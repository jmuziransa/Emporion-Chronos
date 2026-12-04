'use client';

import { useState } from 'react';
import { useFetch, Spinner, ErrorMessage, Btn, Badge, Td, Th } from '../_components';

const API = 'http://localhost:8000/api/v1';

function TradesTable() {
  const { data, loading, error, refetch } = useFetch<any[]>(`${API}/admin/trades?limit=25`);

  if (loading) return <Spinner />;
  if (error) return <ErrorMessage message={error} onRetry={refetch} />;

  const trades = data || [];

  return (
    <div>
      <div className="flex items-center justify-between mb-4">
        <p className="text-sm" style={{ color: 'var(--muted-foreground)' }}>Showing last {trades.length} trade(s)</p>
        <Btn variant="outline" size="sm" onClick={refetch}>Refresh</Btn>
      </div>
      <div className="rounded-xl border overflow-x-auto" style={{ borderColor: 'var(--border)' }}>
        <table className="w-full min-w-[600px]">
          <thead>
            <tr style={{ backgroundColor: 'var(--muted)' }}>
              <Th>ID</Th>
              <Th>Symbol</Th>
              <Th>Direction</Th>
              <Th>Volume</Th>
              <Th>Open Price</Th>
              <Th>Close Price</Th>
              <Th>PnL</Th>
              <Th>Status</Th>
              <Th>Time</Th>
            </tr>
          </thead>
          <tbody>
            {trades.length === 0 ? (
              <tr className="border-t" style={{ borderColor: 'var(--border)' }}>
                <Td colSpan={9} className="text-center py-8" style={{ color: 'var(--muted-foreground)' }}>No trades found</Td>
              </tr>
            ) : trades.map((t: any) => (
              <tr key={t?.id || t?.trade_id || Math.random()} className="border-t" style={{ borderColor: 'var(--border)' }}>
                <Td className="font-mono text-xs">{t?.id || t?.trade_id || '-'}</Td>
                <Td className="font-medium">{t?.symbol || '-'}</Td>
                <Td>
                  <Badge
                    label={t?.direction || t?.type || '-'}
                    variant={t?.direction === 'buy' || t?.type === 'buy' ? 'success' : 'destructive'}
                  />
                </Td>
                <Td>{t?.volume ?? '-'}</Td>
                <Td className="font-mono">{t?.open_price ?? '-'}</Td>
                <Td className="font-mono">{t?.close_price ?? '-'}</Td>
                <Td className="font-mono" style={{ color: (t?.pnl || t?.profit || 0) >= 0 ? 'oklch(0.627 0.194 165.612)' : 'var(--destructive)' }}>
                  {t?.pnl ?? t?.profit ?? '-'}
                </Td>
                <Td>
                  <Badge
                    label={t?.status || 'unknown'}
                    variant={t?.status === 'closed' ? 'default' : t?.status === 'open' ? 'success' : 'warning'}
                  />
                </Td>
                <Td className="text-xs" style={{ color: 'var(--muted-foreground)' }}>{t?.time || t?.timestamp || '-'}</Td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function BotsTable() {
  const { data, loading, error, refetch } = useFetch<any[]>(`${API}/admin/bots`);

  if (loading) return <Spinner />;
  if (error) return <ErrorMessage message={error} onRetry={refetch} />;

  const bots = data || [];

  return (
    <div>
      <div className="flex items-center justify-between mb-4">
        <p className="text-sm" style={{ color: 'var(--muted-foreground)' }}>{bots.length} bot(s) registered</p>
        <Btn variant="outline" size="sm" onClick={refetch}>Refresh</Btn>
      </div>
      <div className="rounded-xl border overflow-x-auto" style={{ borderColor: 'var(--border)' }}>
        <table className="w-full min-w-[500px]">
          <thead>
            <tr style={{ backgroundColor: 'var(--muted)' }}>
              <Th>Name</Th>
              <Th>Strategy</Th>
              <Th>Symbols</Th>
              <Th>Status</Th>
              <Th>Uptime</Th>
              <Th>Trades</Th>
            </tr>
          </thead>
          <tbody>
            {bots.length === 0 ? (
              <tr className="border-t" style={{ borderColor: 'var(--border)' }}>
                <Td colSpan={6} className="text-center py-8" style={{ color: 'var(--muted-foreground)' }}>No bots found</Td>
              </tr>
            ) : bots.map((b: any) => (
              <tr key={b?.id || b?.name || Math.random()} className="border-t" style={{ borderColor: 'var(--border)' }}>
                <Td className="font-medium">{b?.name || '-'}</Td>
                <Td>{b?.strategy || '-'}</Td>
                <Td>{b?.symbols ? (Array.isArray(b.symbols) ? b.symbols.join(', ') : b.symbols) : '-'}</Td>
                <Td>
                  <Badge
                    label={b?.status || 'unknown'}
                    variant={b?.status === 'active' || b?.status === 'running' ? 'success' : b?.status === 'stopped' || b?.status === 'error' ? 'destructive' : 'default'}
                  />
                </Td>
                <Td>{b?.uptime || '-'}</Td>
                <Td>{b?.trades_count ?? '-'}</Td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function StrategiesTable() {
  const { data, loading, error, refetch } = useFetch<any[]>(`${API}/admin/strategies`);

  if (loading) return <Spinner />;
  if (error) return <ErrorMessage message={error} onRetry={refetch} />;

  const strategies = data || [];

  return (
    <div>
      <div className="flex items-center justify-between mb-4">
        <p className="text-sm" style={{ color: 'var(--muted-foreground)' }}>{strategies.length} strategie(s) configured</p>
        <Btn variant="outline" size="sm" onClick={refetch}>Refresh</Btn>
      </div>
      <div className="rounded-xl border overflow-x-auto" style={{ borderColor: 'var(--border)' }}>
        <table className="w-full min-w-[500px]">
          <thead>
            <tr style={{ backgroundColor: 'var(--muted)' }}>
              <Th>Name</Th>
              <Th>Type</Th>
              <Th>Timeframe</Th>
              <Th>Parameters</Th>
              <Th>Status</Th>
              <Th>Performance</Th>
            </tr>
          </thead>
          <tbody>
            {strategies.length === 0 ? (
              <tr className="border-t" style={{ borderColor: 'var(--border)' }}>
                <Td colSpan={6} className="text-center py-8" style={{ color: 'var(--muted-foreground)' }}>No strategies found</Td>
              </tr>
            ) : strategies.map((s: any) => (
              <tr key={s?.id || s?.name || Math.random()} className="border-t" style={{ borderColor: 'var(--border)' }}>
                <Td className="font-medium">{s?.name || '-'}</Td>
                <Td>{s?.type || '-'}</Td>
                <Td>{s?.timeframe || '-'}</Td>
                <Td className="text-xs font-mono max-w-[200px] truncate" title={s?.parameters ? JSON.stringify(s.parameters) : '-'}>
                  {s?.parameters ? JSON.stringify(s.parameters) : '-'}
                </Td>
                <Td>
                  <Badge
                    label={s?.status || 'unknown'}
                    variant={s?.status === 'active' ? 'success' : s?.status === 'error' ? 'destructive' : 'default'}
                  />
                </Td>
                <Td style={{ color: (s?.win_rate || 0) >= 50 ? 'oklch(0.627 0.194 165.612)' : 'var(--destructive)' }}>
                  {s?.win_rate ? `${s.win_rate}%` : '-'}
                </Td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default function DatabasePage() {
  const [tab, setTab] = useState<'trades' | 'bots' | 'strategies'>('trades');

  return (
    <div>
      <h1 className="text-2xl font-bold tracking-tight mb-6">Database</h1>

      <div className="flex gap-1 mb-6 rounded-lg p-1" style={{ backgroundColor: 'var(--muted)' }}>
        {([
          { id: 'trades', label: 'Trades' },
          { id: 'bots', label: 'Bots' },
          { id: 'strategies', label: 'Strategies' },
        ] as const).map(t => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className="flex-1 rounded-md px-4 py-2 text-sm font-medium transition-colors"
            style={{
              backgroundColor: tab === t.id ? 'var(--background)' : 'transparent',
              color: tab === t.id ? 'var(--foreground)' : 'var(--muted-foreground)',
            }}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'trades' && <TradesTable />}
      {tab === 'bots' && <BotsTable />}
      {tab === 'strategies' && <StrategiesTable />}
    </div>
  );
}
