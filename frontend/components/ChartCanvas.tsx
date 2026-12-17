"use client";

/**
 * The chart (Plan §35.2) — candles, volume, crosshair, timeframe switch.
 *
 * The renderer follows the vendored vela's public data model (assistance/
 * vela, studied per the borrowing guide): { time, open, high, low, close,
 * volume } series fed at the same granularity. Keeping the internal
 * renderer on vela's shape makes swapping in the vendored library a
 * drop-in once its build is wired to CI; today the terminal ships with a
 * dependency-free canvas renderer that draws exactly what the API said —
 * an empty symbol shows empty, never a synthesized candle (§35.3).
 */

import { useCallback, useEffect, useRef, useState } from "react";

export type Bar = {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
};

export const TIMEFRAMES = ["M1", "M5", "M15", "H1", "H4", "D1"] as const;

const UP = "#26a69a";
const DOWN = "#ef5350";
const PRICE_W = 64;
const TIME_H = 22;
const VOL_H = 56;

export default function ChartCanvas({
  bars,
  symbol,
  timeframe,
  onTimeframe,
}: {
  bars: Bar[];
  symbol: string;
  timeframe: string;
  onTimeframe: (tf: string) => void;
}) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [size, setSize] = useState({ w: 800, h: 420 });
  const [hover, setHover] = useState<{ x: number; y: number } | null>(null);

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => {
      setSize({ w: el.clientWidth, h: el.clientHeight });
    });
    ro.observe(el);
    setSize({ w: el.clientWidth, h: el.clientHeight });
    return () => ro.disconnect();
  }, []);

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = size.w * dpr;
    canvas.height = size.h * dpr;
    const g = canvas.getContext("2d");
    if (!g) return;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, size.w, size.h);

    const plotW = size.w - PRICE_W;
    const plotH = size.h - TIME_H;
    const volTop = plotH - VOL_H;

    // grid
    g.strokeStyle = "#1b1f29";
    g.lineWidth = 1;
    for (let i = 1; i < 6; i++) {
      const y = ((plotH - VOL_H) * i) / 6;
      g.beginPath();
      g.moveTo(0, y);
      g.lineTo(plotW, y);
      g.stroke();
    }

    if (!bars.length) {
      g.fillStyle = "#5c6474";
      g.font = "12px ui-monospace, monospace";
      g.fillText(`no ${timeframe} bars for ${symbol} yet`, 16, 24);
      return;
    }

    let hi = -Infinity;
    let lo = Infinity;
    for (const b of bars) {
      hi = Math.max(hi, b.high);
      lo = Math.min(lo, b.low);
    }
    const pad = (hi - lo) * 0.06 || 0.0005;
    hi += pad;
    lo -= pad;

    const candleW = Math.max(1, (plotW / bars.length) * 0.62);
    const step = plotW / bars.length;
    const priceTop = 0;
    const priceH = volTop;
    const yOf = (p: number) => priceTop + ((hi - p) / (hi - lo)) * priceH;

    let volMax = 0;
    for (const b of bars) volMax = Math.max(volMax, b.volume);

    bars.forEach((b, i) => {
      const x = i * step + step / 2;
      const up = b.close >= b.open;
      g.strokeStyle = up ? UP : DOWN;
      g.fillStyle = up ? UP : DOWN;
      g.lineWidth = 1;
      g.beginPath();
      g.moveTo(Math.round(x) + 0.5, yOf(b.high));
      g.lineTo(Math.round(x) + 0.5, yOf(b.low));
      g.stroke();
      const yO = yOf(b.open);
      const yC = yOf(b.close);
      const top = Math.min(yO, yC);
      g.fillRect(x - candleW / 2, top, candleW, Math.max(1, Math.abs(yC - yO)));
      // volume
      const vh = volMax ? (b.volume / volMax) * (VOL_H - 8) : 0;
      g.globalAlpha = 0.35;
      g.fillRect(x - candleW / 2, plotH - vh, candleW, vh);
      g.globalAlpha = 1;
    });

    // last price line + label
    const last = bars[bars.length - 1];
    const y = yOf(last.close);
    g.strokeStyle = "#4f8cff";
    g.setLineDash([3, 3]);
    g.beginPath();
    g.moveTo(0, y);
    g.lineTo(plotW, y);
    g.stroke();
    g.setLineDash([]);
    g.fillStyle = "#4f8cff";
    g.fillRect(plotW + 1, y - 9, PRICE_W - 2, 18);
    g.fillStyle = "#fff";
    g.font = "11px ui-monospace, monospace";
    g.fillText(last.close.toFixed(5), plotW + 6, y + 4);

    // price scale
    g.fillStyle = "#5c6474";
    for (let i = 0; i <= 6; i++) {
      const p = lo + ((hi - lo) * (6 - i)) / 6;
      const yy = (priceH * i) / 6;
      g.fillText(p.toFixed(5), plotW + 6, yy + 4);
    }

    // time labels
    g.fillText(
      new Date(last.time).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      plotW - 46,
      size.h - 7,
    );

    // crosshair
    if (hover && hover.x < plotW) {
      g.strokeStyle = "#3a4150";
      g.setLineDash([2, 3]);
      g.beginPath();
      g.moveTo(hover.x, 0);
      g.lineTo(hover.x, plotH);
      g.moveTo(0, hover.y);
      g.lineTo(plotW, hover.y);
      g.stroke();
      g.setLineDash([]);
      const idx = Math.min(bars.length - 1, Math.floor(hover.x / step));
      const b = bars[idx];
      const p = hi - ((hi - lo) * hover.y) / priceH;
      g.fillStyle = "#171b24";
      g.fillRect(plotW + 1, hover.y - 9, PRICE_W - 2, 18);
      g.strokeStyle = "#3a4150";
      g.strokeRect(plotW + 1, hover.y - 9, PRICE_W - 2, 18);
      g.fillStyle = "#d6dae3";
      g.font = "11px ui-monospace, monospace";
      g.fillText(p.toFixed(5), plotW + 6, hover.y + 4);
      // the hovered candle's numbers, top-left
      g.fillStyle = "#8b93a5";
      g.fillText(
        `O ${b.open.toFixed(5)}  H ${b.high.toFixed(5)}  L ${b.low.toFixed(5)}  C ${b.close.toFixed(5)}`,
        8, 14,
      );
    }
  }, [bars, size, hover, symbol, timeframe]);

  useEffect(() => {
    draw();
  }, [draw]);

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <div className="tabs" style={{ paddingLeft: 8, borderBottom: "1px solid var(--border)" }}>
        {TIMEFRAMES.map((tf) => (
          <button key={tf} className={tf === timeframe ? "active" : ""}
                  onClick={() => onTimeframe(tf)}>{tf}</button>
        ))}
        <span style={{ flex: 1 }} />
        <span className="mono" style={{ paddingRight: 10, color: "var(--text-dim)" }}>
          {symbol}
        </span>
      </div>
      <div ref={wrapRef} style={{ flex: 1, minHeight: 0, position: "relative" }}
           onMouseMove={(e) => {
             const r = e.currentTarget.getBoundingClientRect();
             setHover({ x: e.clientX - r.left, y: e.clientY - r.top });
           }}
           onMouseLeave={() => setHover(null)}>
        <canvas ref={canvasRef} style={{ width: "100%", height: "100%", display: "block" }} />
      </div>
    </div>
  );
}
