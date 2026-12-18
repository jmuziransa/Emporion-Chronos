"use client";

/**
 * The chart (Plan §35.2, §35.6, after the TradeLocker references) —
 * candles, volume, crosshair, timeframe switch, drawing objects, and
 * the settings the references put in their settings areas (their
 * "Settings in TradeLocker" support article): trades on chart, the ask
 * price line, the previous day's close, high/low labels, a countdown to
 * the bar close, log scale, the watermark, the crosshair style, price
 * precision and the timezone.
 *
 * Everything drawn is drawn from real data: bars from the data plane,
 * the ask from the live quote, the previous close from the bars
 * themselves, positions from the account — never a synthesized value.
 *
 * The renderer follows the vendored vela's public data model (assistance/
 * vela, studied per the borrowing guide): { time, open, high, low, close,
 * volume } series fed at the same granularity — an empty symbol shows
 * empty, never a synthesized candle (§35.3).
 */

import { useCallback, useEffect, useRef, useState } from "react";
import type { ChartSettings } from "@/lib/settings";

export type Bar = {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
};

/** §35.6 drawing objects — the chart snapshot's portable shape. */
export type Drawing = {
  type: "trend" | "hline" | "rect";
  points: { time: number; price: number }[];
};

export const TIMEFRAMES = ["M1", "M5", "M15", "H1", "H4", "D1"] as const;

const TF_SECONDS: Record<string, number> = {
  M1: 60, M5: 300, M15: 900, H1: 3600, H4: 14400, D1: 86400,
};

const UP = "#26a69a";
const DOWN = "#ef5350";
const DRAW = "#14b8a6";
const PRICE_W = 64;
const TIME_H = 22;
const VOL_H = 56;

const DEFAULT_CHART: ChartSettings = {
  autoScale: true, logScale: false, priceLine: true,
  prevDayCloseLine: false, highLowLabels: true, countdown: true,
  crosshairStyle: "cross", watermark: true, precision: "auto",
  timezone: "local",
};

export type ChartPosition = {
  instrument: string;
  qty: number;            // signed: + long, - short
  avg_price: number | null;
};

