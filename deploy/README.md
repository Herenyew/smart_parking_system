# Production deployment

## Topology and scope

Run Docker Engine with the Docker Compose v2 plugin on a dedicated Linux host. This is a **single-host** deployment with SQLite, not a horizontally scaled or highly available service.

```text
Internet -> TCP 80/443 -> Caddy -> private backend network -> Gunicorn :3001
                         |                                  |
                    bundled /srv                       /data/parking.db
                 caddy_data + caddy_config               parking_data
```

Only the frontend publishes ports. Do not publish port 3001, attach unrelated containers to the backend network, or expose the Docker socket. The backend network is internal, using subnet `172.30.83.0/29`, with only Caddy fixed at `172.30.83.2`. The API receives a dynamic address and is reached by its `api` network alias, so one-off API provisioning containers do not compete for a fixed service IP. Caddy also has an egress-capable network for certificate issuance. Caddy serves the built bundle, never the repository. Its loopback-only HTTP health listener on port 8080 is not published.

Before deployment, check for conflicts with host, VPN, LAN, and other Docker routes. If the subnet conflicts, change the backend IPAM subnet, Caddy's backend `ipv4_address`, and the API's `TRUSTED_PROXY_CIDRS` **together** in `compose.yaml`. The trusted CIDR must remain the exact new Caddy IP with `/32`, not the whole subnet. Stop services and recreate the backend network without removing volumes when applying this change. Never expand trust to unrelated containers or a CDN.

The API runs as UID/GID `10001:10001`, with a read-only root filesystem, writable named database volume, bounded `/tmp`, dropped capabilities, no-new-privileges, a 512 MiB memory limit, 128 PID limit, and one CPU. Gunicorn uses two workers and four threads per worker. Its unused control socket is explicitly disabled so Gunicorn 27 does not attempt to write under the nonexistent home directory on the read-only filesystem. Caddy has a 256 MiB limit, 128 PID limit, and one CPU; only its certificate/config volumes and bounded `/tmp` are writable. It drops all capabilities except binding low ports. The containers restart unless explicitly stopped. A health failure reports unhealthy; Docker does not automatically restart a still-running unhealthy process.

## Production prerequisites

- A real public DNS hostname whose A/AAAA records point to this host. Remove stale AAAA records if IPv6 is unavailable. Permit inbound TCP 80/443 and outbound DNS/HTTPS for ACME. No UDP port is required: this configuration enables HTTP/1.1 and HTTP/2 only.
- Docker Engine and current Compose v2 with health dependencies, resource limits, and `up --wait` support. Keep the OS, Engine, and base images patched. These images follow maintained major-version tags; qualify refreshed builds before release and record image IDs for rollback.
- An operator-approved inventory of **free parking only**, with verified authority to offer the spaces. No demo inventory or payment/card processing belongs in production.
- Explicitly approved user accounts. A production database provisioned through `python -m server.ops` is required; merely creating an empty SQLite file is not sufficient. The API intentionally fails readiness/startup until the backend's production checks pass.
- A privacy notice and retention/access policy covering account and reservation data. The Google Maps reference iframe contacts Google directly from the browser (including visitor IP/referrer); disclose this before enabling public access. The CSP permits only the existing `https://www.google.com` frame, not arbitrary embeds. See the application's privacy documentation for product-level disclosures.
- Tested, encrypted off-host backups and a restore procedure. Keep inventory files, account exports, credentials, and backups outside the repository and Docker build context. No real credentials are provided by this deployment.

## Configure and build

Run commands from the repository root:

```sh
cp deploy/.env.example deploy/.env
chmod 600 deploy/.env
```

Edit both values. `APP_HOST` must be **one exact DNS hostname only**: no scheme, path, port, wildcard, whitespace, comma, or Caddy configuration syntax. Set `APP_ORIGIN` to exactly `https://` followed by that same hostname, with no trailing slash or explicit port. For example, the sample uses the reserved `parking.example.com`; replace it with your real domain. Treat the deployment environment as trusted administrator input, never user input.

Compose requires both variables. The API independently validates `APP_ORIGIN` and incoming Host. If the hostnames disagree, its Host-aware readiness check fails and Caddy will not start through the health dependency. `APP_ENV=production`, `COOKIE_SECURE=true`, and `DATABASE_PATH=/data/parking.db` are fixed in Compose, not supplied by untrusted input.

```sh
docker compose --env-file deploy/.env config --quiet
docker compose --env-file deploy/.env build --pull
docker compose --env-file deploy/.env run --rm --no-deps frontend caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
```

Use the same `--env-file` and Compose project name for **every** command, including provisioning and backups. The fixed project name `smart-parking` determines the persistent volume names; do not change it on an existing deployment without explicitly migrating data.

