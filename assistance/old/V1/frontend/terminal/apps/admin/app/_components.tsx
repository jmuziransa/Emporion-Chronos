'use client';

import { useState, useEffect, useCallback, useRef } from 'react';

export const API = 'http://localhost:8000/api/v1';

export function useFetch<T>(url: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const urlRef = useRef(url);
  urlRef.current = url;

  const fetchData = useCallback(async () => {
    const u = urlRef.current;
    if (!u) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(u);
      if (!res.ok) {
        const text = await res.text().catch(() => '');
        throw new Error(`${res.status} ${res.statusText}${text ? `: ${text}` : ''}`);
      }
      const json = await res.json();
      setData(json);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchData(); }, [fetchData]);

  return { data, loading, error, refetch: fetchData };
}

export function apiFetch(url: string, options?: RequestInit) {
  return fetch(`${API}${url}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
}

export function StatCard({ title, value, sub, color }: { title: string; value: string | number; sub?: string; color?: string }) {
  return (
    <div className="rounded-xl border border-(--border) p-5" style={{ backgroundColor: 'var(--card)' }}>
      <p className="text-sm" style={{ color: 'var(--muted-foreground)' }}>{title}</p>
      <p className="text-2xl font-bold mt-1" style={{ color: color || 'var(--foreground)' }}>{value}</p>
      {sub && <p className="text-xs mt-1" style={{ color: 'var(--muted-foreground)' }}>{sub}</p>}
    </div>
  );
}

export function Badge({ label, variant }: { label: string; variant?: 'default' | 'success' | 'destructive' | 'warning' }) {
  const colors: Record<string, { bg: string; fg: string }> = {
    default: { bg: 'var(--muted)', fg: 'var(--muted-foreground)' },
    success: { bg: 'oklch(0.878 0.152 165.612)', fg: 'oklch(0.154 0.07 165.612)' },
    destructive: { bg: 'oklch(0.885 0.062 27.325)', fg: 'oklch(0.396 0.141 27.325)' },
    warning: { bg: 'oklch(0.905 0.13 98.25)', fg: 'oklch(0.45 0.11 98.25)' },
  };
  const c = colors[variant || 'default'];
  return (
    <span
      className="inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium"
      style={{ backgroundColor: c.bg, color: c.fg }}
    >
      {label}
    </span>
  );
}

export function Spinner() {
  return (
    <div className="flex items-center justify-center py-12">
      <div className="h-8 w-8 animate-spin rounded-full border-2 border-b-transparent" style={{ borderColor: 'var(--primary)', borderBottomColor: 'transparent' }} />
    </div>
  );
}

export function Input({ value, onChange, placeholder, className, type }: {
  value: string; onChange: (v: string) => void; placeholder?: string; className?: string; type?: string;
}) {
  return (
    <input
      type={type || 'text'}
      value={value}
      onChange={e => onChange(e.target.value)}
      placeholder={placeholder}
      className={`rounded-lg border px-3 py-2 text-sm outline-none transition-colors placeholder:text-sm ${className || ''}`}
      style={{ borderColor: 'var(--border)', backgroundColor: 'var(--background)', color: 'var(--foreground)' }}
    />
  );
}

export function Select({ value, onChange, options }: {
  value: string; onChange: (v: string) => void; options: { value: string; label: string }[];
}) {
  return (
    <select
      value={value}
      onChange={e => onChange(e.target.value)}
      className="rounded-lg border px-3 py-2 text-sm outline-none"
      style={{ borderColor: 'var(--border)', backgroundColor: 'var(--background)', color: 'var(--foreground)' }}
    >
      {options.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  );
}

export function Btn({ children, onClick, variant, disabled, size, className }: {
  children: React.ReactNode; onClick?: () => void; variant?: 'primary' | 'destructive' | 'outline' | 'ghost' | 'success';
  disabled?: boolean; size?: 'sm' | 'md'; className?: string;
}) {
  const base = 'inline-flex items-center justify-center rounded-lg text-sm font-medium transition-colors disabled:opacity-50 disabled:pointer-events-none';
  const sizes = { sm: 'px-3 py-1.5 text-xs', md: 'px-4 py-2 text-sm' };
  const variants: Record<string, React.CSSProperties> = {
    primary: { backgroundColor: 'var(--primary)', color: 'var(--primary-foreground)' },
    destructive: { backgroundColor: 'var(--destructive)', color: 'white' },
    outline: { border: '1px solid var(--border)', color: 'var(--foreground)', backgroundColor: 'transparent' },
    ghost: { color: 'var(--foreground)', backgroundColor: 'transparent' },
    success: { backgroundColor: 'oklch(0.627 0.194 165.612)', color: 'white' },
  };
  return (
    <button onClick={onClick} disabled={disabled}
      className={`${base} ${sizes[size || 'md']} ${className || ''}`}
      style={variants[variant || 'primary']}
    >
      {children}
    </button>
  );
}

export function Td({ children, className, colSpan, style, title }: {
  children: React.ReactNode; className?: string; colSpan?: number; style?: React.CSSProperties; title?: string;
}) {
  return <td colSpan={colSpan} title={title} className={`px-4 py-3 text-sm ${className || ''}`} style={style}>{children}</td>;
}

export function Th({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <th className={`px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider ${className || ''}`} style={{ color: 'var(--muted-foreground)' }}>
      {children}
    </th>
  );
}

export function ErrorMessage({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex flex-col items-center justify-center py-12 gap-4">
      <div className="rounded-lg px-6 py-4 text-sm" style={{ backgroundColor: 'oklch(0.885 0.062 27.325)', color: 'oklch(0.396 0.141 27.325)' }}>
        {message}
      </div>
      {onRetry && <Btn variant="outline" size="sm" onClick={onRetry}>Retry</Btn>}
    </div>
  );
}

export function EmptyState({ message }: { message: string }) {
  return (
    <div className="flex items-center justify-center py-12">
      <p className="text-sm" style={{ color: 'var(--muted-foreground)' }}>{message}</p>
    </div>
  );
}

export function AlertMessage({ msg, ok, onDismiss }: { msg: string; ok: boolean; onDismiss?: () => void }) {
  return (
    <div className="mb-4 rounded-lg px-4 py-3 text-sm flex items-center justify-between" style={{
      backgroundColor: ok ? 'oklch(0.878 0.152 165.612)' : 'oklch(0.885 0.062 27.325)',
      color: ok ? 'oklch(0.154 0.07 165.612)' : 'oklch(0.396 0.141 27.325)',
    }}>
      <span>{msg}</span>
      {onDismiss && (
        <button onClick={onDismiss} className="ml-4 text-xs font-semibold opacity-70 hover:opacity-100">&times;</button>
      )}
    </div>
  );
}
