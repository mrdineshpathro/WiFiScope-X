# WiFiScope X V3 API

The supported UI runs at `http://127.0.0.1:8080`. The stable V3 API is rooted at `/api/v3`; the previous `/api` routes remain mounted as compatibility aliases. Unless marked public or loopback-only, endpoints require an authenticated browser session or a valid Bearer session token. The first administrator is created from the local loopback browser only. API schema is available to authenticated users at `GET /api/v3/openapi.json` (and `/api/openapi.json`).

Sessions are opaque random values; only SHA-256 token hashes are stored. The browser receives an HttpOnly, SameSite=Strict cookie. State-changing browser requests are origin-checked. Admin-only endpoints enforce the `admin` role; viewers receive read-only access.

## Bootstrap and accounts

| Method | V3 route | Access | Description |
|---|---|---|---|
| GET | `/api/v3/health` | Public | Minimal service status/version; no host telemetry |
| GET | `/api/v3/auth/status` | Public | Whether bootstrap is needed and whether the browser has a session |
| POST | `/api/v3/auth/setup` | Loopback only, once | Create the first administrator; password length 14–128 characters |
| POST | `/api/v3/auth/login` | Public, rate-limited | Start an authenticated session |
| POST | `/api/v3/auth/logout` | Session optional | Revoke current session and clear cookie |
| GET | `/api/v3/auth/me` | User | Current account and role |
| PATCH | `/api/v3/auth/password` | User | Change password and revoke other sessions |
| GET / POST | `/api/v3/auth/users` | Admin | List accounts / create admin or viewer |
| PATCH | `/api/v3/auth/users/{user_id}` | Admin | Change role or deactivate/reactivate; last active admin is protected |

API clients may send `Authorization: Bearer <session-token>` instead of the cookie. The raw token is returned only in the browser cookie and is never logged. V2 clients may use the same routes under `/api`.

## Network, inventory and telemetry

| Method | V3 route | Access | Description |
|---|---|---|---|
| GET | `/api/v3/overview` | User | Snapshot: local network state, passive inventory, recent host counters, alert counts, aggregate DNS and capability limits; includes display-timezone metadata |
| GET | `/api/v3/network` | User | Current host interface, route, resolver and DHCP metadata |
| GET | `/api/v3/devices?q=&limit=&online=` | User | Stored passive neighbor/DHCP inventory, with optional search and online-state filter |
| GET | `/api/v3/devices/{device_id}` | User | One device record plus explicit unavailable-topology reason |
| POST | `/api/v3/devices/refresh` | Admin | Refresh local neighbor table and readable DHCP leases; no scan |
| PATCH | `/api/v3/devices/{device_id}` | Admin | Set or clear a local display alias (`{"alias":"Lab laptop"}` or `{"alias":null}`) |
| GET | `/api/v3/traffic?range=1h&interface=eth0` | User | Measured host-interface samples for `1h`, `24h`, `7d` or `30d` |
| POST | `/api/v3/traffic/sample` | Admin | Record an immediate sample of local host counters |
| GET | `/api/v3/dns?limit=100` | User | Aggregate-only domain counts; no automatic resolver source |
| POST | `/api/v3/dns/import-pihole` | Admin | Multipart `file` upload, Pi-hole CSV, maximum 5 MiB; client columns discarded |

A bandwidth sample is tagged `scope=host_interface` and `source=local_host_interface`. It is not per-device or necessarily the whole LAN. DHCP leases and neighbor-state observations are not active reachability probes.

## Dashboard preferences, alerts, settings and capabilities

| Method | V3 route | Access | Description |
|---|---|---|---|
| GET | `/api/v3/dashboard/preferences` | User | Read this account's selected and ordered summary cards |
| PUT | `/api/v3/dashboard/preferences` | User | Persist a unique, non-empty list of `interfaces`, `neighbors`, `gateway`, `alerts` |
| GET | `/api/v3/alerts` | User | Recent real alerts and configured rules |
| POST | `/api/v3/alerts/rules` | Admin | Create a `new_device`, `rx_rate_bps` or `tx_rate_bps` rule; rate units are bytes/second |
| PATCH | `/api/v3/alerts/rules/{rule_id}` | Admin | Enable/pause a rule |
| DELETE | `/api/v3/alerts/rules/{rule_id}` | Admin | Delete a rule; existing alerts remain as history |
| PATCH | `/api/v3/alerts/{alert_id}` | Admin | Acknowledge or reopen an alert |
| GET | `/api/v3/settings` | User | Branding, privacy posture, runtime settings, timezone and optional service state |
| PATCH | `/api/v3/settings/monitoring` | Admin | Update sample interval (1–60s), inventory interval (15–3600s), retention (1–3650 days) |
| PATCH | `/api/v3/settings/timezone` | Admin | Set the shared display timezone using an IANA name; timestamps remain stored in UTC |
| GET | `/api/v3/routers/capabilities` | User | Reports configured adapters; empty by default |
| GET | `/api/v3/diagnostics` | Admin | Runtime, database and frontend checks; records an audit event |
| GET | `/api/v3/audit` | Admin | Recent administrative audit metadata |

Alert rules do not backfill old devices. New-neighbor alerts are generated only for passive observations after rule creation. Rate rules apply to host counters only and have a five-minute cooldown. Dashboard preferences are per-account, while the display timezone is a shared administrator setting.

## Reports and optional assistant

| Method | V3 route | Access | Description |
|---|---|---|---|
| POST | `/api/v3/reports` | Admin | Generate/download JSON, CSV or HTML; report metadata is retained, files are not |
| GET | `/api/v3/reports/history` | User | Local report metadata history |
| GET | `/api/v3/assistant/status` | User | Whether optional loopback Ollama is enabled |
| POST | `/api/v3/assistant/summary` | Admin | Ask local Ollama about aggregate counts/host totals; disabled by default |

Ollama requests intentionally omit device IDs, IP/MAC addresses, hostnames and DNS names. AI output is advisory and can be wrong. PDF/XLSX output is not implemented in V3.0.0.

## Realtime

- `GET /api/v3/events` streams authenticated SSE `snapshot` events.
- `WS /api/v3/ws` sends authenticated JSON messages: `{"type":"snapshot","data":...}` and periodic `heartbeat` messages.
- Equivalent `/api/events` and `/api/ws` routes are retained for V2 clients.
- Optional Redis publishes only a snapshot-invalidation signal so multiple workers can prompt local consumers to refresh; telemetry is fetched from the authenticated API and is not put on the Redis channel.

All APIs are local-only by default. Remote binding requires explicit remote-access configuration and CLI confirmation; use an HTTPS reverse proxy/VPN and restrict `WIFISCOPE_ALLOWED_HOSTS`.
