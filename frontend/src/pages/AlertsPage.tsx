import { useCallback, useEffect, useState } from 'react';
import { Bell, Check, Plus, Trash2 } from 'lucide-react';
import type { Alert, AlertRule } from '../types';
import { api } from '../services/api';
import { useAuth } from '../services/AuthContext';
import { useLive } from '../services/LiveContext';
import { Button, ErrorState, formatBytes, formatDate, LoadingState, Notice, PageHeader, Panel, PanelTitle } from '../components/ui';

type AlertResult = { items: Alert[]; rules: AlertRule[]; unacknowledged: number; note: string };

export function AlertsPage() {
  const { user } = useAuth();
  const { snapshot } = useLive();
  const [data, setData] = useState<AlertResult | null>(null);
  const [kind, setKind] = useState<'new_device' | 'rx_rate_bps' | 'tx_rate_bps'>('new_device');
  const [name, setName] = useState('');
  const [threshold, setThreshold] = useState('');
  const [interfaceFilter, setInterfaceFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try { setData(await api.get<AlertResult>('/alerts?limit=250')); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Alert data is unavailable.'); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  async function addRule(event: React.FormEvent) {
    event.preventDefault(); setSaving(true); setError(null); setMessage(null);
    const body: Record<string, unknown> = { name: name.trim() || (kind === 'new_device' ? 'New passive neighbor' : `${kind === 'rx_rate_bps' ? 'RX' : 'TX'} rate threshold`), kind, interface_filter: interfaceFilter || null };
    if (kind !== 'new_device') body.threshold_bps = Number(threshold);
    try {
      await api.post('/alerts/rules', body);
      setMessage('Alert rule created. It applies only to future observed events and real host-interface samples.');
      setName(''); setThreshold(''); await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not create the rule.'); }
    finally { setSaving(false); }
  }

  async function toggleRule(rule: AlertRule) {
    try { await api.patch(`/alerts/rules/${rule.id}`, { enabled: !rule.enabled }); await load(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not update rule.'); }
  }
  async function removeRule(rule: AlertRule) {
    try { await api.delete(`/alerts/rules/${rule.id}`); await load(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not remove rule.'); }
  }
  async function acknowledge(item: Alert, acknowledged: boolean) {
    try { await api.patch(`/alerts/${item.id}`, { acknowledged }); await load(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not update alert.'); }
  }

  const needsThreshold = kind !== 'new_device';
  const interfaces = snapshot?.network.interfaces || [];

  return <>
    <PageHeader eyebrow="RULE-DRIVEN · REAL OBSERVATIONS ONLY" title="Alerts & rules" description="Alerts are created only from enabled administrator rules and actual passive observations." />
    {message && <Notice tone="success">{message}</Notice>}{error && <ErrorState message={error} retry={() => void load()} />}
    <div className="alert-overview"><div className="alert-overview-icon"><Bell size={19} /></div><div><b>{data?.unacknowledged ?? 0} unacknowledged alert{(data?.unacknowledged ?? 0) === 1 ? '' : 's'}</b><p>{data?.note || 'Rules start disabled until an administrator configures them.'}</p></div></div>
    <div className="alerts-layout">
      <div className="alerts-main">
        <Panel><PanelTitle title="Recent alerts" subtitle="Acknowledge alerts to clear them from the open count." />
          {loading ? <LoadingState /> : data?.items.length ? <div className="alert-list">{data.items.map((item) => <article key={item.id} className={`alert-item ${item.acknowledged_at ? 'alert-item-ack' : ''}`}><span className={`alert-severity severity-${item.severity}`}>{item.severity}</span><div className="alert-item-content"><div className="alert-title-row"><b>{item.title}</b><span>{formatDate(item.occurred_at)}</span></div><p>{item.message}</p>{item.resource_id && <small>Observed resource: <code>{item.resource_id}</code></small>}{item.metric_value != null && <small>Measured: {formatBytes(item.metric_value, true)}</small>}</div>{user?.role === 'admin' && <button className="icon-action" onClick={() => void acknowledge(item, !item.acknowledged_at)} title={item.acknowledged_at ? 'Reopen alert' : 'Acknowledge'} aria-label={item.acknowledged_at ? 'Reopen alert' : 'Acknowledge alert'}><Check size={16} /></button>}</article>)}</div> : <div className="table-empty">No alerts have been generated. Create a rule to monitor future passive events or host-interface rates.</div>}
        </Panel>
      </div>
      <div className="alerts-side">
        {user?.role === 'admin' && <Panel><PanelTitle title="Create alert rule" subtitle="No backfill is performed; rules apply to future samples." /><form className="rule-form" onSubmit={addRule}><label>Rule type<select value={kind} onChange={(event) => setKind(event.target.value as typeof kind)}><option value="new_device">New passive neighbor</option><option value="rx_rate_bps">Host RX rate exceeds threshold</option><option value="tx_rate_bps">Host TX rate exceeds threshold</option></select></label><label>Rule name<input value={name} onChange={(event) => setName(event.target.value)} maxLength={100} placeholder={kind === 'new_device' ? 'New passive neighbor' : 'Interface rate alert'} /></label>{needsThreshold && <><label>Threshold (bytes per second)<input type="number" min="1" max="1000000000000" step="1" value={threshold} onChange={(event) => setThreshold(event.target.value)} required placeholder="e.g. 1250000" /></label><label>Interface filter<select value={interfaceFilter} onChange={(event) => setInterfaceFilter(event.target.value)}><option value="">All sampled interfaces</option>{interfaces.filter((item) => item.name !== 'lo').map((item) => <option key={item.name} value={item.name}>{item.name}</option>)}</select></label></>}<Button type="submit" disabled={saving || (needsThreshold && Number(threshold) <= 0)}>{saving ? <span className="button-spinner" /> : <Plus size={15} />}{saving ? 'Creating…' : 'Add rule'}</Button></form></Panel>}
        <Panel><PanelTitle title="Configured rules" subtitle="State and cooldown are applied by the backend sampler." />{loading ? <LoadingState /> : data?.rules.length ? <div className="rule-list">{data.rules.map((rule) => <div className="rule-item" key={rule.id}><div className="rule-item-main"><b>{rule.name}</b><small>{rule.kind === 'new_device' ? 'New passive neighbor' : `${rule.kind.startsWith('rx') ? 'RX' : 'TX'} threshold · ${formatBytes(rule.threshold_bps || 0, true)}${rule.interface_filter ? ` · ${rule.interface_filter}` : ''}`}</small><span className={rule.enabled ? 'rule-enabled' : 'rule-disabled'}>{rule.enabled ? 'Enabled' : 'Paused'} · {rule.cooldown_seconds}s cooldown</span></div>{user?.role === 'admin' && <div className="rule-controls"><button className="link-button" onClick={() => void toggleRule(rule)}>{rule.enabled ? 'Pause' : 'Enable'}</button><button className="icon-action danger-action" onClick={() => void removeRule(rule)} aria-label={`Delete ${rule.name}`} title="Delete rule"><Trash2 size={15} /></button></div>}</div>)}</div> : <div className="table-empty compact-empty">No rules configured.</div>}</Panel>
      </div>
    </div>
    <div className="info-grid two-column"><Notice tone="info">New-device rules only fire for a device that appears after the rule is created. The existing inventory is not retroactively alerted.</Notice><Notice tone="warning">Rate alerts measure the local host interface only. They do not represent an individual device or the full LAN.</Notice></div>
  </>;
}
