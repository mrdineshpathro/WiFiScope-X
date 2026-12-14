# V3 architecture and implementation status

## Data flow

```text
Linux kernel /proc + iproute2 + sysfs (read-only)
      ├── interfaces, routes, resolver metadata ─┐
      ├── neighbor cache + readable DHCP leases ─┼─> FastAPI sampler / collectors
      └── host interface byte counters ──────────┘         │
                                                            ├─ SQLAlchemy + Alembic
                                                            │    └─ SQLite by default
                                                            │       optional PostgreSQL
                                                            ├─ authenticated REST / OpenAPI
                                                            ├─ WebSocket + SSE invalidations
                                                            └─ report / alert / aggregate DNS APIs
                                                                     │
                                             React + TypeScript + Vite browser application
                                                     http://127.0.0.1:8080
```

The UI is the operational control plane. The console entry point exposes only backend lifecycle/status, logs, diagnostics and backup/restore operations; normal administration stays in the browser. The service defaults to loopback. It does not require root and executes no user-supplied command strings.

## Retained V2 baseline

- Browser app with authenticated first-run setup, login/logout, admin/viewer roles, password updates, account controls, responsive navigation and data-backed controls.
- FastAPI REST API, authenticated OpenAPI document, WebSocket snapshots and SSE events.
- Versioned SQLAlchemy/Alembic persistence; SQLite default; PostgreSQL driver as an optional extra.
- Loopback-only setup, salted scrypt hashes, hashed sessions, login rate limiting, origin checks, response security headers, audit records and bounded upload.
- Passive Linux interfaces/network state, local neighbor/DHCP inventory, aliases and measured host RX/TX rates with counter reset handling.
- Aggregate-only DNS import from a compatible local Pi-hole CSV; importer ignores client and subsequent columns.
- Administrator-configurable future new-neighbor and host RX/TX threshold alert rules, with cooldown and acknowledgement.
- Actual snapshot reports in JSON/CSV/HTML; report metadata history; runtime diagnostics and time-series retention settings.
- Optional Redis invalidation channel and optional local Ollama summary assistant. Redis messages are only event triggers; Ollama receives aggregate counts/host totals and is constrained to loopback.
- Kali/Linux lifecycle scripts, safe local SQLite backup/restore, Docker host-network deployment and the requested optional language-role modules.

## V3.0.0 additions

- Published the same authenticated routers under `/api/v3` while retaining `/api` aliases and the existing V2-namespaced tables/database path. This avoids a destructive data/configuration reset for existing installations.
- Added per-account dashboard card visibility/order in the existing key/value settings table, with strict validation and audit history.
- Added a validated shared IANA display timezone setting. API event timestamps remain UTC; snapshots include the display-timezone label and the browser applies it only when formatting dates.
- Added an installable PWA manifest/icon and static-shell service worker that bypasses API data; route-level code splitting reduces initial download size.
- Updated package, CLI, frontend and service branding to 3.0.0 / Advanced Network Intelligence OS.

These additions do not make unavailable router integrations, device-level counters, topology, automatic DNS ingest or PDF/XLSX reporting available. They are ordinary persisted preferences, not new monitoring sources.

## Explicitly unavailable

- No production OpenWrt/MikroTik/TP-Link/ASUS/Netgear/Ubiquiti/pfSense/OPNsense adapter, SNMPv3 client or NetFlow/IPFIX ingest is shipped. `RouterRegistry` is an empty-by-default read-only contract, not an adapter implementation.
- No router-wide/per-device throughput, device session duration, active probes, OUI service, OS fingerprinting, topology graph or links inferred from gateway/subnet alone.
- No automatic DNS collector; only administrator-selected aggregate CSV import. Individual DNS identity remains disabled.
- PDF/XLSX report generation, PostgreSQL-specific backup/restore automation and distributed Redis session/rate-limit storage are not implemented.
- PostgreSQL and optional Redis adapters are available as configuration/code paths but were not validated against live external services in this environment.

The UI disables or explains absent sources instead of displaying demo numbers. No synthetic dataset is preloaded into the live database. Test fixtures use temporary databases.

## Provenance and retention

Bandwidth records carry `scope=host_interface`, `source=local_host_interface`, total counters, deltas, rates and capture time. Device inventory is only the local neighbor cache and readable DHCP leases. DNS rows aggregate by domain/hour/source and store no client identifier. Time-series, aggregate DNS, acknowledged alerts, audit history and report metadata are pruned according to the configured retention interval; device inventory is intentionally not auto-deleted.

See [API routes](api.md), [privacy model](privacy.md), [security policy](../SECURITY.md) and [language-role matrix](language-roles.md).
