# V3 language roles

WiFiScope X V3.0.0 is a Python/FastAPI service with a React/TypeScript browser interface. The optional standalone helpers preserve the requested multilingual roles without adding them to the trusted runtime path. A helper's presence does not imply a vendor-router integration or a feature claim in the dashboard.

| Language | Role in this repository | Runtime status |
|---|---|---|
| Python | FastAPI backend, authentication, SQLAlchemy/Alembic storage, passive collectors, reports and diagnostics | Core runtime |
| Bash | Kali/Linux install, start, stop, restart, status, update, backup, restore, doctor, uninstall and log wrappers | Lifecycle scripts |
| PowerShell | Passive Windows interface diagnostics in `optional/powershell/Get-WiFiScopeDiagnostics.ps1` | Standalone optional utility; not the Kali backend |
| C | Optional `/proc/net/dev` host-counter reader | Standalone native helper; not required by the backend |
| C++ | Optional stream sample delta/rate aggregator | Standalone native helper; not required by the backend |
| JavaScript | React browser UI, data tables, route navigation and API/WebSocket clients | Shipped browser application; authored in TypeScript |
| Go | Bounded read-only HTTP helper for an explicitly supplied API endpoint | Standalone optional utility; not a router adapter |
| Rust | JSON counter-input validation helper | Standalone optional utility |
| Assembly | Optional x86-64 unsigned counter delta primitive with C fallback | Standalone optional native helper |
| SQL | Retained V2-namespaced schema and parameterized database operations; V3 display preferences reuse the existing settings table | Core persistence layer |
| Perl | dnsmasq lease input parser | Standalone optional utility |
| Ruby | HTML/text report rendering from JSON input | Standalone optional utility |
| PHP | Local read-only report/API view | Standalone optional utility; not the supported browser server |

Build/test commands for the standalone modules are in [`optional/README.md`](../optional/README.md) and each helper's directory. Toolchain-dependent checks are only reported as passing when the relevant runtime is installed. No helper runs arbitrary shell commands or performs active network discovery.
