import { useEffect, useState } from 'react';
import { ArrowUpRight, ExternalLink, Pencil, X } from 'lucide-react';
import type { Device } from '../types';
import { api } from '../services/api';
import { useAuth } from '../services/AuthContext';
import { Button, formatDate, Notice } from './ui';

type Detail = { device: Device; topology: { available: boolean; reason: string } };

export function DeviceDrawer({ device, onClose, onChanged }: { device: Device | null; onClose: () => void; onChanged: () => void }) {
  const { user } = useAuth();
  const [detail, setDetail] = useState<Detail | null>(null);
  const [alias, setAlias] = useState('');
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    let alive = true;
    setDetail(null);
    setEditing(false);
    setError(null);
    setSaved(false);
    if (device) {
      api.get<Detail>(`/devices/${encodeURIComponent(device.id)}`).then((result) => {
        if (alive) { setDetail(result); setAlias(result.device.alias || ''); }
      }).catch((reason) => { if (alive) setError(reason instanceof Error ? reason.message : 'Device details are unavailable.'); });
    }
    return () => { alive = false; };
  }, [device]);

  if (!device) return null;
  const current = detail?.device || device;
  const title = current.alias || current.hostname || current.mac || current.id;

  async function saveAlias(event: React.FormEvent) {
    event.preventDefault();
    if (!current) return;
    setBusy(true); setError(null); setSaved(false);
    try {
      await api.patch(`/devices/${encodeURIComponent(current.id)}`, { alias: alias.trim() || null });
      setEditing(false); setSaved(true); onChanged();
      const fresh = await api.get<Detail>(`/devices/${encodeURIComponent(current.id)}`);
      setDetail(fresh); setAlias(fresh.device.alias || '');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Alias could not be saved.');
    } finally { setBusy(false); }
  }

  return <>
    <button className="drawer-backdrop" aria-label="Close device details" onClick={onClose} />
    <aside className="device-drawer" role="dialog" aria-modal="true" aria-label="Device details">
      <div className="drawer-header"><div><span className="eyebrow">PASSIVE INVENTORY RECORD</span><h2>{title}</h2></div><button className="icon-button" onClick={onClose} aria-label="Close"><X size={19} /></button></div>
      <div className="drawer-scroll">
        {error && <Notice tone="warning">{error}</Notice>}
        {saved && <Notice tone="success">Display alias updated.</Notice>}
        <div className="drawer-state-row"><span className={`state-badge ${current.online ? 'state-online' : 'state-quiet'}`}>{current.online ? <><span className="tiny-dot" />Online neighbor</> : 'Lease / unknown'}</span><span className="source-chip">{current.source.replaceAll('_', ' ')}</span></div>
        {user?.role === 'admin' && <div className="alias-box"><div className="alias-box-head"><span><Pencil size={15} /> Local display alias</span>{!editing && <button className="link-button" onClick={() => setEditing(true)}>{current.alias ? 'Edit' : 'Set alias'}</button>}</div>{editing ? <form className="alias-form" onSubmit={saveAlias}><input value={alias} onChange={(event) => setAlias(event.target.value)} maxLength={128} placeholder="Optional friendly name" autoFocus /><div><Button type="submit" disabled={busy}>{busy ? 'Saving…' : 'Save alias'}</Button><Button type="button" variant="quiet" onClick={() => { setEditing(false); setAlias(current.alias || ''); }}>Cancel</Button></div></form> : <p>{current.alias || 'No alias set. Device details remain based on observed sources.'}</p>}</div>}
        <div className="detail-section"><h3>Identity</h3><DetailRow label="Hostname" value={current.hostname || 'Not reported'} /><DetailRow label="MAC address" value={current.mac || 'Not available'} mono /><DetailRow label="Device ID" value={current.id} mono /><DetailRow label="Connection type" value={current.connection_type} /><DetailRow label="Neighbor state" value={current.neighbor_state || 'Unknown'} /></div>
        <div className="detail-section"><h3>Addresses <span>{current.addresses.length}</span></h3>{current.addresses.length ? current.addresses.map((row) => <DetailRow key={`${row.address}-${row.interface}`} label={`IPv${row.family}${row.interface ? ` · ${row.interface}` : ''}`} value={row.address} mono />) : <p className="muted-copy">No address is available in passive sources.</p>}</div>
        <div className="detail-section"><h3>Observation</h3><DetailRow label="First observed" value={formatDate(current.first_seen)} /><DetailRow label="Last observed" value={formatDate(current.last_seen)} /><DetailRow label="Manufacturer" value={current.manufacturer_estimated || 'Unknown / not resolved'} /><DetailRow label="Category" value={`${current.category_estimated} · estimated`} /><DetailRow label="Operating system" value={`${current.os_estimated} · estimated`} /></div>
        <div className="detail-section"><h3>Traffic & topology</h3><div className="unavailable-callout"><b>Per-device traffic unavailable</b><p>{current.bandwidth_scope}. Host counters are not apportioned to devices.</p></div><div className="unavailable-callout"><b>No topology data</b><p>{detail?.topology.reason || 'No authorized router topology source is configured; links are not inferred.'}</p></div></div>
        <p className="drawer-footnote"><ArrowUpRight size={13} /> Device state reflects passive neighbor/lease observations; no active probe is performed.</p>
        <a className="drawer-doc-link" href="https://github.com/mrdineshpathro/WiFiScope-X" target="_blank" rel="noreferrer">Project documentation <ExternalLink size={13} /></a>
      </div>
    </aside>
  </>;
}

function DetailRow({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return <div className="detail-row"><span>{label}</span><b className={mono ? 'mono' : ''}>{value}</b></div>;
}
