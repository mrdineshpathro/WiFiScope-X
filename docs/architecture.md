# Architecture and implementation status

## Core data flow

```text
Linux kernel /proc + iproute2 + sysfs
                │ (read-only queries)
                ├── interface addresses/routes/DNS ──> Python network collector
                ├── neighbor cache + DHCP leases ────> Python inventory collector
                └── /proc/net/dev byte counters ──────> Python sampler
                                                        │
                                      SQLite migrations, source-tagged records
                                                        │
                     CLI / standard-library HTTP API / SSE dashboard / reports
```

The Python package is the only required runtime. No service is installed automatically. The dashboard runs as a foreground, read-only process. A local database is under the user's state directory and is not shared with a simulated source.

## Provenance and units

- Device data comes from the local kernel neighbor table or a readable local dnsmasq lease file. A DHCP lease by itself is not proof that a device is online.
- Bandwidth rows are tagged `scope=host_interface` and `source=local_host_interface`. RX/TX are the kernel byte counters for each local interface. RX/TX are not equivalent to router WAN totals and cannot be attributed to individual devices.
- A counter reset records the new non-negative counter as the next delta. The first observation creates a baseline with zero usage.
- Stored rates are bytes/second. Decimal KB/MB/GB and binary MiB/GiB use separate keys.
- DNS import stores per-hour domain aggregates only; input client columns are discarded. A DNS query is not proof of a human page visit.
- Synthetic router fixtures use `source=simulated` and are not inserted into live telemetry tables.

## Security boundaries

The collectors only run fixed-argument `ip`, `iw` and `nmcli` commands if present (no shell expansion). There is no packet capture or active address sweep. The public-IP request is opt-in. Remote dashboard APIs require a long bearer token; the local default is loopback. SQL uses parameterized values.

## Optional language modules

The language assignments from the design prompt are kept as optional tools and are not dependencies of the core. Each helper has its own readme/build instructions; only helpers whose toolchain is present can be claimed as tested. They are not dynamically loaded into the Python process.

| Language | Optional responsibility | Status |
|---|---|---|
| Python | CLI, inventory, database, dashboard API and reports | Core, tested |
| Bash | user-scoped install/update/uninstall | Core packaging scripts, shell syntax checked |
| PowerShell | passive Windows endpoint diagnostics | standalone optional script |
| C | low-overhead `/proc/net/dev` JSON reader | standalone optional helper, GCC-tested |
| C++ | streaming counter-delta/rate aggregator | standalone optional helper, G++-tested |
| JavaScript | dashboard rendering, SSE and Chart.js charts | shipped; syntax checked |
| Go | bounded read-only HTTP router/API collector | standalone optional helper; not a vendor adapter |
| Rust | JSON counter input validation | standalone optional helper |
| Assembly | optional x86-64 counter delta primitive with C fallback | standalone optional helper, assembled/tested where supported |
| SQL | SQLite schema migration | core, tested |
| Perl | dnsmasq lease parser to JSON | standalone optional helper |
| Ruby | report rendering from JSON | standalone optional helper |
| PHP | escaped local dashboard/API reporting view | standalone optional helper |

These helpers are examples/optional utilities, not claims that every requested router vendor or native fast path is integrated. See `optional/README.md`.

## Planned phases (not available until implemented and tested)

1. Core CLI and passive inventory — implemented.
2. Authenticated documented router integrations — adapter interface and simulator only; no live vendor adapters yet.
3. Historical data and aggregate statistics — SQLite samples and usage buckets implemented; advanced per-device sessions/retention UI remain.
4. Authorized DNS analytics — aggregate Pi-hole CSV import; live API adapters and category feeds remain.
5. Dashboard — local read-only dashboard and SSE implemented; device detail analytics and full chart/report suite remain.
6. Optional native/language tools — examples included; Python runtime does not require them.
7. Offline AI — not implemented.
8. Hardening — core review/tests and remote API token protection present; account RBAC/credential vault/rate limiting remain.
9. Documentation and packaging — initial repository docs/scripts/workflow included.

## Database overview

`src/wifiscope_x/migrations/001_initial.sql` creates the base schema for devices, addresses, aliases, interfaces, router metadata, sessions, local interface samples, hourly/daily/weekly/monthly aggregates, DNS events, domain aggregates, alerts, accounts, consent preferences, application settings, audit entries and report history. Unused tables are scaffolding, not proof that corresponding services are implemented. The default runtime does not create accounts or store router credentials.