## Provision before starting

Provisioning uses the same API image, nonroot identity, production settings, and named volume as the service. It bypasses Gunicorn with `docker compose run --no-deps`, so a failed or not-yet-started API is not a prerequisite. There is intentionally no automatic seed/bootstrap container.

```sh
docker compose --env-file deploy/.env run --rm --no-deps api python -m server.ops --help
docker compose --env-file deploy/.env run --rm --no-deps api python -m server.ops init --production
```

Import the operator-authorized inventory and create or explicitly approve verified accounts before checking production readiness. With your protected input files mounted read-only as described below, the ops subcommand contract is:

| Subcommand after `python -m server.ops` | Purpose |
| --- | --- |
| `init --production` | Initialize without development/demo seeding. |
| `import-inventory FILE --operator-authorized` | Import explicitly authorized free-parking inventory. |
| `create-user PROFILE.json --identity-verified` | Create a verified user; password entry uses interactive `getpass`. |
| `approve-user USER_ID --identity-verified` | Approve an existing verified account. |
| `revoke-user USER_ID` | Revoke an account. |
| `reset-password USER_ID --identity-verified` | Reset a verified user's password interactively. |
| `check --production` | Validate production database readiness. |
| `backup PATH` | Write a supported database backup to a writable mounted path. |
| `restore BACKUP` | Restore into `DATABASE_PATH`; the destination must not exist. |
| `maintenance` | Run backend database maintenance. |

The CLI uses `DATABASE_PATH=/data/parking.db` from Compose; it also supports the global `--database` option before the subcommand. For restore drills use a separate, absent destination, never overwrite the active database. Inspect each subcommand's `--help`; the root/backend operations documentation is authoritative for JSON schemas and detailed backup/restore behavior. Initialization alone must not be treated as proof that inventory/accounts are approved. Do not substitute development seeding or write SQL to bypass production guards.

```sh
docker compose --env-file deploy/.env run --rm --no-deps api python -m server.ops check --production
```

One-off API containers receive dynamic backend addresses, so provisioning commands do not conflict with the running API's IP. Still follow the backend's concurrency and maintenance requirements; stop both services for restore and other operations requiring exclusive database access. Caddy alone has a fixed backend IP, so stop the frontend before using its one-off validation command on an existing deployment (or validate in an isolated container without that network). A dynamic API address does not make concurrent database administration safe by itself.

For an input file required by a documented ops subcommand, add a read-only bind mount to the one-off `run` command (before `api`), for example `--volume /absolute/protected/inventory.json:/run/inventory.json:ro`, then supply `/run/inventory.json` to that subcommand. The file must be readable by UID 10001 without opening it to unrelated users. Never bake inventory or account exports into an image, and never put passwords in shell arguments or deployment env files; use the ops CLI's documented secure input method.

A newly created `parking_data` volume inherits `/data` ownership and mode from the API image (`10001:10001`, `0700`). An existing volume retains its old permissions. If ops reports permission errors, stop services and have the host administrator correct that specific volume's ownership; do not run the API as root or make the volume world-writable.

## Start and verify

After all backend provisioning checks pass:

```sh
docker compose --env-file deploy/.env up -d --wait --wait-timeout 120
docker compose --env-file deploy/.env ps
docker compose --env-file deploy/.env logs --tail 100 api frontend
```

Caddy obtains and renews a certificate automatically for `APP_HOST`, stores ACME state in `caddy_data`, and redirects public HTTP to HTTPS. Preserve both Caddy volumes between releases. Certificate issuance requires working public DNS and connectivity; the reserved example domain cannot be used for a real deployment.

From a machine outside the host, replace the domain in these commands:

```sh
curl --max-time 15 -I http://parking.example.com/
curl --max-time 15 -I https://parking.example.com/
curl --max-time 15 --fail-with-body https://parking.example.com/api/ready
curl --max-time 15 -i https://parking.example.com/api/not-a-route
curl --max-time 15 -i https://parking.example.com/assets/not-a-real-file.js
curl --max-time 15 -i https://parking.example.com/.env
curl --max-time 15 -i https://parking.example.com/src/main.tsx
```

Expected: HTTP redirects to HTTPS; the SPA entry is `no-cache`; readiness is HTTP 200 only when backend checks pass; the unknown API route is an API 404 (never HTML); missing assets and source/config paths are 404 (never the SPA). Check one **actual hashed filename** from the built page: it should have `Cache-Control: public, max-age=31536000, immutable`. Check browser login and the complete permitted reservation lifecycle using an explicitly approved account and approved free parking. Inspect CSP console failures and security headers in the actual browser. These checks are manual acceptance criteria, not claims that this repository has been production-verified.

