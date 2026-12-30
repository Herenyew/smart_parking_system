"""Immediate-proxy trust and persistent client-IP rate-limit regressions."""

import os
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from werkzeug.datastructures import Headers

from server.common.db import connect
from server.common.errors import APIError
from server.common.security import client_ip
from server.config.settings import Settings
from server.service import APIService
from server.web import create_app


class ProxyConfigurationTests(unittest.TestCase):
    def settings(self, cidrs):
        with patch.dict(os.environ, {}, clear=True):
            return Settings.load({"TRUSTED_PROXY_CIDRS": cidrs})

    def test_default_empty_and_canonical_networks(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(Settings.load().trusted_proxy_cidrs, ())
        self.assertEqual(self.settings("  ").trusted_proxy_cidrs, ())
        settings = self.settings(
            " 172.30.83.2/32, 10.2.3.4/24, fd12:3456::123/64, ::1 "
        )
        self.assertEqual(
            tuple(map(str, settings.trusted_proxy_cidrs)),
            ("172.30.83.2/32", "10.2.3.0/24", "fd12:3456::/64", "::1/128"),
        )
        for cidr in (
            "10.0.0.0/8",
            "172.16.0.0/12",
            "192.168.0.0/16",
            "127.0.0.1/32",
            "fd00::/32",
        ):
            self.assertTrue(self.settings(cidr).trusted_proxy_cidrs)

    def test_invalid_public_and_broad_networks_fail_startup_configuration(self):
        for value in (
            None,
            [],
            "not-a-network",
            "proxy.local/32",
            "172.30.83.2/33",
            "172.30.83.2/32,",
            ",172.30.83.2/32",
            "172.30.83.2/32,,127.0.0.1",
            "0.0.0.0/0",
            "::/0",
            "10.0.0.0/7",
            "172.30.83.2/8",
            "fc00::/7",
            "fd00::/31",
            "8.8.8.8/32",
            "2001:4860::/32",
            "0.0.0.0/8",
            "169.254.0.0/16",
            "fe80::/64",
            "fd12::2%eth0/128",
            "192.0.2.1/32",
        ):
            with (
                self.subTest(value=value),
                self.assertRaisesRegex(ValueError, "TRUSTED_PROXY_CIDRS"),
            ):
                self.settings(value)

    def test_resolution_validates_actual_peer_and_all_header_values(self):
        networks = self.settings("172.30.83.2/32,fd12:3456::2/128").trusted_proxy_cidrs
        for peer in (None, "", "proxy.local", "172.30.83.2:3001", "fe80::1%eth0"):
            with self.subTest(peer=peer), self.assertRaises(APIError):
                client_ip(peer, Headers({"X-Real-IP": "203.0.113.1"}), networks)
        for peer, header, expected in (
            ("172.30.83.2", "203.0.113.7", "203.0.113.7"),
            ("fd12:3456::2", "2001:0db8:0000::7", "2001:db8::7"),
            ("172.30.83.2", "::ffff:203.0.113.7", "203.0.113.7"),
        ):
            self.assertEqual(
                client_ip(peer, Headers({"X-Real-IP": header}), networks), expected
            )
        self.assertEqual(
            client_ip("::ffff:203.0.113.7", Headers(), networks), "203.0.113.7"
        )
        for headers in (
            Headers([("X-Real-IP", "203.0.113.1"), ("X-Real-IP", "203.0.113.1")]),
            Headers({"X-Real-IP": "203.0.113.1, 203.0.113.2"}),
        ):
            with self.assertRaises(APIError):
                client_ip("172.30.83.2", headers, networks)


class ProxyTransportTests(unittest.TestCase):
    peer = "172.30.83.2"

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "parking.db"
        self.config = {
            "APP_ENV": "development",
            "DATABASE_PATH": str(self.path),
            "APP_ORIGIN": "https://parking.example",
            "COOKIE_SECURE": False,
            "TRUSTED_PROXY_CIDRS": self.peer + "/32",
        }
        self.app = create_app(self.config)

    def tearDown(self):
        self.temp.cleanup()

    def request(
        self, method="GET", path="/api/health", *, peer=None, headers=None, data=None
    ):
        return self.app.test_client(use_cookies=False).open(
            path,
            method=method,
            json=data,
            headers=headers,
            base_url="https://parking.example",
            environ_overrides={"REMOTE_ADDR": self.peer if peer is None else peer},
        )

    def sql(self, statement, parameters=()):
        with closing(connect(self.path)) as db, db:
            return [tuple(row) for row in db.execute(statement, parameters)]

    def seed_rate(self, ip, scope, count):
        with closing(connect(self.path)) as db, db:
            db.executemany(
                "INSERT INTO rate_limit_attempts VALUES (?,?,?,?)",
                [
                    (scope + str(index), ip, scope, time.time())
                    for index in range(count)
                ],
            )

    def test_untrusted_peers_ignore_all_forwarding_headers(self):
        for peer in ("127.0.0.1", "172.30.83.3", "172.30.83.1", "203.0.113.9"):
            for headers in (
                None,
                {"X-Real-IP": "malformed"},
                [("X-Real-IP", "203.0.113.1"), ("X-Real-IP", "203.0.113.2")],
                {
                    "Forwarded": "for=1.2.3.4;host=evil.example;proto=http",
                    "X-Forwarded-For": "1.2.3.4",
                    "X-Real-IP": "1.2.3.4",
                },
            ):
                with self.subTest(peer=peer, headers=headers):
                    self.assertEqual(
                        self.request(peer=peer, headers=headers).status_code, 200
                    )
        self.seed_rate("172.30.83.3", "sensitive", 120)
        result = self.request(
            "PATCH",
            "/api/profile",
            peer="172.30.83.3",
            data={},
            headers={"X-Real-IP": "203.0.113.10", "X-Forwarded-For": "203.0.113.11"},
        )
        self.assertEqual(result.status_code, 429)

    def test_trusted_peer_requires_one_valid_real_ip_and_fails_closed(self):
        invalid_headers = [
            None,
            {"X-Forwarded-For": "203.0.113.1"},
            {"Forwarded": "for=203.0.113.1"},
            [("X-Real-IP", "203.0.113.1"), ("X-Real-IP", "203.0.113.2")],
        ]
        invalid_headers.extend(
            {"X-Real-IP": value}
            for value in (
                "",
                " ",
                "203.0.113.1,203.0.113.2",
                "203.0.113.1, 203.0.113.1",
                "proxy.example",
                "203.0.113.1:123",
                "[2001:db8::1]",
                "fe80::1%eth0",
                "unknown",
                '"203.0.113.1"',
                "203.000.113.1",
            )
        )
        for headers in invalid_headers:
            with self.subTest(headers=headers):
                result = self.request(headers=headers)
                self.assertEqual(result.status_code, 400)
                self.assertEqual(
                    result.get_json(),
                    {"error": "Trusted proxy must supply a single valid X-Real-IP"},
                )
                self.assertEqual(result.headers["Cache-Control"], "no-store")
                self.assertIn("X-Request-ID", result.headers)
                mutation = self.request("POST", "/api/auth/login", headers=headers)
                self.assertEqual(mutation.status_code, 400)
                self.assertEqual(mutation.get_json(), result.get_json())
        self.assertEqual(self.sql("SELECT COUNT(*) FROM rate_limit_attempts")[0][0], 0)
        self.assertEqual(
            self.request(
                headers={"X-Real-IP": "203.0.113.1", "X-Forwarded-For": "garbage"}
            ).status_code,
            200,
        )

    def test_default_empty_does_not_trust_even_private_peers(self):
        self.config["TRUSTED_PROXY_CIDRS"] = ""
        self.app = create_app(self.config)
        self.assertEqual(
            self.request(headers={"X-Real-IP": "invalid"}).status_code, 200
        )
        self.seed_rate(self.peer, "sensitive", 120)
        self.assertEqual(
            self.request(
                "PATCH", "/api/profile", data={}, headers={"X-Real-IP": "203.0.113.9"}
            ).status_code,
            429,
        )

    def test_distinct_client_registration_and_sensitive_limits(self):
        self.seed_rate("203.0.113.10", "registration", 20)
        first = self.request(
            "POST", "/api/auth/register", data={}, headers={"X-Real-IP": "203.0.113.10"}
        )
        second = self.request(
            "POST", "/api/auth/register", data={}, headers={"X-Real-IP": "203.0.113.11"}
        )
        self.assertEqual((first.status_code, second.status_code), (429, 400))
        self.seed_rate("203.0.113.20", "sensitive", 120)
        first = self.request(
            "PATCH", "/api/profile", data={}, headers={"X-Real-IP": "203.0.113.20"}
        )
        second = self.request(
            "PATCH", "/api/profile", data={}, headers={"X-Real-IP": "203.0.113.21"}
        )
        self.assertEqual((first.status_code, second.status_code), (429, 401))
        self.assertEqual(
            self.sql(
                "SELECT COUNT(*) FROM rate_limit_attempts WHERE ip=?", (self.peer,)
            )[0][0],
            0,
        )
        self.assertEqual(
            self.sql(
                "SELECT COUNT(*) FROM rate_limit_attempts WHERE ip='203.0.113.21'"
            )[0][0],
            1,
        )
        self.app = create_app(self.config)
        self.assertEqual(
            self.request(
                "PATCH", "/api/profile", data={}, headers={"X-Real-IP": "203.0.113.20"}
            ).status_code,
            429,
        )

    def test_login_uses_validated_client_ip_not_forwarded_for_or_proxy(self):
        with closing(connect(self.path)) as db, db:
            db.executemany(
                "INSERT INTO login_attempts VALUES (?,?,?,?)",
                [
                    (
                        str(index),
                        "203.0.113.30",
                        str(index) + "@uaeu.ac.ae",
                        time.time(),
                    )
                    for index in range(30)
                ],
            )
        credentials = {"email": "unknown@uaeu.ac.ae", "password": "wrong"}
        first = self.request(
            "POST",
            "/api/auth/login",
            data=credentials,
            headers={"X-Real-IP": "203.0.113.30", "X-Forwarded-For": "203.0.113.31"},
        )
        second = self.request(
            "POST",
            "/api/auth/login",
            data=credentials,
            headers={"X-Real-IP": "203.0.113.31", "X-Forwarded-For": "203.0.113.30"},
        )
        self.assertEqual((first.status_code, second.status_code), (429, 401))
        self.assertEqual(
            self.sql(
                "SELECT ip FROM login_attempts WHERE email=?", (credentials["email"],)
            ),
            [("203.0.113.31",)],
        )
        self.assertEqual(
            self.sql("SELECT COUNT(*) FROM login_attempts WHERE ip=?", (self.peer,))[0][
                0
            ],
            0,
        )

    def test_canonical_ipv6_and_mapped_client_addresses_share_counters(self):
        self.config["TRUSTED_PROXY_CIDRS"] += ",fd12:3456::2/128"
        self.app = create_app(self.config)
        self.seed_rate("2001:db8::20", "sensitive", 120)
        self.assertEqual(
            self.request(
                "PATCH",
                "/api/profile",
                peer="fd12:3456::2",
                data={},
                headers={"X-Real-IP": "2001:0db8:0000::20"},
            ).status_code,
            429,
        )
        self.sql("DELETE FROM rate_limit_attempts")
        self.seed_rate("203.0.113.20", "sensitive", 120)
        self.assertEqual(
            self.request(
                "PATCH",
                "/api/profile",
                data={},
                headers={"X-Real-IP": "::ffff:203.0.113.20"},
            ).status_code,
            429,
        )

    def test_service_boundary_enforces_proxy_validation_without_flask_middleware(self):
        runtime = self.app.extensions["parking"]
        with self.assertRaises(APIError) as raised:
            APIService(runtime, "POST", "/api/auth/register", {}, Headers(), self.peer)
        self.assertEqual(raised.exception.status, 400)
        service = APIService(
            runtime,
            "POST",
            "/api/auth/register",
            {},
            Headers({"X-Real-IP": "203.0.113.40"}),
            self.peer,
        )
        with self.assertRaises(APIError) as raised:
            service.execute({})
        self.assertEqual(
            raised.exception.status, 400
        )  # Invalid registration, not invalid proxy.
        self.assertEqual(
            self.sql("SELECT DISTINCT ip FROM rate_limit_attempts"), [("203.0.113.40",)]
        )

    def test_production_host_checks_and_local_health_remain_independent(self):
        self.sql("UPDATE lots SET category='free',hourly_rate=0,service_fee=0")
        self.sql("UPDATE app_metadata SET value='operator' WHERE key='inventory_mode'")
        self.config.update(APP_ENV="production", COOKIE_SECURE=True)
        self.app = create_app(self.config)
        self.assertEqual(self.request(peer="127.0.0.1").status_code, 200)
        self.assertEqual(self.request().status_code, 400)
        self.assertEqual(
            self.request(
                headers={
                    "X-Real-IP": "203.0.113.1",
                    "Host": "evil.example",
                    "X-Forwarded-Host": "parking.example",
                }
            ).status_code,
            400,
        )
        result = self.request(
            path="/api/config",
            headers={
                "X-Real-IP": "203.0.113.1",
                "X-Forwarded-Host": "evil.example",
                "X-Forwarded-Proto": "http",
                "Forwarded": "for=1.2.3.4;host=evil.example;proto=http",
            },
        )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(
            set(result.get_json()),
            {"environment", "inventoryMode", "registrationEnabled", "paymentsEnabled"},
        )
        self.assertFalse(result.get_json()["registrationEnabled"])


if __name__ == "__main__":
    unittest.main()
