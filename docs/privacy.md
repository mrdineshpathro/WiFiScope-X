# Privacy and authorized monitoring

WiFiScope X is intended for networks owned by or explicitly authorized by the administrator. The software cannot verify authorization. Keep monitoring transparent, minimize retention, and protect exports and backups.

## Data stored by V3.0.0

- **Local network configuration:** interface name/type/state, configured addresses, MAC, route/gateway, resolver addresses, selected DHCP option names and best-effort Wi-Fi metadata from the host OS.
- **Passive device inventory:** local neighbor table and readable DHCP leases; address, MAC when present, hostname from a lease, interface, neighbor state, source and observation times. Aliases are optional local labels. Manufacturer/category/OS are unknown or estimated unless a trustworthy source is available.
- **Host-interface telemetry:** byte totals/deltas, rates, interface, capture time and explicit `host_interface`/`local_host_interface` provenance.
- **Aggregate DNS:** only after an administrator imports an authorized Pi-hole CSV. Stored values are domain, hourly bucket, record type counts, success/failure/blocked totals and source. Client/device columns and all fields after query status are discarded.
- **Accounts and security metadata:** username, display name, salted scrypt password hash, opaque session-token hash/expiry, role, administrative audit metadata and report metadata. Plain passwords and raw session tokens are not stored.
- **Alert rules/history:** administrator-defined rule parameters and event metadata based on passive observations or host counters.
- **Preferences:** each account's selected dashboard cards/order, plus the shared administrator-configured IANA display timezone. Neither preference adds telemetry collection.

The SQLite database is stored in the user state directory with owner-only permissions where the platform permits. The historical V2 database filename/schema namespace remains in place to preserve existing installations. PostgreSQL can be selected via an administrator-supplied SQLAlchemy URL; credentials should be supplied through a protected environment or secret manager, not committed to `.env.example`.

## Not collected or inferred

No packet payloads, passwords, cookies, private messages, page contents, access tokens, TLS data, certificate injection, HTTPS interception, credential interception, ARP spoofing, deauthentication or encrypted-DNS bypass. There is no active network scan or probe. No live router API credentials are included or collected by the V3.0.0 core.

Host interface byte counters are not assigned to individual devices and may not equal whole-LAN or WAN totals. A device's DHCP lease does not prove it is online; neighbor state is a local cache observation. A DNS query does not prove that a person visited a website. VPNs, DoH/DoT, resolver choice, caching and background application traffic all affect DNS visibility. Per-device DNS, per-device bandwidth and topology remain unavailable unless reliable, authorized sources are implemented.

## Sources, retention and sharing

No network telemetry is sent to a cloud service by default. The installable PWA service worker caches only the static application shell/assets and explicitly bypasses `/api`; authenticated telemetry responses are never placed in its cache. The optional Ollama endpoint is restricted to loopback; only aggregate counts and host-interface totals are sent to the configured local model. Optional Redis carries only invalidation signals. A PostgreSQL instance is an administrator-selected external service. Public IP lookup is not part of the V3 dashboard.

The default retention is 90 days for time-series samples, aggregate DNS buckets, acknowledged alerts, audit events and report metadata. The administrator may change it in Settings; pruning runs periodically. Device inventory is retained until an administrator reviews/deletes the database. SQLite secure-delete is enabled, but physical erasure depends on the filesystem, storage hardware and backup copies.

Use `./backup.sh` to create a consistent SQLite snapshot. Restore with `./restore.sh PATH` while the service is stopped; a verified pre-restore backup is retained. Reports and backups can contain addresses, device identifiers and DNS names. Share only with authorized recipients and remove files when no longer needed. Built-in backup/restore applies to file-backed SQLite only.

Per-device DNS attribution is disabled. Do not attempt attribution without explicit consent, an authorized source and reliable identity mapping. Keep aggregate reporting as the default.
