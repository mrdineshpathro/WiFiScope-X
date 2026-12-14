import { useCallback, useEffect, useMemo, useState } from 'react';
import { Activity, Download, RefreshCw } from 'lucide-react';
import type { Sample } from '../types';
import { api } from '../services/api';
import { useAuth } from '../services/AuthContext';
import { useLive } from '../services/LiveContext';
import { TrafficChart } from '../components/Chart';
import { Button, ErrorState, formatBytes, formatDate, LoadingState, Notice, PageHeader, Panel, PanelTitle } from '../components/ui';

type TrafficResult = { points: Sample[]; note: string; range: string; scope: string };
const ranges = [{ value: '1h', label: 'Last hour' }, { value: '24h', label: '24 hours' }, { value: '7d', label: '7 days' }, { value: '30d', label: '30 days' }];

export function TrafficPage() {
  const { user } = useAuth();
  const { snapshot } = useLive();
  const [range, setRange] = useState('1h');
  const [interfaceName, setInterfaceName] = useState('');
  const [points, setPoints] = useState<Sample[]>([]);
  const [note, setNote] = useState('');
  const [loading, setLoading] = useState(true);
  const [sampling, setSampling] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const interfaces = useMemo(() => [...new Set([...(snapshot?.network.interfaces || []).map((item) => item.name), ...(snapshot?.bandwidth || []).map((item) => item.interface)])].filter((name) => name !== 'lo'), [snapshot]);

  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const query = new URLSearchParams({ range });
      if (interfaceName) query.set('interface', interfaceName);
      const data = await api.get<TrafficResult>(`/traffic?${query.toString()}`);
      setPoints(data.points); setNote(data.note);
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Traffic data is unavailable.'); }
    finally { setLoading(false); }
  }, [range, interfaceName]);

  useEffect(() => { void load(); }, [load]);

  async function sampleNow() {
    setSampling(true); setError(null);
    try {
      await api.post('/traffic/sample');
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Sampling failed.'); }
    finally { setSampling(false); }
  }

  const received = points.reduce((sum, point) => sum + point.rx_delta_bytes, 0);
  const transmitted = points.reduce((sum, point) => sum + point.tx_delta_bytes, 0);
  const latest = [...points].sort((a, b) => b.captured_at - a.captured_at)[0];

  return <>
    <PageHeader eyebrow="HOST COUNTERS · MEASURED DATA" title="Traffic analytics" description="Time-series RX/TX deltas read from this host's kernel interface counters." action={<div className="page-actions"><label className="select-control"><span>Range</span><select value={range} onChange={(event) => setRange(event.target.value)}>{ranges.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}</select></label>{user?.role === 'admin' && <Button onClick={() => void sampleNow()} disabled={sampling}>{sampling ? <span className="button-spinner" /> : <RefreshCw size={15} />}{sampling ? 'Sampling…' : 'Sample now'}</Button>}</div>} />
    {error && <ErrorState message={error} retry={() => void load()} />}
    <div className="traffic-stat-grid"><TrafficStat label="RECEIVED IN RANGE" value={formatBytes(received)} icon={<Download size={16} />} color="teal" /><TrafficStat label="TRANSMITTED IN RANGE" value={formatBytes(transmitted)} icon={<Activity size={16} />} color="violet" /><TrafficStat label="LATEST COMBINED RATE" value={latest ? formatBytes(latest.rx_bytes_per_second + latest.tx_bytes_per_second, true) : '—'} icon={<Activity size={16} />} color="blue" /><TrafficStat label="SAMPLED INTERFACES" value={new Set(points.map((item) => item.interface)).size} icon={<Activity size={16} />} color="amber" /></div>
    <Panel className="traffic-detail-panel"><PanelTitle title="Interface throughput" subtitle="Decimal bytes per second · rates derived from adjacent counter samples" action={<label className="select-control"><span>Interface</span><select value={interfaceName} onChange={(event) => setInterfaceName(event.target.value)}><option value="">All observed</option>{interfaces.map((name) => <option key={name} value={name}>{name}</option>)}</select></label>} />
      {loading ? <LoadingState label="Loading actual counter samples…" /> : <><div className="large-chart"><TrafficChart samples={points} displayTimezone={snapshot?.display_timezone} /></div><div className="panel-footnote"><span><i className="legend-dot rx-dot" />Received (RX)</span><span><i className="legend-dot tx-dot" />Transmitted (TX)</span><span className="footnote-right">Latest sample {latest ? formatDate(latest.captured_at, snapshot?.display_timezone) : 'not available'}</span></div></>}
    </Panel>
    <div className="info-grid two-column"><Notice tone="warning">{note || 'Host interface counters do not measure individual devices or necessarily the entire LAN. Bridges and virtual interfaces can affect totals.'}</Notice><Notice tone="info">A first reading establishes a baseline. A rate appears only after a subsequent counter sample; a counter reset is handled as a fresh baseline.</Notice></div>
    <Panel className="samples-panel"><PanelTitle title="Recent samples" subtitle="Source and scope are stored with every point." />{loading ? <LoadingState /> : points.length ? <div className="table-scroll"><table className="data-table"><thead><tr><th>CAPTURED</th><th>INTERFACE</th><th>RX DELTA</th><th>TX DELTA</th><th>RX RATE</th><th>TX RATE</th><th>SCOPE</th></tr></thead><tbody>{[...points].reverse().slice(0, 50).map((point) => <tr key={point.id}><td>{formatDate(point.captured_at, snapshot?.display_timezone)}</td><td className="mono">{point.interface}</td><td>{formatBytes(point.rx_delta_bytes)}</td><td>{formatBytes(point.tx_delta_bytes)}</td><td>{formatBytes(point.rx_bytes_per_second, true)}</td><td>{formatBytes(point.tx_bytes_per_second, true)}</td><td><span className="scope-tag">{point.scope}</span></td></tr>)}</tbody></table></div> : <div className="table-empty">No counter samples have been recorded for this time range.</div>}</Panel>
  </>;
}

function TrafficStat({ label, value, icon, color }: { label: string; value: string | number; icon: React.ReactNode; color: string }) {
  return <div className="traffic-stat"><span className={`traffic-stat-icon ${color}`}>{icon}</span><small>{label}</small><b>{value}</b><span>From stored host-interface samples</span></div>;
}
