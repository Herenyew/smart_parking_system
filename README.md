# Smart Parking

Full-stack React/TypeScript/Tailwind frontend and Python/Flask backend, built from the Figma Make export. The original `code.zip` is unchanged.

## Deployment scope and readiness

The repository now includes a hardened deployment for **one Linux host, local SQLite storage, operator-managed free parking, and manually verified accounts**. It is not a paid-parking platform or a highly available, multi-host service.

**Public launch still requires your real domain/host, authorized inventory, identity/recovery process, privacy/retention policy, monitored encrypted off-host backups, and target-environment acceptance.** No real infrastructure or provider accounts have been deployed/configured for you. See the [launch checklist](PRODUCTION_CHECKLIST.md) before enrolling users.

Production mode deliberately:

- Requires an exact public HTTPS origin, Secure cookies and an explicit persistent database path.
- Rejects demo/unconfigured inventory and paid lots/nonzero fees.
- Disables public registration and denies unapproved accounts, including old sessions.
- Requires idempotency keys for reservation creation and extension.
- Uses a production WSGI server behind a same-origin TLS proxy, not Vite or Python's development HTTP server.

## What is implemented

- Persistent accounts, salted scrypt passwords, hashed session tokens, expiry/logout, operator revocation and password recovery.
- Parking search/filtering, interval availability, transactional double-booking protection, cancellation, ending and extension.
- Atomic idempotent writes and retry handling for lost responses; no automatic mutation retries.
- Profile editing, actual booking summaries, guarded routes, session restoration/expiry, error boundaries and outage-retry states.
- Strict JSON/body validation, exact production Host/Origin checks, persistent rate limits, explicit immediate-proxy client-IP trust, security headers and sanitized request IDs/logs.
- Transactional schema migration, validated operator inventory import, account provisioning, online SQLite backups, restore lockouts and maintenance CLI.
- Containerized Gunicorn/Caddy deployment with automatic HTTPS, persistent volumes, private backend networking, read-only filesystems and resource limits.
- Automated backend and Chromium browser regressions, dependency audit checks and build/container validation in CI.
- Google map iframe is optional and loaded **only after explicit user action**; the UI explains that loading contacts Google. Booking works without it.

No payments/card data, university SSO, automated email verification/recovery, push delivery, live occupancy sensors, QR permits or gate access are integrated. Unsupported features are not represented as successful services. Production availability reflects app reservations against operator inventory, **not** measured physical occupancy.

## Run locally

Requirements: **Node.js 22.12+**, npm, and **Python 3.12+** with SQLite/scrypt support. Linux is the documented/tested toolchain. Use npm and `package-lock.json`; the original pnpm lockfile is archived under `.figma/backup/`.

```sh
npm ci
python3 -m venv .venv
.venv/bin/python -m pip install -r server/requirements.txt
```

In one terminal, start the local backend:

```sh
APP_ENV=development HOST=127.0.0.1 PORT=3001 npm run server
```

In a second terminal:

```sh
npm run dev -- --port 5173
```

Open **http://127.0.0.1:5173**. Vite proxies `/api` to port 3001. The local stdlib transport remains for compatibility/development only; it refuses production mode. For local Flask transport testing instead, use `.venv/bin/python -m flask --app server.web:create_app run --host 127.0.0.1 --port 3001`.

Development seeds simulated inventory in a new database and permits registration with fictional `@uaeu.ac.ae` addresses/passwords of at least eight characters. Do not use real institution credentials. Production accounts are provisioned by operators with at least 12-character passwords, not through that form. Demo and production must use separate databases.

The inherited account model still uses UAEU email, student/staff ID and gender fields. Confirm institution, eligibility and data-minimization requirements before real enrollment. Existing development data is migrated without deletion; old unmarked inventory is not silently promoted to production.

## Production deployment

Start with [deploy/README.md](deploy/README.md), then [server/OPERATIONS.md](server/OPERATIONS.md) for provisioning/recovery.

The documented sequence is:

1. Configure the real `APP_HOST`/`APP_ORIGIN` in a protected deployment environment file.
2. Validate and build both images.
3. Initialize a separate production database; import genuinely authorized **free** inventory.
4. Provision approved accounts through the operator CLI; passwords are prompted, never stored in profile files.
5. Establish privacy/recovery/backup/monitoring policies and pass the launch checklist.
6. Start Compose and perform external HTTPS/browser acceptance on the actual host.

Only Caddy publishes ports 80/443. Gunicorn and the database stay private. SQLite requires local durable storage and a single host; do not mount it over NFS or scale the API across hosts. Caddy trusts no arbitrary inbound forwarding chain; the backend accepts client IP only from its explicitly configured immediate Caddy address. Changes to network topology require corresponding trust-policy review.

Static hosting alone is insufficient. `npm run build` produces the frontend, not the account/booking API. `public/_redirects` is only a frontend SPA fallback; the production Caddy configuration routes API requests separately.

## Validate

After installing dependencies:

```sh
npm run typecheck
npm run build
npm run test:api
npx playwright install chromium
npm run test:e2e
npm audit --omit=dev
```

`test:api` uses the root `.venv` and package-aware unittest discovery. Browser tests start isolated Flask/Vite servers on ports 3001/5179 with a temporary database, refuse existing servers, and clean up after themselves. They never use the operator database. On a fresh Linux CI machine install browser system dependencies with `npx playwright install --with-deps chromium`.

CI is defined in [.github/workflows/ci.yaml](.github/workflows/ci.yaml). It validates builds, backend/browser regressions, known dependency advisories and container configuration/builds; it does **not** deploy production or prove public DNS/TLS behavior. An optional isolated Podman image/HTTPS smoke test is documented in the deployment guide.

## Key files

| Path | Responsibility |
| --- | --- |
| `src/app/App.tsx`, `src/app/api.ts` | Runtime capabilities, authentication, routes and bounded API requests |
| `src/app/idempotency.ts` | Retry keys retained only for pending/uncertain operations |
| `src/app/components/` | UI retaining the original dark palette and parking flow |
| `server/web.py`, `server/config.py` | Flask WSGI transport and fail-closed production settings |
| `server/service.py` | Shared authentication/booking rules and idempotent operations |
| `server/storage.py` | SQLite schema/migrations and inventory/readiness checks |
| `server/ops.py` | Restricted provisioning, recovery, backups and maintenance |
| `server/SCHEMA.md` | API transport, proxy, migration and idempotency contracts |
| `compose.yaml`, `Dockerfile*`, `deploy/Caddyfile` | Production topology and HTTPS/static/API routing |
| `tests/`, `server/test_*.py` | Browser and backend regression tests |

The older documents under `src/app/` describe the historical visual export. This root README and the deployment/operations guides are authoritative for the implemented application.
