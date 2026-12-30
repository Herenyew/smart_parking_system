# Backend integration and schema contract

This documents the implemented backend contract, alongside the [operations CLI guide](OPERATIONS.md) and [deployment guide](../deploy/README.md). It is **not** a claim that the entire application is production-ready. The supported boundary is one host with local SQLite/WAL, operator-managed free inventory, and manually verified/approved accounts. There is no payment or identity-verification provider integration.

## Runtime

Install `server/requirements.txt`, then run from the repository root:

```sh
gunicorn --bind 0.0.0.0:3001 --workers 2 --threads 4 --timeout 30 --no-control-socket --forwarded-allow-ips '' 'server.web:create_app()'
```

- `APP_ENV`: exactly `development` (default) or `production`.
- `DATABASE_PATH`: defaults to `server/data/parking.db`; production requires an explicitly supplied absolute path. Use persistent local storage, not a network filesystem. Restrict directory/database/backup permissions to the service account.
- `APP_ORIGIN`: exact HTTP(S) origin, with no trailing slash, path, credentials, query or fragment. Production requires HTTPS and a nonlocalhost/nonloopback hostname. Origins with explicit ports are distinct from origins without them.
- `COOKIE_SECURE`: boolean (`true/false`, `1/0`, `yes/no`); defaults false; production requires true.
- `SESSION_TTL_SECONDS`: positive integer, default 604800.
- `TRUSTED_PROXY_CIDRS`: comma-separated immediate-proxy IP networks; default empty (trust no proxy). Entries are stripped and parsed with `ipaddress.ip_network(..., strict=False)`, so host bits are normalized and a bare IP means `/32` or `/128`. An empty/whitespace-only setting disables trust; empty entries within a nonempty list, invalid networks, public networks, and overly broad networks fail startup. Networks must be wholly within RFC1918 IPv4 (`10/8`, `172.16/12`, `192.168/16`), IPv4 loopback (`127/8`), IPv6 ULA (`fc00::/7`), or IPv6 loopback (`::1/128`), and be at least `/8` for IPv4 or `/32` for IPv6. Prefer exact `/32` or `/128` proxy host routes. This setting is not returned by `/api/config`.

`server.web:create_app(test_config=None)` accepts the same uppercase settings as an override mapping. It never bypasses production validation for tests. `server.service.APIService` is the reusable business object; `server.app` is only the development stdlib transport and refuses startup unless `APP_ENV=development`.

Production public registration returns 403. The restricted `server.ops` CLI provisions accounts and approves them **after manual verification**. Matching the university email suffix is not verification. Approval is checked at login and on every authenticated request, including sessions issued before approval checks existed. Removing an approval immediately denies subsequent authenticated requests; session deletion is also available for explicit revocation.

## Proxy, browser and logging contract

Terminate HTTPS at a same-origin proxy and preserve the configured public `Host`. Flask `TRUSTED_HOSTS` contains only the `APP_ORIGIN` hostname in production; development additionally allows localhost, 127.0.0.1 and ::1. Health probes must send that public Host, not localhost. No ProxyFix is used. Forwarded Host/scheme headers never select a trusted host or change application cookie/origin security; `COOKIE_SECURE` is explicit.

### Immediate-proxy client-IP contract

For each WSGI request, `APIService` validates the actual, unchanged WSGI `REMOTE_ADDR` as an IP address and matches it against `TRUSTED_PROXY_CIDRS`. Only a matching **immediate peer**, not any address asserted in a header, can supply a client IP:

- Trusted peer: require exactly one `X-Real-IP` header containing one bare `ipaddress.ip_address` value. Missing, empty, duplicate, comma-separated, quoted, hostname, port-bearing, scoped IPv6, or otherwise invalid values return sanitized HTTP 400. Never fall back to the peer, `Forwarded`, or `X-Forwarded-For` on validation failure. Standard WSGI servers combine duplicate header lines with commas; that form is also rejected.
- Untrusted peer: ignore `X-Real-IP`, `Forwarded`, and `X-Forwarded-*`, even if malformed or duplicated, and use the actual peer address. An absent/malformed actual peer fails HTTP 400, rather than trusting a header or using a shared unknown identity.
- Trusted-peer matching uses the actual peer's IP address family. Resolved rate-limit identities are canonicalized, including IPv6 compression and mapping IPv4-mapped IPv6 client addresses to IPv4, to prevent equivalent spellings from splitting counters.
- Validation is enforced by the business-service constructor, not solely middleware. Both SQLite registration/general counters and login-specific counters use this same resolved identity. The development stdlib transport does not enable proxy trust.

