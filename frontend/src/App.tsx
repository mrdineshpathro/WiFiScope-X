import { lazy, Suspense } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthScreen } from './components/AuthScreen';
import { Layout } from './components/Layout';
import { useAuth, AuthProvider } from './services/AuthContext';
import { LiveProvider } from './services/LiveContext';
import { ErrorState } from './components/ui';

const OverviewPage = lazy(() => import('./pages/OverviewPage').then(({ OverviewPage: Page }) => ({ default: Page })));
const DevicesPage = lazy(() => import('./pages/DevicesPage').then(({ DevicesPage: Page }) => ({ default: Page })));
const TrafficPage = lazy(() => import('./pages/TrafficPage').then(({ TrafficPage: Page }) => ({ default: Page })));
const DnsPage = lazy(() => import('./pages/DnsPage').then(({ DnsPage: Page }) => ({ default: Page })));
const AlertsPage = lazy(() => import('./pages/AlertsPage').then(({ AlertsPage: Page }) => ({ default: Page })));
const ReportsPage = lazy(() => import('./pages/ReportsPage').then(({ ReportsPage: Page }) => ({ default: Page })));
const AssistantPage = lazy(() => import('./pages/AssistantPage').then(({ AssistantPage: Page }) => ({ default: Page })));
const SettingsPage = lazy(() => import('./pages/SettingsPage').then(({ SettingsPage: Page }) => ({ default: Page })));

export function App() {
  return <AuthProvider><Root /></AuthProvider>;
}

function Root() {
  const { user, loading, error } = useAuth();
  if (loading) return <div className="auth-loading"><span className="spinner" /><p>Connecting to WiFiScope X…</p></div>;
  if (!user) return <><AuthScreen />{error && <div className="service-error"><ErrorState message={error} /></div>}</>;
  return <BrowserRouter><LiveProvider><Suspense fallback={<div className="loading-state"><span className="spinner" />Loading browser module…</div>}><Routes><Route element={<Layout />}><Route index element={<OverviewPage />} /><Route path="devices" element={<DevicesPage />} /><Route path="traffic" element={<TrafficPage />} /><Route path="dns" element={<DnsPage />} /><Route path="alerts" element={<AlertsPage />} /><Route path="reports" element={<ReportsPage />} /><Route path="assistant" element={<AssistantPage />} /><Route path="settings" element={<SettingsPage />} /><Route path="*" element={<Navigate to="/" replace />} /></Route></Routes></Suspense></LiveProvider></BrowserRouter>;
}
