# WiFiScope X

**Privacy-conscious, authorized network visibility for Kali Linux and other Linux hosts.**

WiFiScope X is a local-first Python CLI, SQLite inventory and read-only web dashboard. Its working core observes interface configuration, the host's kernel neighbor table and readable DHCP lease files, then records **the local host's own interface byte counters**. It does not assume that a host is a router and never divides host counters into guessed device usage.

> **Authorization boundary:** Use only on systems and networks you own or are explicitly authorized to administer. The current release is passive by default. It does not perform a ping sweep, packet capture, ARP spoofing, Wi-Fi deauthentication, HTTPS interception, encrypted-DNS bypass, credential collection or router-authentication bypass.

## Current implementation status

This repository is a working **phase-one foundation with selected phase-two/three utilities**, not a claim that every vendor adapter and enterprise feature in the master specification is complete.

### Implemented and testable

- Linux interface discovery using `ip`/sysfs; IPv4/IPv6 addresses and prefixes, MAC, link state, default routes, DNS resolver configuration and best-effort Wi-Fi SSID/signal/rate via `iw`.
- Passive IPv4/IPv6 neighbor-table inventory and dnsmasq lease reading. Device type, vendor and OS remain **unknown/estimated** unless a trustworthy source supplies them.
- Local interface RX/TX counters from `/proc/net/dev`, with baseline handling, reset-safe deltas, rates, samples and hourly/daily/weekly/monthly aggregate buckets.
- SQLite migrations, restrictive local file permissions, device aliases, aggregate DNS statistics schema, alerts/settings/audit/report tables, and explicit `local_host_interface` provenance.
- A test-only simulated router adapter whose values are marked synthetic and are not inserted into live telemetry.
- Aggregate DNS CSV import for a locally exported, compatible Pi-hole query log. Client columns are discarded. DNS attribution is not enabled.
- A loopback-first dashboard with Server-Sent Events, responsive device inventory, locally bundled Chart.js traffic chart and CSV/HTML report download. Remote API access requires a bearer token of at least 24 characters.
- TXT, CSV, JSON, XML and HTML reports. PDF/XLSX are optional (`pip install '.[reports]'`).
- Optional Textual/Rich terminal UI (`pip install '.[tui]'`); the CLI remains dependency-light without extras.
- CLI JSON output, diagnostics, migration initialization, report export, and a Kali-only interactive-terminal startup banner.

### Explicitly unavailable in this release

- Live OpenWrt/MikroTik/TP-Link/ASUS/Netgear/Ubiquiti/pfSense/OPNsense integrations, SNMPv3, IPFIX/NetFlow and router DNS API adapters. The plugin contract and simulated adapter are present; live adapter capability is **not** advertised as available.
- Per-device bandwidth, router-wide bandwidth, device session duration, MAC manufacturer/OUI resolution, OS fingerprinting, individual DNS attribution, automated anomaly detection, active health probes and alert generation.
- Account/role management, PostgreSQL, encrypted secret vault, PDF/XLSX without the optional extras, and an AI/Ollama engine.
- The optional language-specific tools under `optional/` are standalone reference helpers; they are not all invoked by the Python runtime. See [architecture notes](docs/architecture.md) for what was and was not exercised here.

If the router or DNS source does not expose authorized statistics, WiFiScope X reports them unavailable rather than manufacturing estimates.

## Quick start

