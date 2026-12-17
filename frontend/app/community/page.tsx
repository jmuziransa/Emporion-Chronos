"use client";

/**
 * The community (Plan §37) — verified leaderboards (composite risk score,
 * never raw return), the idea feed ranked honestly by construction, chat
 * with its moderation, and copy discovery. Chat never carries trading
 * authority; the join action routes to the copy-group rail flow.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";

type Tab = "leaderboard" | "feed" | "chat" | "discovery";

export default function CommunityPage() {
  const [tab, setTab] = useState<Tab>("leaderboard");
  const [board, setBoard] = useState<any>(null);
  const [feed, setFeed] = useState<any>(null);
  const [discovery, setDiscovery] = useState<any>(null);
  const [profile, setProfile] = useState<any>(null);
  const [rooms, setRooms] = useState<any[]>([]);
  const [activeRoom, setActiveRoom] = useState<any>(null);
  const [messages, setMessages] = useState<any[]>([]);
  const [draft, setDraft] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const feedRef = useRef<HTMLDivElement>(null);

  const loadBoard = useCallback(() => {
    api.get("/api/social/leaderboard").then(setBoard).catch((e: any) => setError(e.message));
  }, []);

  const loadFeed = useCallback(() => {
    api.get("/api/social/feed").then(setFeed).catch((e: any) => setError(e.message));
  }, []);

  const loadDiscovery = useCallback(() => {
    api.get("/api/social/discovery?min_record_days=30").then(setDiscovery)
      .catch((e: any) => setError(e.message));
  }, []);

  const loadRooms = useCallback(() => {
    api.get("/api/social/rooms").then(setRooms).catch(() => {});
  }, []);

  useEffect(() => {
    loadBoard();
    loadFeed();
    loadDiscovery();
    loadRooms();
  }, [loadBoard, loadFeed, loadDiscovery, loadRooms]);

  async function openRoom(room: any) {
    setActiveRoom(room);
    setMessages(await api.get(`/api/social/rooms/${room.id}/messages`));
  }

  async function send() {
    if (!activeRoom || !draft.trim()) return;
    const out = await api.post(`/api/social/rooms/${activeRoom.id}/messages`,
                               { body: draft });
    setDraft("");
    if (!out.posted) {
      setNotice(out.reason);
      return;
    }
    setNotice(null);
    setMessages(await api.get(`/api/social/rooms/${activeRoom.id}/messages`));
  }

  async function moderate(action: string, message: any) {
    const reason = action === "remove_message"
      ? "unverifiable claim — chat never carries trading authority (§37.4)"
      : "repeated violations";
    try {
      await api.post(`/api/social/rooms/${activeRoom.id}/moderate`, {
        action, target_message_id: message.id,
        target_user_id: message.author_id, reason, minutes: 60,
      });
      setMessages(await api.get(`/api/social/rooms/${activeRoom.id}/messages`));
    } catch (err: any) {
      setError(err instanceof ApiError ? String(err.detail ?? err.message) : err.message);
    }
  }

  const band = (b: string) =>
    b === "low" ? "var(--up)" : b === "moderate" ? "#b39ddb" : "var(--down)";

  return (
    <>
      <div className="topbar">
        <span className="brand">EMPORION<span style={{ color: "var(--accent)" }}>·</span>CHRONOS</span>
        <div className="tabs">
          {(["leaderboard", "feed", "chat", "discovery"] as const).map((t) => (
            <button key={t} className={tab === t ? "active" : ""}
                    onClick={() => setTab(t)}>{t}</button>
          ))}
        </div>
        <span className="spacer" />
        <a href="/" style={{ color: "var(--text-dim)", textDecoration: "none", fontSize: 12 }}>← terminal</a>
      </div>

      <div style={{ padding: 12, maxWidth: 960, margin: "0 auto" }} ref={feedRef}>
        {error && <div className="verdict rejected" style={{ marginBottom: 10 }}>{error}</div>}
        {notice && <div className="verdict filled" style={{ marginBottom: 10 }}>{notice}</div>}
        {profile && (
          <div className="panel" style={{ marginBottom: 10 }}>
            <header>
              profile #{profile.user_id}
              <button style={{ padding: "2px 8px", fontSize: 11, marginLeft: 8 }}
                      onClick={() => setProfile(null)}>close</button>
            </header>
            <div className="panel-body">
              <div className="dim">{profile.bio || "no bio — the numbers below come from the ledger, not a form"}</div>
              <div style={{ display: "flex", gap: 18, marginTop: 8, fontSize: 13 }}>
                <span>records <strong>{profile.certified_records.length}</strong></span>
                <span>ideas <strong>{profile.ideas.published}</strong>
                  {" "}(hit {profile.ideas.hit_target} · stopped {profile.ideas.stopped} · open {profile.ideas.open})</span>
                <span>followers <strong>{profile.followers}</strong></span>
                <span>listings <strong>{profile.listings}</strong></span>
              </div>
            </div>
          </div>
        )}

        {tab === "leaderboard" && (
          <div className="panel">
            <header>Verified leaderboard
              {board && <span className="faint"> · {board.formula}</span>}
            </header>
            <div className="panel-body">
              <table className="grid">
                <thead><tr><th>#</th><th>Trader</th><th>Score</th><th>Band</th><th>Max DD %</th><th>Record</th><th>Trades</th></tr></thead>
                <tbody>
                  {(board?.rows ?? []).map((r: any, i: number) => (
                    <tr key={r.user_id} style={{ cursor: "pointer" }}
                        onClick={() => api.get(`/api/social/profiles/${r.user_id}`).then(setProfile)}>
                      <td>{i + 1}</td>
                      <td>trader #{r.user_id}</td>
                      <td className="mono">{r.composite_score.toFixed(1)}</td>
                      <td style={{ color: band(r.band) }}>{r.band}</td>
                      <td>{r.max_drawdown_pct.toFixed(2)}</td>
                      <td className="faint">{r.record_days}d</td>
                      <td className="faint">{r.total_trades}</td>
                    </tr>
                  ))}
                  {board && board.rows.length === 0 && (
                    <tr><td colSpan={7} className="empty">no certified records yet — paper wins never rank here</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === "feed" && (
          <>
            {feed && <div className="faint" style={{ fontSize: 11, marginBottom: 8 }}>{feed.formula}</div>}
            {(feed?.rows ?? []).map((row: any) => (
              <div key={row.id} className="panel" style={{ marginBottom: 8 }}>
                <header>
                  {row.symbol} · {row.direction} · {row.timeframe}
                  <span className={`badge ${row.outcome === "hit_target" ? "env-paper" : row.outcome === "stopped" ? "env-live" : "env-demo"}`}>
                    {row.outcome ?? "unscored"}
                  </span>
                  <span className="faint">author band: {row.author_record_band ?? "none"}</span>
                  <span className="spacer" />
                  <span className="faint">score {row.feed_score.toFixed(2)}</span>
                </header>
                <div className="panel-body" style={{ fontSize: 13 }}>
                  <div style={{ fontWeight: 600, marginBottom: 4 }}>{row.title}</div>
                  <div className="faint">{row.outcome_detail || "—"}</div>
                  <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
                    <button style={{ padding: "3px 10px", fontSize: 12 }}
                            onClick={() => api.post(`/api/social/ideas/${row.id}/engage/save`)
                              .then(loadFeed)}>save ({row.saves})</button>
                    <button style={{ padding: "3px 10px", fontSize: 12 }}
                            onClick={() => api.post(`/api/social/ideas/${row.id}/engage/react`)
                              .then(loadFeed)}>react ({row.reactions})</button>
                    <button style={{ padding: "3px 10px", fontSize: 12 }}
                            onClick={() => api.post(`/api/social/ideas/${row.id}/score`)
                              .then(loadFeed)}>score the outcome</button>
                  </div>
                </div>
              </div>
            ))}
            {feed && feed.rows.length === 0 && <div className="empty">no published ideas yet</div>}
          </>
        )}

        {tab === "chat" && (
          <div style={{ display: "grid", gridTemplateColumns: "220px 1fr", gap: 8 }}>
            <div className="panel">
              <header>Rooms</header>
              <div className="panel-body">
                {rooms.map((r: any) => (
                  <div key={r.id} onClick={() => openRoom(r)}
                       style={{ padding: "4px 6px", cursor: "pointer",
                                background: activeRoom?.id === r.id ? "var(--panel-2)" : undefined,
                                borderRadius: 4, fontSize: 13 }}>
                    {r.slug}
                    {r.quality_state && <span className="badge env-live" style={{ marginLeft: 6, fontSize: 10 }}>{r.quality_state}</span>}
                    {r.is_private && <span className="faint" style={{ marginLeft: 6 }}>private</span>}
                  </div>
                ))}
                {rooms.length === 0 && <div className="empty">no rooms</div>}
              </div>
            </div>
            <div className="panel">
              <header>{activeRoom ? activeRoom.slug : "pick a room"}
                {activeRoom?.quality_state &&
                  <span className="badge env-live" style={{ marginLeft: 8 }}>
                    feed quality: {activeRoom.quality_state}
                  </span>}
              </header>
              <div className="panel-body">
                {!activeRoom && <div className="empty">public rooms are moderated; chat never carries trading authority</div>}
                {activeRoom && (
                  <>
                    <div style={{ display: "flex", flexDirection: "column", gap: 4, maxHeight: 360, overflowY: "auto" }}>
                      {messages.map((m: any) => (
                        <div key={m.id} style={{ fontSize: 13 }}>
                          {m.hidden ? (
                            <span className="faint" style={{ fontStyle: "italic" }}>
                              [removed: {m.hidden_reason}]
                            </span>
                          ) : (
                            <>
                              <span className="mono dim">#{m.author_id}</span>: {m.body}
                              <button style={{ padding: "0 6px", fontSize: 10, marginLeft: 6 }}
                                      onClick={() => moderate("remove_message", m)}>remove</button>
                            </>
                          )}
                        </div>
                      ))}
                    </div>
                    <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
                      <input value={draft} onChange={(e) => setDraft(e.target.value)}
                             onKeyDown={(e) => e.key === "Enter" && send()}
                             placeholder="say something honest" style={{ flex: 1 }} />
                      <button className="primary" onClick={send}>send</button>
                    </div>
                  </>
                )}
              </div>
            </div>
          </div>
        )}

        {tab === "discovery" && (
          <div className="panel">
            <header>Copy discovery
              {discovery && <span className="faint"> · {discovery.join_note}</span>}
            </header>
            <div className="panel-body">
              <table className="grid">
                <thead><tr><th>Leader</th><th>Score</th><th>Band</th><th>Max DD %</th><th>Record</th><th>Followers</th><th>Slippage</th></tr></thead>
                <tbody>
                  {(discovery?.rows ?? []).map((r: any) => (
                    <tr key={r.user_id}>
                      <td>trader #{r.user_id}</td>
                      <td className="mono">{r.composite_score.toFixed(1)}</td>
                      <td style={{ color: band(r.band) }}>{r.band}</td>
                      <td>{r.max_drawdown_pct.toFixed(2)}</td>
                      <td className="faint">{r.record_days}d</td>
                      <td>{r.followers}</td>
                      <td className="faint" style={{ fontSize: 11 }}>{r.slippage_divergence}</td>
                    </tr>
                  ))}
                  {discovery && discovery.rows.length === 0 && (
                    <tr><td colSpan={7} className="empty">no leaders meet the filter (90 days certified by default)</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </>
  );
}
