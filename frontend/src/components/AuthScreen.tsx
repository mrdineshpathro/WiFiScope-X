import { useState } from 'react';
import { Activity, ArrowRight, Eye, EyeOff, LockKeyhole, ShieldCheck, Wifi } from 'lucide-react';
import { useAuth } from '../services/AuthContext';

export function AuthScreen() {
  const { loading, setupRequired, login, setup, error, clearError } = useAuth();
  const [username, setUsername] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    clearError();
    setLocalError(null);
    if (setupRequired && password !== confirm) {
      setLocalError('The passwords do not match.');
      return;
    }
    setBusy(true);
    try {
      if (setupRequired) await setup(username, displayName, password);
      else await login(username, password);
    } catch (reason) {
      setLocalError(reason instanceof Error ? reason.message : 'Authentication failed.');
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return <main className="auth-loading"><div className="spinner" /><p>Connecting to the local WiFiScope X service…</p></main>;
  }

  return (
    <main className="auth-shell">
      <div className="auth-visual">
        <div className="auth-grid" />
        <div className="auth-brand"><span className="brand-mark"><Wifi size={21} /></span><span>WiFiScope <b>X</b></span></div>
        <div className="auth-visual-copy">
          <span className="eyebrow light"><Activity size={14} /> NETWORK INTELLIGENCE CENTER</span>
          <h1>Know your network.<br /><span>Respect its boundaries.</span></h1>
          <p>Private, passive visibility for networks you own or are explicitly authorized to administer.</p>
        </div>
        <div className="auth-visual-foot"><ShieldCheck size={16} /> Local-first by design <span /> No packet capture</div>
      </div>
      <div className="auth-form-side">
        <div className="auth-form-wrap">
          <div className="auth-mini-brand"><span className="brand-mark"><Wifi size={18} /></span> WiFiScope <b>X</b></div>
          <div className="auth-heading">
            <span className="eyebrow">{setupRequired ? 'FIRST-RUN SETUP' : 'SECURE WORKSPACE'}</span>
            <h2>{setupRequired ? 'Create your administrator' : 'Welcome back'}</h2>
            <p>{setupRequired ? 'This account manages local monitoring, users, alert rules, and reports.' : 'Sign in to view authorized network telemetry.'}</p>
          </div>
          {setupRequired && <div className="auth-notice"><LockKeyhole size={16} /><span>Initial setup is available only from the loopback browser on this host.</span></div>}
          <form className="auth-form" onSubmit={submit}>
            {setupRequired && <label>Display name<input value={displayName} onChange={(event) => setDisplayName(event.target.value)} autoComplete="name" required maxLength={128} placeholder="Network administrator" /></label>}
            <label>Username<input value={username} onChange={(event) => setUsername(event.target.value)} autoComplete="username" required minLength={3} maxLength={64} placeholder="admin" /></label>
            <label>Password<div className="password-control"><input type={showPassword ? 'text' : 'password'} value={password} onChange={(event) => setPassword(event.target.value)} autoComplete={setupRequired ? 'new-password' : 'current-password'} required minLength={setupRequired ? 14 : 1} maxLength={128} placeholder={setupRequired ? 'At least 14 characters' : 'Your password'} /><button type="button" className="password-toggle" onClick={() => setShowPassword((value) => !value)} aria-label={showPassword ? 'Hide password' : 'Show password'}>{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></div></label>
            {setupRequired && <label>Confirm password<input type="password" value={confirm} onChange={(event) => setConfirm(event.target.value)} autoComplete="new-password" required minLength={14} maxLength={128} /></label>}
            {(localError || error) && <div className="form-error" role="alert">{localError || error}</div>}
            <button className="button button-primary auth-submit" disabled={busy} type="submit">{busy ? <><span className="button-spinner" /> Working…</> : <>{setupRequired ? 'Create administrator' : 'Sign in'} <ArrowRight size={17} /></>}</button>
          </form>
          {setupRequired && <p className="auth-password-note">Use a unique passphrase. Only a salted scrypt hash is stored locally.</p>}
          <div className="auth-meta"><span>WiFiScope X 2.0.0</span><span>MIT · Kali Linux</span></div>
        </div>
      </div>
    </main>
  );
}
