'use client';

import { useFetch, StatCard, Spinner, ErrorMessage, Btn } from '../_components';

const API = 'http://localhost:8000/api/v1';

export default function DashboardPage() {
  const { data, loading, error, refetch } = useFetch<any>(`${API}/admin/dashboard`);

  if (loading) return <Spinner />;
  if (error) return <ErrorMessage message={error} onRetry={refetch} />;

  const d = data || {};
  const isOnline = d?.system_status !== 'offline';

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold tracking-tight">Dashboard</h1>
        <Btn variant="outline" size="sm" onClick={refetch}>Refresh</Btn>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <StatCard title="Total Trades" value={d?.total_trades ?? '-'} sub="All time" />
        <StatCard title="Active Bots" value={d?.active_bots ?? '-'} sub="Currently running" color="oklch(0.488 0.243 264.376)" />
        <StatCard title="Strategies" value={d?.strategies_count ?? '-'} sub="Deployed" color="oklch(0.627 0.194 165.612)" />
        <StatCard
          title="System Status"
          value={isOnline ? 'Online' : 'Offline'}
          sub={d?.uptime ? `Uptime: ${d.uptime}` : undefined}
          color={isOnline ? 'oklch(0.627 0.194 165.612)' : 'var(--destructive)'}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl border p-5" style={{ borderColor: 'var(--border)', backgroundColor: 'var(--card)' }}>
          <h2 className="text-base font-semibold mb-4">Recent Activity</h2>
          {d?.recent_activity?.length ? (
            <div className="space-y-3">
              {(d.recent_activity || []).slice(0, 10).map((a: any, i: number) => (
                <div key={i} className="flex items-center justify-between border-b pb-2 text-sm" style={{ borderColor: 'var(--border)' }}>
                  <span>{a?.message || a?.action || '-'}</span>
                  <span style={{ color: 'var(--muted-foreground)' }} className="text-xs">{a?.timestamp || ''}</span>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-sm" style={{ color: 'var(--muted-foreground)' }}>No recent activity</p>
          )}
        </div>

        <div className="rounded-xl border p-5" style={{ borderColor: 'var(--border)', backgroundColor: 'var(--card)' }}>
          <h2 className="text-base font-semibold mb-4">Resource Usage</h2>
          {d?.resources ? (
            <div className="space-y-4">
              {[
                { label: 'CPU', value: d.resources?.cpu },
                { label: 'Memory', value: d.resources?.memory },
                { label: 'Disk', value: d.resources?.disk },
              ].map(r => (
                <div key={r.label}>
                  <div className="flex justify-between text-sm mb-1">
                    <span>{r.label}</span>
                    <span style={{ color: 'var(--muted-foreground)' }}>{r.value ?? '-'}</span>
                  </div>
                  <div className="h-2 rounded-full" style={{ backgroundColor: 'var(--muted)' }}>
                    <div className="h-2 rounded-full transition-all" style={{ width: r.value || '0%', backgroundColor: 'var(--primary)' }} />
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-sm" style={{ color: 'var(--muted-foreground)' }}>No resource data</p>
          )}
        </div>
      </div>
    </div>
  );
}
