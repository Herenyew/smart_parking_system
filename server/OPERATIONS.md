# Operator provisioning and recovery

These commands are **host-administrator tools**, not public API endpoints. Access to the database/container is equivalent to access to personal data and account administration. Restrict it accordingly. Never use direct SQL to bypass approval, inventory, or recovery checks.

Use `python -m server.ops --help` inside the API image, or `.venv/bin/python -m server.ops --help` locally. Supply the database with `DATABASE_PATH` or the **global** `--database PATH` option, before the subcommand. There is no implicit database path in this CLI.

## 1. Initialize a separate production database

From the repository root, after configuring/building as described in [deployment](../deploy/README.md):

```sh
docker compose --env-file deploy/.env run --rm --no-deps api python -m server.ops init --production
```

This initializes/migrates schema, but adds **no demo data**. It does not grant permission to offer real parking. Production startup intentionally fails until authorized free inventory has been imported.

Do not reuse a development database. Demo imports cannot be relabeled as operator inventory. Schema migrations are transactional and non-destructive, but take a backup before running them on existing data. Unknown schema versions fail closed.

## 2. Import authorized inventory

Prepare a protected JSON file outside this repository and image build context. Its format is:

```json
{
  "version": 1,
  "lots": [
    {
      "id": 101,
      "name": "Operator-approved lot name",
      "lat": 25.0,
      "lng": 55.0,
      "category": "free",
      "zoneType": "parking-lot",
      "hourlyRate": 0,
      "serviceFee": 0,
      "spots": [
        { "id": "P-01", "type": "standard" },
        { "id": "P-02", "type": "standard" }
      ]
    }
  ]
}
```

**This is a format example, not actual authorized inventory.** Replace every name, coordinate, ID and spot with operator-approved values. An optional `distance` string is accepted but is not used for live walking directions. `zoneType` is `street` or `parking-lot`. Spot IDs are unique within their lot, 1–20 ASCII letters/digits/`_.:-`; only standard spots are supported. Lot IDs are unique positive 32-bit integers. Files are limited to 2 MiB, 1,000 lots and 100,000 total spots. Rates/fees must be integer zero and categories must be `free`; paid parking is blocked, not silently treated as paid.

The authority flag is an administrator attestation, **not** independent legal verification. Confirm the operator's right to offer every space before using it.

With services stopped for provisioning/maintenance, bind-mount your file read-only (replace the host path):

```sh
docker compose --env-file deploy/.env run --rm --no-deps --volume /absolute/protected/inventory.json:/run/inventory.json:ro api python -m server.ops import-inventory /run/inventory.json --operator-authorized
```

The input must be readable by UID 10001 without making it public. On SELinux hosts, arrange an appropriate private bind-mount label/ACL with your administrator; do not disable host isolation globally.

Import validates the complete document before a transaction, then validates references and production inventory before committing. Updates require a **full inventory document**, may rename/update metadata or add lots/spots, and cannot remove existing spaces or reservations. Retirement of spaces with existing bookings needs a separately reviewed data migration. Inventory is operator-managed, not a physical occupancy feed.

## 3. Provision manually verified accounts

Production public registration is disabled. Verify each person's identity and eligibility using your institution's approved process. A matching `@uaeu.ac.ae` suffix is not verification.

Create a protected account-profile JSON file outside the repository:

```json
{
  "fullName": "Synthetic Example Person",
  "studentId": "EXAMPLE-001",
  "email": "synthetic-example@uaeu.ac.ae",
  "phone": "+971000000000",
  "vehiclePlate": "EXAMPLE-001",
  "userType": "staff",
  "gender": "female"
}
```

The example is fictional. The existing account model accepts `student`/`staff` and `male`/`female`; institutional email and these fields must be confirmed as appropriate before real enrollment. Do **not** add passwords to the JSON file.

```sh
docker compose --env-file deploy/.env run --rm --no-deps --volume /absolute/protected/account-profile.json:/run/profile.json:ro api python -m server.ops create-user /run/profile.json --identity-verified
```

An interactive terminal is required. The CLI prompts twice for a password of at least 12 characters without echoing it. Never put passwords in shell arguments, environment variables, pipes, logs, email, or source files. Use an approved secure channel for any administrator-assisted credential handoff; establish your organization's actual identity/recovery procedure before enrolling users. Protect and retain the returned `userId` in your operator account roster for subsequent administration.

The following commands use `USER_ID` as a documentation placeholder; replace it with the real opaque ID:

```sh
# Grant access only after manual identity/eligibility verification:
docker compose --env-file deploy/.env run --rm --no-deps api python -m server.ops approve-user USER_ID --identity-verified

# Immediately remove approval and revoke all sessions:
docker compose --env-file deploy/.env run --rm --no-deps api python -m server.ops revoke-user USER_ID

# Administrator-assisted recovery: re-verify identity; prompt for a new password:
docker compose --env-file deploy/.env run --rm --no-deps api python -m server.ops reset-password USER_ID --identity-verified
```

