# Parking API

Flask WSGI API with transport-independent business rules and local SQLite persistence. Production is deliberately bounded to **single-host, operator-managed free parking with manually approved accounts**. No payments, SSO, sensor feed or automated email recovery is implemented.

- [Application setup](../README.md)
- [Production deployment](../deploy/README.md)
- [Provisioning, backup and recovery](OPERATIONS.md)
- [Schema, proxy and idempotency details](SCHEMA.md)
- [Launch gate](../PRODUCTION_CHECKLIST.md)

## Install and run

From the repository root, use Python 3.12+:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r server/requirements.txt
```

Local development, on loopback only:

```sh
.venv/bin/python -m flask --app server.web:create_app run --host 127.0.0.1 --port 3001
```

The legacy `python3 server/app.py` transport is retained for development compatibility and refuses `APP_ENV=production`. Do not expose either development server publicly.

Production uses the included Gunicorn container behind Caddy. It will refuse startup until production settings and imported inventory pass validation. See the deployment guide rather than starting it with development defaults.

## Configuration

| Variable | Development default | Production requirement |
| --- | --- | --- |
| `APP_ENV` | `development` | `production` |
| `DATABASE_PATH` | `server/data/parking.db` | Explicit absolute path on protected persistent **local** storage |
| `APP_ORIGIN` | empty | Exact nonlocalhost HTTPS origin; no path/trailing slash |
| `COOKIE_SECURE` | `false` | `true` |
| `SESSION_TTL_SECONDS` | `604800` | Set the approved account-session policy; Compose uses eight hours |
| `TRUSTED_PROXY_CIDRS` | empty | Compose trusts only Caddy's exact private address |

Do not broadly trust forwarded headers. Only a configured immediate peer may provide one valid `X-Real-IP`; untrusted peers' values are ignored and malformed values from trusted peers fail closed. Host/scheme forwarding never bypasses origin or host checks. Direct loopback health checks do not need forwarded headers. Proxy topology changes require coordinated deployment configuration and review.

## HTTP contract

Responses are JSON; errors use `{"error":"message"}`. Requests containing JSON must be objects with `Content-Type: application/json`; maximum body size is 16 KiB, and nonfinite numeric values are rejected. Send `{}` for logout/cancel/end. No cross-origin CORS support is enabled; frontend and API use one origin.

| Method | Route | Behavior |
| --- | --- | --- |
| GET | `/api/health` | Database-independent liveness |
| GET | `/api/ready` | Schema, database integrity and production inventory checks |
| GET | `/api/config` | Public allowlisted runtime capabilities; no secrets or personal data |
| POST | `/api/auth/register` | Development only; production returns 403 |
| POST | `/api/auth/login` | Email/password; production also requires operator approval |
| GET | `/api/auth/me` | Current cookie-authenticated user or 401/403 |
| POST | `/api/auth/logout` | Revoke requesting session and clear cookie |
| GET | `/api/lots` | Inventory with dynamic spot totals and availability **now** |
| GET | `/api/lots/:id/spots?start=ISO&duration=1` | Spot availability over the requested full interval |
| POST | `/api/reservations` | Create owned reservation; production requires `Idempotency-Key` |
| GET | `/api/reservations` | Only the caller's reservations |
| POST | `/api/reservations/:id/cancel` | Cancel upcoming reservation |
| POST | `/api/reservations/:id/end` | End active session, release unused interval |
| POST | `/api/reservations/:id/extend` | Add one hour, subject to overlap/maximum; production requires `Idempotency-Key` |
| GET | `/api/profile` | Current user profile |
| PATCH | `/api/profile` | Nonempty subset of `fullName,phone,vehiclePlate` only |
| GET | `/api/notifications` | Status summaries of caller's actual reservations |

User JSON: `id,fullName,studentId,email,phone,vehiclePlate,userType,gender`. Credentials, token hashes and approval metadata are never returned. The inherited email domain is `@uaeu.ac.ae`; `userType` is `student`/`staff` and `gender` is `male`/`female`. Operator-created passwords require at least 12 characters; the development form accepts eight. Passwords are not trimmed.

Reservation creation body:

```json
{
  "lotId": 101,
  "spotId": "P-01",
  "startTime": "2027-01-15T09:00:00+04:00",
  "duration": 2,
  "vehicleType": "sedan"
}
```

This is a format example, not real inventory or a permanently valid future time. `duration` is a whole number 1–4, `vehicleType` is `sedan`/`suv`/`truck`, and start must be future ISO 8601 with explicit timezone. Query timestamps must be URL-encoded. Server responses normalize time to UTC; the UI displays device-local time.

Reservation JSON: `id,lotId,lotName,spotId,startTime,endTime,duration,vehicleType,total,status,paymentStatus`. Status is `upcoming`, `active`, `completed` or `cancelled`. Payment status is always `not_collected`; production inventory is zero-fee. Paid demo totals exist only for development and are not payment transactions.

Intervals are half-open `[start,end)`, so adjacent bookings are valid. `BEGIN IMMEDIATE` serializes overlap checks and writes across Gunicorn workers. Extension is exactly `{"hours":1}`, maximum four purchased hours. Ending an active session releases the remaining interval but does not imply refunds or change purchased duration. Ownership is checked for every reservation mutation; other users' IDs return 404.

## Retry and session safety

Creation and extension use user-scoped idempotency keys. Use a UUID per intentional operation and retain it for a timeout/network/5xx retry with the **same** payload. The key, operation and saved outcome commit atomically. Reusing a key for different details returns 409. Definitive business errors are also replayed, so a new intentional attempt after a definitive failure must use a new key. Frontend keys are retired after definitive outcomes, but retained while the outcome is uncertain. See `SCHEMA.md` for the full contract.

Passwords use salted scrypt; sessions use random tokens whose hashes—not raw values—are stored. Cookies are HttpOnly/SameSite=Lax and Secure in production. Login rechecks current credentials/approval transactionally before issuing a session, closing the concurrent-reset race. Approval removal denies future authenticated requests; operator reset/reapproval also revokes sessions.

Restore is intentionally stricter: it removes every approval/session and marks all restored accounts for recovery. Old backup credentials cannot be reactivated by approval alone. A different password and explicit identity-verified reapproval are required. This prevents backups from silently undoing later security decisions.

Production mutation Origin must exactly match configuration. Cookie-bearing mutations without Origin are rejected; cookie-free CLI requests may omit it. IP/email login limits and persistent mutation/registration limits supplement proxy body/time limits; they are not a substitute for load/abuse testing and external monitoring. NAT clients share per-IP limits.

Application logs contain sanitized method/status/request ID only; no raw paths, bodies, cookies, credentials or personal details. Gunicorn/Caddy access logging is disabled in the deployment. Keep operational diagnostics restricted.

## Tests

```sh
npm run test:api
# Equivalent:
.venv/bin/python -m unittest discover -s server -t . -p 'test_*.py' -v
```

Package-aware discovery (`-t .`) is required. Tests use isolated temporary databases and cover both transports, authentication/approvals, production guards, proxy trust, strict JSON, validation, ownership, concurrent overlap/idempotency, reset races, migrations, provisioning and backup/restore lockouts. They do not touch your production database.

See the root README for real-browser tests and dependency audit commands. Passing tests do not provision a real host or replace the production launch checklist.
