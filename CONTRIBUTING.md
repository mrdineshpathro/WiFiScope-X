# Contributing

WiFiScope X prioritizes authorization, privacy, provenance and honest capability reporting. Do not introduce data collection or active behavior without updating the threat model and privacy documentation.

## Development setup

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --editable '.[test]'
.venv/bin/python -m unittest discover -s tests -v
cd frontend
npm ci
npm run build
```

Optional database/runtime packages are in the `postgres` and `redis` extras. The local assistant uses the Python standard library and an administrator-run loopback Ollama service. Optional native/language helpers are independent of the backend; see [`docs/language-roles.md`](docs/language-roles.md).

## Requirements for changes

- Add deterministic tests with isolated temporary databases. Do not depend on live Wi-Fi, routers, public DNS or credentials.
- Preserve metric provenance. Host counters must never be called per-device or router-wide usage.
- Do not infer a topology edge, DNS attribution or identity from unrelated observations.
- Keep all router integrations documented, read-only, explicitly administrator-authorized and authentication-preserving. Do not add authentication bypass.
- Do not add active discovery, packet capture, traffic disruption, HTTPS interception, certificate injection, encrypted-DNS bypass, credential collection, covert persistence or arbitrary shell execution.
- Keep DNS aggregate-only by default. Input importers must discard client fields and bound file size/row handling.
- Keep V2 browser-first. Do not add an interactive terminal monitoring menu or make the browser call localhost services other than same-origin API proxy routes.
- Validate and bound API input, protect secrets, enforce user roles, avoid logging private data and update privacy/security docs when storage changes.
- Synthetic fixtures belong in tests or a clearly isolated demo store; never mix them into live telemetry.
- State unsupported and untested capabilities explicitly. An interface or mock is not proof of a working integration.

## Migrations, frontend and tests

Create a new Alembic revision for schema changes; do not rewrite migrations already released. `frontend/` is built with Vite and writes the static app to `src/wifiscope_x/v2/web/`, which is packaged with the Python wheel. Run the V2 unit/integration tests, TypeScript/Vite build and available native tests before making support claims. Update README, API, architecture and language-role docs as needed.
