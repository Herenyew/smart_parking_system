"""Transport-independent parking business API and validation helpers."""

import hashlib
import hmac
import ipaddress
import json
import math
import re
import secrets
import sqlite3
import time
import uuid
from contextlib import closing
from datetime import datetime, timezone
from http.cookies import CookieError, SimpleCookie

try:
    from .storage import check_inventory, check_ready, connect
except ImportError:
    from storage import check_inventory, check_ready, connect

USER_FIELDS = (
    "id",
    "fullName",
    "studentId",
    "email",
    "phone",
    "vehiclePlate",
    "userType",
    "gender",
)

COOKIE_NAME = "parking_session"
MAX_BODY = 16 * 1024
LOGIN_WINDOW = 15 * 60


class APIError(Exception):
    def __init__(self, status, message):
        self.status = status
        self.message = message


def client_ip(remote_addr, headers, trusted_proxy_cidrs=()):
    """Resolve exactly one client IP only across an explicitly trusted peer boundary."""
    try:
        if not isinstance(remote_addr, str) or "%" in remote_addr:
            raise ValueError()
        peer = ipaddress.ip_address(remote_addr)
    except ValueError:
        raise APIError(400, "Invalid connection peer address") from None
    trusted = any(
        peer.version == network.version and peer in network
        for network in trusted_proxy_cidrs
    )
    if trusted:
        if hasattr(headers, "getlist"):
            values = headers.getlist("X-Real-IP")
        elif hasattr(headers, "get_all"):
            values = headers.get_all("X-Real-IP", [])
        else:
            value = headers.get("X-Real-IP")
            values = [] if value is None else [value]
        try:
            if len(values) != 1 or not isinstance(values[0], str) or "%" in values[0]:
                raise ValueError()
            peer = ipaddress.ip_address(values[0])
        except ValueError:
            raise APIError(
                400, "Trusted proxy must supply a single valid X-Real-IP"
            ) from None
    # Prevent equivalent IPv4/IPv4-mapped IPv6 forms from splitting rate counters.
    return str(getattr(peer, "ipv4_mapped", None) or peer)


def text(data, key, maximum=200, minimum=1, strip=True):
    value = data.get(key)
    if not isinstance(value, str):
        raise APIError(400, f"{key} must be a string")
    if strip:
        value = value.strip()
    if not minimum <= len(value) <= maximum or any(ord(c) < 32 for c in value):
        raise APIError(
            400,
            f"{key} must contain {minimum}-{maximum} characters without control characters",
        )
    return value


def email_value(data):
    value = text(data, "email", 254).lower()
    if not re.fullmatch(r"[^\s@]+@uaeu\.ac\.ae", value):
        raise APIError(400, "email must end with @uaeu.ac.ae")
    return value


def integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise APIError(400, f"{name} must be an integer between {low} and {high}")
    return value


def iso_timestamp(value, name="startTime"):
    if (
        not isinstance(value, str)
        or len(value) > 64
        or not re.match(r"^\d{4}-\d{2}-\d{2}T", value)
    ):
        raise APIError(400, f"{name} must be an ISO timestamp with timezone")
    try:
        parsed = datetime.fromisoformat(
            value[:-1] + "+00:00" if value.endswith("Z") else value
        )
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError()
        stamp = parsed.timestamp()
        # Keep all timestamps safely representable in UTC, including after extensions.
        if not 0 <= stamp <= 253402210800:
            raise ValueError()
        return stamp
    except (ValueError, OverflowError):
        raise APIError(400, f"{name} must be an ISO timestamp with timezone") from None


def iso(stamp):
    return (
        datetime.fromtimestamp(stamp, timezone.utc).isoformat().replace("+00:00", "Z")
    )


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=bytes.fromhex(salt), n=16384, r=8, p=1
    ).hex()
    return salt + ":" + digest


def password_matches(password, stored):
    salt, _ = stored.split(":")
    return hmac.compare_digest(password_hash(password, salt), stored)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def public_user(row):
    return {key: row[key] for key in USER_FIELDS}


