export type User = {
  id: string;
  username: string;
  display_name: string;
  role: 'admin' | 'viewer';
  active: boolean;
  created_at: string | null;
};

export type NetworkInterface = {
  name: string;
  kind: string;
  state: string;
  mac?: string | null;
  ipv4?: Array<{ address: string; cidr?: string | null }>;
  ipv6?: Array<{ address: string; cidr?: string | null }>;
  ssid?: string | null;
  signal_dbm?: number | null;
  channel?: number | null;
};

export type Device = {
  id: string;
  mac: string | null;
  hostname: string | null;
  alias: string | null;
  addresses: Array<{ address: string; family: number; interface?: string | null; state?: string | null; source?: string }>;
  interface: string | null;
  connection_type: string;
  neighbor_state: string | null;
  online: boolean;
  manufacturer_estimated: string | null;
  category_estimated: string;
  os_estimated: string;
  source: string;
  flagged_unknown: boolean;
  first_seen: string | null;
  last_seen: string | null;
  bandwidth_scope: string;
};

export type Sample = {
  id: number;
  captured_at: number;
  interface: string;
  scope: 'host_interface';
  source: 'local_host_interface';
  rx_total_bytes: number;
  tx_total_bytes: number;
  rx_delta_bytes: number;
  tx_delta_bytes: number;
  rx_bytes_per_second: number;
  tx_bytes_per_second: number;
};

export type Alert = {
  id: string;
  rule_id: string | null;
  kind: string;
  severity: string;
  title: string;
  message: string;
  resource_id: string | null;
  metric_value: number | null;
  occurred_at: string;
  acknowledged_at: string | null;
  acknowledged_by: string | null;
};

export type AlertRule = {
  id: string;
  name: string;
  kind: 'new_device' | 'rx_rate_bps' | 'tx_rate_bps';
  threshold_bps: number | null;
  interface_filter: string | null;
  enabled: boolean;
  cooldown_seconds: number;
  created_at: string;
};

export type DomainAggregate = {
  domain: string;
  category: string;
  request_count: number;
  success_count: number;
  failed_count: number;
  blocked_count: number;
  record_types: Record<string, number>;
  first_seen: string;
  last_seen: string;
};

export type Snapshot = {
  generated_at: string;
  display_timezone: string;
  network: {
    interfaces: NetworkInterface[];
    default_gateways: Array<{ gateway?: string; interface?: string; family: number }>;
    default_gateway?: string | null;
    local_ipv4: string[];
    local_ipv6: string[];
    dns_servers: string[];
    active_wifi?: NetworkInterface | null;
    connection_status: boolean;
    scope_note: string;
  };
  devices: Device[];
  device_count: number;
  online_device_count: number;
  bandwidth: Sample[];
  alerts: Alert[];
  open_alert_count: number;
  domains: DomainAggregate[];
  capabilities: Record<string, string | number>;
};

export type ApiError = Error & { status?: number };
