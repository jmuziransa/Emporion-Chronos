'use client';

import { useState } from 'react';
import { useFetch, apiFetch, Spinner, ErrorMessage, Btn, AlertMessage, Input } from '../_components';

const API = 'http://localhost:8000/api/v1';

export default function IngestionPage() {
  const { data, loading, error, refetch } = useFetch<any>(`${API}/admin/ingestion`);
  const [actionMsg, setActionMsg] = useState<{ msg: string; ok: boolean } | null>(null);
  const [newSymbol, setNewSymbol] = useState('');
  const [symbols, setSymbols] = useState<string[]>([]);

  const ingestAction = async (action: string) => {
    setActionMsg(null);
    try {
      const res = await apiFetch(`/admin/ingestion/${action}`, { method: 'POST' });
      const ok = res.ok;
      const msg = ok ? `${action} successful` : await res.text().catch(() => 'failed');
      setActionMsg({ msg, ok });
      refetch();
    } catch (e: any) {
      setActionMsg({ msg: e.message, ok: false });
    }
  };

  const triggerRecovery = async () => {
    setActionMsg(null);
    try {
      const res = await apiFetch('/admin/recovery', { method: 'POST' });
      const ok = res.ok;
      const msg = ok ? 'Recovery triggered' : await res.text().catch(() => 'failed');
      setActionMsg({ msg, ok });
    } catch (e: any) {
      setActionMsg({ msg: e.message, ok: false });
    }
  };

  if (loading) return <Spinner />;
  if (error) return <ErrorMessage message={error} onRetry={refetch} />;

  const d = data || {};
  const running = d?.status === 'running';
  const ingestedSymbols = d?.symbols || [];
  if (symbols.length === 0 && ingestedSymbols.length > 0) setSymbols(ingestedSymbols);

  const addSymbol = () => {
    if (!newSymbol.trim()) return;
    setSymbols(prev => [...prev.filter(s => s !== newSymbol.toUpperCase()), newSymbol.toUpperCase()]);
    setNewSymbol('');
  };
  const removeSymbol = (sym: string) => setSymbols(prev => prev.filter(s => s !== sym));

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold tracking-tight">Ingestion Control</h1>
        <Btn variant="outline" size="sm" onClick={refetch}>Refresh</Btn>
      </div>

      {actionMsg && (
        <AlertMessage msg={actionMsg.msg} ok={actionMsg.ok} onDismiss={() => setActionMsg(null)} />
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
        <div className="rounded-xl border p-5" style={{ borderColor: 'var(--border)', backgroundColor: 'var(--card)' }}>
          <p className="text-sm" style={{ color: 'var(--muted-foreground)' }}>Status</p>
          <div className="flex items-center gap-2 mt-2">
            <span className={`inline-block h-3 w-3 rounded-full ${running ? 'animate-pulse' : ''}`}
              style={{ backgroundColor: running ? 'oklch(0.627 0.194 165.612)' : 'var(--destructive)' }} />
            <span className="text-lg font-bold">{running ? 'Running' : 'Stopped'}</span>
          </div>
        </div>
        <div className="rounded-xl border p-5" style={{ borderColor: 'var(--border)', backgroundColor: 'var(--card)' }}>
          <p className="text-sm" style={{ color: 'var(--muted-foreground)' }}>Candles Today</p>
          <p className="text-2xl font-bold mt-1">{d?.candles_today ?? '-'}</p>
        </div>
        <div className="rounded-xl border p-5" style={{ borderColor: 'var(--border)', backgroundColor: 'var(--card)' }}>
          <p className="text-sm" style={{ color: 'var(--muted-foreground)' }}>Interval</p>
          <p className="text-2xl font-bold mt-1">{d?.interval ? `${d.interval}s` : '-'}</p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        <div className="rounded-xl border p-5" style={{ borderColor: 'var(--border)', backgroundColor: 'var(--card)' }}>
          <h2 className="text-base font-semibold mb-3">Symbols Being Ingested</h2>
          <div className="flex flex-wrap gap-2 mb-3">
            {symbols.length > 0 ? symbols.map((s: string) => (
              <span key={s} className="inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-xs font-mono" style={{ backgroundColor: 'var(--muted)' }}>
                {s}
                <button onClick={() => removeSymbol(s)} className="text-muted-foreground hover:text-red-400 ml-1">&times;</button>
              </span>
            )) : <p className="text-sm w-full" style={{ color: 'var(--muted-foreground)' }}>No symbols configured</p>}
          </div>
          <div className="flex gap-2">
            <Input value={newSymbol} onChange={setNewSymbol} placeholder="e.g. BTCUSD" className="flex-1" />
            <Btn size="sm" onClick={addSymbol} disabled={!newSymbol.trim()}>+ Add</Btn>
          </div>
        </div>

        <div className="rounded-xl border p-5" style={{ borderColor: 'var(--border)', backgroundColor: 'var(--card)' }}>
          <h2 className="text-base font-semibold mb-3">Statistics</h2>
          <div className="space-y-2 text-sm">
            <div className="flex justify-between">
              <span style={{ color: 'var(--muted-foreground)' }}>Total Candles</span>
              <span className="font-medium">{d?.total_candles ?? '-'}</span>
            </div>
            <div className="flex justify-between">
              <span style={{ color: 'var(--muted-foreground)' }}>Symbols</span>
              <span className="font-medium">{d?.symbols?.length ?? '-'}</span>
            </div>
            <div className="flex justify-between">
              <span style={{ color: 'var(--muted-foreground)' }}>Last Ingestion</span>
              <span className="font-medium">{d?.last_ingestion || '-'}</span>
            </div>
            <div className="flex justify-between">
              <span style={{ color: 'var(--muted-foreground)' }}>Errors Today</span>
              <span className="font-medium" style={{ color: (d?.errors_today || 0) > 0 ? 'var(--destructive)' : 'inherit' }}>{d?.errors_today ?? 0}</span>
            </div>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap gap-3">
        {running ? (
          <Btn variant="destructive" onClick={() => ingestAction('stop')}>Stop Ingestion</Btn>
        ) : (
          <Btn variant="success" onClick={() => ingestAction('start')}>Start Ingestion</Btn>
        )}
        <Btn variant="outline" onClick={() => ingestAction('restart')}>Restart</Btn>
        <Btn variant="outline" onClick={triggerRecovery}>Trigger Recovery</Btn>
      </div>
    </div>
  );
}
