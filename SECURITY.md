# Security policy

WiFiScope X is for authorized network administration, not covert surveillance or offensive activity. Monitor only networks you own or are explicitly authorized to administer.

## V2 security controls

- Backend binds to loopback port 8080 by default. Remote binding requires both `WIFISCOPE_REMOTE_ACCESS_ENABLED=true` and an explicit `--allow-remote` lifecycle flag. Browser API routes remain authenticated in either mode.
- First-run administrator creation is local-loopback-only. Passwords use a salted scrypt hash; login attempts are rate-limited in-process; sessions are opaque, revocable and stored by hash. Browser sessions use HttpOnly, SameSite=Strict cookies; secure cookies are set when the app receives HTTPS through a trusted local proxy.
- Users have admin/viewer roles. Viewer APIs are read-only; admin endpoints enforce roles and account changes revoke sessions. Cross-origin writes are rejected unless the origin is the application itself or an explicitly configured development origin.
- HTTP security headers, request validation, upload limits, parameterized SQL, restrictive SQLite permissions and Alembic migrations are applied. Uvicorn access logs are disabled by the lifecycle CLI to avoid recording API paths/remote addresses.
- The V2 server does not expose arbitrary shell execution. Collector calls use fixed arguments and local read-only OS data. No vendor router adapter or router credential vault is provided.
- Ollama is disabled by default and the endpoint is constrained to HTTP loopback; proxy environment variables and redirects are not honored. Redis notifications contain invalidation signals only.

## Remote deployment

Prefer loopback, a trusted VPN, or an HTTPS reverse proxy on the same host. Complete first-run setup locally, configure an explicit host allowlist, and keep the database and reverse proxy administrator-controlled. Do not expose direct plaintext HTTP over an untrusted network. A browser account is required for every network/API data route. Remote deployments and optional PostgreSQL/Redis services must be threat-modeled by the administrator.

## Explicitly prohibited behavior

No HTTPS interception, certificate injection, ARP spoofing, deauthentication, encrypted-DNS bypass, covert persistence, credential interception, capture of passwords/cookies/private messages/page contents/tokens, unsupported-router claims or fabricated per-device traffic/topology.

## Reporting a vulnerability

Please do not publish details of an unpatched vulnerability. Report it through a private GitHub security advisory at <https://github.com/mrdineshpathro/WiFiScope-X/security/advisories/new>. Include the affected version, impact and reproduction steps, and remove device identifiers, IP addresses, tokens, private DNS names and personal information from logs. Never send credentials or user data.

The project is maintained on a best-effort basis. Please allow time to investigate and coordinate a fix before public disclosure; do not rely on WiFiScope X as a security boundary.
