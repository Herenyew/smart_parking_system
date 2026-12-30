"""Operator-only provisioning and WAL-safe recovery. Run python -m server.ops --help."""

import argparse
import getpass
import json
import math
import os
import re
import sqlite3
import sys
import tempfile
import time
import uuid
from contextlib import closing
from pathlib import Path

from server.common.db import SCHEMA_VERSION, check_inventory, check_ready, connect, initialize
from server.common.errors import APIError
from server.common.security import USER_FIELDS, password_hash, password_matches
from server.common.validation import email_value, strict_json, text

MAX_IMPORT_BYTES = 2 * 1024 * 1024


def existing_database(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Database must be an existing regular file, not a symlink")
    return path


def load_document(path):
    with open(path, "rb") as source:
        raw = source.read(MAX_IMPORT_BYTES + 1)
    if len(raw) > MAX_IMPORT_BYTES:
        raise ValueError("Input file exceeds 2 MiB")
    return strict_json(raw)


def init_database(path, *, production=True):
    path = Path(path)
    if path.is_symlink():
        raise ValueError("Database must not be a symlink")
    if not production and path.exists():
        raise ValueError("Demo initialization requires a new database")
    initialize(path, seed_demo=not production)
    with closing(connect(path)) as db:
        mode = db.execute(
            "SELECT value FROM app_metadata WHERE key='inventory_mode'"
        ).fetchone()[0]
        if production and mode == "simulated":
            raise ValueError(
                "Do not promote a demo database; provision a separate production database"
            )
    return {"schemaVersion": SCHEMA_VERSION, "inventoryMode": mode}


def coordinate(value, name, limit):
    if (
        type(value) not in (float, int)
        or not math.isfinite(value)
        or not -limit <= value <= limit
    ):
        raise ValueError(
            f"{name} must be a finite coordinate between {-limit} and {limit}"
        )
    return value


def validate_inventory(document):
    if (
        set(document) != {"version", "lots"}
        or type(document["version"]) is not int
        or document["version"] != 1
    ):
        raise ValueError("Inventory requires exactly version: 1 and lots")
    lots = document["lots"]
    if not isinstance(lots, list) or not 1 <= len(lots) <= 1000:
        raise ValueError("Inventory must contain 1–1000 lots")
    required = {
        "id",
        "name",
        "lat",
        "lng",
        "category",
        "zoneType",
        "hourlyRate",
        "serviceFee",
        "spots",
    }
    lot_rows, spot_rows, lot_ids = [], [], set()
    for lot in lots:
        if (
            not isinstance(lot, dict)
            or not required <= set(lot)
            or set(lot) - required - {"distance"}
        ):
            raise ValueError("Lot has missing or unsupported fields")
        lot_id = lot["id"]
        if (
            type(lot_id) is not int
            or not 1 <= lot_id <= 2147483647
            or lot_id in lot_ids
        ):
            raise ValueError("Lot IDs must be unique positive 32-bit integers")
        lot_ids.add(lot_id)
        if lot["category"] != "free" or any(
            type(lot[key]) is not int or lot[key] != 0
            for key in ("hourlyRate", "serviceFee")
        ):
            raise ValueError(
                "Production inventory supports only free lots with zero rates and fees"
            )
        if lot["zoneType"] not in ("street", "parking-lot"):
            raise ValueError("zoneType must be street or parking-lot")
        name = text(lot, "name", 200)
        distance = text(lot, "distance", 200, 0) if "distance" in lot else ""
        lat = coordinate(lot["lat"], "lat", 90)
        lng = coordinate(lot["lng"], "lng", 180)
        spots = lot["spots"]
        if not isinstance(spots, list) or not 1 <= len(spots) <= 10000:
            raise ValueError("Each lot must have 1–10000 standard spots")
        spot_ids = set()
        for spot in spots:
            if not isinstance(spot, dict) or set(spot) != {"id", "type"}:
                raise ValueError("Each spot requires exactly id and type")
            spot_id = spot["id"]
            if (
                not isinstance(spot_id, str)
                or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,20}", spot_id)
                or spot_id in spot_ids
            ):
                raise ValueError(
                    "Spot IDs must be unique within a lot and use 1–20 safe ASCII characters"
                )
            if spot["type"] != "standard":
                raise ValueError("Only standard spots are currently supported")
            spot_ids.add(spot_id)
            spot_rows.append((lot_id, spot_id, "standard"))
        lot_rows.append(
            (lot_id, name, distance, lat, lng, "free", lot["zoneType"], 0, 0)
        )
    if len(spot_rows) > 100000:
        raise ValueError("Inventory exceeds 100000 spots")
    return lot_rows, spot_rows


