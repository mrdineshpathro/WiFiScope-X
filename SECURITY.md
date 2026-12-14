# Security policy

WiFiScope X is intended only for computers and networks the operator owns or has explicit authorization to administer. It is a passive inventory and local interface-counter tool; it is not an intrusion tool.

## Supported security posture

- The core does not initiate network scans, packet capture, ARP spoofing, Wi-Fi deauthentication, certificate injection, HTTPS interception or encrypted-DNS bypass.
- Router authentication is never bypassed. Live router adapters are not yet shipped; the adapter contract is read-only and requires documented APIs and explicit credentials.
- The dashboard defaults to `127.0.0.1`. Non-loopback binds require `WIFISCOPE_DASHBOARD_TOKEN` with at least 24 characters. Remote `/api/*` routes use a constant-time bearer-token comparison. Static dashboard assets intentionally contain no inventory data.
- SQLite uses bound parameters, foreign keys, a busy timeout and owner-only file/directory permissions when supported by the OS. The core does not store router credentials.
- External public-IP lookup is explicitly opt-in. No telemetry or analytics are sent by default.

## Reporting a vulnerability

Please do not file a public issue for an unpatched security vulnerability. Contact the maintainer through a private GitHub security advisory for the repository at <https://github.com/mrdineshpathro/WiFiScope-X/security/advisories/new>. Include the affected version, impact, reproduction steps and any relevant logs after removing device identifiers, IP addresses, tokens and private DNS names. Do not include credentials or real user data.

We aim to acknowledge reports within seven days and coordinate a fix and disclosure timeline with the reporter. This project is currently maintained on a best-effort basis; avoid deploying it as a security boundary.

## Operational guidance

- Keep the dashboard on loopback or behind a trusted VPN/SSH tunnel. Do not reuse a token; keep it out of shell history, screenshots and issue reports.
- Restrict file access to the local database, report exports and backups. Data may be sensitive even when DNS analytics are aggregate-only.
- Use only known, version-appropriate DNS exports. Treat imported logs as untrusted input.
- Never enable individual-device monitoring without informed consent and a reliable source.
- The tool does not verify the operator's network authorization. That remains the administrator's responsibility.
