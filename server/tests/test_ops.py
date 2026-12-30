"""Provisioning, inventory validation and WAL-safe disaster-recovery tests."""

import copy
import io
import os
import sqlite3
import stat
import tempfile
import time
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from server.ops import (
    copy_database,
    create_user,
    import_inventory,
    init_database,
    inspect_database,
    load_document,
    main,
    maintenance,
    manage_user,
    read_password,
)
from server.common.db import connect
from server.common.errors import APIError
from server.common.security import password_matches
from server.web import create_app


def inventory():
    return {
        "version": 1,
        "lots": [
            {
                "id": 101,
                "name": "Test operator lot",
                "lat": 25.0,
                "lng": 55.0,
                "category": "free",
                "zoneType": "parking-lot",
                "hourlyRate": 0,
                "serviceFee": 0,
                "spots": [
                    {"id": "P-01", "type": "standard"},
                    {"id": "P-02", "type": "standard"},
                ],
            }
        ],
    }


def profile():
    return {
        "fullName": "Test Operator User",
        "studentId": "TEST-01",
        "email": "ops-test@uaeu.ac.ae",
        "phone": "+971000000000",
        "vehiclePlate": "TEST-01",
        "userType": "staff",
        "gender": "female",
    }


class OpsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "production.db"
        init_database(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def import_lots(self):
        return import_inventory(self.path, inventory(), operator_authorized=True)

    def create_account(self):
        return create_user(
            self.path, profile(), "long-test-password", identity_verified=True
        )["userId"]

    def test_production_init_never_seeds_and_is_idempotent(self):
        first = inspect_database(self.path)
        self.assertEqual(first["inventoryMode"], "unconfigured")
        self.assertEqual(first["lots"], 0)
        self.assertEqual(first["users"], 0)
        with self.assertRaises(ValueError):
            inspect_database(self.path, production=True)
        self.assertEqual(init_database(self.path)["inventoryMode"], "unconfigured")

    def test_cli_init_and_permissions_and_required_database(self):
        path = Path(self.temp.name) / "cli" / "parking.db"
        old = os.umask(0o022)
        try:
            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    main(["--database", str(path), "init", "--production"]), 0
                )
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
        finally:
            os.umask(old)
        with patch.dict(os.environ, {}, clear=True), redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                main(["check"])

    def test_inventory_authority_and_full_validation(self):
        with self.assertRaises(ValueError):
            import_inventory(self.path, inventory())
        variants = []
        for field, value in (
            ("category", "paid"),
            ("hourlyRate", 3),
            ("serviceFee", True),
            ("lat", float("nan")),
            ("lng", 181),
            ("id", True),
            ("zoneType", "unknown"),
            ("spots", []),
            ("name", ""),
        ):
            data = inventory()
            data["lots"][0][field] = value
            variants.append(data)
        data = inventory()
        data["lots"].append(copy.deepcopy(data["lots"][0]))
        variants.append(data)
        data = inventory()
        data["lots"][0]["spots"].append({"id": "P-01", "type": "standard"})
        variants.append(data)
        data = inventory()
        data["lots"][0]["spots"][0]["type"] = "accessible"
        variants.append(data)
        for data in variants:
            with self.subTest(data=data), self.assertRaises((ValueError, APIError)):
                import_inventory(self.path, data, operator_authorized=True)
        self.assertEqual(inspect_database(self.path)["lots"], 0)

    def test_inventory_import_updates_additively_no_deletion(self):
        self.assertEqual(self.import_lots()["spots"], 2)
        self.assertEqual(
            inspect_database(self.path, production=True)["inventoryMode"], "operator"
        )
        updated = inventory()
        updated["lots"][0]["name"] = "Renamed operator lot"
        updated["lots"][0]["spots"].append({"id": "P-03", "type": "standard"})
        import_inventory(self.path, updated, operator_authorized=True)
        with self.assertRaises(ValueError):
            self.import_lots()
        with closing(connect(self.path)) as db:
            self.assertEqual(
                db.execute("SELECT name FROM lots").fetchone()[0],
                "Renamed operator lot",
            )
        self.assertEqual(inspect_database(self.path)["spots"], 3)

    def test_no_relabeling_demo_or_old_unconfigured_inventory(self):
        demo = Path(self.temp.name) / "demo.db"
        init_database(demo, production=False)
        with self.assertRaises(ValueError):
            import_inventory(demo, inventory(), operator_authorized=True)
        with self.assertRaises(ValueError):
            init_database(demo)
        self.assertEqual(inspect_database(demo)["inventoryMode"], "simulated")
        with closing(connect(demo)) as db, db:
            db.execute(
                "UPDATE app_metadata SET value='unconfigured' WHERE key='inventory_mode'"
            )
        with self.assertRaises(ValueError):
            import_inventory(demo, inventory(), operator_authorized=True)

    def test_import_failure_rolls_back_everything(self):
        self.import_lots()
        updated = inventory()
        updated["lots"][0]["name"] = "Must roll back"
        with patch(
            "server.ops.check_inventory", side_effect=ValueError("test failure")
        ):
            with self.assertRaises(ValueError):
                import_inventory(self.path, updated, operator_authorized=True)
        with closing(connect(self.path)) as db:
            self.assertEqual(
                db.execute("SELECT name FROM lots").fetchone()[0], "Test operator lot"
            )

    def test_profile_validation_identity_and_password_protection(self):
        with self.assertRaises(ValueError):
            create_user(self.path, profile(), "long-test-password")
        for password in ("short", "            "):
            with self.assertRaises((ValueError, APIError)):
                create_user(self.path, profile(), password, identity_verified=True)
        bad = profile()
        bad["email"] = "test@uaeu.ac.ae.evil.example"
        with self.assertRaises(APIError):
            create_user(self.path, bad, "long-test-password", identity_verified=True)
        bad = profile()
        bad["password"] = "must-not-read-passwords-from-json"
        with self.assertRaises(ValueError):
            create_user(self.path, bad, "long-test-password", identity_verified=True)
        user = self.create_account()
        with closing(connect(self.path)) as db:
            row = db.execute("SELECT * FROM users WHERE id=?", (user,)).fetchone()
            self.assertNotEqual(row["password_hash"], "long-test-password")
            self.assertTrue(
                password_matches("long-test-password", row["password_hash"])
            )
            self.assertIsNotNone(
                db.execute(
                    "SELECT approved_at FROM account_approvals WHERE user_id=?", (user,)
                ).fetchone()[0]
            )
        with self.assertRaises(sqlite3.IntegrityError):
            self.create_account()
        self.assertEqual(inspect_database(self.path)["users"], 1)

    def test_account_revocation_password_reset_and_reapproval_revoke_sessions(self):
        user = self.create_account()
        for action in ("revoke", "approve", "reset"):
            with closing(connect(self.path)) as db, db:
                db.execute(
                    "INSERT INTO sessions VALUES(?,?,?)",
                    ("test-token", user, time.time() + 1000),
                )
            manage_user(
                self.path,
                user,
                action,
                identity_verified=True,
                password="replacement-password",
            )
            with closing(connect(self.path)) as db:
                self.assertEqual(
                    db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 0
                )
                self.assertEqual(
                    db.execute("SELECT COUNT(*) FROM account_approvals").fetchone()[0],
                    0 if action == "revoke" else 1,
                )
        with closing(connect(self.path)) as db:
            self.assertTrue(
                password_matches(
                    "replacement-password",
                    db.execute("SELECT password_hash FROM users").fetchone()[0],
                )
            )
        with self.assertRaises(ValueError):
            manage_user(self.path, user, "reset", password="replacement-password")
        with self.assertRaises(ValueError):
            manage_user(self.path, "missing-user", "revoke")

    def test_provisioned_account_works_in_production_and_revocation_immediate(self):
        self.import_lots()
        user = self.create_account()
        app = create_app(
            {
                "APP_ENV": "production",
                "DATABASE_PATH": str(self.path),
                "APP_ORIGIN": "https://parking.example.com",
                "COOKIE_SECURE": True,
                "TRUSTED_PROXY_CIDRS": "",
            }
        )
        client = app.test_client()
        base = "https://parking.example.com"
        response = client.post(
            "/api/auth/login",
            base_url=base,
            json={"email": profile()["email"], "password": "long-test-password"},
            headers={"Origin": base},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(client.get("/api/auth/me", base_url=base).status_code, 200)
        manage_user(self.path, user, "revoke")
        self.assertEqual(client.get("/api/auth/me", base_url=base).status_code, 401)

    def test_backup_includes_uncheckpointed_wal_restore_revokes_sessions(self):
        self.import_lots()
        user = self.create_account()
        backup = Path(self.temp.name) / "backup.db"
        restored = Path(self.temp.name) / "restored.db"
        with closing(connect(self.path)) as writer:
            writer.execute("PRAGMA wal_autocheckpoint=0")
            writer.execute(
                "INSERT INTO sessions VALUES(?,?,?)",
                ("persisted-token", user, time.time() + 1000),
            )
            writer.commit()
            self.assertTrue(Path(str(self.path) + "-wal").exists())
            copy_database(self.path, backup)
        self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o600)
        self.assertEqual(
            inspect_database(backup, production=True)["approvedAccounts"], 1
        )
        with closing(connect(backup)) as db:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 1
            )
        copy_database(backup, restored, revoke_sessions=True)
        self.assertEqual(inspect_database(restored, production=True)["spots"], 2)
        with closing(connect(restored)) as db:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 0
            )
        self.assertFalse(any(Path(self.temp.name).glob(".parking-snapshot-*")))

    def test_restore_locks_stale_credentials_until_reset_and_explicit_reapproval(self):
        self.import_lots()
        user = self.create_account()
        backup = Path(self.temp.name) / "before-security-change.db"
        restored = Path(self.temp.name) / "restored-security.db"
        copy_database(self.path, backup)
        manage_user(
            self.path,
            user,
            "reset",
            identity_verified=True,
            password="changed-after-backup",
        )
        manage_user(self.path, user, "revoke")
        copy_database(backup, restored, revoke_sessions=True)
        counts = inspect_database(restored, production=True)
        self.assertEqual(counts["approvedAccounts"], 0)
        self.assertEqual(counts["recoveryRequiredAccounts"], 1)
        app = create_app(
            {
                "APP_ENV": "production",
                "DATABASE_PATH": str(restored),
                "APP_ORIGIN": "https://parking.example.com",
                "COOKIE_SECURE": True,
                "TRUSTED_PROXY_CIDRS": "",
            }
        )
        client = app.test_client()
        base = "https://parking.example.com"

        def login(password):
            return client.post(
                "/api/auth/login",
                base_url=base,
                headers={"Origin": base},
                json={"email": profile()["email"], "password": password},
            )

        self.assertEqual(login("long-test-password").status_code, 403)
        with self.assertRaisesRegex(ValueError, "new password"):
            manage_user(restored, user, "approve", identity_verified=True)
        with self.assertRaisesRegex(ValueError, "different password"):
            manage_user(
                restored,
                user,
                "reset",
                identity_verified=True,
                password="long-test-password",
            )
        manage_user(
            restored,
            user,
            "reset",
            identity_verified=True,
            password="fresh-recovery-password",
        )
        self.assertEqual(inspect_database(restored)["recoveryRequiredAccounts"], 0)
        self.assertEqual(login("fresh-recovery-password").status_code, 403)
        manage_user(restored, user, "approve", identity_verified=True)
        self.assertEqual(login("long-test-password").status_code, 401)
        self.assertEqual(login("fresh-recovery-password").status_code, 200)
        self.assertEqual(client.get("/api/auth/me", base_url=base).status_code, 200)

    def test_restore_recovery_marker_blocks_approval_bypass_and_development_login(self):
        self.import_lots()
        user = self.create_account()
        restored = Path(self.temp.name) / "recovery-marker.db"
        copy_database(self.path, restored, revoke_sessions=True)
        with closing(connect(restored)) as db, db:
            db.execute(
                "INSERT INTO account_approvals VALUES (?,?)", (user, time.time())
            )
        for env in ("production", "development"):
            app = create_app(
                {
                    "APP_ENV": env,
                    "DATABASE_PATH": str(restored),
                    "APP_ORIGIN": "https://parking.example.com",
                    "COOKIE_SECURE": True,
                    "TRUSTED_PROXY_CIDRS": "",
                }
            )
            response = app.test_client().post(
                "/api/auth/login",
                base_url="https://parking.example.com",
                headers={"Origin": "https://parking.example.com"},
                json={"email": profile()["email"], "password": "long-test-password"},
            )
            self.assertEqual(response.status_code, 403)
            self.assertNotIn("Set-Cookie", response.headers)
        manage_user(
            restored,
            user,
            "reset",
            identity_verified=True,
            password="fresh-recovery-password",
        )
        self.assertEqual(inspect_database(restored)["approvedAccounts"], 0)

    def test_backup_restore_refuse_overwrite_missing_sources_and_symlinks(self):
        with self.assertRaises(ValueError):
            copy_database(self.path, self.path)
        with self.assertRaises(ValueError):
            copy_database(
                Path(self.temp.name) / "missing.db", Path(self.temp.name) / "out.db"
            )
        self.assertFalse((Path(self.temp.name) / "missing.db").exists())
        linked = Path(self.temp.name) / "linked.db"
        linked.symlink_to(self.path)
        with self.assertRaises(ValueError):
            copy_database(linked, Path(self.temp.name) / "out.db")
        with self.assertRaises(ValueError):
            copy_database(self.path, linked)

    def test_backup_failure_has_no_partial_destination(self):
        output = Path(self.temp.name) / "out.db"
        with patch("server.ops.check_ready", side_effect=ValueError("test failure")):
            with self.assertRaises(ValueError):
                copy_database(self.path, output)
        self.assertFalse(output.exists())
        self.assertFalse(any(Path(self.temp.name).glob(".parking-snapshot-*")))

    def test_maintenance_preserves_idempotency_and_accounts(self):
        user = self.create_account()
        now = time.time()
        with closing(connect(self.path)) as db, db:
            db.executemany(
                "INSERT INTO sessions VALUES (?,?,?)",
                [("expired", user, now - 10), ("valid", user, now + 10000)],
            )
            db.execute(
                "INSERT INTO login_attempts VALUES ('old','127.0.0.1','test',?)",
                (now - 1000,),
            )
            db.execute(
                "INSERT INTO rate_limit_attempts VALUES ('old','127.0.0.1','sensitive',?)",
                (now - 1000,),
            )
            db.execute(
                "INSERT INTO idempotency_keys VALUES (?,'keep-this-key','hash','{}',200,?)",
                (user, now - 100000),
            )
        result = maintenance(self.path)
        self.assertEqual(result["expiredSessionsRemoved"], 1)
        with closing(connect(self.path)) as db:
            for table in ("users", "account_approvals", "idempotency_keys", "sessions"):
                self.assertEqual(
                    db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 1
                )
            for table in ("login_attempts", "rate_limit_attempts"):
                self.assertEqual(
                    db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0
                )

    def test_password_prompts_require_tty_and_confirmation(self):
        with patch("server.ops.sys.stdin.isatty", return_value=False):
            with self.assertRaises(ValueError):
                read_password()
        with (
            patch("server.ops.sys.stdin.isatty", return_value=True),
            patch(
                "server.ops.getpass.getpass",
                side_effect=["long-test-password", "not-matching"],
            ),
        ):
            with self.assertRaises(ValueError):
                read_password()

    def test_input_file_limits_and_invalid_json(self):
        input_file = Path(self.temp.name) / "input.json"
        for raw in (b"[]", b'{"bad":1e999}', b"x" * (2 * 1024 * 1024 + 1)):
            input_file.write_bytes(raw)
            with self.assertRaises((APIError, ValueError)):
                load_document(input_file)


if __name__ == "__main__":
    unittest.main()
