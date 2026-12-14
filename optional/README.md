# Optional language helpers

These tools are standalone, optional examples requested for a multilingual architecture. They are not required by or dynamically integrated into the Python core. Treat their output as untrusted input; use only on authorized systems. Toolchain availability varies by platform. Current repository validation uses GCC/G++, Perl and Node.js where installed; Go, Rust, Ruby, PHP and PowerShell were not available in the development environment at initial verification.

| Tool | Purpose | Build/run |
|---|---|---|
| C | Read `/proc/net/dev` and emit local interface counters as JSON | `make -C native/c`; `native/c/ifstats` |
| C++ | Process `timestamp interface rx tx` samples, calculating reset-safe deltas and rates | `make -C native/cpp`; pipe samples to `native/cpp/stream_aggregator` |
| Go | One read-only HTTP GET to an explicitly supplied API endpoint with optional bearer env var and a 5-second timeout | `cd optional/go && go build` |
| Rust | Validate JSON counter records supplied on stdin; no network access | `cd optional/rust && cargo run` |
| Assembly | x86-64 unsigned counter delta; C fallback/test harness | `make -C optional/asm test` (x86-64/GCC) |
| Perl | Parse dnsmasq lease rows from stdin to JSON | `perl optional/perl/parse_dnsmasq.pl < leases.txt` |
| Ruby | Render a compact report from report JSON stdin | `ruby optional/ruby/report.rb < report.json` |
| PHP | Optional server-rendered read-only view; hard-coded loopback API default | `php -S 127.0.0.1:8081 -t optional/php`; configure token in PHP process env if used |
| PowerShell | Read local Windows network configuration, no probing | `pwsh -File optional/powershell/Get-WiFiScopeDiagnostics.ps1` |

The helpers are not substitutes for authenticated vendor-specific router integrations and are not used to claim end-to-end support for every language/runtime in the core.
