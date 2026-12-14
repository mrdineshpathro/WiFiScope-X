# Local dashboard API

The standard-library HTTP server is started by `wifiscope dashboard`. By default it binds to `127.0.0.1:8765`. API responses are local-host telemetry; routes are read-only.

| Method | Route | Description |
|---|---|---|
| GET | `/` | Static dashboard shell |
| GET | `/api/snapshot` | Network config, device inventory, recent host-interface samples, alerts, aggregate domains, capability flags |
| GET | `/api/events` | Server-Sent Events with `snapshot` messages at the configured interval |
| GET | `/api/export?format=csv` | Report export; `csv`, `json`, `xml`, `html`, `txt`, optional `pdf`/`xlsx` |

For a non-loopback bind, configure `WIFISCOPE_DASHBOARD_TOKEN` with at least 24 characters. Send it on API requests as `Authorization: Bearer <token>`. Setting a token on a loopback bind also enforces authentication, which is useful behind a reverse proxy or tunnel. Static HTML/CSS/JS are public but contain no monitoring data. Avoid placing the token in query parameters, URLs, access logs, screenshots or shell history.

Example:

```bash
export WIFISCOPE_DASHBOARD_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
wifiscope dashboard --host 0.0.0.0 --port 8765
curl -H "Authorization: Bearer $WIFISCOPE_DASHBOARD_TOKEN" http://127.0.0.1:8765/api/snapshot
```

The current API does not provide user accounts, write operations, CSRF-protected administration or a configurable reverse-proxy trust boundary. Keep it local or behind a trusted tunnel. Do not treat it as a hardened multi-user service.
