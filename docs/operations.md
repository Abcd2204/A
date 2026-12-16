# Operations and recovery

Use a reviewed revision, a non-admin OS identity, encrypted disks, restrictive file permissions and synchronized time. Keep broker secrets out of the dashboard, build variables, logs and command arguments. Use a dedicated paper process separate from data collection. Never run untrusted code in the credentialed environment.

Bind to loopback. Local users able to connect can see the selected research results. Configure authenticated TLS access before any remote use. Leave QF_HOST unset for local use. It can add one trusted hostname. The service checks hosts, request origin metadata and input sizes and uses constant-time checks on the operator stop token. Do not log bodies or headers in proxies. Server logs contain only event, timestamp, status and elapsed time.

## Storage and backup

Preserve research attempts, trial results, partitions and seals in one registry. Keep order IDs, stops, broker snapshots and audit events together. Use a trusted local persistent disk for SQLite. Place large datasets and trained artifacts on approved mounted storage via ingestion output paths and models.evaluate's artifact_dir. Restrict backups according to vendor rights. Record Git revision, configuration and dependencies with each snapshot. Monitor remaining disk space and suspend new jobs on storage failure.

Stop writers for a coordinated backup. Copy validated Parquet and sidecar manifest pairs, configuration and versioned model folders separately using storage snapshots. Back up SQLite journals to an encrypted location. Repeat for QF_HOME if configured separately. The following commands use new directories and refuse overwrite.

```sh
python -m scripts.journal backup var var-backups/snapshot-001
python -m scripts.journal restore var-backups/snapshot-001 var-restores/drill-001
python -m execution status --db var-restores/drill-001/paper.sqlite
```

Each copy uses SQLite backup and integrity_check. Restore latches the paper stop. Discard interrupted copies. Inspect the complete restored research history and seals. Verify inputs with data.storage.load_daily and compare trusted hashes before reusing artifacts. Never load untrusted joblib files. Never overwrite an active journal. A backup may predate fills or stops. Reconcile independently against broker records before any recovery decision.

## Fault response

Monitor disk, clock, exchange calendar, data age, heartbeat, errors, pending orders, cash and positions. A missing watcher heartbeat or stale snapshot requires review. Stop submissions, follow [incident response](../RISK_POLICY.md), check the broker independently and preserve the audit trail. The watcher cannot intervene during an outage. Configure external alerts and rehearse recovery locally before forward testing.
