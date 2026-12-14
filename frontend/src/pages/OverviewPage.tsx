import { useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { Activity, ArrowDown, ArrowRight, ArrowUp, ArrowUpRight, Bell, CircleHelp, Clock3, Globe2, Network, RefreshCw, Router, ShieldCheck, Wifi } from 'lucide-react';
import { Link } from 'react-router-dom';
import { api } from '../services/api';
import type { Device } from '../types';
import { useLive } from '../services/LiveContext';
import { DeviceDrawer } from '../components/DeviceDrawer';
import { TrafficChart } from '../components/Chart';
import { MetricCard } from '../components/MetricCard';
import { DeviceTable } from '../components/DeviceTable';
import { Button, formatBytes, formatDate, LoadingState, Notice, PageHeader, Panel, PanelTitle } from '../components/ui';

type DashboardWidget = 'interfaces' | 'neighbors' | 'gateway' | 'alerts';
const DASHBOARD_WIDGETS: Array<{ id: DashboardWidget; label: string }> = [
  { id: 'interfaces', label: 'Active interfaces' },
  { id: 'neighbors', label: 'Observed neighbors' },
  { id: 'gateway', label: 'Default route' },
  { id: 'alerts', label: 'Open alerts' },
];
const DEFAULT_DASHBOARD_WIDGETS: DashboardWidget[] = DASHBOARD_WIDGETS.map(({ id }) => id);

type MetricDefinition = {
  label: string; value: string | number; detail: string; icon: ReactNode;
  tone: 'teal' | 'blue' | 'violet' | 'amber'; foot: string;
};

export function OverviewPage() {
  const { snapshot, connection, refresh } = useLive();
  const [selected, setSelected] = useState<Device | null>(null);
  const [interfaceFilter, setInterfaceFilter] = useState('');
  const [dashboardWidgets, setDashboardWidgets] = useState<DashboardWidget[]>(DEFAULT_DASHBOARD_WIDGETS);
  const [dashboardLoading, setDashboardLoading] = useState(true);
  const [dashboardSaving, setDashboardSaving] = useState(false);
  const [dashboardMessage, setDashboardMessage] = useState<string | null>(null);
  const [dashboardError, setDashboardError] = useState<string | null>(null);
  const interfaces = snapshot?.network.interfaces || [];
  const activeInterfaces = interfaces.filter((item) => item.state === 'up' && item.kind !== 'loopback');
  const samples = snapshot?.bandwidth || [];
  const options = useMemo(() => [...new Set([...interfaces.map((item) => item.name), ...samples.map((item) => item.interface)])].filter((name) => name !== 'lo'), [interfaces, samples]);
  const points = useMemo(() => interfaceFilter ? samples.filter((item) => item.interface === interfaceFilter) : samples, [samples, interfaceFilter]);
  const recentRx = points.reduce((sum, item) => sum + item.rx_delta_bytes, 0);
  const recentTx = points.reduce((sum, item) => sum + item.tx_delta_bytes, 0);
  const latest = [...points].sort((a, b) => b.captured_at - a.captured_at)[0];
  const defaultGateway = snapshot?.network.default_gateway || snapshot?.network.default_gateways?.[0]?.gateway || null;
  const devices = snapshot?.devices || [];
  const metricDefinitions: Record<DashboardWidget, MetricDefinition> = {
    interfaces: { label: 'ACTIVE INTERFACES', value: activeInterfaces.length, detail: `${interfaces.length} configured interface${interfaces.length === 1 ? '' : 's'}`, icon: <Network size={18} />, tone: 'teal', foot: 'Read from the local system' },
    neighbors: { label: 'OBSERVED NEIGHBORS', value: snapshot?.device_count ?? devices.length, detail: `${snapshot?.online_device_count ?? devices.filter((item) => item.online).length} currently active neighbor state${(snapshot?.online_device_count ?? 0) === 1 ? '' : 's'}`, icon: <Wifi size={18} />, tone: 'blue', foot: 'Neighbor table + readable leases' },
    gateway: { label: 'DEFAULT ROUTE', value: defaultGateway || 'Unavailable', detail: snapshot?.network.default_gateways?.[0]?.interface || 'No gateway reported', icon: <Router size={18} />, tone: 'violet', foot: 'Configuration only · not probed' },
    alerts: { label: 'OPEN ALERTS', value: snapshot?.open_alert_count ?? 0, detail: 'Generated from enabled administrator rules', icon: <Bell size={18} />, tone: 'amber', foot: 'No synthetic alert counts' },
  };

  useEffect(() => {
    let active = true;
    void api.get<{ widgets: DashboardWidget[] }>('/dashboard/preferences')
      .then((preferences) => {
        const validWidgets = Array.isArray(preferences.widgets)
          ? [...new Set(preferences.widgets.filter((widget) => DEFAULT_DASHBOARD_WIDGETS.includes(widget)))]
          : [];
        if (active && validWidgets.length > 0) setDashboardWidgets(validWidgets);
      })
      .catch((reason: unknown) => {
        if (active) setDashboardError(reason instanceof Error ? reason.message : 'Dashboard layout could not be loaded.');
      })
      .finally(() => { if (active) setDashboardLoading(false); });
    return () => { active = false; };
  }, []);

  function toggleDashboardWidget(widget: DashboardWidget) {
    setDashboardError(null);
    if (dashboardWidgets.includes(widget)) {
      if (dashboardWidgets.length === 1) {
        setDashboardMessage('At least one dashboard card must remain visible.');
        return;
      }
      setDashboardWidgets(dashboardWidgets.filter((item) => item !== widget));
    } else {
      setDashboardWidgets([...dashboardWidgets, widget]);
    }
    setDashboardMessage(null);
  }

  function moveDashboardWidget(index: number, direction: -1 | 1) {
    setDashboardMessage(null);
    setDashboardError(null);
    setDashboardWidgets((current) => {
      const target = index + direction;
      if (target < 0 || target >= current.length) return current;
      const next = [...current];
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });
  }

  async function saveDashboardLayout() {
    setDashboardSaving(true);
    setDashboardMessage(null);
    setDashboardError(null);
    try {
      const result = await api.put<{ widgets: DashboardWidget[] }>('/dashboard/preferences', { widgets: dashboardWidgets });
      setDashboardWidgets(result.widgets);
      setDashboardMessage('Your dashboard layout is saved to this account.');
    } catch (reason) {
      setDashboardError(reason instanceof Error ? reason.message : 'Dashboard layout could not be saved.');
    } finally {
      setDashboardSaving(false);
    }
  }

  if (!snapshot) return <><PageHeader eyebrow="AUTHORIZED SCOPE · LIVE HOST STATE" title="Network overview" description="Live passive inventory and local host interface telemetry." /><LoadingState label={connection === 'reconnecting' ? 'Reconnecting to the local backend…' : 'Collecting current host state…'} /></>;

  return <>
    <PageHeader eyebrow="AUTHORIZED SCOPE · LIVE HOST STATE" title="Network overview" description="A live, passive view of this host's network state and observed neighbors." action={<div className="updated-control"><span className={`live-marker ${connection === 'live' ? 'live-marker-on' : ''}`} />Updated {formatDate(snapshot.generated_at)}<button className="icon-button" onClick={() => void refresh()} aria-label="Refresh overview" title="Refresh now"><RefreshCw size={15} /></button></div>} />

    <Panel className="dashboard-layout-panel">
      <PanelTitle title="Dashboard layout" subtitle="Choose which measured summary cards appear and set their order. Preferences are saved per account." action={<span className="subtle-count">{dashboardWidgets.length} of {DASHBOARD_WIDGETS.length} visible</span>} />
      <div className="dashboard-widget-list">
        {DASHBOARD_WIDGETS.map(({ id, label }) => {
          const position = dashboardWidgets.indexOf(id);
          const visible = position >= 0;
          return <div className={`dashboard-widget-row ${visible ? 'dashboard-widget-enabled' : ''}`} key={id}>
            <label className="dashboard-widget-toggle"><input type="checkbox" checked={visible} disabled={visible && dashboardWidgets.length === 1} onChange={() => toggleDashboardWidget(id)} /><span>{label}</span></label>
            <div className="dashboard-widget-order"><span>{visible ? `Position ${position + 1}` : 'Hidden'}</span><button className="icon-button" aria-label={`Move ${label} up`} title="Move up" disabled={!visible || position === 0} onClick={() => moveDashboardWidget(position, -1)}><ArrowUp size={14} /></button><button className="icon-button" aria-label={`Move ${label} down`} title="Move down" disabled={!visible || position === dashboardWidgets.length - 1} onClick={() => moveDashboardWidget(position, 1)}><ArrowDown size={14} /></button></div>
          </div>;
        })}
      </div>
      {dashboardError && <Notice tone="warning">{dashboardError}</Notice>}
      <div className="dashboard-layout-footer"><span>{dashboardLoading ? 'Loading your saved layout…' : dashboardMessage || 'Changes take effect immediately; save to keep them for your next session.'}</span><Button variant="secondary" onClick={() => void saveDashboardLayout()} disabled={dashboardLoading || dashboardSaving}>{dashboardSaving ? <span className="button-spinner" /> : null}{dashboardSaving ? 'Saving…' : 'Save layout'}</Button></div>
    </Panel>

    <div className="overview-grid metrics-grid">
      {dashboardWidgets.map((widget) => <MetricCard key={widget} {...metricDefinitions[widget]} />)}
    </div>

    <div className="overview-main-grid">
      <Panel className="traffic-panel">
        <PanelTitle title="Host interface traffic" subtitle="Kernel byte-counter deltas · this computer only" action={<div className="panel-action-row"><span className="scope-tag"><Activity size={12} /> LOCAL HOST</span><select aria-label="Interface filter" value={interfaceFilter} onChange={(event) => setInterfaceFilter(event.target.value)}><option value="">All interfaces</option>{options.map((name) => <option key={name} value={name}>{name}</option>)}</select><Link className="link-button" to="/traffic">Details <ArrowUpRight size={14} /></Link></div>} />
        <div className="traffic-summary-row"><div><span><i className="legend-dot rx-dot" />Recent RX</span><b>{formatBytes(recentRx)}</b></div><div><span><i className="legend-dot tx-dot" />Recent TX</span><b>{formatBytes(recentTx)}</b></div><div className="traffic-latest"><span>Latest rate</span><b>{latest ? `${formatBytes(latest.rx_bytes_per_second + latest.tx_bytes_per_second, true)}` : 'Waiting for samples'}</b></div></div>
        <div className="overview-chart"><TrafficChart samples={points} compact displayTimezone={snapshot.display_timezone} /></div>
        <div className="panel-footnote"><span><i className="legend-dot rx-dot" />Received</span><span><i className="legend-dot tx-dot" />Transmitted</span><span className="footnote-right">Not per-device / not necessarily whole-LAN traffic</span></div>
      </Panel>

      <Panel className="network-state-panel">
        <PanelTitle title="Network state" subtitle="Configuration observed on this system" action={<span className={`status-chip ${snapshot.network.connection_status ? 'status-chip-ok' : 'status-chip-muted'}`}>{snapshot.network.connection_status ? 'Connected' : 'No active link'}</span>} />
        <div className="network-summary-list">
          <StateLine icon={<Wifi size={16} />} label="Active Wi-Fi" value={snapshot.network.active_wifi?.ssid || 'Not connected / unavailable'} detail={snapshot.network.active_wifi?.signal_dbm != null ? `${snapshot.network.active_wifi.signal_dbm} dBm` : undefined} />
          <StateLine icon={<Network size={16} />} label="Local IPv4" value={snapshot.network.local_ipv4?.join(', ') || 'Not configured'} mono />
          <StateLine icon={<Globe2 size={16} />} label="DNS resolvers" value={snapshot.network.dns_servers?.join(', ') || 'Not reported'} mono />
        </div>
        <div className="route-pills"><div><span>IPv4 gateway</span><b>{snapshot.network.default_gateways?.find((route) => route.family === 4)?.gateway || '—'}</b></div><div><span>IPv6 gateway</span><b>{snapshot.network.default_gateways?.find((route) => route.family === 6)?.gateway || '—'}</b></div></div>
        <Notice tone="info">Network state is read from local interface and route configuration. No reachability probe runs.</Notice>
      </Panel>
    </div>

    <Panel className="devices-preview-panel">
      <PanelTitle title="Recently observed devices" subtitle="Passive neighbor table and readable DHCP leases · no active scan" action={<Link className="button button-secondary button-small" to="/devices">View inventory <ArrowRight size={14} /></Link>} />
      <DeviceTable devices={devices.slice(0, 6)} onSelect={setSelected} />
      <div className="data-scope-line"><ShieldCheck size={14} /><span>Device bandwidth and topology are not inferred. Unknown device types remain labeled as unknown.</span><span className="last-refresh"><Clock3 size={13} /> {formatDate(snapshot.generated_at)}</span></div>
    </Panel>

    <div className="overview-bottom-grid">
      <Panel><PanelTitle title="Authorized capabilities" subtitle="Live data sources and limits" /><div className="capability-list"><Capability name="Local host counters" status="Available" good /><Capability name="Passive neighbor inventory" status="Read-only" good /><Capability name="Router per-device counters" status="Unavailable" /><Capability name="Automatic DNS source" status="Not configured" /></div></Panel>
      <Panel className="privacy-panel"><div className="privacy-icon"><ShieldCheck size={19} /></div><div><h2>Privacy & visibility</h2><p>DNS visibility is aggregate-only when you import an authorized resolver export. VPNs, encrypted DNS and caching reduce visibility; a query does not prove a person visited a site.</p><Link to="/dns">Review DNS scope <ArrowRight size={14} /></Link></div></Panel>
    </div>
    <div className="bottom-limit"><CircleHelp size={14} /> <span>{String(snapshot.capabilities?.device_bandwidth || 'Per-device traffic is unavailable without an authorized exporter.')}</span></div>
    <DeviceDrawer device={selected} onClose={() => setSelected(null)} onChanged={() => void refresh()} />
  </>;
}

function StateLine({ icon, label, value, detail, mono = false }: { icon: React.ReactNode; label: string; value: string; detail?: string; mono?: boolean }) {
  return <div className="state-line"><span className="state-line-icon">{icon}</span><div><small>{label}</small><b className={mono ? 'mono' : ''}>{value}</b></div>{detail && <span className="state-line-detail">{detail}</span>}</div>;
}

function Capability({ name, status, good = false }: { name: string; status: string; good?: boolean }) {
  return <div className="capability-row"><span className={`cap-dot ${good ? 'cap-dot-good' : ''}`} /><span>{name}</span><b>{status}</b></div>;
}
