"use client";

/**
 * The live-trading ceremony (§23.3) — the account's last gate before real
 * money, and the only one that cannot be clicked through.
 *
 * Two steps, with a cooling delay between them, because that is what the API
 * enforces: the request is recorded (checklist + typed phrase + a code when
 * 2FA is enrolled), waits `EMPORION_LIVE_CEREMONY_COOLING_S` (24 h by
 * default), and only then does a second call with a fresh code flip
 * `live_permitted`. The permission decays after 180 days and must be earned
 * again — the panel says so instead of quietly refusing months later.
 *
 * The typed phrase is derived from the account's own label by the server and
 * echoed back on a failed attempt, so this component never guesses it.
 */

import { useCallback, useEffect, useState } from "react";
import { ApiError, api } from "@/lib/api";

const ITEMS: [key: string, text: string][] = [
  ["attestations_reviewed",
   "I have reviewed this account's attestations (API trading, bots, copying)."],
  ["rails_reviewed",
   "I have read the seven rails as they are set on this account — allowlist, position cap, daily loss, duplicate, hours, order ceiling, kill switch."],
  ["kill_switch_tested",
   "I have set the kill switch on this account and released it, so I know where it is and what it does."],
  ["costs_understood",
   "I understand the costs: spread, commission and slippage are real and are charged on every trade."],
  ["live_consequences_acknowledged",
   "I understand that live trading can lose real money, including more than I expect, and that no label here is a guarantee."],
];

