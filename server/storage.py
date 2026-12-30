"""SQLite storage and the explicitly simulated, eight-space lot inventory."""

import sqlite3
from contextlib import closing
from pathlib import Path

LOT_SEEDS = [
    (1, "Al Majaz Waterfront", "2 min walk", 25.3189, 55.3775, "paid", "parking-lot"),
    (2, "Al Qasba Area", "5 min walk", 25.3248, 55.3851, "paid", "street"),
    (3, "Rolla Square", "1 min walk", 25.3570, 55.3909, "paid", "parking-lot"),
    (4, "Sharjah City Centre", "3 min walk", 25.3297, 55.3825, "free", "parking-lot"),
    (5, "Al Nahda Park Area", "4 min walk", 25.3042, 55.3678, "paid", "street"),
    (6, "Sharjah Corniche", "2 min walk", 25.3547, 55.3814, "paid", "parking-lot"),
    (7, "King Faisal Street", "1 min walk", 25.3605, 55.3945, "paid", "street"),
    (8, "Mega Mall Parking", "5 min walk", 25.3282, 55.3742, "free", "parking-lot"),
]
SPOT_IDS = ("A-23", "A-24", "A-25", "A-26", "B-01", "B-02", "B-03", "B-04")


def connect(path):
    db = sqlite3.connect(str(path), timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA busy_timeout = 10000")
    return db


SCHEMA_VERSION = 1


def initialize(path, *, seed_demo=True):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(path)) as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, SCHEMA_VERSION):
            raise ValueError("Unsupported database schema version")
        schema = """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                fullName TEXT NOT NULL,
                studentId TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                phone TEXT NOT NULL,
                vehiclePlate TEXT NOT NULL,
                userType TEXT NOT NULL,
                gender TEXT NOT NULL,
                password_hash TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                expires_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS session_expiry ON sessions(expires_at);
            CREATE TABLE IF NOT EXISTS login_attempts (
                id TEXT PRIMARY KEY,
                ip TEXT NOT NULL,
                email TEXT NOT NULL,
                attempted_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS attempts_time ON login_attempts(attempted_at);
            CREATE TABLE IF NOT EXISTS lots (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                distance TEXT NOT NULL,
                lat REAL NOT NULL,
                lng REAL NOT NULL,
                category TEXT NOT NULL,
                zoneType TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS spots (
                lot_id INTEGER NOT NULL REFERENCES lots(id),
                id TEXT NOT NULL,
                type TEXT NOT NULL DEFAULT 'standard',
                PRIMARY KEY (lot_id, id)
            );
            CREATE TABLE IF NOT EXISTS reservations (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id),
                lot_id INTEGER NOT NULL,
                spot_id TEXT NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL NOT NULL,
                duration INTEGER NOT NULL CHECK(duration BETWEEN 1 AND 4),
                vehicle_type TEXT NOT NULL,
                total INTEGER NOT NULL,
                state TEXT NOT NULL DEFAULT 'booked',
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                FOREIGN KEY (lot_id, spot_id) REFERENCES spots(lot_id, id)
            );
            CREATE INDEX IF NOT EXISTS reservation_overlap
                ON reservations(lot_id, spot_id, state, start_time, end_time);
            CREATE INDEX IF NOT EXISTS reservation_owner ON reservations(user_id);
        """
        try:
            for statement in schema.split(";"):
                if statement.strip():
                    db.execute(statement)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(lots)")}
            if "hourly_rate" not in columns:
                db.execute(
                    "ALTER TABLE lots ADD COLUMN hourly_rate INTEGER NOT NULL DEFAULT 3"
                )
                db.execute("UPDATE lots SET hourly_rate = 0 WHERE category = 'free'")
            if "service_fee" not in columns:
                db.execute(
                    "ALTER TABLE lots ADD COLUMN service_fee INTEGER NOT NULL DEFAULT 1"
                )
                db.execute("UPDATE lots SET service_fee = 0 WHERE category = 'free'")
            db.execute(
                "CREATE TABLE IF NOT EXISTS app_metadata (key TEXT PRIMARY KEY, value TEXT)"
            )
            db.execute("""CREATE TABLE IF NOT EXISTS account_approvals (
                user_id TEXT PRIMARY KEY REFERENCES users(id), approved_at REAL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS idempotency_keys (
                user_id TEXT NOT NULL REFERENCES users(id), key TEXT NOT NULL,
                request_hash TEXT NOT NULL, response_json TEXT NOT NULL,
                status_code INTEGER NOT NULL, created_at REAL NOT NULL,
                PRIMARY KEY(user_id, key))""")
            db.execute("""CREATE TABLE IF NOT EXISTS rate_limit_attempts (
                id TEXT PRIMARY KEY, ip TEXT NOT NULL, scope TEXT NOT NULL,
                attempted_at REAL NOT NULL)""")
            db.execute(
                "CREATE INDEX IF NOT EXISTS rate_attempts_time ON rate_limit_attempts(attempted_at)"
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS rate_attempts_scope ON rate_limit_attempts(ip,scope,attempted_at)"
            )
            db.execute("CREATE INDEX IF NOT EXISTS attempts_ip ON login_attempts(ip)")
            db.execute(
                "CREATE INDEX IF NOT EXISTS attempts_email ON login_attempts(email)"
            )
            # Never add demo inventory to an existing/operator database on restart.
            empty = not db.execute("SELECT 1 FROM lots LIMIT 1").fetchone()
            marked = db.execute(
                "SELECT 1 FROM app_metadata WHERE key='inventory_mode'"
            ).fetchone()
            if seed_demo and empty and not marked:
                db.executemany(
                    """INSERT INTO lots(id,name,distance,lat,lng,category,zoneType,
                       hourly_rate,service_fee) VALUES (?,?,?,?,?,?,?,?,?)""",
                    [
                        (
                            *lot,
                            3 if lot[5] == "paid" else 0,
                            1 if lot[5] == "paid" else 0,
                        )
                        for lot in LOT_SEEDS
                    ],
                )
                db.executemany(
                    "INSERT INTO spots(lot_id,id) VALUES (?,?)",
                    [(lot[0], spot) for lot in LOT_SEEDS for spot in SPOT_IDS],
                )
                mode = "simulated"
            else:
                mode = "unconfigured"
            db.execute(
                "INSERT OR IGNORE INTO app_metadata(key,value) VALUES ('inventory_mode',?)",
                (mode,),
            )
            db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            db.commit()
        except Exception:
            db.rollback()
            raise