For the parent-owned Compose/Caddy deployment, use **`TRUSTED_PROXY_CIDRS=172.30.83.2/32`**: Caddy is `172.30.83.2`, the API is `172.30.83.3`, and their private network is `172.30.83.0/29`. Do **not** trust the entire subnet or the API's address. Caddy must **overwrite**, not preserve or append, inbound `X-Real-IP` with its actual client connection address on every API request, including proxied health checks. It must preserve the configured public Host. The parent owns that Caddy/Compose configuration; backend validation cannot verify the proxy's overwrite behavior. If another CDN/proxy precedes Caddy, resolve that separately at Caddy with its own explicit trust boundary; the API never walks a forwarding chain.

Restrict network access so only intended workloads can reach the backend and no untrusted container can occupy/spoof the trusted proxy address. Broad private CIDRs still trust every address in them: the administrator is accountable for the trust list; use host routes. A direct health probe from `127.0.0.1` remains untrusted with this configuration, requires no `X-Real-IP`, and still must send the configured public Host. Requests from the trusted Caddy address without a valid header fail 400 on **all** endpoints.

Production mutations require the exact configured Origin whenever an Origin is supplied. Without Origin, requests carrying the authentication-cookie name are rejected, even with `Sec-Fetch-Site: same-origin`. Cookie-free CLI login requests may omit Origin; cross-site fetch hints are rejected. The API does not offer cross-origin CORS access.

SQLite-backed rolling 900-second limits are 20 registration attempts and 120 total POST/PATCH operations per resolved client IP. Existing login protection additionally limits 5 failed attempts per normalized email and 30 per resolved client IP; successful login attempts are removed from the login-specific counter. Without the explicit trust configuration above, clients behind one proxy still share its peer-IP limits; correctly configuring the narrow proxy host route and overwriting header resolves that proxy-induced sharing. Clients genuinely sharing a public NAT IP still share IP limits. Malformed/oversized bodies, invalid trusted-proxy identity, and Origin rejections are rejected before business rate accounting, so also configure proxy body, connection and request limits. Old peer-keyed records expire after the same 900-second window; no schema migration is needed.

Responses include no-store, nosniff, frame DENY, no-referrer and a freshly generated `X-Request-ID`. Application request logs are JSON containing only `method`, integer `status`, and `request_id`; no URL, query, client IP, credentials, user input or traceback. Gunicorn access logging is off by default: do not enable its default URL-bearing access format or request/body/header logging at the proxy. Review deployment logging independently.

- `GET /api/health` (also `/health`): liveness, no database access. Inventory label is the startup snapshot, not a current readiness claim.
- `GET /api/ready`: SQLite quick_check, schema/required-column checks, and production inventory validation. Failures return sanitized HTTP 503. Production startup applies the same checks and refuses invalid inventory.
- JSON request objects only, at most 16 KiB. Nonfinite numbers, including exponent overflow and nested nonfinite values, are rejected.

## Schema and migrations

`server.storage.initialize(path, *, seed_demo=True)` enables WAL, performs an explicit transactional/non-destructive migration from the original `PRAGMA user_version=0` schema, and sets `PRAGMA user_version=1`. Unknown versions fail closed. `connect(path)` returns a sqlite3.Row connection with foreign keys enabled and a 10-second busy timeout; callers must close it and commit/rollback their own work. Use explicit column lists for imports.

`seed_demo=False` creates/migrates tables but never inserts demo lots or spots. The default inserts demo inventory only into an empty, as-yet-unmarked database; restarting never replenishes inventory. A migrated old database without metadata is **unconfigured**, even if it previously contained demo inventory. Existing users, sessions and reservations remain intact. Free lots migrated from the old schema receive zero rates/fees.

Existing tables remain `users`, `sessions`, `login_attempts`, `lots`, `spots`, and `reservations`. Additions (exact definitions):

```sql
ALTER TABLE lots ADD COLUMN hourly_rate INTEGER NOT NULL DEFAULT 3;
ALTER TABLE lots ADD COLUMN service_fee INTEGER NOT NULL DEFAULT 1;

CREATE TABLE app_metadata (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE account_approvals (
    user_id TEXT PRIMARY KEY REFERENCES users(id),
    approved_at REAL
);
CREATE TABLE idempotency_keys (
    user_id TEXT NOT NULL REFERENCES users(id),
    key TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    response_json TEXT NOT NULL,
    status_code INTEGER NOT NULL,
    created_at REAL NOT NULL,
    PRIMARY KEY (user_id, key)
);
CREATE TABLE rate_limit_attempts (
    id TEXT PRIMARY KEY,
    ip TEXT NOT NULL,
    scope TEXT NOT NULL,
    attempted_at REAL NOT NULL
);
```