def import_inventory(path, document, *, operator_authorized=False):
    if not operator_authorized:
        raise ValueError(
            "Confirm authority to offer these real parking spaces with --operator-authorized"
        )
    lots, spots = validate_inventory(document)
    existing_database(path)
    with closing(connect(path)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            check_ready(db)
            mode = db.execute(
                "SELECT value FROM app_metadata WHERE key='inventory_mode'"
            ).fetchone()[0]
            existing_lots = {row[0] for row in db.execute("SELECT id FROM lots")}
            existing_spots = {
                (row[0], row[1]) for row in db.execute("SELECT lot_id,id FROM spots")
            }
            if mode not in ("operator", "unconfigured"):
                raise ValueError(
                    "Do not relabel simulated inventory; start with a new production database"
                )
            if mode != "operator" and (
                existing_lots
                or db.execute("SELECT 1 FROM reservations LIMIT 1").fetchone()
            ):
                raise ValueError(
                    "Existing unconfigured inventory must be reviewed/migrated separately, not relabeled"
                )
            if not existing_lots <= {lot[0] for lot in lots} or not existing_spots <= {
                (spot[0], spot[1]) for spot in spots
            }:
                raise ValueError(
                    "Import cannot remove existing lots/spots; use a separately reviewed retirement migration"
                )
            db.executemany(
                """INSERT INTO lots(id,name,distance,lat,lng,category,zoneType,hourly_rate,service_fee)
                VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                name=excluded.name,distance=excluded.distance,lat=excluded.lat,lng=excluded.lng,
                category=excluded.category,zoneType=excluded.zoneType,
                hourly_rate=excluded.hourly_rate,service_fee=excluded.service_fee""",
                lots,
            )
            db.executemany(
                "INSERT OR IGNORE INTO spots(lot_id,id,type) VALUES (?,?,?)", spots
            )
            db.execute(
                "UPDATE app_metadata SET value='operator' WHERE key='inventory_mode'"
            )
            db.execute(
                "INSERT OR REPLACE INTO app_metadata(key,value) VALUES ('inventory_imported_at',?)",
                (str(time.time()),),
            )
            check_inventory(db)
    return {"lots": len(lots), "spots": len(spots), "inventoryMode": "operator"}


def validate_profile(profile):
    fields = set(USER_FIELDS) - {"id"}
    if set(profile) != fields:
        raise ValueError(
            "Account profile requires exactly fullName, studentId, email, phone, vehiclePlate, userType and gender"
        )
    result = {
        key: text(profile, key, 200 if key == "fullName" else 50)
        for key in fields - {"email"}
    }
    result["email"] = email_value(profile)
    if result["userType"] not in ("student", "staff") or result["gender"] not in (
        "male",
        "female",
    ):
        raise ValueError(
            "Use student/staff userType and male/female gender, matching the existing account model"
        )
    return result


def validate_password(password):
    text({"password": password}, "password", 1024, 12, strip=False)
    if not password.strip():
        raise ValueError("Password must not be blank")
    return password


def verified(flag):
    if not flag:
        raise ValueError(
            "Verify the person's identity through your approved process, then pass --identity-verified"
        )


def create_user(path, profile, password, *, identity_verified=False):
    verified(identity_verified)
    values = validate_profile(profile)
    digest = password_hash(validate_password(password))
    user_id = uuid.uuid4().hex
    values["id"] = user_id
    existing_database(path)
    with closing(connect(path)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "INSERT INTO users("
                + ",".join(USER_FIELDS)
                + ",password_hash) VALUES(?,?,?,?,?,?,?,?,?)",
                (*[values[key] for key in USER_FIELDS], digest),
            )
            db.execute(
                "INSERT INTO account_approvals(user_id,approved_at) VALUES (?,?)",
                (user_id, time.time()),
            )
    return {"userId": user_id, "approved": True}


def manage_user(path, user_id, action, *, identity_verified=False, password=None):
    if action not in ("approve", "revoke", "reset"):
        raise ValueError("Unsupported account operation")
    if action in ("approve", "reset"):
        verified(identity_verified)
    digest = password_hash(validate_password(password)) if action == "reset" else None
    existing_database(path)
    with closing(connect(path)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT password_hash FROM users WHERE id=?", (user_id,)
            ).fetchone()
            if row is None:
                raise ValueError("Account not found")
            recovery_required = (
                db.execute(
                    "SELECT 1 FROM app_metadata WHERE key=?",
                    ("account_recovery:" + user_id,),
                ).fetchone()
                is not None
            )
            if action == "approve":
                if recovery_required:
                    raise ValueError(
                        "Restored accounts require a new password before explicit reapproval"
                    )
                db.execute(
                    "INSERT OR REPLACE INTO account_approvals(user_id,approved_at) VALUES (?,?)",
                    (user_id, time.time()),
                )
            elif action == "revoke":
                db.execute("DELETE FROM account_approvals WHERE user_id=?", (user_id,))
            else:
                if recovery_required and password_matches(
                    password, row["password_hash"]
                ):
                    raise ValueError(
                        "Recovery requires a different password, not the backed-up password"
                    )
                if recovery_required:
                    db.execute(
                        "DELETE FROM account_approvals WHERE user_id=?", (user_id,)
                    )
                db.execute(
                    "UPDATE users SET password_hash=? WHERE id=?", (digest, user_id)
                )
                db.execute(
                    "DELETE FROM app_metadata WHERE key=?",
                    ("account_recovery:" + user_id,),
                )
                db.execute(
                    "DELETE FROM app_metadata WHERE key=?",
                    ("account_recovery:" + user_id,),
                )
            # Even reapproval cannot resurrect an old session.
            db.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
    return {"userId": user_id, "action": action, "sessionsRevoked": True}


def inspect_database(path, *, production=False):
    existing_database(path)
    with closing(connect(path)) as db:
        check_ready(db, production=production)
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Database contains invalid references")
        result = {
            "schemaVersion": SCHEMA_VERSION,
            "inventoryMode": db.execute(
                "SELECT value FROM app_metadata WHERE key='inventory_mode'"
            ).fetchone()[0],
        }
        for key, table in (
            ("users", "users"),
            ("approvedAccounts", "account_approvals"),
            ("lots", "lots"),
            ("spots", "spots"),
            ("reservations", "reservations"),
        ):
            result[key] = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        result["recoveryRequiredAccounts"] = db.execute(
            "SELECT COUNT(*) FROM users WHERE EXISTS (SELECT 1 FROM app_metadata WHERE key='account_recovery:' || users.id)"
        ).fetchone()[0]
        return result


def maintenance(path):
    existing_database(path)
    now = time.time()
    with closing(connect(path)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            sessions = db.execute(
                "DELETE FROM sessions WHERE expires_at<=?", (now,)
            ).rowcount
            login = db.execute(
                "DELETE FROM login_attempts WHERE attempted_at<=?", (now - 900,)
            ).rowcount
            rates = db.execute(
                "DELETE FROM rate_limit_attempts WHERE attempted_at<=?", (now - 900,)
            ).rowcount
    return {
        "expiredSessionsRemoved": sessions,
        "oldLoginAttemptsRemoved": login,
        "oldRateAttemptsRemoved": rates,
    }


def copy_database(source, destination, *, revoke_sessions=False):
    """Online SQLite snapshot, atomically installed without replacing an existing file."""
    source = existing_database(source)
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise ValueError(
            "Destination must not exist; never overwrite a live database or backup"
        )
    if not destination.parent.is_dir():
        raise ValueError("Destination directory must already exist and be protected")
    descriptor, temporary = tempfile.mkstemp(
        prefix=".parking-snapshot-", suffix=".db", dir=destination.parent
    )
    os.close(descriptor)
    started = time.monotonic()

    def progress(status, remaining, total):
        if time.monotonic() - started > 60:
            raise TimeoutError(
                "Database snapshot exceeded 60 seconds; retry during a quieter period"
            )

    try:
        # Read-only URI prevents typo-created source databases; SQLite's backup API includes WAL data.
        with closing(
            sqlite3.connect(
                source.resolve().as_uri() + "?mode=ro", uri=True, timeout=10
            )
        ) as origin:
            with closing(connect(temporary)) as target:
                origin.backup(target, pages=128, progress=progress, sleep=0.05)
                check_ready(target)
                if target.execute("PRAGMA foreign_key_check").fetchone():
                    raise ValueError("Snapshot contains invalid references")
                if revoke_sessions:
                    # A backup predates later revocations and password resets.
                    # Never resume authentication from its stale security decisions.
                    with target:
                        target.execute("DELETE FROM sessions")
                        target.execute("DELETE FROM account_approvals")
                        target.execute(
                            "INSERT OR REPLACE INTO app_metadata(key,value) SELECT 'account_recovery:' || id, ? FROM users",
                            (str(time.time()),),
                        )
                # Produce a standalone snapshot, not a file dependent on a sidecar.
                target.execute("PRAGMA journal_mode=DELETE")
        with open(temporary, "rb") as snapshot:
            os.fsync(snapshot.fileno())
        # link is atomic and fails if another process created destination meanwhile.
        os.link(temporary, destination)
        directory = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        for candidate in (
            temporary,
            temporary + "-wal",
            temporary + "-shm",
            temporary + "-journal",
        ):
            try:
                os.unlink(candidate)
            except FileNotFoundError:
                pass
    return {
        "ok": True,
        "sessionsRevoked": revoke_sessions,
        "accountsLockedForRecovery": revoke_sessions,
    }


def read_password():
    if not sys.stdin.isatty():
        raise ValueError(
            "An interactive terminal is required; never pass passwords in command arguments, files or pipes"
        )
    password = getpass.getpass("New password (at least 12 characters): ")
    confirmation = getpass.getpass("Confirm new password: ")
    if password != confirmation:
        raise ValueError("Passwords do not match")
    return validate_password(password)


def parser():
    command = argparse.ArgumentParser(description=__doc__)
    command.add_argument(
        "--database",
        default=os.environ.get("DATABASE_PATH"),
        help="SQLite path (or set DATABASE_PATH); no implicit demo database",
    )
    sub = command.add_subparsers(dest="command", required=True)
    init = sub.add_parser(
        "init", help="Initialize/migrate schema without production demo data"
    )
    mode = init.add_mutually_exclusive_group(required=True)
    mode.add_argument("--production", action="store_true")
    mode.add_argument("--demo", action="store_true")
    inventory = sub.add_parser(
        "import-inventory",
        help="Import full validated operator-authorized free inventory; never delete spaces",
    )
    inventory.add_argument("file")
    inventory.add_argument("--operator-authorized", action="store_true", required=True)
    account = sub.add_parser(
        "create-user",
        help="Create and approve a manually verified account; password is prompted, never read from profile",
    )
    account.add_argument("profile")
    account.add_argument("--identity-verified", action="store_true", required=True)
    for name in ("approve-user", "revoke-user", "reset-password"):
        action = sub.add_parser(name)
        action.add_argument("user_id")
        if name != "revoke-user":
            action.add_argument(
                "--identity-verified", action="store_true", required=True
            )
    check = sub.add_parser(
        "check", help="Check schema, references and inventory; output counts only"
    )
    check.add_argument("--production", action="store_true")
    sub.add_parser(
        "maintenance",
        help="Expire sessions and rate counters; preserve idempotency history",
    )
    backup = sub.add_parser(
        "backup", help="WAL-safe online backup to a new protected file"
    )
    backup.add_argument("destination")
    restore = sub.add_parser(
        "restore",
        help="Restore into a NEW database path; lock all accounts pending password reset and reapproval; stop services first",
    )
    restore.add_argument("backup")
    return command


def main(argv=None):
    os.umask(0o077)
    command = parser()
    args = command.parse_args(argv)
    if not args.database:
        command.error("--database or DATABASE_PATH is required")
    try:
        path = Path(args.database).absolute()
        if args.command == "init":
            result = init_database(path, production=args.production)
        elif args.command == "import-inventory":
            result = import_inventory(
                path,
                load_document(args.file),
                operator_authorized=args.operator_authorized,
            )
        elif args.command == "create-user":
            profile = load_document(args.profile)
            result = create_user(
                path, profile, read_password(), identity_verified=args.identity_verified
            )
        elif args.command in ("approve-user", "revoke-user", "reset-password"):
            action = {
                "approve-user": "approve",
                "revoke-user": "revoke",
                "reset-password": "reset",
            }[args.command]
            result = manage_user(
                path,
                args.user_id,
                action,
                identity_verified=getattr(args, "identity_verified", False),
                password=read_password() if action == "reset" else None,
            )
        elif args.command == "check":
            result = inspect_database(path, production=args.production)
        elif args.command == "maintenance":
            result = maintenance(path)
        elif args.command == "backup":
            result = copy_database(path, args.destination)
        else:
            result = copy_database(args.backup, path, revoke_sessions=True)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (APIError, ValueError, OSError, sqlite3.DatabaseError, EOFError) as exc:
        message = exc.message if isinstance(exc, APIError) else str(exc)
        print("Operation failed: " + message, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
