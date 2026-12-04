'use client';

import { useState } from 'react';
import { useFetch, apiFetch, Spinner, ErrorMessage, Btn, Input, Select, Badge, AlertMessage, EmptyState } from '../_components';

const API = 'http://localhost:8000/api/v1';

export default function TerminalsPage() {
  const { data, loading, error, refetch } = useFetch<any[]>(`${API}/admin/terminals`);
  const [actionMsg, setActionMsg] = useState<{ id: string; msg: string; ok: boolean } | null>(null);
  const [showAddForm, setShowAddForm] = useState(false);
  const [newTerminal, setNewTerminal] = useState({ name: '', path: '', login: '', server: '', platform: 'mt5' });
  const [adding, setAdding] = useState(false);

  const doAction = async (name: string, action: string) => {
    setActionMsg(null);
    try {
      const res = await apiFetch(`/admin/terminals/${encodeURIComponent(name)}/${action}`, { method: 'POST' });
      const ok = res.ok;
      const msg = ok ? `${action} success` : await res.text().catch(() => 'failed');
      setActionMsg({ id: name + action, msg, ok });
      refetch();
    } catch (e: any) {
      setActionMsg({ id: name + action, msg: e.message, ok: false });
    }
  };

  const testConnection = async (name: string) => {
    setActionMsg(null);
    try {
      const res = await apiFetch(`/admin/terminals/${encodeURIComponent(name)}/test`, { method: 'POST' });
      const d = await res.json().catch(() => ({}));
      setActionMsg({ id: name + 'test', msg: d?.message || (res.ok ? 'Connection OK' : 'Connection failed'), ok: res.ok });
    } catch (e: any) {
      setActionMsg({ id: name + 'test', msg: e.message, ok: false });
    }
  };

  const addTerminal = async () => {
    if (!newTerminal.name || !newTerminal.path || !newTerminal.login || !newTerminal.server) {
      setActionMsg({ id: 'add', msg: 'All fields are required', ok: false });
      return;
    }
    setAdding(true);
    setActionMsg(null);
    try {
      const res = await apiFetch('/admin/terminals', {
        method: 'POST',
        body: JSON.stringify(newTerminal),
      });
      if (!res.ok) throw new Error(await res.text());
      setActionMsg({ id: 'add', msg: 'Terminal added successfully', ok: true });
      setNewTerminal({ name: '', path: '', login: '', server: '', platform: 'mt5' });
      setShowAddForm(false);
      refetch();
    } catch (e: any) {
      setActionMsg({ id: 'add', msg: `Error: ${e.message}`, ok: false });
    } finally {
      setAdding(false);
    }
  };

  if (loading) return <Spinner />;
  if (error) return <ErrorMessage message={error} onRetry={refetch} />;

  const terminals = data || [];

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold tracking-tight">Broker Terminals</h1>
        <div className="flex gap-2">
          <Btn variant="outline" size="sm" onClick={refetch}>Refresh</Btn>
          <Btn size="sm" onClick={() => setShowAddForm(p => !p)}>{showAddForm ? 'Cancel' : 'Add Terminal'}</Btn>
        </div>
      </div>

      {actionMsg && (
        <AlertMessage msg={actionMsg.msg} ok={actionMsg.ok} onDismiss={() => setActionMsg(null)} />
      )}

      {showAddForm && (
        <div className="rounded-xl border p-5 mb-6 space-y-4" style={{ borderColor: 'var(--border)', backgroundColor: 'var(--card)' }}>
          <h2 className="text-base font-semibold">Add Terminal</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            <Input value={newTerminal.name} onChange={v => setNewTerminal(p => ({ ...p, name: v }))} placeholder="Name" />
            <Input value={newTerminal.path} onChange={v => setNewTerminal(p => ({ ...p, path: v }))} placeholder="Path" />
            <Input value={newTerminal.login} onChange={v => setNewTerminal(p => ({ ...p, login: v }))} placeholder="Login" />
            <Input value={newTerminal.server} onChange={v => setNewTerminal(p => ({ ...p, server: v }))} placeholder="Server" />
            <Select
              value={newTerminal.platform}
              onChange={v => setNewTerminal(p => ({ ...p, platform: v }))}
              options={[
                { value: 'mt5', label: 'MetaTrader 5' },
                { value: 'mt4', label: 'MetaTrader 4' },
                { value: 'ctrader', label: 'cTrader' },
              ]}
            />
          </div>
          <Btn onClick={addTerminal} disabled={adding}>{adding ? 'Adding...' : 'Submit'}</Btn>
        </div>
      )}

      {terminals.length === 0 ? (
        <EmptyState message="No terminals configured" />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 gap-4">
          {terminals.map((t: any) => (
            <div key={t.name} className="rounded-xl border p-5 space-y-4" style={{ borderColor: 'var(--border)', backgroundColor: 'var(--card)' }}>
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="font-semibold">{t.name}</h2>
                  <p className="text-xs mt-0.5 font-mono" style={{ color: 'var(--muted-foreground)' }}>{t.path || t.type || '-'}</p>
                </div>
                <Badge
                  label={t.status === 'online' ? 'Online' : 'Offline'}
                  variant={t.status === 'online' ? 'success' : 'destructive'}
                />
              </div>

              <div className="space-y-1.5 text-sm">
                <div className="flex justify-between">
                  <span style={{ color: 'var(--muted-foreground)' }}>Login</span>
                  <span className="font-mono">{t.login || '-'}</span>
                </div>
                <div className="flex justify-between">
                  <span style={{ color: 'var(--muted-foreground)' }}>Server</span>
                  <span className="font-mono">{t.server || '-'}</span>
                </div>
                {t.platform && (
                  <div className="flex justify-between">
                    <span style={{ color: 'var(--muted-foreground)' }}>Platform</span>
                    <span>{t.platform}</span>
                  </div>
                )}
              </div>

              <div className="flex gap-2 pt-2 border-t" style={{ borderColor: 'var(--border)' }}>
                {t.status === 'online' ? (
                  <Btn variant="destructive" size="sm" onClick={() => doAction(t.name, 'disconnect')}>Disconnect</Btn>
                ) : (
                  <Btn variant="success" size="sm" onClick={() => doAction(t.name, 'connect')}>Connect</Btn>
                )}
                <Btn variant="outline" size="sm" onClick={() => testConnection(t.name)}>Test</Btn>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
