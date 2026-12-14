import type { ReactNode } from 'react';

type Props = { label: string; value: string | number; detail: string; icon: ReactNode; tone: 'teal' | 'blue' | 'violet' | 'amber'; foot?: string };
export function MetricCard({ label, value, detail, icon, tone, foot }: Props) {
  return <article className={`metric-card metric-${tone}`}><div className="metric-top"><span>{label}</span><span className="metric-icon">{icon}</span></div><strong>{value}</strong><div className="metric-detail">{detail}</div>{foot && <div className="metric-foot">{foot}</div>}</article>;
}
