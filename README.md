# WiFiScope X 3.0.0

**Network Intelligence Center · Kali Linux · MIT**

Developed by [Dinesh Pathro](https://github.com/mrdineshpathro)

WiFiScope X is a browser-first, local-first platform for administrators monitoring networks they own or are explicitly authorized to administer. The supported operator interface is the authenticated React/TypeScript dashboard at **`http://127.0.0.1:8080`**; terminal commands are limited to installation, backend lifecycle/status, diagnostics, backups/restores and logs.

## Safe scope by default

- Passive Linux inventory from the local neighbor table and readable DHCP leases; no ping sweep or active scan.
- Real RX/TX deltas from the monitored host's kernel interface counters. They describe **this host only** and are never divided into guessed device usage.
- Aggregate-only DNS analytics from an administrator-selected Pi-hole CSV export. Client fields are discarded; no DNS source is read automatically.
- User authentication and admin/viewer roles, local aliases, configurable alert rules, history, JSON/CSV/HTML reports, REST endpoints, WebSocket and SSE updates.
- No packet capture, HTTPS interception, certificate injection, ARP spoofing, Wi-Fi deauthentication, encrypted-DNS bypass, credential interception, shell-execution API, or router-authentication bypass.

A DNS query is not proof that a person visited a site. VPNs, encrypted DNS and caching limit DNS visibility. Router-wide/per-device bandwidth, vendor router APIs, individual DNS attribution and real topology remain **unavailable unless an authorized data source is implemented and configured**. The application labels those limits rather than estimating them.

## Install and use

Requirements: Kali/Linux, Python 3.10+, and `iproute2` recommended for richer route/neighbor details. The React client is built into the repository; Node.js is only needed for frontend development.

```bash
./install.sh       # creates a user-owned virtual environment; no root service
./start.sh         # starts the local backend in the background
./status.sh
```

Open **<http://127.0.0.1:8080>**. On first run, create an administrator from this loopback page using a unique passphrase of at least 14 characters. Setup is intentionally local-only. Passwords are stored as salted scrypt hashes; browser sessions use opaque, revocable tokens in HttpOnly, SameSite=Strict cookies. The installable PWA caches only the static application shell/assets; its service worker bypasses `/api` entirely, so live telemetry is online-only and authenticated responses are not cached.

```bash
./logs.sh          # follow the service log; use --lines 200 to inspect a fixed tail
./restart.sh
./stop.sh
./doctor.sh
./backup.sh        # defaults to ~/.local/state/wifiscope-x/backups/
./restore.sh /path/to/backup.sqlite3  # stops service; validates and preserves pre-restore data
./update.sh        # fast-forward current Git upstream if configured, reinstall and restart if needed
./uninstall.sh     # remove application; keep database/logs/backups
./uninstall.sh --purge  # asks before deleting saved state; requires a terminal
```

The installer and service run as the regular user. `install.sh` asks before installing missing system packages with `apt`; it does not install a root daemon. The default database remains `${XDG_STATE_HOME:-~/.local/state}/wifiscope-x/wifiscope-v2.sqlite3` to preserve existing V2 data and configuration, with owner-only permissions where supported. Alembic migrations run at backend startup; the V3 settings use the existing schema's key/value table.

The non-interactive service CLI is also available as `wifiscope serve`, `wifiscope status`, `wifiscope doctor`, `wifiscope logs`, `wifiscope backup PATH` and `wifiscope restore PATH`. Normal operation and configuration are in the authenticated browser UI, not an interactive terminal menu.

## Browser modules

- **Overview:** live local route/interface state, passive neighbor inventory and sampled host counters. Choose, reorder and save summary cards per account; values remain sourced from actual host measurements.
- **Device inventory:** search, local display aliases, observation provenance and detail drawer. Unknown/estimated fields stay marked; no router topology is fabricated.
- **Traffic analytics:** RX/TX samples by range/interface, plus an administrator-only “Sample now” action. The first counter reading establishes a baseline.
- **DNS analytics:** aggregate domain query counts. Administrators may upload a compatible local Pi-hole CSV (maximum 5 MiB); only timestamp/domain/type/status aggregates are stored. Import formats vary by Pi-hole version; verify the export first.
- **Alerts:** administrator-enabled new-neighbor or local host RX/TX rate rules, cooldown, acknowledgement and rule controls. Rules only act on future real observations.
- **Reports:** administrator-generated JSON, CSV or HTML downloads and metadata history. Files are not retained by the backend. PDF/XLSX exports are not included in V3.0.0.
- **Local assistant:** optional Ollama integration, disabled by default. If enabled, its endpoint must be loopback-only; the prompt contains aggregate counts and host totals, not device identifiers or DNS names. AI responses can be wrong.
- **Settings:** sampling/retention controls, administrator-managed IANA display timezone, account roles, password changes, runtime diagnostics and optional-service status. Event timestamps remain stored in UTC.

The admin account can create `admin` or read-only `viewer` users. Viewer access is authenticated and read-only. Disabling a user or changing their role revokes their existing sessions.

## API and realtime updates

The stable V3 API is under **`/api/v3`**; the prior `/api` routes remain mounted for V2 client compatibility. Data and administrative endpoints require an authenticated session. `/api/v3/auth/status`, `/api/v3/auth/login`, `/api/v3/auth/setup` and `/api/v3/health` are bootstrap/health exceptions. The authenticated OpenAPI document is **`/api/v3/openapi.json`**. Realtime updates are available at authenticated **`/api/v3/ws`** and **`/api/v3/events`**; corresponding `/api` aliases remain supported.

Common endpoints include `GET /api/v3/overview`, `GET /api/v3/network`, `GET /api/v3/devices`, `POST /api/v3/devices/refresh`, `GET /api/v3/traffic`, `POST /api/v3/traffic/sample`, `GET /api/v3/dns`, `POST /api/v3/dns/import-pihole`, `GET /api/v3/alerts`, `POST /api/v3/alerts/rules`, `GET /api/v3/dashboard/preferences`, `PUT /api/v3/dashboard/preferences`, `GET /api/v3/settings`, `PATCH /api/v3/settings/monitoring`, `PATCH /api/v3/settings/timezone`, `GET /api/v3/diagnostics`, and `POST /api/v3/reports`. See [API details](docs/api.md).

## Remote use and optional services

Remote binding is off by default. Prefer loopback, a trusted VPN, or an HTTPS reverse proxy on the same host. Finish first-run setup locally. For a deliberate direct remote bind, set `WIFISCOPE_REMOTE_ACCESS_ENABLED=true`, configure `WIFISCOPE_ALLOWED_HOSTS` in `.env`, then run `./start.sh --allow-remote`. Direct HTTP over an untrusted network is not safe; use encrypted transport. Browser API access is always authenticated.

Environment examples are in [`.env.example`](.env.example).

- **PostgreSQL:** `python -m pip install '.[postgres]'`, then set a protected `WIFISCOPE_DATABASE_URL=postgresql+psycopg://...`. The built-in backup/restore scripts currently support file-backed SQLite; use PostgreSQL's `pg_dump`/`pg_restore` for PostgreSQL.
- **Redis:** `python -m pip install '.[redis]'` and set `WIFISCOPE_REDIS_URL`. Redis carries snapshot-invalidation notifications only; it receives no device or DNS records.
- **Ollama:** install/run Ollama locally, select a model with `WIFISCOPE_OLLAMA_MODEL`, and set `WIFISCOPE_OLLAMA_ENABLED=true`. The backend rejects non-loopback model endpoints and does not honor HTTP proxy variables for this call.
- **Docker on Linux/Kali:** `docker compose up --build` uses the host network namespace so the loopback-only setup form and passive host view work, runs as an unprivileged user, drops capabilities and stores state in a named volume. It binds to host loopback port 8080; remote access is disabled.

## Development and verification

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --editable '.[test]'
.venv/bin/python -m unittest discover -s tests -v
cd frontend && npm ci && npm run build
cd .. && make test-native
```

`npm run build` writes the packaged static browser client to `src/wifiscope_x/v2/web/`. For UI development, run `wifiscope serve` in one terminal and `npm run dev` from `frontend/` in another; Vite proxies `/api/v3` (including WebSocket upgrades) to the loopback backend while legacy `/api` routes remain available. The C/C++/Assembly and other language tools are optional stand-alone helpers; see [language roles](docs/language-roles.md) and [`optional/README.md`](optional/README.md). Tests use isolated SQLite databases and do not require a live router or Wi-Fi adapter.

## Limitations that matter

- No live OpenWrt, MikroTik, TP-Link, ASUS, Netgear, Ubiquiti, pfSense or OPNsense adapter ships enabled. The read-only adapter contract is a framework only.
- No router-wide/per-device byte counters, session-duration analytics, active health probes, OUI lookup, OS fingerprinting or device graph/topology are asserted.
- DNS capture is not enabled; only explicitly imported aggregate exports are stored. Individual DNS attribution is disabled.
- PostgreSQL support is optional and code-path availability is not a claim of deployment validation. Redis is an optional invalidation bus. Both require administrator configuration.
- Browser-generated reports currently support JSON, CSV and HTML; no PDF/XLSX output in V3.0.0.
- The optional language helpers are not all loaded by the Python backend and may require toolchains not installed on Kali by default.

See [privacy](docs/privacy.md), [security](SECURITY.md), [architecture/status matrix](docs/architecture.md), [language roles](docs/language-roles.md), [contributing](CONTRIBUTING.md) and [third-party notices](docs/third-party.md).
