# Optional language helpers

V2.0.0's trusted runtime is the authenticated Python/FastAPI backend plus the JavaScript/TypeScript browser UI and SQL migrations. These stand-alone helpers are optional, do not execute inside the backend, and do not establish support for router vendors or unavailable telemetry. See [`docs/language-roles.md`](../docs/language-roles.md) for the complete 13-language role matrix.

| Language | Purpose | Build/run |
|---|---|---|
| C | Read `/proc/net/dev` host counters as JSON | `make -C native/c`; `native/c/ifstats` |
| C++ | Compute reset-safe deltas/rates from input records | `make -C native/cpp`; pipe samples to `native/cpp/stream_aggregator` |
| Go | Bounded read-only HTTP request to an explicit API endpoint | `cd optional/go && go build` |
| Rust | Validate JSON counter records on stdin | `cd optional/rust && cargo run` |
| x86-64 Assembly | Counter delta primitive with C fallback | `make -C optional/asm test` |
| Perl | Parse dnsmasq lease rows from stdin | `perl optional/perl/parse_dnsmasq.pl < leases.txt` |
| Ruby | Render a report from JSON stdin | `ruby optional/ruby/report.rb < report.json` |
| PHP | Escaped read-only local report/API view | `php -S 127.0.0.1:8081 -t optional/php` |
| PowerShell | Passive Windows endpoint diagnostics | `pwsh -File optional/powershell/Get-WiFiScopeDiagnostics.ps1` |

Toolchain-dependent helpers are only considered tested when that toolchain is available. They are not substitutes for documented, authenticated router APIs. Use the app only on authorized systems and networks.