Caddy's liveness endpoint checks only Caddy. The API health check calls `/api/ready` via `127.0.0.1` with `Host: APP_HOST` and no forwarded headers. Loopback is not in `TRUSTED_PROXY_CIDRS`, so this check needs no `X-Real-IP`. Neither image health nor `depends_on` is continuous external monitoring. Monitor the public HTTPS readiness endpoint, certificate expiry, disk space/inodes, volume growth, backup age, restart counts, and host memory. Alert on failures rather than relying only on container restarts.

## Proxy and browser security contract

- `/api` and `/api/*` go to `api:3001` without stripping the prefix and cannot reach SPA fallback. Caddy preserves the public Host and overwrites `X-Real-IP` with the actual immediate client address (`{http.request.remote.host}`). It also overwrites `X-Forwarded-For`, `X-Forwarded-Host`, and `X-Forwarded-Proto` rather than passing through caller values. The API trusts **only `X-Real-IP`**, and only when the actual WSGI immediate peer belongs to `TRUSTED_PROXY_CIDRS=172.30.83.2/32`; a missing or malformed value from that trusted peer is rejected. Other peers cannot supply a trusted client IP. Gunicorn's generic forwarded-header trust stays disabled; Flask must not install broad proxy-trust middleware. There is **no CDN/proxy-chain trust**: if another proxy is placed in front of Caddy, its address is the observed client, not an arbitrary forwarded visitor IP. Such a topology requires a separate security review.
- Caddy's global incoming timeouts are 10 seconds for headers, 15 seconds for request bodies, 30 seconds for response writes, and 60 seconds idle. API requests have a `16KB` body limit at the proxy, in addition to backend validation. Proxy-level rejection can return a non-JSON 413 response; it must never fall back to the SPA.
- Gunicorn access logging is disabled (no raw URL/query-string access log). Caddy access logging is not enabled, and its global JSON log filter removes the structured `request` object from proxy-error diagnostics (including raw URLs, headers, and client addresses). Status/error diagnostics remain available. Backend application logs should retain their sanitized method/status/request-ID contract; do not enable raw request/header/body logging for troubleshooting. Gunicorn error logging remains on stderr for process failures; treat operational logs as restricted data and review diagnostics for sensitive details.
- CSP: scripts/connect/default/base/form are same-origin; inline styles are allowed for existing UI style attributes; images may use self, data, or HTTPS; fonts use self/data; only the Google reference-map frame is allowed; objects and framing of this app are forbidden. No inline/eval scripts are permitted. External HTTPS image providers may also receive visitor metadata; review these during privacy acceptance.
- HSTS lasts one year **without** `includeSubDomains` or preload, so deployment does not silently impose HTTPS on unrelated subdomains. Only expand this policy after all subdomains are explicitly reviewed.
- Dotfiles and common source/config/database paths are denied. Missing `/assets/*` files are real 404s; existing build assets in that namespace are immutable. Other routes first use an existing static file, otherwise `index.html`, with `no-cache` so deployments revalidate the entry point. Never put sensitive files in `public/` or any frontend source: client bundles are public by definition.
- Secure cookies require real HTTPS. Cookie-authenticated mutations must retain the exact production Origin; do not weaken backend CSRF/Origin checks to troubleshoot a domain mismatch.

## Updates, backups, rollback, and shutdown

1. Record current source revision and image IDs (`docker compose --env-file deploy/.env images`) and preserve the old images under release-specific tags before rebuilding `:local` images.
2. Use the backend's supported [SQLite backup and recovery procedure](../server/OPERATIONS.md). Restores lock every account pending a different password and explicit reapproval, preventing stale backups from resurrecting revoked credentials. Reconcile newer bookings/security decisions before reopening access. For an offline backup/restore, stop **both** services first and preserve all SQLite files, including any WAL/SHM files. Do not `cp` a live SQLite database and assume it is consistent. Protect backups as personal data and test restoration on an isolated host.
3. Review backend migration/ops instructions before changing the database. Build tested images, stop both services, perform any documented maintenance with `run --rm --no-deps api python -m server.ops ...`, then `up -d --wait --wait-timeout 120` and repeat external/browser acceptance checks. This single-host setup does not promise zero-downtime upgrades.
4. If rollback is needed, stop services, restore the previous API/frontend images and a compatible database backup as required by the backend migration contract, then start and verify. Rolling back just the image does not reverse a schema/data change. Retain Caddy certificate state.

```sh
# Graceful maintenance stop, preserving containers and volumes:
docker compose --env-file deploy/.env stop
# Remove containers/networks while preserving all named volumes:
docker compose --env-file deploy/.env down
```

