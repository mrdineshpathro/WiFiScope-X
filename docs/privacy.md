# Privacy and authorized monitoring

WiFiScope X is designed for authorized administration, not covert surveillance. It does not authenticate the operator's authority; obtain permission before observing a network or importing logs.

## Data collected by the current core

- Local system interface configuration: interface names/types, IP addresses/prefix lengths, MAC addresses, routes, DNS resolvers and best-effort Wi-Fi SSID/signal details.
- Passive neighbor entries: observed IP/MAC/interface/kernel state. Readable dnsmasq leases may add a hostname/IP/MAC. Names/types/OS/vendor are not actively fingerprinted and remain estimates/unknown.
- Local host RX/TX byte counters sampled by `monitor` or while the dashboard is open.
- Optional aggregate DNS rows from an administrator-selected Pi-hole CSV export: domain, hourly timestamp, record type, resolver status and source. Client columns are discarded.
- Device aliases and report/audit metadata when set by a local administrator.

## Not collected by the current core

Passwords, cookies, page contents, private messages, authentication tokens, packet payloads and individual device browsing histories. It does not intercept HTTPS, bypass encrypted DNS, spoof ARP, deauthenticate wireless clients or perform active network discovery. The public-IP request is opt-in and sent to `api.ipify.org` only when explicitly requested.

## Scope pitfalls

A host interface counter is the traffic seen by one interface on the monitored computer. It is not a router counter, cannot reliably identify a LAN client, may include local/virtual traffic and must not be converted into per-device estimates. A DHCP lease is not proof the client is online. An ARP/neighbor state is only a local cache observation. DNS lookups do not establish that a person opened a page; apps, background services, caches and prefetching also issue queries.

## Retention and access

The database is user-local and defaults to owner-only file permissions. Data is retained until the operator removes it or runs `wifiscope db purge --days N`; automatic deletion scheduling and a restore command are not yet implemented. Use `wifiscope db backup PATH` for a consistent SQLite backup. SQLite `secure_delete` is enabled for deletion operations, but physical erasure depends on the filesystem, SSD wear-leveling and backups. Exports and backups may contain network identifiers—store and share them carefully, and securely delete them when no longer needed. No data is transmitted to a cloud service by default.

Individual-device DNS reporting is disabled and not implemented. Do not enable such a feature without explicit, informed consent from each monitored person and reliable device identity. Aggregate analytics should remain the default.
