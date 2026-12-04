'use client';

import { useState, useEffect } from 'react';
import { useFetch, apiFetch, Spinner, ErrorMessage, Btn, Input, Select, AlertMessage } from '../_components';

const API = 'http://localhost:8000/api/v1';

export default function ConfigPage() {
  const { data, loading, error, refetch } = useFetch<any>(`${API}/admin/config`);
  const [form, setForm] = useState<any>({});
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');

  useEffect(() => {
    if (data) setForm({ ...data });
  }, [data]);

  const set = (key: string, value: string) => setForm((prev: any) => ({ ...prev, [key]: value }));

  const save = async () => {
    setSaving(true);
    setMessage('');
    try {
      const res = await apiFetch('/admin/config', {
        method: 'POST',
        body: JSON.stringify(form),
      });
      if (!res.ok) throw new Error(await res.text());
      setMessage('Config saved');
      refetch();
    } catch (e: any) {
      setMessage(`Error: ${e.message}`);
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <Spinner />;
  if (error) return <ErrorMessage message={error} onRetry={refetch} />;

  const fields = [
    { key: 'base_storage_path', label: 'Base Storage Path', type: 'text', placeholder: '/data/trading' },
    { key: 'parquet_compression', label: 'Parquet Compression', type: 'select', options: [
      { value: 'snappy', label: 'Snappy' }, { value: 'gzip', label: 'Gzip' }, { value: 'zstd', label: 'Zstd' }, { value: 'none', label: 'None' },
    ]},
    { key: 'max_history_days', label: 'Max History Days', type: 'number', placeholder: '365' },
    { key: 'default_sl_percent', label: 'Default SL %', type: 'number', placeholder: '2.0' },
    { key: 'default_tp_percent', label: 'Default TP %', type: 'number', placeholder: '4.0' },
    { key: 'max_drawdown_percent', label: 'Max Drawdown %', type: 'number', placeholder: '20' },
    { key: 'daily_loss_limit_percent', label: 'Daily Loss Limit %', type: 'number', placeholder: '5' },
    { key: 'execution_mode', label: 'Execution Mode', type: 'select', options: [
      { value: 'live', label: 'Live' }, { value: 'paper', label: 'Paper' }, { value: 'backtest', label: 'Backtest' },
    ]},
    { key: 'risk_mode', label: 'Risk Mode', type: 'select', options: [
      { value: 'conservative', label: 'Conservative' }, { value: 'moderate', label: 'Moderate' }, { value: 'aggressive', label: 'Aggressive' },
    ]},
    { key: 'log_level', label: 'Log Level', type: 'select', options: [
      { value: 'DEBUG', label: 'Debug' }, { value: 'INFO', label: 'Info' }, { value: 'WARNING', label: 'Warning' }, { value: 'ERROR', label: 'Error' },
    ]},
  ];

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold tracking-tight">System Config</h1>
        <div className="flex gap-2">
          <Btn variant="outline" size="sm" onClick={() => { if (data) setForm({ ...data }); }}>Revert</Btn>
          <Btn size="sm" onClick={save} disabled={saving}>{saving ? 'Saving...' : 'Save'}</Btn>
        </div>
      </div>

      {message && (
        <AlertMessage msg={message} ok={!message.startsWith('Error')} onDismiss={() => setMessage('')} />
      )}

      <div className="rounded-xl border p-6" style={{ borderColor: 'var(--border)', backgroundColor: 'var(--card)' }}>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {fields.map(f => (
            <div key={f.key}>
              <label className="mb-1.5 block text-sm font-medium">{f.label}</label>
              {f.type === 'select' ? (
                <Select
                  value={form?.[f.key] || ''}
                  onChange={v => set(f.key, v)}
                  options={f.options!.map(o => ({ value: o.value, label: o.label }))}
                />
              ) : (
                <Input
                  type={f.type}
                  value={form?.[f.key] !== undefined ? String(form[f.key]) : ''}
                  onChange={v => set(f.key, v)}
                  placeholder={f.placeholder}
                  className="w-full"
                />
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
