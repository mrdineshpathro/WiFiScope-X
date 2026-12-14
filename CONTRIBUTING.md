# Contributing

Thanks for helping improve WiFiScope X. The project prioritizes privacy, correct provenance and transparent capability limits over collecting more data.

## Development setup

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --editable '.[test]'
make test
make lint
```

Optional UI and report dependencies are in the `tui` and `reports` extras. Optional native helpers are independent of the Python runtime; build them with `make test-native` when gcc/g++ are available.

## Contribution requirements

- Make changes on a topic branch and open a pull request with a concise problem statement, test evidence and user-facing impact.
- Add deterministic tests using simulated data. Do not make tests depend on a live router, public IP service or Wi-Fi adapter.
- Keep data-source provenance on every metric. Do not label host counters as per-device or router-wide usage.
- Do not add active discovery, packet inspection, authentication bypass, credential collection, traffic disruption or stealth features.
- Use documented, read-only router APIs and explicit administrator credentials for any future adapter. Never put credentials in test fixtures or logs.
- DNS changes must remain aggregate by default. Individual device attribution requires a strong consent and identity model.
- Validate and bound external inputs; use SQL parameters; set HTTP timeouts; never invoke a shell with user-controlled strings.
- Update README and privacy/security documentation when a feature collects or stores new data.

## Style

Python targets 3.10+, uses type hints and the standard library for the core. Keep optional packages optional. SQL schema changes belong in a new numbered migration and require tests for upgrades from the previous schema.

## Testing

Run `make test` and `make lint`. If adding optional code in another language, include a standalone build/test instruction and state clearly when that toolchain was not available for validation. Do not claim a feature is supported solely because an interface or placeholder exists.
