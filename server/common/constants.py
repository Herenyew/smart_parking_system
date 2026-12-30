"""Centralized backend domain constants, limits, and schema metadata."""

from __future__ import annotations

USER_FIELDS: tuple[str, ...] = (
    "id",
    "fullName",
    "studentId",
    "email",
    "phone",
    "vehiclePlate",
    "userType",
    "gender",
)

PROFILE_UPDATABLE_FIELDS: frozenset[str] = frozenset(
    {"fullName", "phone", "vehiclePlate"}
)

COOKIE_NAME: str = "parking_session"
MAX_BODY: int = 16 * 1024
LOGIN_WINDOW: int = 15 * 60
DEFAULT_SESSION_TTL: int = 604800
MAX_INT32: int = 2147483647

MIN_DURATION_HOURS: int = 1
MAX_DURATION_HOURS: int = 4
VALID_DURATION_STRINGS: tuple[str, ...] = ("1", "2", "3", "4")

VALID_USER_TYPES: tuple[str, ...] = ("student", "staff")
VALID_GENDERS: tuple[str, ...] = ("male", "female")
VALID_VEHICLE_TYPES: tuple[str, ...] = ("sedan", "suv", "truck")

RATE_LIMIT_SENSITIVE: int = 120
RATE_LIMIT_REGISTRATION: int = 20
LOGIN_LIMIT_IP: int = 30
LOGIN_LIMIT_EMAIL: int = 5

SCHEMA_VERSION: int = 1

LOT_SEEDS: list[tuple[int, str, str, float, float, str, str]] = [
    (1, "Al Majaz Waterfront", "2 min walk", 25.3189, 55.3775, "paid", "parking-lot"),
    (2, "Al Qasba Area", "5 min walk", 25.3248, 55.3851, "paid", "street"),
    (3, "Rolla Square", "1 min walk", 25.3570, 55.3909, "paid", "parking-lot"),
    (4, "Sharjah City Centre", "3 min walk", 25.3297, 55.3825, "free", "parking-lot"),
    (5, "Al Nahda Park Area", "4 min walk", 25.3042, 55.3678, "paid", "street"),
    (6, "Sharjah Corniche", "2 min walk", 25.3547, 55.3814, "paid", "parking-lot"),
    (7, "King Faisal Street", "1 min walk", 25.3605, 55.3945, "paid", "street"),
    (8, "Mega Mall Parking", "5 min walk", 25.3282, 55.3742, "free", "parking-lot"),
]

SPOT_IDS: tuple[str, ...] = (
    "A-23",
    "A-24",
    "A-25",
    "A-26",
    "B-01",
    "B-02",
    "B-03",
    "B-04",
)

REQUIRED_SCHEMA_COLUMNS: dict[str, str] = {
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
}
