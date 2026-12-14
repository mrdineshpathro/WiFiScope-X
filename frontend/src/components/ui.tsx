import type { PropsWithChildren, ReactNode } from 'react';
import { AlertCircle, Check, CircleHelp, LoaderCircle } from 'lucide-react';

export function PageHeader({ eyebrow, title, description, action }: { eyebrow: string; title: string; description: string; action?: ReactNode }) {
  return <div className="page-header"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{description}</p></div>{action && <div className="page-header-action">{action}</div>}</div>;
}

export function Panel({ children, className = '' }: PropsWithChildren<{ className?: string }>) {
  return <section className={`panel ${className}`}>{children}</section>;
}

export function PanelTitle({ title, subtitle, action }: { title: string; subtitle?: string; action?: ReactNode }) {
  return <div className="panel-heading"><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action && <div className="panel-heading-action">{action}</div>}</div>;
}

export function Notice({ children, tone = 'info' }: PropsWithChildren<{ tone?: 'info' | 'warning' | 'success' }>) {
  const Icon = tone === 'success' ? Check : tone === 'warning' ? AlertCircle : CircleHelp;
  return <div className={`notice notice-${tone}`}><Icon size={17} /><div>{children}</div></div>;
}

export function EmptyState({ title, description, icon }: { title: string; description: string; icon?: ReactNode }) {
  return <div className="empty-state"><div className="empty-icon">{icon || <CircleHelp size={21} />}</div><strong>{title}</strong><p>{description}</p></div>;
}

export function LoadingState({ label = 'Loading current data…' }: { label?: string }) {
  return <div className="loading-state"><LoaderCircle size={18} className="spin" /><span>{label}</span></div>;
}

export function ErrorState({ message, retry }: { message: string; retry?: () => void }) {
  return <div className="error-state"><AlertCircle size={18} /><span>{message}</span>{retry && <button className="button button-quiet button-small" onClick={retry}>Retry</button>}</div>;
}

export function formatBytes(value: number, perSecond = false) {
  if (!Number.isFinite(value) || value < 0) return '—';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let amount = value;
  let index = 0;
  while (amount >= 1000 && index < units.length - 1) { amount /= 1000; index += 1; }
  const digits = amount >= 100 ? 0 : amount >= 10 ? 1 : 2;
  return `${amount.toFixed(digits)} ${units[index]}${perSecond ? '/s' : ''}`;
}

function configuredDisplayTimezone() {
  try {
    return typeof window === 'undefined' ? undefined : window.localStorage.getItem('wifiscope.display-timezone') || undefined;
  } catch { /* Fall back to the browser's locale if storage is blocked. */ }
  return undefined;
}

export function formatDate(value?: string | number | null, timeZone = configuredDisplayTimezone()) {
  if (value === null || value === undefined) return '—';
  const date = typeof value === 'number' ? new Date(value * 1000) : new Date(value);
  if (Number.isNaN(date.getTime())) return '—';
  try {
    return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short', timeZone }).format(date);
  } catch {
    return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(date);
  }
}

export function formatTime(value: number, includeSeconds = false, timeZone = configuredDisplayTimezone()) {
  const date = new Date(value * 1000);
  if (Number.isNaN(date.getTime())) return '—';
  const options: Intl.DateTimeFormatOptions = {
    hour: '2-digit', minute: '2-digit', ...(includeSeconds ? { second: '2-digit' } : {}), timeZone,
  };
  try {
    return new Intl.DateTimeFormat(undefined, options).format(date);
  } catch {
    const fallback = { ...options };
    delete fallback.timeZone;
    return new Intl.DateTimeFormat(undefined, fallback).format(date);
  }
}

export function Button({ children, variant = 'primary', className = '', ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'quiet' | 'danger' }) {
  return <button className={`button button-${variant} ${className}`} {...props}>{children}</button>;
}