def booking_status(row, now):
    if row["state"] == "cancelled":
        return "cancelled"
    if row["state"] == "ended" or row["end_time"] <= now:
        return "completed"
    return "upcoming" if row["start_time"] > now else "active"


def public_booking(row, now):
    return {
        "id": row["id"],
        "lotId": row["lot_id"],
        "lotName": row["lotName"],
        "spotId": row["spot_id"],
        "startTime": iso(row["start_time"]),
        "endTime": iso(row["end_time"]),
        "duration": row["duration"],
        "vehicleType": row["vehicle_type"],
        "total": row["total"],
        "status": booking_status(row, now),
        "paymentStatus": "not_collected",
    }


BOOKING_SELECT = """SELECT r.*, l.name AS lotName, l.category, l.hourly_rate, l.service_fee
                    FROM reservations r JOIN lots l ON l.id = r.lot_id"""


def conflict(db, lot, spot, start, end, exclude=""):
    return (
        db.execute(
            """SELECT 1 FROM reservations WHERE lot_id = ? AND spot_id = ?
        AND state = 'booked' AND start_time < ? AND end_time > ? AND id != ? LIMIT 1""",
            (lot, spot, end, start, exclude),
        ).fetchone()
        is not None
    )


def strict_json(raw):
    def finite(value):
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("Non-finite number")
        if isinstance(value, dict):
            for child in value.values():
                finite(child)
        elif isinstance(value, list):
            for child in value:
                finite(child)

    try:
        data = json.loads(raw.decode("utf-8"))
        finite(data)
    except (ValueError, UnicodeError, RecursionError):
        raise APIError(400, "Malformed JSON body") from None
    if not isinstance(data, dict):
        raise APIError(400, "JSON body must be an object")
    return data


