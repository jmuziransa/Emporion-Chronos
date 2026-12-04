'use client';

import { useState } from 'react';
import { useFetch, apiFetch, Spinner, ErrorMessage, Btn, Input, Badge, Td, Th, AlertMessage, EmptyState } from '../_components';

const API = 'http://localhost:8000/api/v1';

export default function BrokersPage() {
  const { data, loading, error, refetch } = useFetch<any[]>(`${API}/admin/brokers`);
  const [actionMsg, setActionMsg] = useState<{ msg: string; ok: boolean } | null>(null);
  const [showAddForm, setShowAddForm] = useState(false);
  const [newBroker, setNewBroker] = useState({ name: '', path: '', login: '', password: '', server: '' });
  const [adding, setAdding] = useState(false);

  const connectBroker = async (name: string) => {
    setActionMsg(null);
    try {
      const res = await apiFetch(`/admin/terminals/${encodeURIComponent(name)}/connect`, { method: 'POST' });
      const ok = res.ok;
      const msg = ok ? 'Connected' : await res.text().catch(() => 'failed');
      setActionMsg({ msg, ok });
      refetch();
    } catch (e: any) {
      setActionMsg({ msg: e.message, ok: false });
    }
  };

  const disconnectBroker = async (name: string) => {
    setActionMsg(null);
    try {
      const res = await apiFetch(`/admin/terminals/${encodeURIComponent(name)}/disconnect`, { method: 'POST' });
      const ok = res.ok;
      const msg = ok ? 'Disconnected' : await res.text().catch(() => 'failed');
      setActionMsg({ msg, ok });
      refetch();
    } catch (e: any) {
      setActionMsg({ msg: e.message, ok: false });
    }
  };

  const removeBroker = async (name: string) => {
    setActionMsg(null);
    try {
      const res = await apiFetch(`/admin/brokers/${encodeURIComponent(name)}`, { method: 'DELETE' });
      if (!res.ok) throw new Error(await res.text());
      setActionMsg({ msg: `Broker "${name}" removed`, ok: true });
      refetch();
    } catch (e: any) {
      setActionMsg({ msg: `Error: ${e.message}`, ok: false });
    }
  };

  const addBroker = async () => {
    if (!newBroker.name || !newBroker.server) {
      setActionMsg({ msg: 'Name and server are required', ok: false });
      return;
    }
    setAdding(true);
    setActionMsg(null);
    try {
      const res = await apiFetch('/admin/brokers', {
        method: 'POST',
        body: JSON.stringify(newBroker),
      });
      if (!res.ok) throw new Error(await res.text());
      setActionMsg({ msg: `Broker "${newBroker.name}" added`, ok: true });
      setNewBroker({ name: '', path: '', login: '', password: '', server: '' });
      setShowAddForm(false);
      refetch();
    } catch (e: any) {
      setActionMsg({ msg: `Error: ${e.message}`, ok: false });
    } finally {
      setAdding(false);
    }
  };

  if (loading) return <Spinner />;
  if (error) return <ErrorMessage message={error} onRetry={refetch} />;

  const brokers = data || [];

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold tracking-tight">Brokers</h1>
        <div className="flex gap-2">
          <Btn variant="outline" size="sm" onClick={refetch}>Refresh</Btn>
          <Btn size="sm" onClick={() => setShowAddForm(p => !p)}>{showAddForm ? 'Cancel' : 'Add Broker'}</Btn>
        </div>
      </div>

      {actionMsg && (
        <AlertMessage msg={actionMsg.msg} ok={actionMsg.ok} onDismiss={() => setActionMsg(null)} />
      )}

      {showAddForm && (
        <div className="rounded-xl border p-5 mb-6 space-y-4" style={{ borderColor: 'var(--border)', backgroundColor: 'var(--card)' }}>
          <h2 className="text-base font-semibold">Add Broker</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            <Input value={newBroker.name} onChange={v => setNewBroker(p => ({ ...p, name: v }))} placeholder="Name" />
            <Input value={newBroker.path} onChange={v => setNewBroker(p => ({ ...p, path: v }))} placeholder="Path" />
            <Input value={newBroker.login} onChange={v => setNewBroker(p => ({ ...p, login: v }))} placeholder="Login" />
            <Input value={newBroker.password} onChange={v => setNewBroker(p => ({ ...p, password: v }))} placeholder="Password" type="password" />
            <Input value={newBroker.server} onChange={v => setNewBroker(p => ({ ...p, server: v }))} placeholder="Server" />
          </div>
          <Btn onClick={addBroker} disabled={adding}>{adding ? 'Adding...' : 'Submit'}</Btn>
        </div>
      )}

      <div className="rounded-xl border" style={{ borderColor: 'var(--border)' }}>
        <div className="flex items-center justify-between p-5 border-b" style={{ borderColor: 'var(--border)' }}>
          <h2 className="text-base font-semibold">All Brokers ({brokers.length})</h2>
        </div>
        {brokers.length === 0 ? (
          <div className="p-5">
            <EmptyState message="No brokers registered" />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr style={{ backgroundColor: 'var(--muted)' }}>
                  <Th>Name</Th>
                  <Th>Type</Th>
                  <Th>Path</Th>
                  <Th>Login</Th>
                  <Th>Server</Th>
                  <Th>Status</Th>
                  <Th className="text-right">Actions</Th>
                </tr>
              </thead>
              <tbody>
                {brokers.map((b: any) => (
                  <tr key={b.name || b.id} className="border-t" style={{ borderColor: 'var(--border)' }}>
                    <Td className="font-medium">{b.name}</Td>
                    <Td>{b.type || b.platform || '-'}</Td>
                    <Td className="font-mono text-xs">{b.path || '-'}</Td>
                    <Td className="font-mono">{b.login || '-'}</Td>
                    <Td className="font-mono">{b.server || '-'}</Td>
                    <Td>
                      <Badge
                        label={b.status || 'unknown'}
                        variant={b.status === 'connected' || b.status === 'online' ? 'success' : b.status === 'error' ? 'destructive' : 'default'}
                      />
                    </Td>
                    <Td className="text-right">
                      <div className="flex gap-2 justify-end">
                        {(b.status === 'connected' || b.status === 'online') ? (
                          <Btn variant="destructive" size="sm" onClick={() => disconnectBroker(b.name)}>Disconnect</Btn>
                        ) : (
                          <Btn variant="success" size="sm" onClick={() => connectBroker(b.name)}>Connect</Btn>
                        )}
                        <Btn variant="destructive" size="sm" onClick={() => removeBroker(b.name)}>Remove</Btn>
                      </div>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
