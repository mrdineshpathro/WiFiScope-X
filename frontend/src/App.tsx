import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthScreen } from './components/AuthScreen';
import { Layout } from './components/Layout';
import { useAuth, AuthProvider } from './services/AuthContext';
import { LiveProvider } from './services/LiveContext';
import { OverviewPage } from './pages/OverviewPage';
import { DevicesPage } from './pages/DevicesPage';
import { TrafficPage } from './pages/TrafficPage';
import { DnsPage } from './pages/DnsPage';
import { AlertsPage } from './pages/AlertsPage';
import { ReportsPage } from './pages/ReportsPage';
import { AssistantPage } from './pages/AssistantPage';
import { SettingsPage } from './pages/SettingsPage';
import { ErrorState } from './components/ui';

export function App() {
  return <AuthProvider><Root /></AuthProvider>;
}

function Root() {
  const { user, loading, error } = useAuth();
  if (loading) return <div className="auth-loading"><span className="spinner" /><p>Connecting to WiFiScope X…</p></div>;
  if (!user) return <><AuthScreen />{error && <div className="service-error"><ErrorState message={error} /></div>}</>;
  return <BrowserRouter><LiveProvider><Routes><Route element={<Layout />}><Route index element={<OverviewPage />} /><Route path="devices" element={<DevicesPage />} /><Route path="traffic" element={<TrafficPage />} /><Route path="dns" element={<DnsPage />} /><Route path="alerts" element={<AlertsPage />} /><Route path="reports" element={<ReportsPage />} /><Route path="assistant" element={<AssistantPage />} /><Route path="settings" element={<SettingsPage />} /><Route path="*" element={<Navigate to="/" replace />} /></Route></Routes></LiveProvider></BrowserRouter>;
}
