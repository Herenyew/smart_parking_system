"""HTTP integration tests; all databases and listeners are temporary."""

import hashlib
import http.client
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from server.app import COOKIE_NAME, ParkingServer
from server.common.db import SPOT_IDS


class APITests(unittest.TestCase):
    cookie: str | None = None

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "parking.db"
        self.server = ParkingServer(
            ("127.0.0.1", 0), self.db_path, app_origin="https://parking.example"
        )
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.01},
            daemon=True,
        )
        self.thread.start()
        self.cookie = None
        self.start = time.time() + 3600

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp.cleanup()

    def request(
        self,
        method,
        path,
        data=None,
        *,
        cookie: bool | str | None = True,
        headers=None,
        raw=None,
    ):
        body = (
            raw
            if raw is not None
            else (json.dumps(data).encode() if data is not None else None)
        )
        request_headers = (
            {"Content-Type": "application/json"} if body is not None else {}
        )
        if cookie is True:
            cookie = self.cookie
        if cookie:
            request_headers["Cookie"] = cookie
        request_headers.update(headers or {})
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=10
        )
        try:
            connection.request(method, path, body=body, headers=request_headers)
            response = connection.getresponse()
            payload = response.read()
            response_headers = dict(response.getheaders())
            self.assertEqual(
                response.getheader("Content-Type"), "application/json; charset=utf-8"
            )
            parsed = json.loads(payload)
            if response.status >= 400:
                self.assertEqual(set(parsed), {"error"})
                self.assertIsInstance(parsed["error"], str)
            return response.status, parsed, response_headers
        finally:
            connection.close()

    def registration(self, email: object = "person@uaeu.ac.ae", **changes):
        data = dict(
            fullName="Test Person",
            studentId="20260001",
            email=email,
            phone="+971501234567",
            password="password123",
            vehiclePlate="SHJ 1234",
            userType="student",
            gender="female",
        )
        data.update(changes)
        return data

    def register(self, email="person@uaeu.ac.ae"):
        status, data, headers = self.request(
            "POST", "/api/auth/register", self.registration(email)
        )
        self.assertEqual(status, 201, data)
        self.cookie = headers["Set-Cookie"].split(";", 1)[0]
        return data["user"], headers

    @staticmethod
    def iso(stamp):
        return datetime.fromtimestamp(stamp, timezone.utc).isoformat()

    def booking(self, **changes):
        data = dict(
            lotId=1,
            spotId="A-23",
            startTime=self.iso(self.start),
            duration=1,
            vehicleType="sedan",
        )
        data.update(changes)
        return data

    def reserve(self, **changes):
        status, data, _ = self.request(
            "POST", "/api/reservations", self.booking(**changes)
        )
        self.assertEqual(status, 201, data)
        return data["reservation"]

    def spots(self, start=None, duration=1):
        query = urlencode(
            {
                "start": self.iso(self.start if start is None else start),
                "duration": duration,
            }
        )
        status, data, _ = self.request("GET", "/api/lots/1/spots?" + query)
        self.assertEqual(status, 200, data)
        return data["spots"]

    def sql(self, query, parameters=()):
        with closing(sqlite3.connect(self.db_path)) as db, db:
            return db.execute(query, parameters).fetchall()

    def test_public_health_and_original_simulated_inventory(self):
        status, data, _ = self.request("GET", "/api/health", cookie=False)
        self.assertEqual((status, data), (200, {"ok": True, "inventory": "simulated"}))
        status, data, _ = self.request("GET", "/api/lots", cookie=False)
        self.assertEqual(status, 200)
        self.assertEqual(len(data["lots"]), 8)
        self.assertEqual(data["lots"][0]["name"], "Al Majaz Waterfront")
        self.assertEqual(data["lots"][7]["name"], "Mega Mall Parking")
        for lot in data["lots"]:
            self.assertEqual(
                set(lot),
                {
                    "id",
                    "name",
                    "available",
                    "total",
                    "distance",
                    "lat",
                    "lng",
                    "category",
                    "zoneType",
                    "hourlyRate",
                },
            )
            self.assertEqual((lot["available"], lot["total"]), (8, 8))
            self.assertEqual(lot["hourlyRate"], 0 if lot["category"] == "free" else 3)
        spots = self.spots()
        self.assertEqual([s["id"] for s in spots], list(SPOT_IDS))
        self.assertTrue(all(s["available"] and s["type"] == "standard" for s in spots))

    def test_registration_session_profile_logout_login(self):
        user, headers = self.register("PERSON@UAEU.AC.AE")
        self.assertEqual(user["email"], "person@uaeu.ac.ae")
        self.assertEqual(
            set(user),
            {
                "id",
                "fullName",
                "studentId",
                "email",
                "phone",
                "vehiclePlate",
                "userType",
                "gender",
            },
        )
        for flag in ("HttpOnly", "SameSite=Lax", "Path=/", "Max-Age=604800"):
            self.assertIn(flag, headers["Set-Cookie"])
        self.assertNotIn("Secure", headers["Set-Cookie"])
        for path in ("/api/auth/me", "/api/profile"):
            self.assertEqual(self.request("GET", path)[1], {"user": user})
        stored = self.sql("SELECT password_hash FROM users")[0][0]
        self.assertNotIn("password123", stored)
        assert self.cookie is not None
        token = self.cookie.split("=", 1)[1]
        self.assertEqual(
            self.sql("SELECT token_hash FROM sessions")[0][0],
            hashlib.sha256(token.encode()).hexdigest(),
        )
        self.assertNotIn(token, str(self.sql("SELECT * FROM sessions")))
        status, data, _ = self.request(
            "PATCH",
            "/api/profile",
            {"fullName": "Updated Name", "phone": "123", "vehiclePlate": "NEW 456"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["user"]["fullName"], "Updated Name")
        status, _, headers = self.request("POST", "/api/auth/logout", {})
        self.assertEqual(status, 200)
        self.assertIn("Max-Age=0", headers["Set-Cookie"])
        self.assertEqual(self.request("GET", "/api/auth/me")[0], 401)
        status, data, headers = self.request(
            "POST",
            "/api/auth/login",
            {"email": user["email"], "password": "password123"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["user"]["fullName"], "Updated Name")
        self.assertNotEqual(headers["Set-Cookie"].split(";")[0], self.cookie)

    def test_duplicate_email_and_registration_validation(self):
        self.register()
        self.assertEqual(
            self.request(
                "POST", "/api/auth/register", self.registration("PERSON@uaeu.ac.ae")
            )[0],
            409,
        )
        for changes in (
            {"email": "x@example.org"},
            {"email": "x@uaeu.ac.ae.evil"},
            {"email": "@uaeu.ac.ae"},
            {"password": "short"},
            {"password": None},
            {"phone": 123},
            {"fullName": "  "},
            {"userType": "admin"},
            {"gender": "unknown"},
            {"studentId": ""},
        ):
            with self.subTest(changes=changes):
                self.assertEqual(
                    self.request(
                        "POST", "/api/auth/register", self.registration(**changes)
                    )[0],
                    400,
                )

    def test_private_routes_require_authentication(self):
        for method, path, data in (
            ("GET", "/api/auth/me", None),
            ("POST", "/api/auth/logout", {}),
            ("GET", "/api/profile", None),
            ("PATCH", "/api/profile", {"fullName": "x"}),
            ("GET", "/api/reservations", None),
            ("POST", "/api/reservations", self.booking()),
            ("POST", "/api/reservations/missing/cancel", {}),
            ("POST", "/api/reservations/missing/end", {}),
            ("POST", "/api/reservations/missing/extend", {"hours": 1}),
            ("GET", "/api/notifications", None),
        ):
            with self.subTest(path=path, method=method):
                self.assertEqual(self.request(method, path, data, cookie=False)[0], 401)

    def test_server_calculates_prices_and_status_ignoring_client_claims(self):
        self.register()
        booking = self.reserve(
            total=0, paymentStatus="paid", status="completed", user_id="someone-else"
        )
        self.assertEqual(booking["total"], 4)
        self.assertEqual(booking["paymentStatus"], "not_collected")
        self.assertEqual(booking["status"], "upcoming")
        self.assertEqual(
            len(self.request("GET", "/api/reservations")[1]["reservations"]), 1
        )
        self.assertEqual(
            self.request("GET", "/api/lots/999999999999999999999999/spots")[0], 404
        )

    def test_concurrent_extension_and_booking_cannot_overlap(self):
        self.register()
        booking = self.reserve()
        barrier = threading.Barrier(2)

        def extend():
            barrier.wait(timeout=5)
            return self.request(
                "POST", f"/api/reservations/{booking['id']}/extend", {"hours": 1}
            )[0]

        def book():
            barrier.wait(timeout=5)
            return self.request(
                "POST",
                "/api/reservations",
                self.booking(startTime=self.iso(self.start + 3600)),
            )[0]

        with ThreadPoolExecutor(max_workers=2) as pool:
            extending, booking_next = pool.submit(extend), pool.submit(book)
            results = (extending.result(), booking_next.result())
        self.assertIn(results, ((200, 409), (409, 201)))

    def test_cancelled_reservation_cannot_be_reactivated(self):
        self.register()
        booking = self.reserve()
        path = f"/api/reservations/{booking['id']}"
        self.assertEqual(self.request("POST", path + "/cancel", {})[0], 200)
        for action, data in (("cancel", {}), ("end", {}), ("extend", {"hours": 1})):
            self.assertEqual(self.request("POST", path + "/" + action, data)[0], 409)

    def test_session_expiry_rotation_and_secure_cookie(self):
        self.server.secure_cookie = True
        self.register()
        status, _, headers = self.request(
            "POST",
            "/api/auth/login",
            {"email": "person@uaeu.ac.ae", "password": "password123"},
        )
        self.assertEqual(status, 200)
        self.assertIn("Secure", headers["Set-Cookie"])
        self.assertEqual(
            self.request("GET", "/api/auth/me")[0], 401
        )  # old token revoked
        self.cookie = headers["Set-Cookie"].split(";")[0]
        self.assertEqual(self.request("GET", "/api/auth/me")[0], 200)
        self.sql("UPDATE sessions SET expires_at = ?", (time.time() - 1,))
        self.assertEqual(self.request("GET", "/api/auth/me")[0], 401)
        self.assertEqual(
            self.request("GET", "/api/auth/me", cookie=f"{COOKIE_NAME}=forged")[0], 401
        )

    def test_login_rate_limit_and_window_expiry(self):
        self.register()
        for _ in range(5):
            self.assertEqual(
                self.request(
                    "POST",
                    "/api/auth/login",
                    {"email": "person@uaeu.ac.ae", "password": "wrong"},
                )[0],
                401,
            )
        status, _, headers = self.request(
            "POST",
            "/api/auth/login",
            {"email": "person@uaeu.ac.ae", "password": "password123"},
        )
        self.assertEqual(status, 429)
        self.assertIn("Retry-After", headers)
        self.sql("UPDATE login_attempts SET attempted_at = ?", (time.time() - 901,))
        self.assertEqual(
            self.request(
                "POST",
                "/api/auth/login",
                {"email": "person@uaeu.ac.ae", "password": "password123"},
            )[0],
            200,
        )
        self.assertEqual(
            self.request(
                "POST",
                "/api/auth/login",
                {"email": "unknown@uaeu.ac.ae", "password": "wrong"},
            )[1],
            {"error": "Invalid email or password"},
        )

    def test_login_ip_limit_ignores_forwarding_headers(self):
        self.sql(
            "INSERT INTO login_attempts VALUES ('seed', '127.0.0.1', 'other@uaeu.ac.ae', ?)",
            (time.time(),),
        )
        with closing(sqlite3.connect(self.db_path)) as db, db:
            db.executemany(
                "INSERT INTO login_attempts VALUES (?, ?, ?, ?)",
                [
                    (str(i), "127.0.0.1", f"{i}@uaeu.ac.ae", time.time())
                    for i in range(29)
                ],
            )
        self.assertEqual(
            self.request(
                "POST",
                "/api/auth/login",
                {"email": "unknown@uaeu.ac.ae", "password": "wrong"},
                headers={"X-Forwarded-For": "8.8.8.8"},
            )[0],
            429,
        )

    def test_origin_checks(self):
        for origin in (
            "https://evil.example",
            "null",
            "http://localhost.evil:3000",
            "http://localhost:3000/path",
            "http://localhost@evil.example",
            "http://localhost:bad",
        ):
            with self.subTest(origin=origin):
                self.assertEqual(
                    self.request(
                        "POST", "/api/auth/login", {}, headers={"Origin": origin}
                    )[0],
                    403,
                )
        for index, origin in enumerate(
            (
                "http://localhost:5173",
                "http://127.0.0.1:8443",
                "https://parking.example",
            )
        ):
            with self.subTest(origin=origin):
                self.assertEqual(
                    self.request(
                        "POST",
                        "/api/auth/register",
                        self.registration(f"{index}@uaeu.ac.ae"),
                        headers={"Origin": origin},
                    )[0],
                    201,
                )
        self.assertEqual(
            self.request(
                "POST", "/api/auth/login", {}, headers={"Sec-Fetch-Site": "cross-site"}
            )[0],
            403,
        )

    def test_json_and_method_errors(self):
        for raw in (b"not json", b"[]", b"null", b'{"x":NaN}', b"\xff", b""):
            with self.subTest(raw=raw):
                self.assertEqual(
                    self.request("POST", "/api/auth/login", raw=raw)[0], 400
                )
        self.assertEqual(
            self.request(
                "POST", "/api/auth/login", {}, headers={"Content-Type": "text/plain"}
            )[0],
            415,
        )
        self.assertEqual(
            self.request("POST", "/api/auth/login", raw=b" " * 16385)[0], 413
        )
        self.assertEqual(self.request("PUT", "/api/profile", {})[0], 405)
        self.assertEqual(self.request("OPTIONS", "/api/profile")[0], 405)
        self.assertEqual(self.request("GET", "/missing")[0], 404)

    def test_paid_and_free_bookings_and_notifications(self):
        self.register()
        self.assertEqual(
            self.request("GET", "/api/notifications")[1], {"notifications": []}
        )
        paid = self.reserve(duration=2)
        self.assertEqual(paid["total"], 7)
        self.assertEqual(paid["status"], "upcoming")
        self.assertEqual(paid["paymentStatus"], "not_collected")
        self.assertEqual(paid["lotName"], "Al Majaz Waterfront")
        self.assertEqual(
            set(paid),
            {
                "id",
                "lotId",
                "lotName",
                "spotId",
                "startTime",
                "endTime",
                "duration",
                "vehicleType",
                "total",
                "status",
                "paymentStatus",
            },
        )
        free = self.reserve(lotId=4, duration=4, vehicleType="truck")
        self.assertEqual(free["total"], 0)
        reservations = self.request("GET", "/api/reservations")[1]["reservations"]
        self.assertEqual({r["id"] for r in reservations}, {paid["id"], free["id"]})
        notes = self.request("GET", "/api/notifications")[1]["notifications"]
        self.assertEqual(len(notes), 2)
        for note in notes:
            self.assertEqual(set(note), {"id", "title", "message", "read", "createdAt"})
            self.assertFalse(note["read"])
            self.assertIn("A-23", note["message"])
        self.assertFalse(self.spots()[0]["available"])
        self.assertEqual(
            self.request("GET", "/api/lots")[1]["lots"][0]["available"], 8
        )  # future != occupied now

    def test_conflicts_half_open_boundaries_and_cancellation(self):
        booking = None
        self.register()
        booking = self.reserve()
        for start, duration in (
            (self.start, 1),
            (self.start - 1800, 1),
            (self.start + 1800, 1),
            (self.start - 1800, 2),
        ):
            self.assertEqual(
                self.request(
                    "POST",
                    "/api/reservations",
                    self.booking(startTime=self.iso(start), duration=duration),
                )[0],
                409,
            )
        self.reserve(startTime=self.iso(self.start + 3600))  # back-to-back is valid
        self.reserve(spotId="A-24")
        self.reserve(lotId=2)
        status, data, _ = self.request(
            "POST", f"/api/reservations/{booking['id']}/cancel", {}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["reservation"]["status"], "cancelled")
        self.assertTrue(self.spots()[0]["available"])
        self.reserve()  # cancellation actually releases inventory

    def test_concurrent_conflict_is_transactional(self):
        self.register()
        barrier = threading.Barrier(2)

        def book():
            barrier.wait(timeout=5)
            return self.request("POST", "/api/reservations", self.booking())[0]

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(lambda _: book(), range(2)))
        self.assertEqual(sorted(statuses), [201, 409])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM reservations")[0][0], 1)

    def test_ownership_and_profile_allowlist(self):
        self.register()
        booking = self.reserve()
        self.register("second@uaeu.ac.ae")
        self.assertEqual(
            self.request("GET", "/api/reservations")[1], {"reservations": []}
        )
        self.assertEqual(
            self.request("GET", "/api/notifications")[1], {"notifications": []}
        )
        for action, body in (("cancel", {}), ("end", {}), ("extend", {"hours": 1})):
            self.assertEqual(
                self.request(
                    "POST", f"/api/reservations/{booking['id']}/{action}", body
                )[0],
                404,
            )
        for body in (
            {"email": "changed@uaeu.ac.ae"},
            {"userType": "staff"},
            {"password": "newpassword"},
            {},
            {"fullName": "New", "gender": "male"},
            {"fullName": None},
        ):
            self.assertEqual(self.request("PATCH", "/api/profile", body)[0], 400)
        self.assertEqual(self.sql("SELECT state FROM reservations")[0][0], "booked")

    def test_reservation_invalid_inputs(self):
        self.register()
        for changes in (
            {"startTime": self.iso(time.time() - 1)},
            {"startTime": "2027-01-01T10:00:00"},
            {"startTime": "not-a-date"},
            {"startTime": None},
            {"startTime": "9999-12-31T23:59:59Z"},
            {"duration": 0},
            {"duration": 5},
            {"duration": True},
            {"duration": 1.5},
            {"duration": "1"},
            {"vehicleType": "bike"},
            {"lotId": True},
            {"lotId": "1"},
            {"spotId": "Z-99"},
            {"lotId": 999},
        ):
            with self.subTest(changes=changes):
                self.assertIn(
                    self.request("POST", "/api/reservations", self.booking(**changes))[
                        0
                    ],
                    (400, 404),
                )
        self.assertEqual(self.request("POST", "/api/reservations", {})[0], 400)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM reservations")[0][0], 0)
        for query in (
            "",
            "?start=bad&duration=1",
            "?start=2027-01-01T10:00:00Z&duration=0",
            "?start=2027-01-01T10:00:00Z&duration=1&duration=2",
        ):
            self.assertEqual(self.request("GET", "/api/lots/1/spots" + query)[0], 400)
        self.assertEqual(self.request("GET", "/api/lots/999/spots")[0], 404)

    def test_extension_pricing_limit_and_conflict_rollback(self):
        self.register()
        booking = self.reserve()
        path = f"/api/reservations/{booking['id']}/extend"
        blocker = self.reserve(startTime=self.iso(self.start + 3600))
        self.assertEqual(self.request("POST", path, {"hours": 1})[0], 409)
        saved = self.sql(
            "SELECT duration, total FROM reservations WHERE id = ?", (booking["id"],)
        )[0]
        self.assertEqual(saved, (1, 4))
        self.request("POST", f"/api/reservations/{blocker['id']}/cancel", {})
        for duration in (2, 3, 4):
            status, data, _ = self.request("POST", path, {"hours": 1})
            self.assertEqual(status, 200)
            self.assertEqual(data["reservation"]["duration"], duration)
            self.assertEqual(data["reservation"]["total"], duration * 3 + 1)
        self.assertEqual(self.request("POST", path, {"hours": 1})[0], 400)
        for body in (
            {},
            {"hours": 2},
            {"hours": True},
            {"hours": 1.0},
            {"hours": 1, "total": 0},
        ):
            self.assertEqual(self.request("POST", path, body)[0], 400)
        free = self.reserve(lotId=4)
        self.assertEqual(
            self.request(
                "POST", f"/api/reservations/{free['id']}/extend", {"hours": 1}
            )[1]["reservation"]["total"],
            0,
        )

    def test_active_end_and_completed_status(self):
        self.register()
        booking = self.reserve()
        path = f"/api/reservations/{booking['id']}"
        self.assertEqual(self.request("POST", path + "/end", {})[0], 409)
        # No wall-clock sleeps: move a real stored booking into its active interval.
        self.sql(
            "UPDATE reservations SET start_time = ?, end_time = ? WHERE id = ?",
            (time.time() - 1800, time.time() + 1800, booking["id"]),
        )
        self.assertEqual(
            self.request("GET", "/api/reservations")[1]["reservations"][0]["status"],
            "active",
        )
        self.assertEqual(self.request("GET", "/api/lots")[1]["lots"][0]["available"], 7)
        self.assertEqual(self.request("POST", path + "/cancel", {})[0], 409)
        self.assertEqual(self.request("POST", path + "/extend", {"hours": 1})[0], 200)
        status, data, _ = self.request("POST", path + "/end", {})
        self.assertEqual(status, 200)
        self.assertEqual(data["reservation"]["status"], "completed")
        self.assertEqual(data["reservation"]["total"], 7)  # no implied refund/payment
        self.assertEqual(self.request("GET", "/api/lots")[1]["lots"][0]["available"], 8)
        for action, body in (("end", {}), ("cancel", {}), ("extend", {"hours": 1})):
            self.assertEqual(self.request("POST", path + "/" + action, body)[0], 409)
        second = self.reserve(spotId="A-24")
        self.sql(
            "UPDATE reservations SET start_time = ?, end_time = ? WHERE id = ?",
            (time.time() - 7200, time.time() - 3600, second["id"]),
        )
        self.assertTrue(
            all(
                r["status"] == "completed"
                for r in self.request("GET", "/api/reservations")[1]["reservations"]
            )
        )

    def test_database_and_sessions_survive_server_restart(self):
        self.register()
        booking = self.reserve()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.server = ParkingServer(("127.0.0.1", 0), self.db_path)
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.01},
            daemon=True,
        )
        self.thread.start()
        self.assertEqual(self.request("GET", "/api/auth/me")[0], 200)
        self.assertEqual(
            self.request("GET", "/api/reservations")[1]["reservations"][0]["id"],
            booking["id"],
        )
        self.assertFalse(self.spots()[0]["available"])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM spots")[0][0], 64)


if __name__ == "__main__":
    unittest.main()
