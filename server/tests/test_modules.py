"""Direct unit tests for shared backend utilities and modular domain layers."""

from __future__ import annotations

import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

from server.common.constants import VALID_VEHICLE_TYPES
from server.common.db import connect, initialize, transaction
from server.common.errors import APIError
from server.common.validation import one_of
from server.modules.health import get_config, get_health, get_ready
from server.modules.lots import list_lots
from server.service import ALL_ROUTES


class SharedAndModuleUnitTests(unittest.TestCase):
    def test_api_error_payload_with_and_without_code(self):
        plain = APIError(400, "Bad input")
        self.assertEqual(plain.to_payload(), {"error": "Bad input"})
        coded = APIError(409, "Conflict", code="SPOT_TAKEN")
        self.assertEqual(
            coded.to_payload(), {"error": "Conflict", "code": "SPOT_TAKEN"}
        )

    def test_one_of_validator(self):
        self.assertEqual(one_of("sedan", VALID_VEHICLE_TYPES, "vehicleType"), "sedan")
        with self.assertRaises(APIError) as ctx:
            one_of("boat", VALID_VEHICLE_TYPES, "vehicleType")
        self.assertEqual(ctx.exception.status, 400)

    def test_transaction_commits_and_rolls_back_on_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "tx.db"
            initialize(db_path, seed_demo=True)
            with closing(connect(db_path)) as db:
                with transaction(db, immediate=True):
                    db.execute(
                        "INSERT INTO app_metadata(key, value) VALUES ('k1', 'v1')"
                    )
                row = db.execute(
                    "SELECT value FROM app_metadata WHERE key='k1'"
                ).fetchone()
                self.assertEqual(row["value"], "v1")

                with self.assertRaises(RuntimeError):
                    with transaction(db, immediate=True):
                        db.execute(
                            "INSERT INTO app_metadata(key, value) VALUES ('k2', 'v2')"
                        )
                        raise RuntimeError("boom")
                missing = db.execute(
                    "SELECT value FROM app_metadata WHERE key='k2'"
                ).fetchone()
                self.assertIsNone(missing)

    def test_health_and_lots_modules_directly(self):
        fake_app = SimpleNamespace(production=False, inventory_mode="simulated")
        status, cfg = get_config(fake_app)
        self.assertEqual(status, 200)
        self.assertTrue(cfg["registrationEnabled"])
        self.assertFalse(cfg["paymentsEnabled"])

        status, health_body = get_health(fake_app)
        self.assertEqual(status, 200)
        self.assertTrue(health_body["ok"])

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "lots.db"
            initialize(db_path, seed_demo=True)
            with closing(connect(db_path)) as db:
                ready_status, ready_body = get_ready(db, production=False)
                self.assertEqual((ready_status, ready_body), (200, {"ok": True}))
                lots_status, lots_body = list_lots(db)
                self.assertEqual(lots_status, 200)
                self.assertEqual(len(lots_body["lots"]), 8)

    def test_all_routes_registered(self):
        self.assertGreaterEqual(len(ALL_ROUTES), 14)
        methods_and_patterns = {(r.method, r.pattern.pattern) for r in ALL_ROUTES}
        self.assertIn(("POST", r"/api/reservations"), methods_and_patterns)
        self.assertIn(("GET", r"/api/notifications"), methods_and_patterns)
        self.assertIn(("PATCH", r"/api/profile"), methods_and_patterns)