**Never run `docker compose down -v` or prune deployment volumes as routine cleanup.** That destroys database and certificate state. The API receives SIGTERM with a 45-second stop window, longer than Gunicorn's 30-second graceful timeout; Caddy gets 30 seconds.

## Isolated rootless Podman image smoke

On a development machine with rootless Podman and Python 3, the same production Dockerfiles can be checked without Docker Compose:

```sh
podman build --pull=missing -t localhost/smart-parking-api:agent-smoke -f Dockerfile .
podman build --pull=missing -t localhost/smart-parking-frontend:agent-smoke -f Dockerfile.frontend .
podman run --rm --network none --env APP_HOST=parking.example.com localhost/smart-parking-frontend:agent-smoke caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
python3 deploy/smoke_podman.py
```

The build may download base images and npm/Python dependencies. Base-image names are fully qualified to avoid noninteractive Podman short-name prompts. Image tags remain available after testing; no image prune is performed.

The smoke test uses a unique internal network on `172.30.84.0/29`, refuses overlapping Podman networks, reserves Caddy at `.2`, and leaves API address allocation dynamic with alias `api`. Its trust CIDR is the test proxy's exact `/32`. It creates fresh named database and Caddy volumes, uses backend ops functions for a clearly synthetic free lot and approved account, and publishes **only** `127.0.0.1:18080` and `127.0.0.1:18443`. It never uses the deployment volumes or production environment file.

A temporary Caddyfile copy adds `tls internal` and disables trust-store installation. Only the test client's TLS verification is disabled for that ephemeral CA; the production Caddyfile and system trust store are unchanged. No public certificate or real-domain DNS resolution is requested. The synthetic account uses the application's required email suffix solely to satisfy validation; no mail is sent, and it is not a real user's identity or a production credential.

The checks cover HTTPS/API readiness, nonroot/read-only API operation, loopback health checks, HTML/CSP/cache policy, hashed assets, missing-asset/source-path 404s, JSON API 404s, disabled signup, Secure/HttpOnly login cookies, free booking and idempotent replay with one stored reservation, body-size rejection, unpublished API/health ports, and proxy-error logging without a synthetic private request marker. Two isolated bridge clients verify distinct rate-limit IP identities and that spoofed or malformed forwarding headers are overwritten. Rootless host-port forwarding may appear as Caddy's own address, so bridge-client identity checks are separate from loopback routing checks.

To additionally exercise the **built frontend** in installed Playwright Chromium through the same HTTPS/Caddy production configuration, first install npm/browser dependencies (`npm ci`, `npx playwright install chromium`), then run:

```sh
python3 deploy/smoke_podman.py --browser
```

This optional mode checks closed registration, approved login, Secure/HttpOnly cookies, runtime capabilities, actual CSS under CSP, session refresh, profile data, free booking/extension/cancellation, logout and protected routes. It checks for browser/CSP errors and rejects external requests; it does not load Google Maps. Chromium's certificate exception and hostname resolver override are **test-only**, isolated to the synthetic local domain/internal CA. They must never be used to bypass real deployment certificate verification. The default smoke mode requires no Node/browser installation.

Subprocesses and readiness polling have finite timeouts. A `finally` cleanup removes test containers, networks, volumes, and temporary fixtures on normal completion or Python exceptions; as with any process, forced termination or host failure can prevent cleanup, so inspect any reported resource names if interrupted. The smoke applies read-only/tmpfs, capability/no-new-privileges, memory, and PID restrictions. It does not qualify CPU enforcement, Docker Compose behavior, host firewall/DNS or ACME renewal. Browser behavior is checked only when `--browser` is requested, and only against the synthetic local deployment—not the real production host. Complete production acceptance remains required.

## CI and verification boundary

`.github/workflows/ci.yaml` runs Node 22 `npm ci`, typecheck and build; Python 3.12 dependency installation and unittest discovery; known npm/Python dependency advisories; and separate Docker Compose configuration, both image builds, and Caddy configuration validation. A separate 20-minute E2E job installs Python dependencies in `.venv`, installs Playwright Chromium with system dependencies, and runs `npm run test:e2e` using Node 22 and Python 3.12. On failure it uploads `playwright-report/`, `test-results/` and `tests/artifacts/` with seven-day retention; restrict artifact access because browser diagnostics can contain test data. Actions have read-only repository permissions, finite timeouts, and no production credentials, push, or deployment steps.

Container build/config validation does **not** provision a database, issue a certificate, prove live routing, run browser acceptance, or qualify a production host. Perform the runbook checks above on the target environment before release.
