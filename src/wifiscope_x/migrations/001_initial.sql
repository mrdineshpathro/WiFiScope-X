CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY,
    mac TEXT,
    hostname TEXT,
    manufacturer_estimated TEXT,
    category_estimated TEXT NOT NULL DEFAULT 'unknown',
    os_estimated TEXT NOT NULL DEFAULT 'unknown',
    connection_type TEXT NOT NULL DEFAULT 'unknown',
    first_seen TEXT,
    last_seen TEXT,
    last_ip TEXT,
    source TEXT NOT NULL DEFAULT 'system_neighbor_table',
    flagged_unknown INTEGER NOT NULL DEFAULT 1 CHECK (flagged_unknown IN (0,1)),
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_devices_mac ON devices(mac);
CREATE INDEX IF NOT EXISTS idx_devices_last_seen ON devices(last_seen);

CREATE TABLE IF NOT EXISTS device_addresses (
    device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    address TEXT NOT NULL,
    family INTEGER NOT NULL CHECK (family IN (4,6)),
    interface TEXT,
    state TEXT,
    source TEXT NOT NULL,
    first_seen TEXT,
    last_seen TEXT,
    PRIMARY KEY (device_id, address)
);
CREATE INDEX IF NOT EXISTS idx_device_addresses_address ON device_addresses(address);

CREATE TABLE IF NOT EXISTS device_aliases (
    device_id TEXT PRIMARY KEY REFERENCES devices(id) ON DELETE CASCADE,
    alias TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS network_interfaces (
    name TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    mac TEXT,
    state TEXT,
    last_seen TEXT NOT NULL,
    details_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS router_configurations (
    id TEXT PRIMARY KEY,
    adapter TEXT NOT NULL,
    endpoint TEXT NOT NULL,
    username TEXT,
    secret_reference TEXT,
    enabled INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0,1)),
    capabilities_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS device_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    source TEXT NOT NULL DEFAULT 'system_neighbor_table'
);
CREATE INDEX IF NOT EXISTS idx_sessions_device_time ON device_sessions(device_id, started_at);

CREATE TABLE IF NOT EXISTS interface_counters (
    interface TEXT PRIMARY KEY,
    rx_bytes INTEGER NOT NULL,
    tx_bytes INTEGER NOT NULL,
    captured_at REAL NOT NULL,
    source TEXT NOT NULL DEFAULT 'local_host_interface'
);

CREATE TABLE IF NOT EXISTS bandwidth_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    captured_at REAL NOT NULL,
    interface TEXT NOT NULL,
    scope TEXT NOT NULL DEFAULT 'host_interface',
    rx_total_bytes INTEGER NOT NULL,
    tx_total_bytes INTEGER NOT NULL,
    rx_delta_bytes INTEGER NOT NULL,
    tx_delta_bytes INTEGER NOT NULL,
    rx_bytes_per_second REAL NOT NULL,
    tx_bytes_per_second REAL NOT NULL,
    source TEXT NOT NULL DEFAULT 'local_host_interface'
);
CREATE INDEX IF NOT EXISTS idx_bandwidth_time ON bandwidth_samples(captured_at);
CREATE INDEX IF NOT EXISTS idx_bandwidth_interface_time ON bandwidth_samples(interface, captured_at);

CREATE TABLE IF NOT EXISTS hourly_statistics (
    bucket_start TEXT NOT NULL,
    scope TEXT NOT NULL,
    key TEXT NOT NULL,
    rx_bytes INTEGER NOT NULL DEFAULT 0,
    tx_bytes INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (bucket_start, scope, key)
);
CREATE TABLE IF NOT EXISTS daily_statistics (
    bucket_start TEXT NOT NULL,
    scope TEXT NOT NULL,
    key TEXT NOT NULL,
    rx_bytes INTEGER NOT NULL DEFAULT 0,
    tx_bytes INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (bucket_start, scope, key)
);
CREATE TABLE IF NOT EXISTS weekly_statistics (
    bucket_start TEXT NOT NULL,
    scope TEXT NOT NULL,
    key TEXT NOT NULL,
    rx_bytes INTEGER NOT NULL DEFAULT 0,
    tx_bytes INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (bucket_start, scope, key)
);
CREATE TABLE IF NOT EXISTS monthly_statistics (
    bucket_start TEXT NOT NULL,
    scope TEXT NOT NULL,
    key TEXT NOT NULL,
    rx_bytes INTEGER NOT NULL DEFAULT 0,
    tx_bytes INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (bucket_start, scope, key)
);

CREATE TABLE IF NOT EXISTS dns_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    record_type TEXT,
    status TEXT NOT NULL DEFAULT 'unknown',
    blocked INTEGER NOT NULL DEFAULT 0 CHECK (blocked IN (0,1)),
    occurred_at TEXT NOT NULL,
    source TEXT NOT NULL,
    device_id TEXT,
    consented_device INTEGER NOT NULL DEFAULT 0 CHECK (consented_device IN (0,1)),
    CHECK (device_id IS NULL OR consented_device = 1)
);
CREATE INDEX IF NOT EXISTS idx_dns_events_time ON dns_events(occurred_at);
CREATE INDEX IF NOT EXISTS idx_dns_events_domain ON dns_events(domain, occurred_at);

CREATE TABLE IF NOT EXISTS domain_aggregate_statistics (
    domain TEXT NOT NULL,
    hour_start TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'unknown',
    request_count INTEGER NOT NULL DEFAULT 0,
    success_count INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0,
    blocked_count INTEGER NOT NULL DEFAULT 0,
    record_types_json TEXT NOT NULL DEFAULT '{}',
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    source TEXT NOT NULL,
    PRIMARY KEY (domain, hour_start, source)
);
CREATE INDEX IF NOT EXISTS idx_domain_aggregate_time ON domain_aggregate_statistics(hour_start);

CREATE TABLE IF NOT EXISTS network_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    occurred_at TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('information','low','medium','high','critical')),
    kind TEXT NOT NULL,
    message TEXT NOT NULL,
    device_id TEXT,
    source TEXT NOT NULL DEFAULT 'system'
);
CREATE INDEX IF NOT EXISTS idx_alerts_time ON network_alerts(occurred_at);

CREATE TABLE IF NOT EXISTS user_accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('administrator','viewer')),
    created_at TEXT NOT NULL,
    disabled INTEGER NOT NULL DEFAULT 0 CHECK (disabled IN (0,1))
);
CREATE TABLE IF NOT EXISTS consent_preferences (
    id TEXT PRIMARY KEY,
    aggregate_dns_enabled INTEGER NOT NULL DEFAULT 0 CHECK (aggregate_dns_enabled IN (0,1)),
    per_device_dns_enabled INTEGER NOT NULL DEFAULT 0 CHECK (per_device_dns_enabled IN (0,1)),
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS application_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    occurred_at TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT 'local_admin',
    action TEXT NOT NULL,
    target TEXT,
    details_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_audit_time ON audit_logs(occurred_at);
CREATE TABLE IF NOT EXISTS report_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    format TEXT NOT NULL,
    path TEXT,
    result TEXT NOT NULL
);