Timestamps are Unix epoch seconds. `rate_limit_attempts.ip` and `login_attempts.ip` store the canonical resolved client IP under the immediate-proxy contract (or the actual peer for untrusted connections); the column types and schema version remain unchanged. `rate_limit_attempts.scope` is `registration` or `sensitive`. Indexes cover rate timestamps and `(ip,scope,attempted_at)`, session expiry, and login timestamps/IP/email.

`app_metadata.key='inventory_mode'` is the inventory authority marker:

- `simulated` is set only when initialization actually seeds demo inventory.
- `unconfigured` is the default otherwise (existing markers are never overwritten).
- `operator` must be set by the operations CLI in the **same transaction** as validated inventory import.

Production requires `operator`, at least one lot and spot, at least one spot **per lot**, valid foreign keys, and every lot with `category='free'`, integer `hourly_rate=0` and integer `service_fee=0`. Paid categories and nonzero fees/rates are blocked until a payment provider is integrated. These checks also run before mutations and inside reservation/extension write transactions. An operator marker alone does not turn demo lots into operator inventory: import only genuinely operator-authorized inventory.

Lot columns for explicit imports are `id,name,distance,lat,lng,category,zoneType,hourly_rate,service_fee`. Spot columns are `lot_id,id,type` (`type` defaults to `standard`). Lot totals count actual spots; authoritative reservation/extension totals use `duration * hourly_rate + service_fee`, never client price claims. Existing frontend JSON/status fields remain unchanged, including `paymentStatus='not_collected'`.

Approval insertion uses `account_approvals(user_id,approved_at)`; a matching row with a non-NULL approval timestamp is required. The presence of `app_metadata.key='account_recovery:' || user_id` blocks login and existing sessions in every environment, even if an approval row exists. The supported restore command removes all approvals and sessions and adds this marker for every restored user; otherwise old backups could resurrect later-revoked credentials. Operator password reset to a different password removes the marker but keeps recovered accounts unapproved; a subsequent verified reapproval is required. Users retain columns `id,fullName,studentId,email,phone,vehiclePlate,userType,gender,password_hash`. Use `server.service.password_hash(password)` (also re-exported by `server.app` for compatibility) to provision compatible salted scrypt hashes; do not invent a new hash format or put plaintext passwords in logs/command arguments.

## Idempotency contract

`POST /api/reservations` and `POST /api/reservations/<id>/extend` require `Idempotency-Key` in production; it is optional in development. Supplied keys in either environment must match `[A-Za-z0-9_.:-]{8,128}`. UUID strings are supported. Keys are scoped to the authenticated user and shared between both operations.

`request_hash` is SHA-256 of UTF-8 `json.dumps([method,path,parsed_body], sort_keys=True, separators=(',', ':'), allow_nan=False)` using Python's default ASCII escaping. Query strings do not participate; all body fields do. Keep the same key and payload on a network retry. Changing method/path/body with an existing key returns 409. Use a new key for a new operation.

The key lookup, reservation write and saved response share a single `BEGIN IMMEDIATE` transaction; concurrent workers cannot create twice for the same user/key. Saved successes and business 4xx responses replay the original JSON payload and HTTP status, not a recomputed reservation status. Authentication, transport validation, inventory-unavailable and infrastructure failures are not cached. Fresh security headers/request IDs are emitted on replays. There is no automatic idempotency expiry: deleting a key removes its replay guarantee and can allow another operation. Do not include idempotency rows in routine session cleanup.

## Maintenance and disaster recovery

Use the supported CLI in [OPERATIONS.md](OPERATIONS.md), not manual SQL for routine administration. `maintenance` transacts these statements, using its chosen `now` epoch:

```sql
DELETE FROM sessions WHERE expires_at <= :now;
DELETE FROM login_attempts WHERE attempted_at <= :window_start;
DELETE FROM rate_limit_attempts WHERE attempted_at <= :window_start;
```

Here `window_start = now - 900`. Request paths also opportunistically expire these records. Do not delete approvals or idempotency history as session maintenance. Coordinate backups/checkpointing with SQLite's online backup API or equivalent WAL-aware tooling, not a raw copy of only the live database file. Test restore procedures, enforce disk limits, and add operational monitoring before deployment.
