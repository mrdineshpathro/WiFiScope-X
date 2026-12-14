import { useCallback, useEffect, useState } from 'react';
import { Download, FileBarChart2, FileJson, FileSpreadsheet, Globe, RefreshCw } from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../services/AuthContext';
import { Button, ErrorState, formatBytes, formatDate, LoadingState, Notice, PageHeader, Panel, PanelTitle } from '../components/ui';

type HistoryItem = { id: string; format: string; filename: string; generated_at: string; byte_length: number; records_included: number };
const formats = [{ value: 'json', label: 'JSON', icon: FileJson, info: 'Structured data' }, { value: 'csv', label: 'CSV', icon: FileSpreadsheet, info: 'Tabular export' }, { value: 'html', label: 'HTML', icon: Globe, info: 'Readable report' }];

export function ReportsPage() {
  const { user } = useAuth();
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try { const data = await api.get<{ items: HistoryItem[] }>('/reports/history'); setHistory(data.items); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Report history is unavailable.'); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  async function create(format: string) {
    setCreating(format); setError(null); setMessage(null);
    try {
      const { blob, filename } = await api.download('/reports', { format });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a'); anchor.href = url; anchor.download = filename; anchor.click();
      URL.revokeObjectURL(url);
      setMessage(`${filename} downloaded. The report contains current authorized, locally stored data.`);
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Report generation failed.'); }
    finally { setCreating(null); }
  }

  return <>
    <PageHeader eyebrow="DATA-BACKED · ADMIN-GENERATED" title="Reports" description="Generate a point-in-time export from actual network state and stored samples." action={<Button variant="secondary" onClick={() => void load()}><RefreshCw size={15} /> Refresh history</Button>} />
    {message && <Notice tone="success">{message}</Notice>}{error && <ErrorState message={error} retry={() => void load()} />}
    <Panel className="report-create-panel"><PanelTitle title="Create a report" subtitle="Network configuration, passive inventory, host counters, aggregate DNS, alerts and explicit limitations." />
      {user?.role === 'admin' ? <div className="report-format-grid">{formats.map(({ value, label, icon: Icon, info }) => <button className="report-format-card" key={value} onClick={() => void create(value)} disabled={creating !== null}><span className="report-format-icon"><Icon size={20} /></span><b>{label}</b><small>{info}</small><span className="report-download">{creating === value ? <><span className="button-spinner" /> Generating…</> : <><Download size={14} /> Generate & download</>}</span></button>)}</div> : <Notice tone="info">Only administrators can generate reports. Viewers may see the local report history.</Notice>}
      <div className="report-scope-note"><FileBarChart2 size={15} />PDF/XLSX export is not included in V3.0.0; supported download formats are JSON, CSV and HTML.</div>
    </Panel>
    <Panel><PanelTitle title="Recent report history" subtitle="Audit metadata only; generated files are downloaded to your browser and not retained by the backend." />{loading ? <LoadingState /> : history.length ? <div className="table-scroll"><table className="data-table"><thead><tr><th>FILE</th><th>FORMAT</th><th>GENERATED</th><th>RECORDS</th><th>SIZE</th></tr></thead><tbody>{history.map((row) => <tr key={row.id}><td className="report-filename">{row.filename}</td><td><span className="format-chip">{row.format.toUpperCase()}</span></td><td>{formatDate(row.generated_at)}</td><td>{row.records_included.toLocaleString()}</td><td>{formatBytes(row.byte_length)}</td></tr>)}</tbody></table></div> : <div className="table-empty">No report has been generated yet.</div>}</Panel>
    <Notice tone="warning">Exports can contain private local addresses, device identifiers and aggregate DNS names. Protect downloaded reports and share them only with authorized recipients.</Notice>
  </>;
}
