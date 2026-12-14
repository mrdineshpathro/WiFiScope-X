import { useCallback, useEffect, useState } from 'react';
import { Activity, Check, ExternalLink, Github, Instagram, KeyRound, RotateCw, Save, Shield, UserPlus, Users } from 'lucide-react';
import type { User } from '../types';
import { api } from '../services/api';
import { useAuth } from '../services/AuthContext';
import { useLive } from '../services/LiveContext';
import { Button, ErrorState, LoadingState, Notice, PageHeader, Panel, PanelTitle } from '../components/ui';

type Diagnostics = { overall: boolean; checks: Array<{ name: string; ok: boolean; detail: string }>; data_safety: string };
type SettingsData = {
  branding: { product: string; version: string; developer: string; edition: string; platform: string; license: string; github: string; instagram: string; support: string };
  monitoring: { sample_interval_seconds: number; inventory_interval_seconds: number; retention_days: number };
  timezone: string;
  database: { dialect: string; integrity: string };
  remote_access: { enabled: boolean; bind_host: string; note: string };
  privacy: Record<string, string>;
  optional: { ollama_enabled: boolean; ollama_model: string | null; redis_enabled: boolean; redis_status: string };
};

export function SettingsPage() {
  const { user } = useAuth();
  const { refresh } = useLive();
  const [data, setData] = useState<SettingsData | null>(null);
  const [diagnostics, setDiagnostics] = useState<Diagnostics | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sample, setSample] = useState(5);
  const [inventory, setInventory] = useState(60);
  const [retention, setRetention] = useState(90);
  const [timezone, setTimezone] = useState('Asia/Kolkata');
  const [savingTimezone, setSavingTimezone] = useState(false);
  const [newUsername, setNewUsername] = useState('');
  const [newName, setNewName] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [newRole, setNewRole] = useState<'admin' | 'viewer'>('viewer');
  const [currentPassword, setCurrentPassword] = useState('');
  const [nextPassword, setNextPassword] = useState('');
  const [busyUser, setBusyUser] = useState(false);
  const [busyPassword, setBusyPassword] = useState(false);

  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const settings = await api.get<SettingsData>('/settings');
      setData(settings);
      setSample(settings.monitoring.sample_interval_seconds);
      setInventory(settings.monitoring.inventory_interval_seconds);
      setRetention(settings.monitoring.retention_days);
      setTimezone(settings.timezone);
      if (user?.role === 'admin') {
        const [diagnosticResult, userResult] = await Promise.all([
          api.get<Diagnostics>('/diagnostics'),
          api.get<{ items: User[] }>('/auth/users'),
        ]);
        setDiagnostics(diagnosticResult); setUsers(userResult.items);
      }
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Settings could not be loaded.'); }
    finally { setLoading(false); }
  }, [user?.role]);
  useEffect(() => { void load(); }, [load]);

  async function saveMonitoring(event: React.FormEvent) {
    event.preventDefault(); setSaving(true); setError(null); setMessage(null);
    try {
      const result = await api.patch<{ monitoring: SettingsData['monitoring'] }>('/settings/monitoring', {
        sample_interval_seconds: Number(sample), inventory_interval_seconds: Number(inventory), retention_days: Number(retention),
      });
      setSample(result.monitoring.sample_interval_seconds); setInventory(result.monitoring.inventory_interval_seconds); setRetention(result.monitoring.retention_days);
      setMessage('Monitoring intervals and local time-series retention were updated.'); await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Settings could not be saved.'); }
    finally { setSaving(false); }
  }

  async function saveTimezone(event: React.FormEvent) {
    event.preventDefault(); setSavingTimezone(true); setError(null); setMessage(null);
    try {
      const result = await api.patch<{ timezone: string }>('/settings/timezone', { timezone: timezone.trim() });
      setTimezone(result.timezone);
      try { window.localStorage.setItem('wifiscope.display-timezone', result.timezone); }
      catch { /* Browser storage may be disabled; live snapshots also carry the display timezone. */ }
      setMessage(`Date and time display now uses ${result.timezone}. Stored event timestamps remain UTC.`);
      await Promise.all([load(), refresh()]);
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Timezone could not be saved.'); }
    finally { setSavingTimezone(false); }
  }

  async function createUser(event: React.FormEvent) {
    event.preventDefault(); setBusyUser(true); setError(null); setMessage(null);
    try {
      await api.post('/auth/users', { username: newUsername, display_name: newName, password: newPassword, role: newRole });
      setNewUsername(''); setNewName(''); setNewPassword(''); setNewRole('viewer');
      setMessage('Account created. Share the initial password through a separate secure channel.'); await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Account could not be created.'); }
    finally { setBusyUser(false); }
  }

  async function updateUser(target: User, patch: { role?: 'admin' | 'viewer'; active?: boolean }) {
    setError(null); setMessage(null);
    try { await api.patch(`/auth/users/${target.id}`, patch); setMessage(`Account ${target.username} updated.`); await load(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Account could not be updated.'); }
  }

  async function changePassword(event: React.FormEvent) {
    event.preventDefault(); setBusyPassword(true); setError(null); setMessage(null);
    try {
      await api.patch('/auth/password', { current_password: currentPassword, new_password: nextPassword });
      setCurrentPassword(''); setNextPassword(''); setMessage('Password changed. Other active sessions were revoked.');
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Password could not be changed.'); }
    finally { setBusyPassword(false); }
  }

  if (loading && !data) return <><PageHeader eyebrow="ADMINISTRATION · LOCAL CONFIGURATION" title="Settings" description="Runtime controls, privacy posture and account access." /><LoadingState label="Loading backend settings…" /></>;

  return <>
    <PageHeader eyebrow="ADMINISTRATION · LOCAL CONFIGURATION" title="Settings" description="Configure measured collection, review system status, and manage authenticated accounts." action={<Button variant="secondary" onClick={() => void load()}><RotateCw size={15} /> Refresh</Button>} />
    {message && <Notice tone="success">{message}</Notice>}{error && <ErrorState message={error} retry={() => void load()} />}
    <div className="settings-top-grid">
      <Panel><PanelTitle title="Product & edition" subtitle="Current build metadata" /><div className="brand-info"><div className="brand-info-logo">W<span>×</span></div><div><b>{data?.branding.product} <span>{data?.branding.version}</span></b><small>{data?.branding.edition}</small><small>Developer {data?.branding.developer} · {data?.branding.platform} · {data?.branding.license}</small></div></div><div className="brand-links"><a href={data?.branding.github} target="_blank" rel="noreferrer"><Github size={14} /> GitHub <ExternalLink size={12} /></a><a href={data?.branding.instagram} target="_blank" rel="noreferrer"><Instagram size={14} /> Instagram <ExternalLink size={12} /></a><a href={data?.branding.support} target="_blank" rel="noreferrer">Support <ExternalLink size={12} /></a></div></Panel>
      <Panel><PanelTitle title="Security posture" subtitle="Defaults currently applied" /><div className="security-checks"><CheckLine label="Password-authenticated sessions" detail="HttpOnly · SameSite strict" /><CheckLine label="First-run setup" detail="Local loopback only" /><CheckLine label="Remote access" detail={data?.remote_access.enabled ? `Explicitly enabled · ${data.remote_access.bind_host}` : 'Disabled · loopback bind'} /><CheckLine label="DNS and device attribution" detail="Aggregate DNS only · no device DNS" /><CheckLine label="Command execution API" detail="Not exposed" /></div></Panel>
    </div>
    {user?.role === 'admin' && <Panel className="monitoring-settings-panel"><PanelTitle title="Display timezone" subtitle="Shared application display preference; stored event times remain UTC." /><form className="settings-fields" onSubmit={saveTimezone}><label>IANA timezone <span>Examples: Asia/Kolkata, UTC, Europe/London</span><input type="text" value={timezone} onChange={(event) => setTimezone(event.target.value)} maxLength={64} required /></label><div className="settings-save"><span>Timezone labels are applied in the browser. Backend timestamps remain UTC and include this display timezone as metadata.</span><Button type="submit" disabled={savingTimezone}>{savingTimezone ? <span className="button-spinner" /> : <Save size={15} />}{savingTimezone ? 'Saving…' : 'Save timezone'}</Button></div></form></Panel>}
    {user?.role === 'admin' && <Panel className="monitoring-settings-panel"><PanelTitle title="Monitoring & retention" subtitle="Changes are stored in the local database and take effect without a restart." /><form className="settings-fields" onSubmit={saveMonitoring}><label>Host counter sample interval <span>seconds · 1–60</span><input type="number" min="1" max="60" value={sample} onChange={(event) => setSample(Number(event.target.value))} required /></label><label>Passive inventory refresh <span>seconds · 15–3600</span><input type="number" min="15" max="3600" value={inventory} onChange={(event) => setInventory(Number(event.target.value))} required /></label><label>Time-series retention <span>days · 1–3650</span><input type="number" min="1" max="3650" value={retention} onChange={(event) => setRetention(Number(event.target.value))} required /></label><div className="settings-save"><span>Devices remain until reviewed separately. Expired DNS, samples, and audit history are pruned by policy.</span><Button type="submit" disabled={saving}>{saving ? <span className="button-spinner" /> : <Save size={15} />}{saving ? 'Saving…' : 'Save monitoring settings'}</Button></div></form></Panel>}
    <div className="settings-two-col">
      <Panel><PanelTitle title="Runtime diagnostics" subtitle="Checks are read-only except for an audit record of the diagnostic run." action={diagnostics && <span className={`status-chip ${diagnostics.overall ? 'status-chip-ok' : 'status-chip-muted'}`}>{diagnostics.overall ? 'Core ready' : 'Review checks'}</span>} />
        {user?.role !== 'admin' ? <Notice tone="info">Runtime diagnostics are available to an administrator only.</Notice> : diagnostics ? <><div className="diagnostic-list">{diagnostics.checks.map((check) => <div key={check.name}><span className={`diagnostic-icon ${check.ok ? 'diagnostic-ok' : 'diagnostic-muted'}`}>{check.ok ? <Check size={13} /> : <Activity size={13} />}</span><span><b>{check.name}</b><small>{check.detail}</small></span><em>{check.ok ? 'Ready' : 'Unavailable'}</em></div>)}</div><p className="diagnostic-footnote">{diagnostics.data_safety}</p></> : <LoadingState label="Running diagnostics…" />}
      </Panel>
      <Panel><PanelTitle title="Optional services & capabilities" subtitle="The app reports unavailable capabilities honestly." /><div className="optional-list"><div><span className="optional-service-icon"><DatabaseIcon /></span><span><b>Database</b><small>{data?.database.dialect?.toUpperCase()} · {data?.database.integrity}</small></span><em>Active</em></div><div><span className="optional-service-icon"><Activity size={16} /></span><span><b>Redis event bus</b><small>{data?.optional.redis_status || 'disabled'} · invalidation signals only</small></span><em>{data?.optional.redis_enabled ? 'Optional' : 'Disabled'}</em></div><div><span className="optional-service-icon"><Shield size={16} /></span><span><b>Router adapters</b><small>No vendor API adapter is configured</small></span><em>Unavailable</em></div><div><span className="optional-service-icon"><Activity size={16} /></span><span><b>Ollama assistant</b><small>{data?.optional.ollama_enabled ? `${data.optional.ollama_model} · local only` : 'Disabled by default'}</small></span><em>{data?.optional.ollama_enabled ? 'Enabled' : 'Optional'}</em></div></div></Panel>
    </div>
    <Panel className="account-panel"><PanelTitle title="Account security" subtitle={`Signed in as ${user?.username} · ${user?.role}`} /><form className="password-change-form" onSubmit={changePassword}><label>Current password<input type="password" autoComplete="current-password" minLength={1} maxLength={128} value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} required /></label><label>New password <span>14–128 characters</span><input type="password" autoComplete="new-password" minLength={14} maxLength={128} value={nextPassword} onChange={(event) => setNextPassword(event.target.value)} required /></label><Button type="submit" variant="secondary" disabled={busyPassword}>{busyPassword ? <span className="button-spinner" /> : <KeyRound size={15} />}{busyPassword ? 'Updating…' : 'Change password'}</Button></form></Panel>
    {user?.role === 'admin' && <div className="settings-two-col user-management-grid">
      <Panel><PanelTitle title="User accounts" subtitle="Role changes and deactivation revoke that account’s sessions." action={<span className="subtle-count"><Users size={14} /> {users.length} account{users.length === 1 ? '' : 's'}</span>} />
        <div className="user-list">{users.map((account) => <div className="user-row" key={account.id}><span className="user-avatar">{account.display_name.slice(0, 1).toUpperCase()}</span><span className="user-row-info"><b>{account.display_name}</b><small>@{account.username} · {account.active ? 'Active' : 'Disabled'}</small></span><select value={account.role} onChange={(event) => void updateUser(account, { role: event.target.value as 'admin' | 'viewer' })} aria-label={`Role for ${account.username}`}><option value="admin">Admin</option><option value="viewer">Viewer</option></select><button className={`account-toggle ${account.active ? 'account-active' : ''}`} onClick={() => void updateUser(account, { active: !account.active })} aria-label={`${account.active ? 'Disable' : 'Enable'} ${account.username}`}>{account.active ? 'Disable' : 'Enable'}</button></div>)}</div>
      </Panel>
      <Panel><PanelTitle title="Add an account" subtitle="New users receive an authenticated browser session after signing in." /><form className="new-user-form" onSubmit={createUser}><label>Username<input value={newUsername} onChange={(event) => setNewUsername(event.target.value)} minLength={3} maxLength={64} pattern="[A-Za-z0-9][A-Za-z0-9_.-]*" required /></label><label>Display name<input value={newName} onChange={(event) => setNewName(event.target.value)} maxLength={128} required /></label><label>Temporary password <span>14 characters minimum</span><input type="password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} minLength={14} maxLength={128} required /></label><label>Role<select value={newRole} onChange={(event) => setNewRole(event.target.value as 'admin' | 'viewer')}><option value="viewer">Viewer · read-only</option><option value="admin">Administrator</option></select></label><Button type="submit" disabled={busyUser}>{busyUser ? <span className="button-spinner" /> : <UserPlus size={15} />}{busyUser ? 'Creating…' : 'Create account'}</Button></form></Panel>
    </div>}
    <div className="settings-info-row"><Notice tone="warning">Back up the SQLite file using <code>backup.sh</code> while the service is running; stop the service before <code>restore.sh</code>. PostgreSQL backups use the standard <code>pg_dump</code>/<code>pg_restore</code> tools.</Notice><Notice tone="info">Remote access stays disabled by default. If you explicitly bind beyond loopback, finish first-run setup locally, restrict allowed hosts, and use a trusted VPN or HTTPS reverse proxy.</Notice></div>
  </>;
}

function CheckLine({ label, detail }: { label: string; detail: string }) {
  return <div className="security-check-line"><span className="check-dot"><Check size={12} /></span><span><b>{label}</b><small>{detail}</small></span></div>;
}

function DatabaseIcon() { return <span className="db-icon">DB</span>; }
