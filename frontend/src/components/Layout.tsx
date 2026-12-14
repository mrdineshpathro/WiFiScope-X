import { useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  Activity, Bell, ChevronDown, CircleHelp, Cpu, FileBarChart2, Gauge, Globe2,
  Menu, Radio, Settings, ShieldCheck, Sparkles, Wifi, X,
} from 'lucide-react';
import { useAuth } from '../services/AuthContext';
import { useLive } from '../services/LiveContext';

const links = [
  { to: '/', label: 'Overview', icon: Gauge, end: true },
  { to: '/devices', label: 'Device inventory', icon: Cpu },
  { to: '/traffic', label: 'Traffic analytics', icon: Activity },
  { to: '/dns', label: 'DNS analytics', icon: Globe2 },
  { to: '/alerts', label: 'Alerts & rules', icon: Bell },
  { to: '/reports', label: 'Reports', icon: FileBarChart2 },
  { to: '/assistant', label: 'Local assistant', icon: Sparkles },
  { to: '/settings', label: 'Settings', icon: Settings },
];

const pageTitles: Record<string, string> = {
  '/': 'Overview', '/devices': 'Device inventory', '/traffic': 'Traffic analytics',
  '/dns': 'Aggregate DNS', '/alerts': 'Alerts & rules', '/reports': 'Reports',
  '/assistant': 'Local assistant', '/settings': 'Settings',
};

export function Layout() {
  const { user, logout } = useAuth();
  const { connection, snapshot } = useLive();
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();
  const title = pageTitles[location.pathname] || 'Network intelligence';
  const openAlerts = snapshot?.open_alert_count || 0;

  function closeMenu() { setMobileOpen(false); }

  return (
    <div className="app-shell">
      {mobileOpen && <button className="mobile-scrim" aria-label="Close navigation" onClick={closeMenu} />}
      <aside className={`sidebar ${mobileOpen ? 'sidebar-open' : ''}`}>
        <div className="sidebar-brand"><span className="brand-mark"><Wifi size={20} /></span><span className="brand-name">WiFiScope <b>X</b><small>NETWORK INTELLIGENCE</small></span><button className="mobile-close" onClick={closeMenu} aria-label="Close navigation"><X size={19} /></button></div>
        <div className="workspace-label">WORKSPACE</div>
        <nav className="side-nav" aria-label="Primary navigation">
          {links.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end} onClick={closeMenu} className={({ isActive }) => `side-link ${isActive ? 'active' : ''}`}>
              <Icon size={18} strokeWidth={1.8} /><span>{label}</span>
              {label === 'Alerts & rules' && openAlerts > 0 && <em className="nav-count">{openAlerts}</em>}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-spacer" />
        <div className="scope-card"><div className="scope-card-icon"><ShieldCheck size={16} /></div><div><b>Privacy by default</b><span>Passive collection only</span></div><CircleHelp size={15} className="scope-help" /></div>
        <div className="sidebar-bottom"><div className="side-footer"><span>v2.0.0</span><span className="footer-dot" /><span>MIT</span><span className="footer-dot" /><span>Kali Linux</span></div><div className="edition-label">NETWORK INTELLIGENCE CENTER</div></div>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <button className="mobile-menu" onClick={() => setMobileOpen(true)} aria-label="Open navigation"><Menu size={20} /></button>
          <div className="breadcrumbs"><span>WiFiScope X</span><span className="crumb-slash">/</span><strong>{title}</strong></div>
          <div className="topbar-actions">
            <div className={`connection-pill connection-${connection}`}><span className="connection-dot" />{connection === 'live' ? 'Live updates' : connection === 'connecting' ? 'Connecting' : connection === 'reconnecting' ? 'Reconnecting' : 'Offline'}</div>
            <div className="user-menu"><span className="user-avatar">{(user?.display_name || user?.username || 'U').slice(0, 1).toUpperCase()}</span><span className="user-name">{user?.display_name || user?.username}<small>{user?.role === 'admin' ? 'Administrator' : 'Viewer'}</small></span><ChevronDown size={14} /><button className="user-logout" onClick={() => void logout()} title="Sign out">Sign out</button></div>
          </div>
        </header>
        <main className="page-content"><Outlet /></main>
        <footer className="app-footer"><span>WiFiScope X <b>·</b> Authorized Network Monitoring</span><span><Radio size={13} /> Data stays on this host by default</span></footer>
      </div>
    </div>
  );
}
