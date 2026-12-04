'use client';

import { useState, useEffect } from 'react';
import { useFetch, apiFetch, Spinner, ErrorMessage, Btn, Input, Select, Badge, Td, Th, AlertMessage, EmptyState } from '../_components';

const API = 'http://localhost:8000/api/v1';

export default function SymbolsPage() {
  const { data, loading, error, refetch } = useFetch<any[]>(`${API}/admin/symbol-map/flat`);
  const [rows, setRows] = useState<any[]>([]);
  const [newRow, setNewRow] = useState({ broker: '', broker_symbol: '', canonical: '', asset_class: 'forex' });
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');

  useEffect(() => {
    if (Array.isArray(data)) setRows(data);
    else if (data && typeof data === 'object') setRows(Object.values(data));
  }, [data]);

  const saveAll = async () => {
    setSaving(true);
    setMessage('');
    try {
      const res = await apiFetch('/admin/symbol-map/flat', { method: 'POST', body: JSON.stringify(rows) });
      if (!res.ok) throw new Error(await res.text());
      setMessage('Symbol mapping saved');
      refetch();
    } catch (e: any) {
      setMessage(`Error: ${e.message}`);
    } finally {
      setSaving(false);
    }
  };

  const removeRow = (index: number) => {
    setRows(prev => prev.filter((_, i) => i !== index));
  };

  const addRow = () => {
    if (!newRow.broker || !newRow.broker_symbol || !newRow.canonical) {
      setMessage('Broker, symbol, and canonical are required');
      return;
    }
    setRows(prev => [...prev, { ...newRow, id: Date.now() }]);
    setNewRow({ broker: '', broker_symbol: '', canonical: '', asset_class: 'forex' });
    setMessage('Row added. Click Save to persist.');
  };

  if (loading) return <Spinner />;
  if (error) return <ErrorMessage message={error} onRetry={refetch} />;

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold tracking-tight">Symbol Mapping</h1>
        <div className="flex gap-2">
          <Btn variant="outline" size="sm" onClick={refetch}>Refresh</Btn>
          <Btn size="sm" onClick={addRow}>+ Add Row</Btn>
          <Btn size="sm" onClick={saveAll} disabled={saving}>{saving ? 'Saving...' : '💾 Save All'}</Btn>
        </div>
      </div>

      {message && (
        <AlertMessage
          msg={message}
          ok={!message.startsWith('Error') && !message.startsWith('Delete') && !message.startsWith('Broker')}
          onDismiss={() => setMessage('')}
        />
      )}

      <div className="rounded-xl border overflow-hidden" style={{ borderColor: 'var(--border)' }}>
        <table className="w-full">
          <thead>
            <tr style={{ backgroundColor: 'var(--muted)' }}>
              <Th>Broker</Th>
              <Th>Broker Symbol</Th>
              <Th>Canonical</Th>
              <Th>Asset Class</Th>
              <Th className="text-right">Actions</Th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr className="border-t" style={{ borderColor: 'var(--border)' }}>
                <Td colSpan={5} className="text-center py-8" style={{ color: 'var(--muted-foreground)' }}>No symbol mappings found</Td>
              </tr>
            ) : rows.map((row, index) => (
              <tr key={index} className="border-t" style={{ borderColor: 'var(--border)' }}>
                <Td>{row.broker}</Td>
                <Td><code className="rounded px-2 py-0.5 text-xs font-mono" style={{ backgroundColor: 'var(--muted)' }}>{row.broker_symbol}</code></Td>
                <Td><code className="rounded px-2 py-0.5 text-xs font-mono" style={{ backgroundColor: 'var(--muted)' }}>{row.canonical}</code></Td>
                <Td><Badge label={row.asset_class} variant={row.asset_class === 'forex' ? 'warning' : 'default'} /></Td>
                <Td className="text-right">
                  <Btn variant="destructive" size="sm" onClick={() => removeRow(index)}>Delete</Btn>
                </Td>
              </tr>
            ))}
            <tr className="border-t" style={{ borderColor: 'var(--border)' }}>
              <Td>
                <Input value={newRow.broker} onChange={v => setNewRow(p => ({ ...p, broker: v }))} placeholder="Broker name" />
              </Td>
              <Td>
                <Input value={newRow.broker_symbol} onChange={v => setNewRow(p => ({ ...p, broker_symbol: v }))} placeholder="e.g. EURUSD" />
              </Td>
              <Td>
                <Input value={newRow.canonical} onChange={v => setNewRow(p => ({ ...p, canonical: v }))} placeholder="e.g. EUR/USD" />
              </Td>
              <Td>
                <Select
                  value={newRow.asset_class}
                  onChange={v => setNewRow(p => ({ ...p, asset_class: v }))}
                  options={[
                    { value: 'forex', label: 'Forex' },
                    { value: 'crypto', label: 'Crypto' },
                    { value: 'equity', label: 'Equity' },
                    { value: 'commodity', label: 'Commodity' },
                    { value: 'index', label: 'Index' },
                  ]}
                />
              </Td>
              <Td className="text-right">
                <Btn size="sm" onClick={addRow} disabled={saving}>Add</Btn>
              </Td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  );
}
