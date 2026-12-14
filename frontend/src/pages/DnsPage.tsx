import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, FileUp, Globe2, Info, LockKeyhole } from 'lucide-react';
import type { DomainAggregate } from '../types';
import { api } from '../services/api';
import { useAuth } from '../services/AuthContext';
import { Button, ErrorState, formatDate, LoadingState, Notice, PageHeader, Panel, PanelTitle } from '../components/ui';

type DnsResponse = { items: DomainAggregate[]; total_aggregate_rows: number; scope: string; automatic_source_configured: boolean; visibility_note: string };

export function DnsPage() {
  const { user } = useAuth();
  const [data, setData] = useState<DnsResponse | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try { setData(await api.get<DnsResponse>('/dns?limit=250')); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Aggregate DNS data is unavailable.'); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  async function importCsv(event: React.FormEvent) {
    event.preventDefault();
    if (!file) { setError('Choose a locally exported Pi-hole CSV first.'); return; }
    const form = new FormData(); form.set('file', file);
    setUploading(true); setError(null); setMessage(null);
    try {
      const result = await api.post<{ imported_rows: number; skipped_rows: number; stored_scope: string }>('/dns/import-pihole', form);
      setMessage(`${result.imported_rows} rows aggregated; ${result.skipped_rows} malformed or header rows skipped. Client columns were discarded.`);
      setFile(null);
      const input = document.getElementById('pihole-file') as HTMLInputElement | null;
      if (input) input.value = '';
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'DNS import failed.'); }
    finally { setUploading(false); }
  }

  return <>
    <PageHeader eyebrow="AGGREGATE-ONLY · ADMIN-INITIATED SOURCES" title="DNS analytics" description="Domain-level query counts from a locally exported, administrator-authorized resolver CSV." />
    <div className="dns-scope-banner"><div className="dns-scope-icon"><LockKeyhole size={18} /></div><div><b>Aggregate DNS is the only supported view</b><p>No client IP, device ID, or individual DNS attribution is accepted or stored. No source is read automatically.</p></div></div>
    {message && <Notice tone="success">{message}</Notice>}
    {error && <ErrorState message={error} retry={() => void load()} />}
    <div className="dns-metrics"><div className="dns-metric"><span>AGGREGATE ROWS</span><b>{data?.total_aggregate_rows ?? '—'}</b><small>Hourly domain/source buckets</small></div><div className="dns-metric"><span>DOMAINS IN VIEW</span><b>{data?.items.length ?? '—'}</b><small>Top domain aggregates returned</small></div><div className="dns-metric"><span>AUTOMATIC SOURCE</span><b>Not configured</b><small>Imports require an admin action</small></div></div>
    <Panel className="dns-table-panel"><PanelTitle title="Aggregate query counts" subtitle="Domain categories are estimated from public suffix patterns; they are not user intent." />
      {loading ? <LoadingState label="Loading stored aggregate DNS counts…" /> : data?.items.length ? <div className="table-scroll"><table className="data-table"><thead><tr><th>DOMAIN</th><th>CATEGORY · ESTIMATED</th><th>QUERIES</th><th>SUCCESS</th><th>FAILED</th><th>BLOCKED</th><th>LAST SEEN</th></tr></thead><tbody>{data.items.map((row) => <tr key={`${row.domain}-${row.category}`}><td className="mono domain-cell">{row.domain}</td><td><span className="category-chip">{row.category.replaceAll('_', ' ')}</span></td><td><b>{row.request_count.toLocaleString()}</b></td><td>{row.success_count.toLocaleString()}</td><td>{row.failed_count.toLocaleString()}</td><td>{row.blocked_count.toLocaleString()}</td><td>{formatDate(row.last_seen)}</td></tr>)}</tbody></table></div> : <div className="table-empty">No aggregate DNS rows are stored. Import an authorized local Pi-hole CSV to populate this table.</div>}
    </Panel>
    <div className="dns-lower-grid">
      <Panel><PanelTitle title="Import an authorized Pi-hole export" subtitle="The file is parsed in memory and is not saved to disk." />
        {user?.role === 'admin' ? <form className="import-form" onSubmit={importCsv}><label className="file-drop"><input id="pihole-file" type="file" accept=".csv,text/csv" onChange={(event) => setFile(event.target.files?.[0] || null)} /><FileUp size={22} /><b>{file?.name || 'Choose a CSV file'}</b><span>Up to 5 MiB · timestamp, query, type, status, …</span></label><Button type="submit" disabled={!file || uploading}>{uploading ? <span className="button-spinner" /> : <FileUp size={15} />}{uploading ? 'Aggregating…' : 'Import aggregate rows'}</Button><small>All columns after query status are discarded. Malformed rows are skipped.</small></form> : <Notice tone="info">Only an administrator can import a DNS CSV. Viewers can read the aggregate results.</Notice>}
      </Panel>
      <Panel className="dns-limitations"><PanelTitle title="Interpretation limits" subtitle="Visibility is incomplete by design and by protocol." /><ul><li><AlertTriangle size={15} /> A DNS query is not proof that a person visited a website.</li><li><Info size={15} /> VPNs, encrypted DNS (DoH/DoT), caching and split-horizon resolvers can reduce visibility.</li><li><Globe2 size={15} /> Domain category labels are rough suffix matches and may be unknown.</li><li><LockKeyhole size={15} /> No per-device DNS attribution or encrypted-DNS bypass is performed.</li></ul><p>Only monitor a resolver and network you are explicitly authorized to administer.</p></Panel>
    </div>
  </>;
}
