# Changelog

## 3.0.0 — 2026-12-14

- Updated product, package, CLI, service and browser branding for WiFiScope X Advanced Network Intelligence OS 3.0.0.
- Added an installable PWA manifest/icon and static-shell service worker that bypasses API data; split route bundles for a smaller initial download and upgraded React Router to its patched 7.x line.
- Published authenticated API, health, OpenAPI, SSE and WebSocket paths under `/api/v3`; retained `/api` aliases for V2 clients.
- Added validated per-account dashboard card visibility/order preferences with persistence in the existing local settings table.
- Added an administrator-managed IANA display timezone. Browser date formatting follows that setting while stored timestamps remain UTC.
- Kept the existing V2 database filename and schema namespace to preserve local accounts, historical data and configuration.
- Updated dashboard controls and V3 API/security/privacy documentation. Router integrations, per-device telemetry, automatic DNS ingestion and PDF/XLSX reports remain unavailable; Docker runtime deployment and live vendor integrations are not validated.

## 2.0.0 — 2026-12-14

Browser-first V2 release target.

- Added a React/TypeScript/Vite dashboard and FastAPI service at the loopback-first URL `http://127.0.0.1:8080`.
- Added SQLAlchemy/Alembic persistence with SQLite by default and opt-in PostgreSQL; optional Redis carries only snapshot invalidation signals.
- Added first-run local administrator setup, scrypt password hashes, authenticated sessions, admin/viewer roles, account management, CSRF/origin checks, security headers and an audit trail.
- Added real passive neighbor/DHCP inventory, host-interface RX/TX sampling, aggregate-only Pi-hole CSV import, configurable event/rate alert rules and JSON/CSV/HTML report downloads.
- Added authenticated REST/OpenAPI, WebSocket and SSE endpoints, runtime diagnostics, monitoring/retention controls and an optional loopback-only Ollama assistant that receives aggregate facts only.
- Added separate install/start/stop/restart/status/update/backup/restore/doctor/uninstall/log lifecycle scripts and Linux host-network Docker configuration.
- Kept router integration, per-device traffic, topology, automatic DNS ingest, individual DNS attribution and PDF/XLSX output explicitly unavailable rather than fabricated.
- Retained optional standalone helpers in Python, Bash, PowerShell, C, C++, JavaScript/TypeScript, Go, Rust, Assembly, SQL, Perl, Ruby and PHP roles.

## 1.0.0 — 2026-12-14

Initial public foundation release.

- Added passive Linux interface/neighbor inventory, SQLite storage and local host interface counter tracking.
- Added aggregate-only Pi-hole CSV helpers, a loopback-first static dashboard, reports and optional native/multilingual utilities.
- Live router integrations, per-device/router-wide statistics, authentication/RBAC, automated alerting and AI analytics were not part of V1.0.0.
