"use client";

/**
 * The settings areas (after TradeLocker's "Settings in TradeLocker"):
 * Platform settings and Chart settings, each toggle real — one-click
 * trading (the floating ticket), trades on chart, push notifications
 * (the browser's own permission), the ask line, log out; and on the
 * chart side the reference's options that this terminal actually has.
 * Nothing here is decorative: every row changes behavior.
 */

import { useEffect, useState } from "react";
import { api, clearToken } from "@/lib/api";
import { useSettings, updateSettings, enableNotifications,
         type ChartSettings } from "@/lib/settings";
import SecurityPanel from "./SecurityPanel";

function Row({ label, hint, children }: {
  label: string; hint?: string; children: React.ReactNode;
}) {
  return (
    <div className="settings-row">
      <div>
        <div>{label}</div>
        {hint && <div className="faint" style={{ fontSize: 11 }}>{hint}</div>}
      </div>
      {children}
    </div>
  );
}

export default function SettingsModal({ onClose }: { onClose: () => void }) {
  const settings = useSettings();
  const [notifState, setNotifState] = useState<string>("");
  const [section, setSection] = useState<"platform" | "chart" | "security">("platform");

  useEffect(() => {
    if (typeof Notification !== "undefined") {
      setNotifState(Notification.permission);
    }
  }, []);

  async function toggleNotifications(on: boolean) {
    if (on) {
      const ok = await enableNotifications();
      if (!ok) {
        setNotifState(Notification?.permission ?? "unsupported");
        return;
      }
      setNotifState("granted");
      updateSettings({ platform: { pushNotifications: true } });
    } else {
      updateSettings({ platform: { pushNotifications: false } });
    }
  }

  const chart = (patch: Partial<ChartSettings>) =>
    updateSettings({ chart: patch });

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <header>
          <strong>Settings</strong>
          <span className="spacer" />
          <button onClick={onClose} title="close">✕</button>
        </header>

        <div className="tabs">
          <button className={section === "platform" ? "active" : ""}
                  onClick={() => setSection("platform")}>Platform</button>
          <button className={section === "chart" ? "active" : ""}
                  onClick={() => setSection("chart")}>Chart</button>
          <button className={section === "security" ? "active" : ""}
                  onClick={() => setSection("security")}>Security</button>
        </div>

        {section === "platform" && (
          <div className="settings-body">
            <Row label="One Click Trading"
                 hint="the floating SELL/BUY ticket over the chart">
              <input type="checkbox"
                     checked={settings.platform.oneClickTrading}
                     onChange={(e) => updateSettings({
                       platform: { oneClickTrading: e.target.checked } })} />
            </Row>
            <Row label="Trades on chart"
                 hint="open positions drawn as entry lines on their chart">
              <input type="checkbox"
                     checked={settings.platform.tradesOnChart}
                     onChange={(e) => updateSettings({
                       platform: { tradesOnChart: e.target.checked } })} />
            </Row>
            <Row label="Show chart ask price" hint="the green dashed ask line">
              <input type="checkbox"
                     checked={settings.platform.showAskLine}
                     onChange={(e) => updateSettings({
                       platform: { showAskLine: e.target.checked } })} />
            </Row>
            <Row label="Push notifications"
                 hint={notifState === "denied"
                        ? "the browser blocked notifications for this site"
                        : notifState === "unsupported"
                        ? "this browser has no notification support"
                        : "alerts surface as browser notifications"}>
              <input type="checkbox" disabled={notifState === "denied"}
                     checked={settings.platform.pushNotifications}
                     onChange={(e) => toggleNotifications(e.target.checked)} />
            </Row>
            <Row label="Log out"
                 hint="revokes every session on the server, then clears this device's token">
              <button onClick={async () => {
                // The token names a session row now, so logging out is a
                // server action: revoke it there, then forget it here. If the
                // call fails (offline, expired), the local token still goes —
                // a device that cannot reach the server must not keep a
                // usable string.
                try {
                  await api.post("/api/auth/logout", {});
                } catch { /* the revoke is best-effort; the local clear is not */ }
                clearToken();
                window.location.href = "/login";
              }}>Log out</button>
            </Row>
          </div>
        )}

        {section === "security" && <SecurityPanel />}

        {section === "chart" && (
          <div className="settings-body">
            <Row label="Price line" hint="the last price's dashed line">
              <input type="checkbox"
                     checked={settings.chart.priceLine}
                     onChange={(e) => chart({ priceLine: e.target.checked })} />
            </Row>
            <Row label="Previous day close line" hint="computed from the bars">
              <input type="checkbox"
                     checked={settings.chart.prevDayCloseLine}
                     onChange={(e) => chart({ prevDayCloseLine: e.target.checked })} />
            </Row>
            <Row label="High and low labels" hint="the visible range's extremes">
              <input type="checkbox"
                     checked={settings.chart.highLowLabels}
                     onChange={(e) => chart({ highLowLabels: e.target.checked })} />
            </Row>
            <Row label="Countdown to bar close" hint="next bar open, mm:ss">
              <input type="checkbox"
                     checked={settings.chart.countdown}
                     onChange={(e) => chart({ countdown: e.target.checked })} />
            </Row>
            <Row label="Logarithmic scale" hint="log price axis">
              <input type="checkbox"
                     checked={settings.chart.logScale}
                     onChange={(e) => chart({ logScale: e.target.checked })} />
            </Row>
            <Row label="Watermark" hint="symbol · timeframe on the canvas">
              <input type="checkbox"
                     checked={settings.chart.watermark}
                     onChange={(e) => chart({ watermark: e.target.checked })} />
            </Row>
            <Row label="Crosshair style">
              <select value={settings.chart.crosshairStyle}
                      onChange={(e) => chart({
                        crosshairStyle: e.target.value as "cross" | "dashed" })}>
                <option value="cross">cross</option>
                <option value="dashed">dashed</option>
              </select>
            </Row>
            <Row label="Precision" hint="price digits (auto: by magnitude)">
              <select value={String(settings.chart.precision)}
                      onChange={(e) => chart({
                        precision: e.target.value === "auto"
                          ? "auto" : Number(e.target.value) as 2 | 5 })}>
                <option value="auto">auto</option>
                <option value="5">5</option>
                <option value="2">2</option>
              </select>
            </Row>
            <Row label="Timezone" hint="chart time labels">
              <select value={settings.chart.timezone}
                      onChange={(e) => chart({
                        timezone: e.target.value as "local" | "utc" })}>
                <option value="local">local</option>
                <option value="utc">UTC</option>
              </select>
            </Row>
          </div>
        )}
      </div>
    </div>
  );
}
