# Production launch gate

This checklist separates implemented engineering controls from decisions and infrastructure that cannot be inferred from a Figma export. **Do not advertise the service as live/production-ready merely because a build or test passes.** Assign an owner and record evidence for every applicable gate before launch.

## Supported release boundary

- One maintained Linux host, local durable SQLite/WAL storage and the documented private-proxy topology.
- Free parking with inventory genuinely authorized and maintained by the operator.
- Manually verified, operator-provisioned accounts and administrator-assisted recovery.
- Reservation-based availability, not sensor-confirmed physical occupancy.

Paid parking, public self-service enrollment, SSO, email verification/recovery, gate enforcement and sensor integration require additional provider-backed implementation and acceptance. Multi-host/high-availability operation requires a database/concurrency/deployment redesign; adding replicas is not a supported scaling step.

## Product and data

- [ ] Confirm operator, institution, branding, eligible users and `@uaeu.ac.ae` account-domain requirement.
- [ ] Confirm every lot/space, coordinates, capacity, booking policy/timezone, maximum duration and operator authority. Import the approved inventory; never promote a demo database.
- [ ] Validate physical operating procedures: who ensures a reserved space is usable, manages closures and resolves conflicts/overstays without sensor/gate integration?
- [ ] Confirm free-only operation; paid inventory must remain blocked until payment authorization, webhooks, refunds, reconciliation and failure handling are implemented and tested.
- [ ] Review whether all inherited personal fields are necessary, particularly gender, institutional ID, phone and plate; establish collection purpose and lawful handling requirements.
- [ ] Publish the actual operator's privacy notice/contact, terms and support/recovery process. Do not invent legal text, support addresses or consent claims.
- [ ] Define account/reservation/audit/backup retention and deletion procedures. Current maintenance expires sessions/rate counters, not personal records or idempotency history.
- [ ] Disclose Google Maps data sharing and verify no Google iframe/request is made before the user explicitly loads the map.

## Identity and access

- [ ] Approve documented identity/eligibility checks and a secure credential-delivery/recovery process. Email suffix alone is not verification.
- [ ] Provision only verified accounts with the CLI; keep operator account IDs in a restricted roster. Do not collect profiles/passwords through unapproved channels.
- [ ] Verify public registration is closed and unapproved/revoked accounts cannot log in or use old sessions.
- [ ] Verify password reset revokes old sessions and an in-flight old-password login cannot survive it.
- [ ] Restrict host/Docker/database access to authorized administrators; secure administrator identities independently, including MFA where supported.
- [ ] Use unique strong passwords; no shared university passwords. If institutional SSO/MFA is mandatory for end users, integrate it before launch rather than relying on this password-only application.

## Infrastructure and security

- [ ] Supply the real domain/hosting account; confirm public A/AAAA records, firewall rules, ACME reachability and automatic certificate renewal.
- [ ] Validate Compose with the actual deployment variables. Confirm `APP_HOST` matches `APP_ORIGIN`, secure cookies and explicit database path are enforced.
- [ ] Review the fixed private proxy subnet for conflicts. Trust only Caddy's exact immediate address, and verify it overwrites incoming forwarding headers. Do not add a CDN/proxy chain without reviewing client identity and limits.
- [ ] API/database/health-listener ports must not be public. Confirm read-only filesystems, nonroot API, dropped capabilities, resource/log bounds and persistent volume permissions on the actual runtime.
- [ ] Patch host, container runtime, base images and pinned application dependencies; scan and qualify the actual release images. Record immutable image IDs/source revision for rollback.
- [ ] Review CSP/security headers in a browser; verify unknown API/static/config/source paths never return sensitive files or an HTML success fallback.
- [ ] Load-test representative concurrent logins/bookings and verify latency/error budgets, rate limits, SQLite contention, memory, disk use and exhaustion behavior. NAT clients intentionally share per-IP limits.
- [ ] Review logs and failure artifacts for sensitive data. Keep request bodies, passwords, cookies and raw URL/query logging disabled; restrict access and retention.

## Operations and recovery

- [ ] Define availability, recovery-time and recovery-point objectives suitable for this single-host service.
- [ ] Configure and monitor encrypted **off-host** backups with protected keys and retention. A snapshot under the same database volume is not disaster recovery.
- [ ] Restore a real backup to an isolated new volume using the supported CLI; verify inventory/bookings/references and record actual restore duration/lost-data window.
- [ ] Verify restored sessions and approvals are removed, all restored accounts are recovery-locked, and access requires a different password plus explicit reapproval after identity checks.
- [ ] Reconcile bookings/security changes newer than the backup before reopening. Never blindly reapprove later-revoked users.
- [ ] Test rollback with compatible images/database and preserve full old volumes; never use `down -v` for routine maintenance/recovery.
- [ ] Configure alerts/on-call ownership for public HTTPS readiness, certificate expiry, application failures, disk/inodes, backup age/failure and resource/restart anomalies.
- [ ] Establish incident response, account revocation, inventory closure, credential compromise and personal-data request procedures.

## Acceptance evidence

- [ ] Typecheck, production build, backend tests and real-browser tests pass on the release revision.
- [ ] Dependency advisories and container image scans are reviewed at release time; a clean scan is not a security guarantee.
- [ ] Container routing/security smoke passes. Local test-only internal-CA bypasses must never be copied into production clients/configuration.
- [ ] External tests on the real domain verify HTTP→HTTPS, publicly trusted certificates, Secure/HttpOnly cookies, origin/Host rejection, API routing and private backend reachability.
- [ ] Approved users complete login, refresh, free reservation, conflict rejection, lost-response retry, extension, cancellation/ending, profile save, logout and recovery using actual production configuration.
- [ ] Browser/mobile/accessibility and privacy acceptance are signed off by the operator; automated Chromium coverage is not a complete accessibility or device audit.
- [ ] Documented operational owners approve launch and the remaining risk/feature scope.

No real domain, hosting credentials, parking inventory, provider accounts or policy decisions were supplied during implementation. Those are explicit launch blockers—not configuration values to guess or credentials to put in source control.
