"""Run the original API contract against Flask plus production guard regressions."""

import json
import logging
import os
import sqlite3
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Event
from unittest.mock import patch

from werkzeug.test import create_environ

from server.app import ParkingServer
from server.common.db import SCHEMA_VERSION, connect, initialize
from server.common.security import password_matches
from server.config.settings import Settings
from server.ops import manage_user
from server.service import APIService
from server.tests import test_api
from server.web import create_app


class FlaskAPITests(test_api.APITests):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "parking.db"
        self.config = {
            "APP_ENV": "development",
            "DATABASE_PATH": str(self.db_path),
            "APP_ORIGIN": "https://parking.example",
            "COOKIE_SECURE": False,
            "TRUSTED_PROXY_CIDRS": "",
        }
        self.base_url = "http://localhost"
        self.app = create_app(self.config)
        self.server = self.app.extensions["parking"]
        self.cookie = None
        self.start = time.time() + 3600

    def tearDown(self):
        self.temp.cleanup()

    def sql(self, query, parameters=()):
        with closing(connect(self.db_path)) as db, db:
            return [tuple(row) for row in db.execute(query, parameters).fetchall()]

    def request(self, method, path, data=None, *, cookie=True, headers=None, raw=None):
        request_headers = {}
        if raw is not None or data is not None:
            request_headers["Content-Type"] = "application/json"
        if cookie is True:
            cookie = self.cookie
        if cookie:
            request_headers["Cookie"] = cookie
        request_headers.update(headers or {})
        body = (
            raw
            if raw is not None
            else json.dumps(data).encode()
            if data is not None
            else None
        )
        # Independent clients ensure concurrency tests exercise separate WSGI requests.
        result = self.app.test_client(use_cookies=False).open(
            path,
            method=method,
            data=body,
            headers=request_headers,
            base_url=self.base_url,
        )
        self.assertEqual(result.content_type, "application/json; charset=utf-8")
        payload = result.get_json()
        if result.status_code >= 400:
            self.assertEqual(set(payload), {"error"})
        return result.status_code, payload, dict(result.headers)

    def production(self, approve=True):
        user, _ = self.register()
        self.sql("UPDATE lots SET category='free',hourly_rate=0,service_fee=0")
        self.sql("UPDATE app_metadata SET value='operator' WHERE key='inventory_mode'")
        if approve:
            self.sql(
                "INSERT INTO account_approvals VALUES (?,?)", (user["id"], time.time())
            )
        self.config.update(APP_ENV="production", COOKIE_SECURE=True)
        self.app = create_app(self.config)
        self.server = self.app.extensions["parking"]
        self.base_url = "https://parking.example"
        return user

    def login_interleaved_with(self, mutation):
        verified, resume = Event(), Event()

        def verify_then_pause(password, stored):
            matched = password_matches(password, stored)
            verified.set()
            if not resume.wait(5):
                raise TimeoutError("Test did not release password verification")
            return matched

        with patch(
            "server.modules.auth.service.password_matches", side_effect=verify_then_pause
        ) as verify:
            with ThreadPoolExecutor(max_workers=1) as pool:
                login = pool.submit(
                    self.request,
                    "POST",
                    "/api/auth/login",
                    {"email": "person@uaeu.ac.ae", "password": "password123"},
                    cookie=False,
                )
                try:
                    self.assertTrue(
                        verified.wait(5), "Login did not reach password verification"
                    )
                    mutation()
                finally:
                    resume.set()
                response = login.result(timeout=5)
            verify.assert_called_once()
        return response

    def test_login_password_reset_during_verification_rejects_stale_credentials(self):
        user = self.production()
        response = self.login_interleaved_with(
            lambda: manage_user(
                self.db_path,
                user["id"],
                "reset",
                identity_verified=True,
                password="replacement-password",
            )
        )
        self.assertEqual(response[:2], (401, {"error": "Invalid email or password"}))
        self.assertNotIn("Set-Cookie", response[2])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM sessions")[0][0], 0)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM login_attempts")[0][0], 1)
        self.assertEqual(self.request("GET", "/api/auth/me")[0], 401)
        status, _, headers = self.request(
            "POST",
            "/api/auth/login",
            {
                "email": "person@uaeu.ac.ae",
                "password": "replacement-password",
            },
            cookie=False,
        )
        self.assertEqual(status, 200)
        self.assertIn("Set-Cookie", headers)

    def test_login_approval_revoked_during_verification_creates_no_session(self):
        user = self.production()
        response = self.login_interleaved_with(
            lambda: manage_user(self.db_path, user["id"], "revoke")
        )
        self.assertEqual(response[:2], (403, {"error": "Account approval required"}))
        self.assertNotIn("Set-Cookie", response[2])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM sessions")[0][0], 0)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM login_attempts")[0][0], 1)
        self.assertEqual(self.request("GET", "/api/auth/me")[0], 401)

    def test_login_missing_user_after_verification_returns_generic_unauthorized(self):
        user = self.production()

        def remove_user():
            with closing(connect(self.db_path)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
                db.execute(
                    "DELETE FROM account_approvals WHERE user_id=?", (user["id"],)
                )
                db.execute("DELETE FROM users WHERE id=?", (user["id"],))

        response = self.login_interleaved_with(remove_user)
        self.assertEqual(response[:2], (401, {"error": "Invalid email or password"}))
        self.assertNotIn("Set-Cookie", response[2])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM sessions")[0][0], 0)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM login_attempts")[0][0], 1)

    def test_login_approval_and_session_creation_hold_same_write_lock(self):
        user = self.production()
        original_check = APIService.check_approval
        original_create = APIService.create_session
        connections = []

        def check_locked(service, db, user_id):
            self.assertTrue(db.in_transaction)
            with closing(connect(self.db_path)) as other:
                other.execute("PRAGMA busy_timeout=0")
                with self.assertRaises(sqlite3.OperationalError):
                    other.execute("BEGIN IMMEDIATE")
            connections.append(db)
            return original_check(service, db, user_id)

        def create_locked(service, db, user_id):
            self.assertTrue(db.in_transaction)
            self.assertIs(db, connections[0])
            return original_create(service, db, user_id)

        with (
            patch.object(APIService, "check_approval", check_locked),
            patch.object(APIService, "create_session", create_locked),
        ):
            status, _, headers = self.request(
                "POST",
                "/api/auth/login",
                {
                    "email": "person@uaeu.ac.ae",
                    "password": "password123",
                },
                cookie=False,
            )
        self.assertEqual(status, 200)
        self.assertEqual(len(connections), 1)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM login_attempts")[0][0], 0)
        self.cookie = headers["Set-Cookie"].split(";", 1)[0]
        self.assertEqual(self.request("GET", "/api/auth/me")[0], 200)
        manage_user(self.db_path, user["id"], "approve", identity_verified=True)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM sessions")[0][0], 0)
        self.assertEqual(self.request("GET", "/api/auth/me")[0], 401)

    def test_public_config_development_is_allowlisted_startup_snapshot(self):
        expected = {
            "environment": "development",
            "inventoryMode": "simulated",
            "registrationEnabled": True,
            "paymentsEnabled": False,
        }
        self.assertEqual(
            self.request("GET", "/api/config", cookie=False)[:2], (200, expected)
        )
        self.sql(
            "UPDATE app_metadata SET value='unconfigured' WHERE key='inventory_mode'"
        )
        with patch(
            "server.service.connect",
            side_effect=AssertionError("Config must not access the database"),
        ):
            status, payload, headers = self.request("GET", "/api/config", cookie=False)
        self.assertEqual((status, payload), (200, expected))
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertNotIn("Set-Cookie", headers)
        self.app = create_app(self.config)
        self.assertEqual(
            self.request("GET", "/api/config", cookie=False)[1],
            {**expected, "inventoryMode": "unconfigured"},
        )

    def test_production_idempotency_storage_failure_rolls_back_reservation(self):
        self.production()
        headers = {
            "Origin": "https://parking.example",
            "Idempotency-Key": "atomic-write-0001",
        }
        self.sql("""CREATE TRIGGER reject_idempotency BEFORE INSERT ON idempotency_keys
                    BEGIN SELECT RAISE(ABORT, 'injected storage failure'); END""")
        self.assertEqual(
            self.request("POST", "/api/reservations", self.booking(), headers=headers)[
                0
            ],
            503,
        )
        self.assertEqual(self.sql("SELECT COUNT(*) FROM reservations")[0][0], 0)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM idempotency_keys")[0][0], 0)
        self.sql("DROP TRIGGER reject_idempotency")
        response = self.request(
            "POST", "/api/reservations", self.booking(), headers=headers
        )
        self.assertEqual(response[0], 201)
        self.assertEqual(
            self.request("POST", "/api/reservations", self.booking(), headers=headers)[
                :2
            ],
            response[:2],
        )
        self.assertEqual(self.sql("SELECT COUNT(*) FROM reservations")[0][0], 1)

    def test_public_config_production_is_allowlisted_and_unauthenticated(self):
        self.production(approve=False)
        self.cookie = None
        expected = {
            "environment": "production",
            "inventoryMode": "operator",
            "registrationEnabled": False,
            "paymentsEnabled": False,
        }
        with patch(
            "server.service.connect",
            side_effect=AssertionError("Config must not access the database"),
        ):
            self.assertEqual(
                self.request("GET", "/api/config", cookie=False)[:2], (200, expected)
            )

    def test_database_and_sessions_survive_server_restart(self):
        self.register()
        booking = self.reserve()
        self.app = create_app(self.config)
        self.assertEqual(self.request("GET", "/api/auth/me")[0], 200)
        self.assertEqual(
            self.request("GET", "/api/reservations")[1]["reservations"][0]["id"],
            booking["id"],
        )
        self.assertFalse(self.spots()[0]["available"])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM spots")[0][0], 64)

    def test_version_zero_migration_preserves_accounts_sessions_and_reservations(self):
        user, _ = self.register()
        booking = self.reserve()
        with closing(connect(self.db_path)) as db, db:
            for table in (
                "account_approvals",
                "idempotency_keys",
                "rate_limit_attempts",
                "app_metadata",
            ):
                db.execute(f"DROP TABLE {table}")
            db.execute("ALTER TABLE lots DROP COLUMN hourly_rate")
            db.execute("ALTER TABLE lots DROP COLUMN service_fee")
            db.execute("PRAGMA user_version=0")
        self.app = create_app(self.config)
        self.assertEqual(
            self.request("GET", "/api/auth/me")[1]["user"]["id"], user["id"]
        )
        self.assertEqual(
            self.request("GET", "/api/reservations")[1]["reservations"][0]["id"],
            booking["id"],
        )
        self.assertEqual(self.sql("SELECT COUNT(*) FROM spots")[0][0], 64)

    def test_production_registration_approval_and_old_sessions(self):
        user = self.production(approve=False)
        origin = {"Origin": "https://parking.example"}
        self.assertEqual(
            self.request(
                "POST", "/api/auth/register", self.registration(), headers=origin
            )[0],
            403,
        )
        self.assertEqual(self.request("GET", "/api/auth/me")[0], 403)
        credentials = {"email": "person@uaeu.ac.ae", "password": "password123"}
        self.assertEqual(
            self.request("POST", "/api/auth/login", credentials, cookie=False)[0], 403
        )
        self.sql(
            "INSERT INTO account_approvals VALUES (?,?)", (user["id"], time.time())
        )
        self.assertEqual(self.request("GET", "/api/auth/me")[0], 200)
        status, _, headers = self.request(
            "POST", "/api/auth/login", credentials, headers=origin
        )
        self.assertEqual(status, 200)
        self.assertIn("Secure", headers["Set-Cookie"])
        self.cookie = headers["Set-Cookie"].split(";")[0]
        self.sql("DELETE FROM account_approvals")
        self.assertEqual(self.request("GET", "/api/auth/me")[0], 403)

    def test_production_origin_and_host(self):
        self.production()
        for origin in (
            "http://localhost:5173",
            "https://evil.example",
            "https://parking.example/",
            "https://parking.example:443",
            "null",
        ):
            self.assertEqual(
                self.request(
                    "PATCH",
                    "/api/profile",
                    {"phone": "123"},
                    headers={"Origin": origin},
                )[0],
                403,
            )
        for headers in (
            {},
            {"Sec-Fetch-Site": "same-origin"},
            {"X-Forwarded-Host": "parking.example"},
        ):
            self.assertEqual(
                self.request(
                    "PATCH", "/api/profile", {"phone": "123"}, headers=headers
                )[0],
                403,
            )
        self.assertEqual(
            self.request(
                "PATCH",
                "/api/profile",
                {"phone": "123"},
                headers={"Origin": "https://parking.example"},
            )[0],
            200,
        )
        # Cookie-free CLI clients may authenticate without Origin.
        self.assertEqual(
            self.request(
                "POST",
                "/api/auth/login",
                {"email": "person@uaeu.ac.ae", "password": "password123"},
                cookie=False,
            )[0],
            200,
        )
        for host in ("localhost", "evil.example", "sub.parking.example", "127.0.0.1"):
            status, _, headers = self.request(
                "GET",
                "/api/health",
                headers={"Host": host, "X-Forwarded-Host": "parking.example"},
            )
            self.assertEqual(status, 400)
            self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(
            self.request(
                "GET",
                "/api/health",
                headers={"Host": "parking.example", "X-Forwarded-Host": "evil.example"},
            )[0],
            200,
        )

    def test_production_idempotency_required_replayed_and_mismatch(self):
        self.production()
        headers = {"Origin": "https://parking.example"}
        self.assertEqual(
            self.request("POST", "/api/reservations", self.booking(), headers=headers)[
                0
            ],
            400,
        )
        for key in ("", "short", "x" * 129, "abcdefgh bad"):
            self.assertEqual(
                self.request(
                    "POST",
                    "/api/reservations",
                    self.booking(),
                    headers={**headers, "Idempotency-Key": key},
                )[0],
                400,
            )
        headers["Idempotency-Key"] = "reservation-0001"
        first = self.request(
            "POST", "/api/reservations", self.booking(), headers=headers
        )
        self.assertEqual(first[0], 201)
        self.assertEqual(first[1]["reservation"]["total"], 0)
        self.assertEqual(
            self.request("POST", "/api/reservations", self.booking(), headers=headers)[
                :2
            ],
            first[:2],
        )
        self.assertEqual(
            self.request(
                "POST", "/api/reservations", self.booking(duration=2), headers=headers
            )[0],
            409,
        )
        self.assertEqual(self.sql("SELECT COUNT(*) FROM reservations")[0][0], 1)
        path = "/api/reservations/" + first[1]["reservation"]["id"] + "/extend"
        self.assertEqual(
            self.request(
                "POST",
                path,
                {"hours": 1},
                headers={"Origin": "https://parking.example"},
            )[0],
            400,
        )
        headers["Idempotency-Key"] = "extension-000001"
        extension = self.request("POST", path, {"hours": 1}, headers=headers)
        self.assertEqual(extension[0], 200)
        self.assertEqual(
            self.request("POST", path, {"hours": 1}, headers=headers)[:2], extension[:2]
        )
        self.assertEqual(extension[1]["reservation"]["duration"], 2)

    def test_idempotency_concurrent_persistent_and_failed_response(self):
        self.register()
        headers = {"Idempotency-Key": "concurrent-0001"}

        def book(_):
            return self.request(
                "POST", "/api/reservations", self.booking(), headers=headers
            )[:2]

        with ThreadPoolExecutor(max_workers=4) as pool:
            replies = list(pool.map(book, range(4)))
        self.assertTrue(all(reply == replies[0] for reply in replies))
        self.assertEqual(replies[0][0], 201)
        self.app = create_app(self.config)
        self.assertEqual(book(0), replies[0])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM reservations")[0][0], 1)
        failed_headers = {"Idempotency-Key": "conflict-key-01"}
        failure = self.request(
            "POST", "/api/reservations", self.booking(), headers=failed_headers
        )
        self.assertEqual(failure[0], 409)
        self.sql("UPDATE reservations SET state='cancelled'")
        self.assertEqual(
            self.request(
                "POST", "/api/reservations", self.booking(), headers=failed_headers
            )[:2],
            failure[:2],
        )

    def test_dynamic_inventory_and_pricing(self):
        self.register()
        self.sql("DELETE FROM spots WHERE lot_id=1 AND id!='A-23'")
        self.sql("UPDATE lots SET hourly_rate=7,service_fee=2 WHERE id=1")
        lot = self.request("GET", "/api/lots")[1]["lots"][0]
        self.assertEqual((lot["total"], lot["available"], lot["hourlyRate"]), (1, 1, 7))
        booking = self.reserve(duration=2)
        self.assertEqual(booking["total"], 16)
        extended = self.request(
            "POST", "/api/reservations/" + booking["id"] + "/extend", {"hours": 1}
        )
        self.assertEqual(extended[1]["reservation"]["total"], 23)

    def test_strict_json_finite_nested_and_size(self):
        for raw in (
            b'{"x":1e999}',
            b'{"x":{"n":NaN}}',
            b'{"x":[-Infinity]}',
            b"[" * 1500,
            b'{"x":1}\n{}',
        ):
            self.assertEqual(self.request("POST", "/api/auth/login", raw=raw)[0], 400)
        self.assertEqual(
            self.request("POST", "/api/auth/login", raw=b" " * 16385)[0], 413
        )

    def test_wsgi_terminated_stream_body_limit(self):
        environ = create_environ(
            "/api/auth/login",
            method="POST",
            base_url="http://localhost",
            data=b"{}" + b" " * 16385,
            content_type="application/json",
        )
        environ.pop("CONTENT_LENGTH", None)
        environ["wsgi.input_terminated"] = True
        environ["REMOTE_ADDR"] = "127.0.0.1"
        result = self.app.test_client().open(environ)
        self.assertEqual(result.status_code, 413)
        self.assertEqual(set(result.get_json()), {"error"})

    def test_structured_logs_and_security_headers(self):
        with self.assertLogs("server.http", level=logging.INFO) as captured:
            status, _, headers = self.request(
                "GET",
                "/unknown-person@example.com?password=private",
                headers={"X-Request-ID": "secret-person"},
            )
        self.assertEqual(status, 404)
        record = json.loads(captured.records[0].getMessage())
        self.assertEqual(set(record), {"method", "status", "request_id"})
        self.assertEqual(record["request_id"], headers["X-Request-ID"])
        self.assertEqual(len(record["request_id"]), 32)
        self.assertNotIn("private", str(captured.output))
        self.assertNotIn("person", str(captured.output))
        self.assertEqual(headers["X-Frame-Options"], "DENY")
        self.assertEqual(headers["Referrer-Policy"], "no-referrer")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["Cache-Control"], "no-store")
        with patch(
            "server.service.connect", side_effect=RuntimeError("secret-path-password")
        ):
            with self.assertLogs("server.http", level=logging.INFO) as captured:
                self.assertEqual(self.request("GET", "/api/lots")[0], 500)
            self.assertNotIn("secret-path", str(captured.output))

    def test_readiness_database_errors_and_liveness(self):
        self.assertEqual(self.request("GET", "/api/ready")[0], 200)
        with patch(
            "server.service.connect",
            side_effect=sqlite3.OperationalError("secret-db-path"),
        ):
            self.assertEqual(
                self.request("GET", "/api/ready")[:2],
                (503, {"error": "Database temporarily unavailable"}),
            )
            self.assertEqual(self.request("GET", "/api/health")[0], 200)
        self.production()
        self.assertEqual(self.request("GET", "/api/ready")[0], 200)
        self.sql("UPDATE lots SET service_fee=1 WHERE id=1")
        self.assertEqual(self.request("GET", "/api/ready")[0], 503)
        self.assertEqual(self.request("GET", "/api/health")[0], 200)
        self.assertEqual(
            self.request(
                "POST",
                "/api/reservations",
                self.booking(),
                headers={
                    "Origin": "https://parking.example",
                    "Idempotency-Key": "unsafe-key-001",
                },
            )[0],
            503,
        )
        self.assertEqual(self.sql("SELECT COUNT(*) FROM reservations")[0][0], 0)

    def test_persistent_registration_and_sensitive_rate_limits(self):
        with closing(connect(self.db_path)) as db, db:
            db.executemany(
                "INSERT INTO rate_limit_attempts VALUES (?,?,?,?)",
                [(str(i), "127.0.0.1", "registration", time.time()) for i in range(20)],
            )
        self.app = create_app(self.config)
        self.assertEqual(
            self.request(
                "POST",
                "/api/auth/register",
                self.registration(),
                headers={"X-Forwarded-For": "8.8.8.8", "X-Real-IP": "8.8.4.4"},
            )[0],
            429,
        )
        self.sql("UPDATE rate_limit_attempts SET attempted_at=?", (time.time() - 901,))
        self.register()
        with closing(connect(self.db_path)) as db, db:
            db.executemany(
                "INSERT INTO rate_limit_attempts VALUES (?,?,?,?)",
                [
                    ("s" + str(i), "127.0.0.1", "sensitive", time.time())
                    for i in range(120)
                ],
            )
        self.assertEqual(
            self.request("PATCH", "/api/profile", {"phone": "123"})[0], 429
        )


class ConfigurationAndMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "parking.db"
        self.config = {
            "APP_ENV": "production",
            "APP_ORIGIN": "https://parking.example",
            "COOKIE_SECURE": True,
            "DATABASE_PATH": str(self.path),
        }

    def tearDown(self):
        self.temp.cleanup()

    def test_configuration_guards(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(Settings.load().production)
            for changes in (
                {"APP_ENV": "typo"},
                {"APP_ORIGIN": "http://parking.example"},
                {"APP_ORIGIN": "https://localhost"},
                {"APP_ORIGIN": "https://foo.localhost."},
                {"APP_ORIGIN": "https://127.0.0.2"},
                {"APP_ORIGIN": "https://[::1]"},
                {"APP_ORIGIN": "https://parking.example/path"},
                {"APP_ORIGIN": "https://parking.example?"},
                {"APP_ORIGIN": "https://."},
                {"APP_ORIGIN": "https://evil_example"},
                {"COOKIE_SECURE": False},
                {"DATABASE_PATH": "relative.db"},
                {"DATABASE_PATH": ""},
                {"SESSION_TTL_SECONDS": 0},
                {"SESSION_TTL_SECONDS": "bad"},
            ):
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    Settings.load({**self.config, **changes})
            no_database = dict(self.config)
            del no_database["DATABASE_PATH"]
            with self.assertRaises(ValueError):
                Settings.load(no_database)
        with patch.dict(os.environ, {"APP_ENV": "production"}):
            with self.assertRaisesRegex(ValueError, "development-only"):
                ParkingServer(("127.0.0.1", 0), self.path)

    def test_production_inventory_startup_guards(self):
        with self.assertRaisesRegex(ValueError, "operator"):
            create_app(self.config)
        with closing(connect(self.path)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM lots").fetchone()[0], 0)
            db.execute(
                "UPDATE app_metadata SET value='operator' WHERE key='inventory_mode'"
            )
        with self.assertRaisesRegex(ValueError, "contain"):
            create_app(self.config)
        with closing(connect(self.path)) as db, db:
            db.execute(
                "INSERT INTO lots VALUES (1,'Operator lot','',25,55,'paid','parking-lot',3,1)"
            )
            db.execute("INSERT INTO spots VALUES (1,'P-1','standard')")
        with self.assertRaisesRegex(ValueError, "free"):
            create_app(self.config)
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE lots SET category='free',hourly_rate=0,service_fee=1")
        with self.assertRaises(ValueError):
            create_app(self.config)
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE lots SET service_fee=0")
        self.assertIsNotNone(create_app(self.config))

    def test_version_zero_migration_is_nondestructive_and_no_reseed(self):
        # Original version-zero inventory schema, independent of current migrations.
        schema = """
            CREATE TABLE lots (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, distance TEXT NOT NULL,
                lat REAL NOT NULL, lng REAL NOT NULL, category TEXT NOT NULL,
                zoneType TEXT NOT NULL);
            CREATE TABLE spots (
                lot_id INTEGER NOT NULL REFERENCES lots(id), id TEXT NOT NULL,
                type TEXT NOT NULL DEFAULT 'standard', PRIMARY KEY(lot_id,id));
        """
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript(schema)
            db.execute(
                "INSERT INTO lots VALUES (99,'Existing','',25,55,'free','street')"
            )
            db.execute("INSERT INTO spots VALUES (99,'X','standard')")
        initialize(self.path, seed_demo=False)
        initialize(self.path, seed_demo=True)
        with closing(connect(self.path)) as db, db:
            self.assertEqual(
                db.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION
            )
            self.assertEqual(db.execute("SELECT COUNT(*) FROM lots").fetchone()[0], 1)
            row = db.execute("SELECT * FROM lots").fetchone()
            self.assertEqual(
                (row["id"], row["hourly_rate"], row["service_fee"]), (99, 0, 0)
            )
            self.assertEqual(
                db.execute(
                    "SELECT value FROM app_metadata WHERE key='inventory_mode'"
                ).fetchone()[0],
                "unconfigured",
            )
            db.execute("PRAGMA user_version=999")
        with self.assertRaisesRegex(ValueError, "schema"):
            initialize(self.path)
        with closing(connect(self.path)) as db, db:
            self.assertEqual(
                db.execute("SELECT name FROM lots").fetchone()[0], "Existing"
            )


if __name__ == "__main__":
    unittest.main()