Requirements: Python 3.10+ and Linux. `iproute2` is strongly recommended for addresses/routes/neighbors; `iw` and NetworkManager's `nmcli` add optional Wi-Fi/DHCP details. The core has no mandatory third-party Python dependencies.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --editable .
wifiscope --help
wifiscope status --json
wifiscope interfaces
wifiscope devices
wifiscope monitor --count 5 --interval 1
wifiscope history --today
wifiscope domains --aggregate
wifiscope report
```

The default database is `${XDG_STATE_HOME:-~/.local/state}/wifiscope-x/wifiscope.sqlite3`. Override it with `--database /path/to/file.sqlite3` (place the global option before the subcommand). Data is local; no external lookup is made unless requested.

### Kali installer

```bash
./install.sh
```

The installer creates a user-owned venv and `~/.local/bin/wifiscope`. It asks before using `apt` to install missing dependencies, does not install a root service, and does not run the application as root. `update.sh` reinstalls the current checkout; fetch source updates separately with Git. See `uninstall.sh`. The database is retained on uninstall unless `--purge` is explicitly approved in an interactive terminal.

### CLI examples

```bash
wifiscope --version
wifiscope status --json
wifiscope interfaces --json
wifiscope devices --no-refresh
wifiscope devices --set-alias mac:aa:bb:cc:dd:ee:ff "Lab laptop"
wifiscope monitor --interface wlan0 --count 10 --interval 1 --json
wifiscope bandwidth --limit 30
wifiscope history --weekly --json
wifiscope domains --aggregate --import-pihole-csv ./pihole-query-log.csv
wifiscope export --format csv --output ./network-report.csv
wifiscope report --format html --output ./network-report.html
wifiscope doctor
wifiscope tui
wifiscope db backup ./backup.sqlite3
wifiscope db purge --days 90
```

`monitor --count 0` runs until interrupted. Counter deltas use bytes; rate output is bytes/second. Decimal MB/GB and binary MiB/GiB labels are kept distinct in the library. Interface totals may count traffic differently on bridged, virtual or multi-interface hosts and should not be interpreted as whole-LAN totals.

The `--public-ip` option on `status`, `report` or `export` makes one explicit request to `api.ipify.org`; the service sees the host's public IP. Without the flag, no public-IP lookup occurs.

### Dashboard

```bash
wifiscope dashboard                 # http://127.0.0.1:8765
```

The dashboard samples local host counters while it is running. The default bind is loopback only. To bind beyond loopback, set a random token (at least 24 characters) in `WIFISCOPE_DASHBOARD_TOKEN` and explicitly supply an address such as `--host 0.0.0.0`. API routes are read-only and require `Authorization: Bearer <token>` on non-loopback binds. Setting the token also protects a loopback backend behind a reverse proxy or tunnel. The static shell contains no private network data; do not expose the service to an untrusted network. The token is not logged or stored by WiFiScope X.

`docker compose up --build` is an optional isolated deployment. It publishes only on `127.0.0.1`, runs as an unprivileged container user and requires `WIFISCOPE_DASHBOARD_TOKEN`. Container networking observes the container's network namespace unless an administrator deliberately changes the setup; it is not a substitute for router telemetry.

### Reports and optional extras

```bash
python -m pip install '.[reports]'  # openpyxl + reportlab: XLSX and PDF
python -m pip install '.[tui]'      # Rich + Textual interactive UI
wifiscope export --format xlsx --output report.xlsx
wifiscope export --format pdf --output report.pdf
```

The Pi-hole import accepts a locally exported CSV shaped like `timestamp,query,type,status,...`. Verify the Pi-hole version's export format before importing; malformed lines are skipped. Client/device columns are not stored. Importing a CSV is an administrator-initiated action.

## Privacy and security

- Aggregate DNS analytics are the only DNS view. Per-device DNS identity is rejected by the SQL schema unless consent is explicitly set; no current ingest path stores it.
- DNS logs may reveal sensitive interests. Use only with informed authorization, retain the minimum, and delete exported logs after use. A DNS query is not proof a person visited a site.
- Credentials are not accepted or stored by the current router plugin framework. Do not put tokens/passwords in the example configuration or commit secrets.
- Remote dashboard access is authenticated; prefer loopback, VPN or SSH port forwarding. The dashboard has no write/admin operations in this release.
- Local SQLite files are created with owner-only permissions where the OS permits. Protect backups and exports too.
- Public IP lookup is opt-in and external.

Read [SECURITY.md](SECURITY.md), [privacy documentation](docs/privacy.md), the [architecture/status matrix](docs/architecture.md) and [third-party notices](docs/third-party.md).

## Development and tests

```bash
make test
make lint
make test-native  # optional C/C++ helpers, requires gcc/g++/make
```

Core tests use the standard library's `unittest` runner and simulated fixtures; they do not require a live Wi-Fi adapter or router. No active network scan is performed. Optional dependencies/toolchains that are not present in a test environment are not reported as verified.

## Repository layout

```text
src/wifiscope_x/        Python CLI, inventory, SQLite, DNS aggregation and dashboard
src/wifiscope_x/web/    Local HTML/CSS/JavaScript dashboard
src/wifiscope_x/routers/ Adapter interface and isolated simulator
src/wifiscope_x/migrations/ Versioned SQLite schema
native/                 Optional C counters and C++ streaming helper
optional/               Optional Go, Rust, assembly, Perl, Ruby, PHP and PowerShell tools
docs/                   Architecture, API and privacy notes
tests/                  Unit and integration tests
install.sh              User-scoped Kali/Linux installer
```

## License

MIT. See [LICENSE](LICENSE).