class APIService:
    """Business API shared by WSGI and the development-only HTTP transport."""

    def __init__(self, app, method, path, query, headers, remote_addr):
        self.app = app
        self.command = method
        self.path_only = path
        self.query = query
        self.headers = headers
        self.remote_addr = client_ip(
            remote_addr, headers, getattr(app, "trusted_proxy_cidrs", ())
        )
        self.out_cookie = None

    def execute(self, data):
        if (self.command, self.path_only) == ("GET", "/api/config"):
            return 200, {
                "environment": "production" if self.app.production else "development",
                "inventoryMode": self.app.inventory_mode,
                "registrationEnabled": not self.app.production,
                "paymentsEnabled": False,
            }
        # Liveness does not depend on SQLite being available.
        if self.command == "GET" and self.path_only in ("/api/health", "/health"):
            return 200, {
                "ok": True,
                "inventory": getattr(
                    self.app,
                    "inventory_mode",
                    "operator" if self.app.production else "simulated",
                ),
            }
        self.rate_limit()
        with closing(connect(self.app.db_path)) as db:
            try:
                if self.command in ("POST", "PATCH"):
                    self.guard_inventory(db)
                result = self.dispatch(db, data)
                db.commit()
                return result
            except Exception:
                db.rollback()
                raise

    def guard_inventory(self, db):
        if self.app.production:
            try:
                check_inventory(db)
            except ValueError:
                raise APIError(503, "Inventory temporarily unavailable") from None

    def rate_limit(self):
        if self.command not in ("POST", "PATCH"):
            return
        scopes = [("sensitive", 120)]
        if self.path_only == "/api/auth/register":
            scopes.append(("registration", 20))
        with closing(connect(self.app.db_path)) as db:
            db.execute("BEGIN IMMEDIATE")
            now = time.time()
            db.execute(
                "DELETE FROM rate_limit_attempts WHERE attempted_at <= ?",
                (now - LOGIN_WINDOW,),
            )
            for scope, limit in scopes:
                count = db.execute(
                    "SELECT COUNT(*) FROM rate_limit_attempts WHERE ip=? AND scope=?",
                    (self.remote_addr, scope),
                ).fetchone()[0]
                if count >= limit:
                    db.commit()
                    raise APIError(429, "Too many requests; try again in 15 minutes")
            db.executemany(
                "INSERT INTO rate_limit_attempts VALUES (?,?,?,?)",
                [
                    (uuid.uuid4().hex, self.remote_addr, scope, now)
                    for scope, _ in scopes
                ],
            )
            db.commit()

    def idempotent(self, db, user, data, operation):
        key = self.headers.get("Idempotency-Key")
        if key is None:
            if self.app.production:
                raise APIError(400, "Idempotency-Key is required")
            return operation()
        if not re.fullmatch(r"[A-Za-z0-9_.:-]{8,128}", key):
            raise APIError(
                400,
                "Idempotency-Key must contain 8-128 ASCII letters, digits, _, ., : or -",
            )
        canonical = json.dumps(
            [self.command, self.path_only, data],
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        digest = hashlib.sha256(canonical.encode()).hexdigest()
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT * FROM idempotency_keys WHERE user_id=? AND key=?",
            (user["id"], key),
        ).fetchone()
        if row:
            if row["request_hash"] != digest:
                raise APIError(
                    409, "Idempotency-Key was already used for a different request"
                )
            return row["status_code"], json.loads(row["response_json"])
        db.execute("SAVEPOINT idempotent_operation")
        try:
            status, payload = operation()
        except APIError as exc:
            if exc.status >= 500:
                raise
            db.execute("ROLLBACK TO idempotent_operation")
            status, payload = exc.status, {"error": exc.message}
        db.execute("RELEASE idempotent_operation")
        db.execute(
            "INSERT INTO idempotency_keys VALUES (?,?,?,?,?,?)",
            (
                user["id"],
                key,
                digest,
                json.dumps(payload, allow_nan=False),
                status,
                time.time(),
            ),
        )
        return status, payload

    def session_cookie(self, token, clear=False):
        cookie = SimpleCookie()
        cookie[COOKIE_NAME] = token
        morsel = cookie[COOKIE_NAME]
        morsel["path"] = "/"
        morsel["httponly"] = True
        morsel["samesite"] = "Lax"
        morsel["max-age"] = 0 if clear else self.app.session_ttl
        if self.app.secure_cookie:
            morsel["secure"] = True
        self.out_cookie = morsel.OutputString()

    def incoming_token(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
            token = cookie[COOKIE_NAME].value if COOKIE_NAME in cookie else ""
        except CookieError:
            token = ""
        return token if re.fullmatch(r"[A-Za-z0-9_-]{43}", token) else ""

    def create_session(self, db, user_id):
        token = secrets.token_urlsafe(32)
        db.execute("DELETE FROM sessions WHERE expires_at <= ?", (time.time(),))
        old = self.incoming_token()
        if old:
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(old),))
        db.execute(
            "INSERT INTO sessions VALUES (?, ?, ?)",
            (token_hash(token), user_id, time.time() + self.app.session_ttl),
        )
        self.session_cookie(token)

    def require_user(self, db):
        token = self.incoming_token()
        row = db.execute(
            """SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ? AND s.expires_at > ?""",
            (token_hash(token), time.time()),
        ).fetchone()
        if not token or row is None:
            self.session_cookie("", clear=True)
            raise APIError(401, "Authentication required")
        self.check_approval(db, row["id"])
        return row

    def check_approval(self, db, user_id):
        if db.execute(
            "SELECT 1 FROM app_metadata WHERE key=?",
            ("account_recovery:" + user_id,),
        ).fetchone():
            raise APIError(403, "Account recovery requires operator assistance")
        if (
            self.app.production
            and not db.execute(
                "SELECT 1 FROM account_approvals WHERE user_id=? AND approved_at IS NOT NULL",
                (user_id,),
            ).fetchone()
        ):
            raise APIError(403, "Account approval required")

    def dispatch(self, db, data):
        method, path = self.command, self.path_only
        if (method, path) == ("GET", "/api/health"):
            return 200, {
                "ok": True,
                "inventory": "operator" if self.app.production else "simulated",
            }
        if (method, path) == ("GET", "/api/ready"):
            try:
                check_ready(db, production=self.app.production)
            except (ValueError, sqlite3.DatabaseError):
                raise APIError(503, "Database temporarily unavailable") from None
            return 200, {"ok": True}
        if (method, path) == ("POST", "/api/auth/register"):
            return self.register(db, data)
        if (method, path) == ("POST", "/api/auth/login"):
            return self.login(db, data)
        if (method, path) == ("GET", "/api/lots"):
            now = time.time()
            lots = []
            for row in db.execute("SELECT * FROM lots ORDER BY id"):
                lot = {
                    key: row[key]
                    for key in (
                        "id",
                        "name",
                        "distance",
                        "lat",
                        "lng",
                        "category",
                        "zoneType",
                    )
                }
                total = db.execute(
                    "SELECT COUNT(*) FROM spots WHERE lot_id=?", (row["id"],)
                ).fetchone()[0]
                lot.update(total=total, hourlyRate=row["hourly_rate"])
                occupied = db.execute(
                    """SELECT COUNT(DISTINCT spot_id) FROM reservations
                    WHERE lot_id = ? AND state = 'booked' AND start_time <= ? AND end_time > ?""",
                    (row["id"], now, now),
                ).fetchone()[0]
                lot["available"] = total - occupied
                lots.append(lot)
            return 200, {"lots": lots}
        match = re.fullmatch(r"/api/lots/(\d+)/spots", path)
        if method == "GET" and match:
            if len(match[1]) > 10 or int(match[1]) > 2147483647:
                raise APIError(404, "Lot not found")
            lot_id = int(match[1])
            if not db.execute("SELECT 1 FROM lots WHERE id = ?", (lot_id,)).fetchone():
                raise APIError(404, "Lot not found")
            if set(self.query) != {"start", "duration"} or any(
                len(v) != 1 for v in self.query.values()
            ):
                raise APIError(400, "Provide start and duration exactly once")
            start = iso_timestamp(self.query["start"][0], "start")
            duration_text = self.query["duration"][0]
            if duration_text not in ("1", "2", "3", "4"):
                raise APIError(400, "duration must be an integer between 1 and 4")
            end = start + int(duration_text) * 3600
            # One snapshot query keeps every spot in the response consistent.
            rows = db.execute(
                """SELECT s.id, s.type, NOT EXISTS (
                SELECT 1 FROM reservations r WHERE r.lot_id = s.lot_id AND r.spot_id = s.id
                AND r.state = 'booked' AND r.start_time < ? AND r.end_time > ?
            ) AS available FROM spots s WHERE s.lot_id = ? ORDER BY s.id""",
                (end, start, lot_id),
            )
            return 200, {
                "spots": [
                    {
                        "id": r["id"],
                        "type": r["type"],
                        "available": bool(r["available"]),
                    }
                    for r in rows
                ]
            }

        private = path in (
            "/api/auth/me",
            "/api/auth/logout",
            "/api/profile",
            "/api/reservations",
            "/api/notifications",
        ) or re.fullmatch(r"/api/reservations/[^/]+/(cancel|end|extend)", path)
        if not private:
            raise APIError(404, "Route not found")
        user = self.require_user(db)
        if method == "GET" and path in ("/api/auth/me", "/api/profile"):
            return 200, {"user": public_user(user)}
        if (method, path) == ("POST", "/api/auth/logout"):
            db.execute(
                "DELETE FROM sessions WHERE token_hash = ?",
                (token_hash(self.incoming_token()),),
            )
            self.session_cookie("", clear=True)
            return 200, {"ok": True}
        if (method, path) == ("PATCH", "/api/profile"):
            if not data or set(data) - {"fullName", "phone", "vehiclePlate"}:
                raise APIError(
                    400, "Only fullName, phone and vehiclePlate may be updated"
                )
            changes = {
                key: text(data, key, 200 if key == "fullName" else 50) for key in data
            }
            db.execute(
                "UPDATE users SET "
                + ", ".join(key + " = ?" for key in changes)
                + " WHERE id = ?",
                (*changes.values(), user["id"]),
            )
            return 200, {
                "user": public_user(
                    db.execute(
                        "SELECT * FROM users WHERE id = ?", (user["id"],)
                    ).fetchone()
                )
            }
        if (method, path) == ("GET", "/api/reservations"):
            rows = db.execute(
                BOOKING_SELECT
                + " WHERE r.user_id = ? ORDER BY r.start_time DESC, r.id",
                (user["id"],),
            ).fetchall()
            now = time.time()
            return 200, {"reservations": [public_booking(r, now) for r in rows]}
        if (method, path) == ("POST", "/api/reservations"):
            return self.idempotent(db, user, data, lambda: self.reserve(db, user, data))
        match = re.fullmatch(r"/api/reservations/([^/]+)/(cancel|end|extend)", path)
        if method == "POST" and match:
            if match[2] == "extend":
                return self.idempotent(
                    db,
                    user,
                    data,
                    lambda: self.modify_booking(db, user, match[1], match[2], data),
                )
            return self.modify_booking(db, user, match[1], match[2], data)
        if (method, path) == ("GET", "/api/notifications"):
            rows = db.execute(
                BOOKING_SELECT
                + " WHERE r.user_id = ? ORDER BY r.updated_at DESC, r.id",
                (user["id"],),
            ).fetchall()
            notifications = []
            now = time.time()
            for row in rows:
                status = booking_status(row, now)
                notifications.append(
                    {
                        "id": "reservation-" + row["id"],
                        "title": "Reservation " + status,
                        "message": f"{row['lotName']} · {row['spot_id']} · {iso(row['start_time'])} · {status}",
                        "read": False,
                        "createdAt": iso(row["created_at"]),
                    }
                )
            return 200, {"notifications": notifications}
        raise APIError(405, "Method not allowed")

    def register(self, db, data):
        if self.app.production:
            raise APIError(403, "Public registration is disabled")
        fields = {
            key: text(data, key, 200 if key == "fullName" else 50)
            for key in (
                "fullName",
                "studentId",
                "phone",
                "vehiclePlate",
                "userType",
                "gender",
            )
        }
        fields["email"] = email_value(data)
        password = text(data, "password", 1024, 8, strip=False)
        if fields["userType"] not in ("student", "staff"):
            raise APIError(400, "userType must be student or staff")
        if fields["gender"] not in ("male", "female"):
            raise APIError(400, "gender must be male or female")
        fields["id"] = uuid.uuid4().hex
        hashed = password_hash(password)
        try:
            db.execute(
                "INSERT INTO users ("
                + ",".join(USER_FIELDS)
                + ",password_hash) VALUES (?,?,?,?,?,?,?,?,?)",
                (*[fields[k] for k in USER_FIELDS], hashed),
            )
        except sqlite3.IntegrityError:
            raise APIError(409, "An account with this email already exists") from None
        self.create_session(db, fields["id"])
        return 201, {"user": public_user(fields)}

    def login(self, db, data):
        email = email_value(data)
        password = text(data, "password", 1024, strip=False)
        now = time.time()
        ip = (
            self.remote_addr
        )  # Canonical peer/client IP validated at the service boundary.
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
        db.execute(
            "DELETE FROM login_attempts WHERE attempted_at <= ?", (now - LOGIN_WINDOW,)
        )
        ip_count = db.execute(
            "SELECT COUNT(*) FROM login_attempts WHERE ip = ?", (ip,)
        ).fetchone()[0]
        email_count = db.execute(
            "SELECT COUNT(*) FROM login_attempts WHERE email = ?", (email,)
        ).fetchone()[0]
        if ip_count >= 30 or email_count >= 5:
            raise APIError(429, "Too many login attempts; try again in 15 minutes")
        attempt_id = uuid.uuid4().hex
        db.execute(
            "INSERT INTO login_attempts VALUES (?, ?, ?, ?)",
            (attempt_id, ip, email, now),
        )
        db.commit()  # Failed attempts must survive the error response/rollback.
        row = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        matched = password_matches(
            password, row["password_hash"] if row else self.app.dummy_password
        )
        if row is None or not matched:
            raise APIError(401, "Invalid email or password")
        # Keep scrypt outside the write lock, but serialize the credential/approval
        # recheck and session creation with administrative resets and revocations.
        db.execute("BEGIN IMMEDIATE")
        current = db.execute(
            "SELECT * FROM users WHERE id = ? AND email = ?", (row["id"], email)
        ).fetchone()
        if current is None or not hmac.compare_digest(
            current["password_hash"], row["password_hash"]
        ):
            raise APIError(401, "Invalid email or password")
        self.check_approval(db, current["id"])
        db.execute("DELETE FROM login_attempts WHERE id = ?", (attempt_id,))
        self.create_session(db, current["id"])
        return 200, {"user": public_user(current)}

    def reserve(self, db, user, data):
        lot_id = integer(data.get("lotId"), "lotId", 1, 2147483647)
        spot_id = text(data, "spotId", 20)
        start = iso_timestamp(data.get("startTime"))
        duration = integer(data.get("duration"), "duration", 1, 4)
        vehicle = text(data, "vehicleType", 20)
        if vehicle not in ("sedan", "suv", "truck"):
            raise APIError(400, "vehicleType must be sedan, suv or truck")
        end = start + duration * 3600
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
        self.guard_inventory(db)
        now = time.time()
        if start <= now:
            raise APIError(400, "startTime must be in the future")
        lot = db.execute("SELECT * FROM lots WHERE id = ?", (lot_id,)).fetchone()
        if lot is None:
            raise APIError(404, "Lot not found")
        if not db.execute(
            "SELECT 1 FROM spots WHERE lot_id = ? AND id = ?", (lot_id, spot_id)
        ).fetchone():
            raise APIError(400, "Invalid spot for this lot")
        if conflict(db, lot_id, spot_id, start, end):
            raise APIError(409, "Spot is already reserved for that time")
        booking_id = uuid.uuid4().hex
        total = duration * lot["hourly_rate"] + lot["service_fee"]
        db.execute(
            """INSERT INTO reservations
            (id,user_id,lot_id,spot_id,start_time,end_time,duration,vehicle_type,total,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                booking_id,
                user["id"],
                lot_id,
                spot_id,
                start,
                end,
                duration,
                vehicle,
                total,
                now,
                now,
            ),
        )
        row = db.execute(BOOKING_SELECT + " WHERE r.id = ?", (booking_id,)).fetchone()
        return 201, {"reservation": public_booking(row, now)}

    def modify_booking(self, db, user, booking_id, action, data):
        if action == "extend" and (
            set(data) != {"hours"}
            or type(data.get("hours")) is not int
            or data["hours"] != 1
        ):
            raise APIError(400, "Extension requires hours: 1")
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
        self.guard_inventory(db)
        row = db.execute(
            BOOKING_SELECT + " WHERE r.id = ? AND r.user_id = ?",
            (booking_id, user["id"]),
        ).fetchone()
        if row is None:
            raise APIError(404, "Reservation not found")
        now = time.time()
        status = booking_status(row, now)
        if action == "cancel":
            if status != "upcoming":
                raise APIError(409, "Only upcoming reservations can be cancelled")
            db.execute(
                "UPDATE reservations SET state = 'cancelled', updated_at = ? WHERE id = ?",
                (now, booking_id),
            )
        elif action == "end":
            if status != "active":
                raise APIError(409, "Only active reservations can be ended")
            db.execute(
                "UPDATE reservations SET state = 'ended', end_time = ?, updated_at = ? WHERE id = ?",
                (now, now, booking_id),
            )
        else:
            if status not in ("upcoming", "active"):
                raise APIError(
                    409, "Only upcoming or active reservations can be extended"
                )
            if row["duration"] >= 4:
                raise APIError(400, "Total reserved duration cannot exceed 4 hours")
            end = row["end_time"] + 3600
            if conflict(
                db, row["lot_id"], row["spot_id"], row["start_time"], end, row["id"]
            ):
                raise APIError(409, "Extension conflicts with another reservation")
            total = (row["duration"] + 1) * row["hourly_rate"] + row["service_fee"]
            db.execute(
                "UPDATE reservations SET end_time = ?, duration = duration + 1, total = ?, updated_at = ? WHERE id = ?",
                (end, total, now, booking_id),
            )
        updated = db.execute(
            BOOKING_SELECT + " WHERE r.id = ?", (booking_id,)
        ).fetchone()
        return 200, {"reservation": public_booking(updated, now)}