export default function LiveCeremony({ accountId, label, livePermitted, onChanged }: {
  accountId: number;
  label: string;
  livePermitted: boolean;
  onChanged?: () => void;
}) {
  const [checked, setChecked] = useState<Record<string, boolean>>({});
  const [phrase, setPhrase] = useState("");
  const [expected, setExpected] = useState<string>("");
  const [code, setCode] = useState("");
  const [missing, setMissing] = useState<string[]>([]);
  const [pendingUntil, setPendingUntil] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const expectedFrom = useCallback(
    () => `TRADE LIVE ${label.trim().split(/\s+/).join(" ").toUpperCase()}`,
    [label]);

  useEffect(() => { setExpected(expectedFrom()); }, [expectedFrom]);

  // A pending request outlives the page: on mount, ask where the ceremony
  // stands so a reload does not look like nothing was ever requested.
  const refreshState = useCallback(async () => {
    try {
      const state = await api.get(`/api/accounts/${accountId}/live-ceremony`);
      if (state.expected_phrase) setExpected(state.expected_phrase);
      if (state.pending) {
        setPendingUntil(state.pending.grants_at ?? null);
        setReady(Boolean(state.pending.ready));
        setNote("a request is recorded for this account — the cooling delay is running");
      } else {
        setPendingUntil(null);
        setReady(false);
      }
      if (state.live_permitted) onChanged?.();
    } catch { /* the form still works without the state read */ }
  }, [accountId, onChanged]);
  useEffect(() => { refreshState(); }, [refreshState]);

  const allChecked = ITEMS.every(([key]) => checked[key]);

  function reasonOf(err: unknown): { text: string; missing?: string[] } {
    if (err instanceof ApiError) {
      const detail: any = (err.detail as any)?.detail ?? err.detail;
      if (detail && typeof detail === "object") {
        const rail = detail.reason
          ? `${detail.reason}${detail.remedy ? ` — ${detail.remedy}` : ""}`
          : "";
        return { text: rail || err.message, missing: detail.missing };
      }
      if (typeof detail === "string") return { text: detail };
    }
    return { text: String((err as Error)?.message ?? err) };
  }

  async function request() {
    setBusy(true);
    setError(null);
    setNote(null);
    setMissing([]);
    try {
      const body: Record<string, unknown> = {
        ...Object.fromEntries(ITEMS.map(([key]) => [key, Boolean(checked[key])])),
        phrase,
      };
      if (code) body.totp_code = code;
      const out = await api.post(`/api/accounts/${accountId}/live-ceremony`, body);
      if (out.passed) {
        setNote("Live authorization granted. It decays in 180 days.");
        onChanged?.();
      } else if (out.pending) {
        setPendingUntil(out.grants_at ?? null);
        setReady(false);
        setNote(out.detail ?? "the request is recorded; confirm after the cooling delay");
      } else {
        setMissing(out.missing ?? []);
        if (out.expected_phrase) setExpected(out.expected_phrase);
        setError(out.detail ?? "the ceremony is incomplete");
      }
    } catch (err) {
      const r = reasonOf(err);
      setMissing(r.missing ?? []);
      setError(r.text);
    } finally {
      setBusy(false);
    }
  }

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      const body: Record<string, unknown> = {};
      if (code) body.totp_code = code;
      const out = await api.post(`/api/accounts/${accountId}/live-ceremony/confirm`, body);
      if (out.passed) {
        setPendingUntil(null);
        setReady(false);
        setNote("Live authorization granted. It decays in 180 days.");
        onChanged?.();
      } else {
        setError(out.reason ?? out.detail ?? "the confirmation was refused");
      }
    } catch (err) {
      setError(reasonOf(err).text);
    } finally {
      setBusy(false);
    }
  }

  if (livePermitted) {
    return (
      <div className="card" style={{ marginTop: 12 }}>
        <div><strong>Live authorization</strong> — granted</div>
        <div className="dim" style={{ marginTop: 6, fontSize: 12 }}>
          This account may place live orders. The authorization expires 180 days
          after the ceremony; renew it before then or live orders stop.
        </div>
      </div>
    );
  }

  return (
    <div className="card" style={{ marginTop: 12 }}>
      <div><strong>Go live on “{label}”</strong></div>
      <div className="dim" style={{ marginTop: 4, fontSize: 12 }}>
        Real money. Five answers, a typed phrase, a code if 2FA is enrolled, and a
        cooling delay before the account may trade live.
      </div>

      <div style={{ display: "grid", gap: 6, marginTop: 10 }}>
        {ITEMS.map(([key, text]) => (
          <label key={key} style={{ display: "flex", gap: 8, alignItems: "flex-start",
                                    fontSize: 12 }}>
            <input type="checkbox" style={{ width: 16, marginTop: 2 }}
                   checked={Boolean(checked[key])}
                   onChange={(e) => setChecked({ ...checked, [key]: e.target.checked })} />
            <span className={missing.includes(key) ? "error" : undefined}>{text}</span>
          </label>
        ))}
      </div>

      <div style={{ marginTop: 10 }}>
        <div className="faint" style={{ fontSize: 11, marginBottom: 4 }}>
          type exactly: <code>{expected}</code>
        </div>
        <input value={phrase} onChange={(e) => setPhrase(e.target.value)}
               placeholder={expected} style={{ width: "100%" }} />
      </div>

      <div style={{ marginTop: 8 }}>
        <div className="faint" style={{ fontSize: 11, marginBottom: 4 }}>
          authenticator code — required if this account has 2FA
        </div>
        <input value={code} onChange={(e) => setCode(e.target.value)}
               inputMode="numeric" placeholder="123456" style={{ width: 140 }} />
      </div>

      {error && <div className="error" style={{ marginTop: 8 }}>{error}</div>}
      {note && <div className="dim" style={{ marginTop: 8 }}>{note}</div>}

      <div style={{ display: "flex", gap: 6, marginTop: 10 }}>
        <button disabled={busy || !allChecked || !phrase}
                onClick={request} style={{ flex: 1 }}>
          Request live authorization
        </button>
        <button disabled={busy || (pendingUntil != null && !ready)} onClick={confirm}
                title={ready ? "the cooling delay has elapsed"
                             : "possible after the cooling delay"}>
          Confirm
        </button>
      </div>
      {pendingUntil && (
        <div className="faint" style={{ fontSize: 11, marginTop: 6 }}>
          {ready
            ? "the cooling delay has elapsed — a code completes the ceremony"
            : `confirm becomes possible at ${new Date(pendingUntil).toLocaleString()}`}
        </div>
      )}
    </div>
  );
}
