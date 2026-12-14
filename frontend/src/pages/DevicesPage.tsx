import { useCallback, useEffect, useState } from 'react';
import { Cpu, Download, RefreshCw, Search, ShieldCheck } from 'lucide-react';
import type { Device } from '../types';
import { api } from '../services/api';
import { useAuth } from '../services/AuthContext';
import { useLive } from '../services/LiveContext';
import { DeviceDrawer } from '../components/DeviceDrawer';
import { DeviceTable } from '../components/DeviceTable';
import { Button, ErrorState, LoadingState, Notice, PageHeader, Panel, PanelTitle } from '../components/ui';

type DeviceResponse = { items: Device[]; total: number; source: string };

export function DevicesPage() {
  const { user } = useAuth();
  const { refresh } = useLive();
  const [query, setQuery] = useState('');
  const [search, setSearch] = useState('');
  const [items, setItems] = useState<Device[]>([]);
  const [total, setTotal] = useState(0);
  const [source, setSource] = useState('');
  const [selected, setSelected] = useState<Device | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(async (term: string) => {
    setLoading(true); setError(null);
    try {
      const data = await api.get<DeviceResponse>(`/devices?limit=1000${term ? `&q=${encodeURIComponent(term)}` : ''}`);
      setItems(data.items); setTotal(data.total); setSource(data.source);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Device inventory is unavailable.');
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(search); }, [load, search]);
  useEffect(() => {
    const timer = window.setTimeout(() => setSearch(query.trim()), 250);
    return () => window.clearTimeout(timer);
  }, [query]);

  async function refreshInventory() {
    setRefreshing(true); setMessage(null); setError(null);
    try {
      const result = await api.post<{ inserted: number; updated: number; total: number; source: string }>('/devices/refresh');
      setMessage(`Passive refresh complete · ${result.inserted} new, ${result.updated} updated.`);
      await load(search); await refresh();
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Passive refresh failed.'); }
    finally { setRefreshing(false); }
  }

  function exportCsv() {
    const header = ['device_id', 'alias', 'hostname', 'address', 'mac', 'interface', 'state', 'source'];
    const rows = items.map((item) => [item.id, item.alias || '', item.hostname || '', item.addresses.map((a) => a.address).join('; '), item.mac || '', item.interface || '', item.online ? 'online neighbor' : 'lease / unknown', item.source]);
    const safeCell = (value: unknown) => {
      const text = String(value);
      const protectedText = /^[\s]*[=+\-@\t\r]/.test(text) ? `'${text}` : text;
      return `"${protectedText.replaceAll('"', '""')}"`;
    };
    const csvValue = [header, ...rows].map((row) => row.map(safeCell).join(',')).join('\r\n');
    const url = URL.createObjectURL(new Blob([csvValue], { type: 'text/csv;charset=utf-8' }));
    const link = document.createElement('a'); link.href = url; link.download = 'wifiscope-x-device-inventory.csv'; link.click(); URL.revokeObjectURL(url);
  }

  return <>
    <PageHeader eyebrow="PASSIVE INVENTORY · LOCAL SOURCES" title="Device inventory" description="Neighbor-cache entries and readable DHCP leases observed by this host." action={<div className="page-actions"><Button variant="secondary" onClick={exportCsv} disabled={!items.length}><Download size={15} /> Export CSV</Button>{user?.role === 'admin' && <Button onClick={() => void refreshInventory()} disabled={refreshing}>{refreshing ? <span className="button-spinner" /> : <RefreshCw size={15} />}{refreshing ? 'Refreshing…' : 'Refresh passive sources'}</Button>}</div>} />
    {message && <Notice tone="success">{message}</Notice>}
    {error && <ErrorState message={error} retry={() => void load(search)} />}
    <div className="inventory-summary"><div><span className="summary-icon"><Cpu size={17} /></span><b>{total}</b><span>stored observations</span></div><div><span className="summary-icon summary-icon-green"><ShieldCheck size={17} /></span><b>{items.filter((item) => item.online).length}</b><span>active neighbor states</span></div><span className="summary-source">Source: {source || 'local passive collection'}</span></div>
    <Panel className="inventory-panel">
      <PanelTitle title="Observed devices" subtitle="Hostname, hardware category, manufacturer and OS may be unavailable or estimated." action={<label className="search-input"><Search size={15} /><input type="search" placeholder="Search name, address or MAC" value={query} onChange={(event) => setQuery(event.target.value)} /><kbd>⌘ K</kbd></label>} />
      {loading ? <LoadingState label="Reading local inventory…" /> : <DeviceTable devices={items} onSelect={setSelected} />}
      <div className="table-bottom-note"><ShieldCheck size={14} /><span>{source || 'No passive inventory source reported.'} Device online state uses a kernel neighbor state, not an active probe.</span></div>
    </Panel>
    <div className="info-grid two-column"><Notice tone="info">No ping sweep or active discovery is performed. Lease-only records may be old and are not proof that a device is currently connected.</Notice><Notice tone="warning">No per-device bandwidth or router topology is inferred from host-interface counters.</Notice></div>
    <DeviceDrawer device={selected} onClose={() => setSelected(null)} onChanged={() => { void load(search); void refresh(); }} />
  </>;
}
