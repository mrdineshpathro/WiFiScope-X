import { useMemo } from 'react';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { Sample } from '../types';
import { formatBytes } from './ui';

export function TrafficChart({ samples, compact = false }: { samples: Sample[]; compact?: boolean }) {
  const data = useMemo(() => samples.map((row) => ({
    time: new Date(row.captured_at * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: compact ? undefined : '2-digit' }),
    rx: Math.max(0, row.rx_bytes_per_second),
    tx: Math.max(0, row.tx_bytes_per_second),
    interface: row.interface,
  })), [samples, compact]);
  if (!samples.length) return <div className={`chart-empty ${compact ? 'chart-empty-compact' : ''}`}><span className="chart-empty-icon">⌁</span><b>Waiting for real samples</b><small>The backend needs at least two local interface counter readings to calculate a rate.</small></div>;
  return (
    <div className={`chart-container ${compact ? 'chart-compact' : ''}`}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 10, right: 6, left: compact ? -20 : 0, bottom: 0 }}>
          <defs>
            <linearGradient id="rx-fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#1ca8a4" stopOpacity={0.22} /><stop offset="100%" stopColor="#1ca8a4" stopOpacity={0.01} /></linearGradient>
            <linearGradient id="tx-fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#8272d8" stopOpacity={0.18} /><stop offset="100%" stopColor="#8272d8" stopOpacity={0.01} /></linearGradient>
          </defs>
          <CartesianGrid vertical={false} stroke="#e8eef4" strokeDasharray="3 5" />
          {!compact && <XAxis dataKey="time" axisLine={false} tickLine={false} tick={{ fill: '#8b98a9', fontSize: 11 }} minTickGap={38} />}
          <YAxis axisLine={false} tickLine={false} tick={{ fill: '#8b98a9', fontSize: 11 }} tickFormatter={(value: number) => formatBytes(value)} width={compact ? 30 : 58} />
          <Tooltip formatter={(value: number, name: string) => [formatBytes(value, true), name === 'rx' ? 'Received' : 'Transmitted']} labelFormatter={(label) => `Local host · ${label}`} contentStyle={{ border: '1px solid #e3eaf1', borderRadius: 10, boxShadow: '0 8px 25px #24354c18', fontSize: 12 }} />
          <Area type="monotone" dataKey="rx" name="rx" stroke="#1ca8a4" strokeWidth={2.2} fill="url(#rx-fill)" dot={false} activeDot={{ r: 4, strokeWidth: 0 }} isAnimationActive={false} />
          <Area type="monotone" dataKey="tx" name="tx" stroke="#8272d8" strokeWidth={2.2} fill="url(#tx-fill)" dot={false} activeDot={{ r: 4, strokeWidth: 0 }} isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