export default function ChartCanvas({
  bars,
  symbol,
  timeframe,
  onTimeframe,
  drawTool = null,
  drawings = [],
  onAddDrawing,
  onUndo,
  onRedo,
  settings,
  positions = [],
  askPrice,
  chartType = "candles",
  overlay = "none",
  exportCanvasRef,
}: {
  bars: Bar[];
  symbol: string;
  timeframe: string;
  onTimeframe: (tf: string) => void;
  drawTool?: string | null;
  drawings?: Drawing[];
  onAddDrawing?: (d: Drawing) => void;
  onUndo?: () => void;
  onRedo?: () => void;
  settings?: Partial<ChartSettings>;
  positions?: ChartPosition[];
  askPrice?: number | null;
  chartType?: "candles" | "line";
  overlay?: "none" | "sma9";
  exportCanvasRef?: { current: HTMLCanvasElement | null };
}) {
  const s: ChartSettings = { ...DEFAULT_CHART, ...settings };

  const wrapRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [size, setSize] = useState({ w: 800, h: 420 });
  const [hover, setHover] = useState<{ x: number; y: number } | null>(null);
  const [dragStart, setDragStart] = useState<{ x: number; y: number } | null>(null);
  const [now, setNow] = useState(Date.now());

  // the scale, shared by drawing and rendering (set during draw; kept in
  // a ref so the mouse handlers map pixels -> {time, price} the same way)
  const scaleRef = useRef<{
    step: number; hi: number; lo: number; priceH: number; plotW: number;
    timeAt: (x: number) => number; priceAt: (y: number) => number;
    xAt: (t: number) => number; yAt: (p: number) => number;
  } | null>(null);

  // the countdown needs a ticking clock; nothing else does
  useEffect(() => {
    if (!s.countdown) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [s.countdown]);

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

  const digits = useCallback((p: number) => {
    const a = Math.abs(p);
    const d = s.precision === "auto"
      ? (a >= 500 ? 2 : a >= 20 ? 3 : 5)   // indices/metals · JPY-class · forex
      : s.precision;
    return p.toFixed(d);
  }, [s.precision]);

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    if (exportCanvasRef) exportCanvasRef.current = canvas;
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
      scaleRef.current = null;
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
    // the ask line and position lines ride inside the scale
    const myPositions = positions.filter(
      (p) => p.instrument === symbol && p.avg_price !== null);
    if (askPrice != null) {
      hi = Math.max(hi, askPrice);
      lo = Math.min(lo, askPrice);
    }
    for (const p of myPositions) {
      hi = Math.max(hi, p.avg_price!);
      lo = Math.min(lo, p.avg_price!);
    }
    const pad = (hi - lo) * 0.06 || 0.0005;
    hi += pad;
    lo -= pad;

    // log scale (the reference's "Logarithmic scale"): the mapping
    // changes, the meaning doesn't
    const lhi = s.logScale ? Math.log(hi) : hi;
    const llo = s.logScale ? Math.log(lo) : lo;
    const yOf = (p: number) => {
      const v = s.logScale ? Math.log(p) : p;
      return ((lhi - v) / (lhi - llo)) * volTop;
    };
    const pOf = (y: number) => {
      const v = llo + ((lhi - llo) * (volTop - y)) / volTop;
      return s.logScale ? Math.exp(v) : v;
    };

    const candleW = Math.max(1, (plotW / bars.length) * 0.62);
    const step = plotW / bars.length;
    const xOf = (i: number) => i * step + step / 2;
    const iOf = (x: number) =>
      Math.max(0, Math.min(bars.length - 1, Math.floor(x / step)));

    scaleRef.current = {
      step, hi, lo, priceH: volTop, plotW,
      timeAt: (x) => bars[iOf(x)].time,
      priceAt: (y) => pOf(y),
      xAt: (t) => {
        let best = 0;
        let bestD = Infinity;
        for (let i = 0; i < bars.length; i++) {
          const d = Math.abs(bars[i].time - t);
          if (d < bestD) { bestD = d; best = i; }
        }
        return xOf(best);
      },
      yAt: yOf,
    };

    let volMax = 0;
    for (const b of bars) volMax = Math.max(volMax, b.volume);

    // watermark (the reference's chart watermark: symbol · timeframe)
    if (s.watermark) {
      g.save();
      g.globalAlpha = 0.05;
      g.fillStyle = "#8b93a5";
      g.font = `600 ${Math.max(28, Math.floor(plotW / 14))}px ui-monospace, monospace`;
      g.textAlign = "center";
      g.fillText(`${symbol} · ${timeframe}`, plotW / 2, volTop / 2 + 10);
      g.textAlign = "left";
      g.restore();
    }

    // candles or line (the reference's chart-type selector)
    if (chartType === "line") {
      g.strokeStyle = "#4f8cff";
      g.lineWidth = 1.6;
      g.beginPath();
      bars.forEach((b, i) => {
        const x = xOf(i);
        const y = yOf(b.close);
        if (i === 0) g.moveTo(x, y);
        else g.lineTo(x, y);
      });
      g.stroke();
    } else {
      bars.forEach((b, i) => {
        const x = xOf(i);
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
        g.fillRect(x - candleW / 2, Math.min(yO, yC), candleW,
                   Math.max(1, Math.abs(yC - yO)));
        const vh = volMax ? (b.volume / volMax) * (VOL_H - 8) : 0;
        g.globalAlpha = 0.35;
        g.fillRect(x - candleW / 2, plotH - vh, candleW, vh);
        g.globalAlpha = 1;
      });
    }

    // the SMA overlay (the ƒx button: one honest indicator, computed
    // from the bars themselves, its value in the legend)
    let smaLast: number | null = null;
    if (overlay === "sma9" && bars.length >= 9) {
      g.strokeStyle = "#f0b429";
      g.lineWidth = 1.4;
      g.beginPath();
      let started = false;
      for (let i = 8; i < bars.length; i++) {
        let sum = 0;
        for (let k = i - 8; k <= i; k++) sum += bars[k].close;
        const v = sum / 9;
        if (i === bars.length - 1) smaLast = v;
        const x = xOf(i);
        const y = yOf(v);
        if (!started) { g.moveTo(x, y); started = true; }
        else g.lineTo(x, y);
      }
      g.stroke();
    }

    // high / low labels (the reference's "High and low labels")
    if (s.highLowLabels) {
      const iHi = bars.reduce((m, b, i) => (b.high > bars[m].high ? i : m), 0);
      const iLo = bars.reduce((m, b, i) => (b.low < bars[m].low ? i : m), 0);
      g.font = "10px ui-monospace, monospace";
      g.fillStyle = UP;
      g.fillText(`H ${digits(bars[iHi].high)}`, xOf(iHi) + 6, yOf(bars[iHi].high) - 4);
      g.fillStyle = DOWN;
      g.fillText(`L ${digits(bars[iLo].low)}`, xOf(iLo) + 6, yOf(bars[iLo].low) + 12);
    }

    // the previous day's close (from the bars themselves)
    if (s.prevDayCloseLine) {
      const lastDay = new Date(bars[bars.length - 1].time).getUTCDate();
      let pdc: number | null = null;
      for (let i = bars.length - 1; i >= 0; i--) {
        if (new Date(bars[i].time).getUTCDate() !== lastDay) {
          pdc = bars[i].close;
          break;
        }
      }
      if (pdc !== null) {
        const y = yOf(pdc);
        g.strokeStyle = "#8b93a5";
        g.setLineDash([6, 4]);
        g.beginPath();
        g.moveTo(0, y);
        g.lineTo(plotW, y);
        g.stroke();
        g.setLineDash([]);
        g.fillStyle = "#8b93a5";
        g.font = "10px ui-monospace, monospace";
        g.fillText(`prev close ${digits(pdc)}`, 4, y - 3);
      }
    }

    // trades on chart (the reference's setting: open positions as
    // entry lines on their instrument's chart)
    for (const p of myPositions) {
      const y = yOf(p.avg_price!);
      g.strokeStyle = p.qty > 0 ? UP : DOWN;
      g.lineWidth = 1.2;
      g.setLineDash([8, 5]);
      g.beginPath();
      g.moveTo(0, y);
      g.lineTo(plotW, y);
      g.stroke();
      g.setLineDash([]);
      g.fillStyle = p.qty > 0 ? UP : DOWN;
      g.font = "10px ui-monospace, monospace";
      g.fillText(
        `${p.qty > 0 ? "long" : "short"} ${Math.abs(p.qty)} @ ${digits(p.avg_price!)}`,
        4, y - 3);
    }

    // the drawing objects (§35.6): anchored by {time, price}, rendered on
    // whatever scale is current — and carried by the idea snapshot (§37.3)
    const renderDrawing = (d: Drawing, dashed: boolean) => {
      g.strokeStyle = DRAW;
      g.fillStyle = DRAW;
      g.lineWidth = 1.4;
      g.setLineDash(dashed ? [4, 4] : []);
      const pts = d.points.map((p) => ({ x: scale.xAt(p.time), y: scale.yAt(p.price) }));
      if (d.type === "hline") {
        const y = pts[0].y;
        g.beginPath();
        g.moveTo(0, y);
        g.lineTo(plotW, y);
        g.stroke();
        g.font = "10px ui-monospace, monospace";
        g.fillText(digits(d.points[0].price), 4, y - 3);
      } else if (d.type === "trend" && pts.length >= 2) {
        g.beginPath();
        g.moveTo(pts[0].x, pts[0].y);
        g.lineTo(pts[1].x, pts[1].y);
        g.stroke();
      } else if (d.type === "rect" && pts.length >= 2) {
        g.globalAlpha = 0.08;
        g.fillRect(pts[0].x, pts[0].y, pts[1].x - pts[0].x, pts[1].y - pts[0].y);
        g.globalAlpha = 1;
        g.strokeRect(pts[0].x, pts[0].y, pts[1].x - pts[0].x, pts[1].y - pts[0].y);
      }
      g.setLineDash([]);
    };
    const scale = scaleRef.current!;
    for (const d of drawings) renderDrawing(d, false);

    // the pending drawing preview while the author drags
    if (dragStart && hover) {
      const pending: Drawing["points"] = [
        { time: scale.timeAt(dragStart.x), price: scale.priceAt(dragStart.y) },
        { time: scale.timeAt(hover.x), price: scale.priceAt(hover.y) },
      ];
      renderDrawing(
        drawTool === "rect"
          ? { type: "rect", points: pending }
          : { type: "trend", points: pending },
        true,
      );
    }

    // the ask line (the reference's "Show Chart Ask Price")
    if (askPrice != null) {
      const y = yOf(askPrice);
      g.strokeStyle = "#3ddc84";
      g.setLineDash([2, 4]);
      g.lineWidth = 1;
      g.beginPath();
      g.moveTo(0, y);
      g.lineTo(plotW, y);
      g.stroke();
      g.setLineDash([]);
    }

    // last price line + label (the reference's "Price line")
    const last = bars[bars.length - 1];
    const lastUp = last.close >= last.open;
    const y = yOf(last.close);
    if (s.priceLine) {
      g.strokeStyle = lastUp ? UP : DOWN;
      g.setLineDash([3, 3]);
      g.beginPath();
      g.moveTo(0, y);
      g.lineTo(plotW, y);
      g.stroke();
      g.setLineDash([]);
    }
    g.fillStyle = lastUp ? UP : DOWN;
    g.fillRect(plotW + 1, y - 9, PRICE_W - 2, 18);
    g.fillStyle = "#fff";
    g.font = "11px ui-monospace, monospace";
    g.fillText(digits(last.close), plotW + 6, y + 4);

    // price scale
    g.fillStyle = "#5c6474";
    for (let i = 0; i <= 6; i++) {
      const p = pOf((volTop * i) / 6);
      const yy = (volTop * i) / 6;
      g.fillText(digits(p), plotW + 6, yy + 4);
    }

    // time labels (the timezone setting)
    const fmt = (t: number) => {
      const d = new Date(t);
      return s.timezone === "utc"
        ? d.toUTCString().slice(17, 22)
        : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    };
    g.fillText(fmt(last.time), plotW - 46, size.h - 7);

    // the countdown to bar close (the reference's "Countdown to bar
    // close") — the next bar's open is the last bar's time + one frame
    if (s.countdown) {
      const tf = TF_SECONDS[timeframe] ?? 60;
      const nextOpen = last.time + tf * 1000;   // bar time is ms
      const remain = Math.max(0, nextOpen - now);
      const mm = Math.floor(remain / 60000);
      const ss = Math.floor((remain % 60000) / 1000);
      g.fillStyle = "#8b93a5";
      g.font = "11px ui-monospace, monospace";
      g.textAlign = "right";
      g.fillText(`${mm}:${String(ss).padStart(2, "0")}`, plotW - 8, size.h - 7);
      g.textAlign = "left";
    }

    // the symbol's legend (the reference's OHLC row) — the hovered bar
    // when there is one, the last bar otherwise
    const idx = hover && hover.x < plotW ? iOf(hover.x) : bars.length - 1;
    const b = bars[idx];
    g.fillStyle = "#8b93a5";
    g.font = "11px ui-monospace, monospace";
    const chg = b.close - b.open;
    g.fillText(
      `${symbol} · ${timeframe}   O ${digits(b.open)}  H ${digits(b.high)}  ` +
      `L ${digits(b.low)}  C ${digits(b.close)}`, 8, 14);
    g.fillStyle = chg >= 0 ? UP : DOWN;
    g.fillText(`${chg >= 0 ? "+" : ""}${digits(chg)}`, 8 + 430, 14);
    if (smaLast !== null) {
      g.fillStyle = "#f0b429";
      g.fillText(`SMA 9 ${digits(smaLast)}`, 8, 30);
    }

    // crosshair (the reference's crosshair styles; hidden while drawing)
    if (hover && hover.x < plotW && !dragStart) {
      g.strokeStyle = "#3a4150";
      g.setLineDash(s.crosshairStyle === "cross" ? [] : [2, 3]);
      g.beginPath();
      g.moveTo(hover.x, 0);
      g.lineTo(hover.x, plotH);
      g.moveTo(0, hover.y);
      g.lineTo(plotW, hover.y);
      g.stroke();
      if (s.crosshairStyle === "cross") {
        g.beginPath();
        g.moveTo(hover.x - 5, hover.y);
        g.lineTo(hover.x + 5, hover.y);
        g.moveTo(hover.x, hover.y - 5);
        g.lineTo(hover.x, hover.y + 5);
        g.stroke();
      }
      g.setLineDash([]);
      const p = scale.priceAt(hover.y);
      g.fillStyle = "#171b24";
      g.fillRect(plotW + 1, hover.y - 9, PRICE_W - 2, 18);
      g.strokeStyle = "#3a4150";
      g.strokeRect(plotW + 1, hover.y - 9, PRICE_W - 2, 18);
      g.fillStyle = "#d6dae3";
      g.font = "11px ui-monospace, monospace";
      g.fillText(digits(p), plotW + 6, hover.y + 4);
    }
  }, [bars, size, hover, symbol, timeframe, drawings, dragStart, drawTool,
      positions, askPrice, chartType, overlay, now, s, digits, exportCanvasRef]);

  useEffect(() => {
    draw();
  }, [draw]);

  function chartPos(e: React.MouseEvent) {
    const r = e.currentTarget.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <div className="tabs" style={{ paddingLeft: 8, borderBottom: "1px solid var(--border)" }}>
        {TIMEFRAMES.map((tf) => (
          <button key={tf} className={tf === timeframe ? "active" : ""}
                  onClick={() => onTimeframe(tf)}>{tf}</button>
        ))}
        <span style={{ flex: 1 }} />
        {onUndo && <button title="undo last drawing" onClick={onUndo}>↶</button>}
        {onRedo && <button title="redo drawing" onClick={onRedo}>↷</button>}
      </div>
      <div
        ref={wrapRef}
        style={{
          flex: 1, minHeight: 0, position: "relative",
          cursor: drawTool ? "crosshair" : "default",
        }}
        onMouseMove={(e) => setHover(chartPos(e))}
        onMouseLeave={() => { setHover(null); setDragStart(null); }}
        onMouseDown={(e) => {
          if (!drawTool || !onAddDrawing) return;
          const p = chartPos(e);
          const scale = scaleRef.current;
          if (!scale) return;
          if (drawTool === "hline") {
            onAddDrawing({ type: "hline",
                           points: [{ time: scale.timeAt(p.x), price: scale.priceAt(p.y) }] });
            return;
          }
          setDragStart(p);
        }}
        onMouseUp={(e) => {
          if (!drawTool || !dragStart || !onAddDrawing) return;
          const scale = scaleRef.current;
          if (!scale) return;
          const p = chartPos(e);
          const moved = Math.abs(p.x - dragStart.x) > 3 || Math.abs(p.y - dragStart.y) > 3;
          if (moved) {
            onAddDrawing({
              type: drawTool === "rect" ? "rect" : "trend",
              points: [
                { time: scale.timeAt(dragStart.x), price: scale.priceAt(dragStart.y) },
                { time: scale.timeAt(p.x), price: scale.priceAt(p.y) },
              ],
            });
          }
          setDragStart(null);
        }}
      >
        <canvas ref={canvasRef} style={{ width: "100%", height: "100%", display: "block" }} />
      </div>
    </div>
  );
}