Approval, revocation and reset revoke previous sessions. Reset does not approve a revoked account. Login revalidates credentials and approval under the same write transaction as session creation, preventing an in-flight old-password login from surviving a concurrent reset. Session-authenticated requests also check approval. A previously started authorized operation may finish while an account is being revoked; revocation is not a rollback of earlier business activity.

## 4. Verify and maintain

```sh
docker compose --env-file deploy/.env run --rm --no-deps api python -m server.ops check --production
docker compose --env-file deploy/.env run --rm --no-deps api python -m server.ops maintenance
```

`check` validates schema, integrity, foreign keys and production inventory, and prints counts, including `approvedAccounts` and `recoveryRequiredAccounts`. Before launch, confirm the expected inventory and approved account counts against your protected roster. A passing database check alone is not a production acceptance test.

`maintenance` removes expired sessions and rate counters older than 15 minutes. It does **not** delete accounts, reservations, approvals, recovery markers or idempotency history. Define and implement an approved personal-data retention/deletion policy; arbitrary deletion can break authorization, booking history or retry safety.

## 5. WAL-safe backups

Schedule backups with monitoring of age/failure and off-host retention appropriate to your recovery objectives. A local backup in the same volume is not disaster recovery.

Create a protected backup directory once, then use a unique filename for every snapshot:

```sh
docker compose --env-file deploy/.env exec -T api python -c "from pathlib import Path; Path('/data/backups').mkdir(mode=0o700, exist_ok=True)"
docker compose --env-file deploy/.env exec -T api python -m server.ops backup /data/backups/parking-release-001.db
```

`backup` uses SQLite's online backup API, including committed WAL data. It checks integrity/references, writes a mode-0600 temporary file, fsyncs it and atomically installs a new destination. It refuses overwrites and symlink sources/destinations; the destination directory must already exist. Snapshot work is bounded to 60 seconds. Do not copy only a live `.db` file, remove live WAL/SHM files, or assume container-volume snapshots are application-consistent.

Export the snapshot to a protected location and encrypt it off-host using your organization's established backup tooling. For example, `docker compose --env-file deploy/.env cp api:/data/backups/parking-release-001.db /absolute/protected-backups/parking-release-001.db` copies a completed snapshot; replace the host path and ensure restrictive permissions. Backups contain personal data, password hashes and session records. No encryption key, off-host destination or backup service is configured by this repository.

## 6. Restore without resurrecting revoked credentials

**Stop the application first. Preserve the original complete volume and image versions. Restore to a new volume, not over an existing database.** The CLI refuses to overwrite any destination. Never remove the old database's WAL/SHM files or run `down -v` as a recovery step.

Use a protected Compose override selecting a **new** `parking_data` volume, for example:

```yaml
volumes:
  parking_data:
    name: smart-parking-recovery-001
```

Keep this override outside the source tree. Apply the same `-f compose.yaml -f /absolute/protected/recovery-volume.yaml` options to **every subsequent command** until you deliberately migrate/switch volumes again. Otherwise you may accidentally restart against the old volume. Follow the deployment guide's UID 10001 volume-permission requirements.

Mount the completed backup read-only and restore into the new volume:

```sh
docker compose --env-file deploy/.env stop
docker compose --env-file deploy/.env -f compose.yaml -f /absolute/protected/recovery-volume.yaml run --rm --no-deps --volume /absolute/protected-backups/parking-release-001.db:/run/snapshot.db:ro api python -m server.ops restore /run/snapshot.db
docker compose --env-file deploy/.env -f compose.yaml -f /absolute/protected/recovery-volume.yaml run --rm --no-deps api python -m server.ops check --production
```

Replace host paths and snapshot names. The source backup is unchanged. Restored reservations/inventory/idempotency history are retained **as of the backup time**. Reconcile any bookings or security decisions made after that time before permitting new reservations; a backup cannot recover data it never contained.

**Every restored account is locked for recovery, all approvals are removed, and all restored sessions are revoked.** This prevents an old backup from reactivating a later-revoked account or old password. A recovery marker also blocks login if someone incorrectly adds an approval row. For each eligible account, manually re-verify identity, reset to a **different** password, then explicitly reapprove it. Reset alone never restores approval. Do not reapprove accounts whose eligibility was revoked after the backup.

Use `reset-password` followed by `approve-user` with the same recovery-volume override. Verify counts, log in with a recovered test account, and exercise the booking lifecycle before reopening access. Old sessions and backed-up passwords must not work. Do not clear recovery metadata or approve users with SQL.

Test this procedure on an isolated deployment periodically. Record restore duration, lost-data window, recovery approvals and acceptance evidence. The included automated restore tests are not a substitute for an off-host restore drill on your infrastructure.
