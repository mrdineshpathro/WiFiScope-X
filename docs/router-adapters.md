# Router adapter framework

The `RouterAdapter` protocol defines capability reporting and read-only client/counter retrieval. `RouterClient` requires stable identity for device counters; counter values are non-negative bytes. A future adapter must use a documented vendor API, an explicit administrator-supplied account/token, short request timeouts, bounded retries, TLS verification, strict response validation and a clear capability result.

Only `SimulatedRouterAdapter` is currently shipped. Its records are synthetic (`source="simulated"`), use documentation-only IP ranges and are not written to live database tables. No live OpenWrt, MikroTik, consumer router, SNMP, IPFIX, NetFlow, Pi-hole or AdGuard adapter is available in this version. `wifiscope doctor` and dashboard capabilities say so.

No adapter may attempt authentication bypass or infer per-device bytes from an interface-wide counter. If a router does not expose per-device traffic, the capability must be reported unavailable.