def check_inventory(db):
    """Fail closed: operator-managed, nonempty, free-only inventory until payments exist."""
    marker = db.execute(
        "SELECT value FROM app_metadata WHERE key='inventory_mode'"
    ).fetchone()
    if marker is None or marker[0] != "operator":
        raise ValueError("Production requires operator inventory")
    if (
        not db.execute("SELECT 1 FROM lots LIMIT 1").fetchone()
        or not db.execute("SELECT 1 FROM spots LIMIT 1").fetchone()
    ):
        raise ValueError("Production inventory must contain lots and spots")
    if db.execute("""SELECT 1 FROM lots WHERE category != 'free'
        OR typeof(hourly_rate) != 'integer' OR hourly_rate != 0
        OR typeof(service_fee) != 'integer' OR service_fee != 0
        OR NOT EXISTS (SELECT 1 FROM spots WHERE spots.lot_id=lots.id) LIMIT 1""").fetchone():
        raise ValueError(
            "Production supports only free lots with zero rates and fees and actual spots"
        )
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Inventory database has invalid references")


def check_ready(db, *, production=False):
    if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
        raise ValueError("Database integrity check failed")
    if db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
        raise ValueError("Unsupported database schema version")
    # Check required columns even on a database with a falsely marked version.
    for table, columns in {
        "users": "id,fullName,studentId,email,phone,vehiclePlate,userType,gender,password_hash",
        "sessions": "token_hash,user_id,expires_at",
        "lots": "id,name,distance,lat,lng,category,zoneType,hourly_rate,service_fee",
        "spots": "lot_id,id,type",
        "account_approvals": "user_id,approved_at",
        "app_metadata": "key,value",
        "idempotency_keys": "user_id,key,request_hash,response_json,status_code,created_at",
        "rate_limit_attempts": "id,ip,scope,attempted_at",
        "login_attempts": "id,ip,email,attempted_at",
        "reservations": "id,user_id,lot_id,spot_id,start_time,end_time,duration,vehicle_type,total,state,created_at,updated_at",
    }.items():
        db.execute(f"SELECT {columns} FROM {table} LIMIT 0")
    if production:
        check_inventory(db)
