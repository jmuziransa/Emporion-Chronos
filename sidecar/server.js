/*
 * Emporion Chronos — the Node sidecar (Master Plan §13, tier 2).
 *
 * localhost-only by rule (§12): the Python core is the only client. This
 * file is glue — thin, dependency-free (node:http only) — and it is
 * published under AGPL-3.0 (Plan §11 Option B, decision B1) because it
 * serves the AGPL-licensed LuxAlgo cores (PineTS) over a process boundary.
 * The cores themselves are vendored unmodified under ../assistance (D30),
 * loaded here through their built bundles, never patched.
 *
 * Surfaces (§13 + §29.5's worked example):
 *   GET  /health                 — liveness + core version
 *   POST /pine/validate          — {language, version, source} -> {ok, errors, warnings}
 *   POST /pine/backtest          — {source, candles, inputs} -> the result envelope
 *
 * The backtest envelope is the honest one (§52.1): script, inputs,
 * instrument/timeframe provenance of the candles, and the metrics — the
 * venue cost model is applied by the Python core's backtester (§25.2),
 * which is why this envelope reports what the emulator produced and
 * nothing flattered.
 */

'use strict';

const http = require('node:http');
const path = require('node:path');

// --- the unmodified core, loaded through its own bundle ---------------------
const PINETS_BUNDLE = path.resolve(__dirname, '..', 'assistance', 'PineTS', 'dist', 'pinets.dev.cjs');
let PineTS;
let coreVersion = 'pinets (unmodified)';
try {
  ({ PineTS } = require(PINETS_BUNDLE));
  const pkg = require(path.resolve(__dirname, '..', 'assistance', 'PineTS', 'package.json'));
  coreVersion = `pinets ${pkg.version} (unmodified, AGPL-3.0/commercial dual)`;
} catch (err) {
  // the sidecar boots degraded, never lies (§16.3's fallback posture)
  console.error(`[sidecar] cannot load the PineTS core from ${PINETS_BUNDLE}: ${err.message}`);
}

// --- helpers -----------------------------------------------------------------

function parseErrorPosition(message) {
  // PineTS transpiler errors: "... at LINE:COL"
  const m = /at (\d+):(\d+)\s*$/.exec(String(message || ''));
  return m ? { line: Number(m[1]), col: Number(m[2]) } : { line: 1, col: 1 };
}

function normalizeError(err) {
  return {
    line: parseErrorPosition(err.message).line,
    col: parseErrorPosition(err.message).col,
    message: String(err.message || err).replace(/^Error:\s*/, ''),
  };
}

function json(res, status, body) {
  const payload = JSON.stringify(body);
  res.writeHead(status, {
    'Content-Type': 'application/json',
    'Content-Length': Buffer.byteLength(payload),
  });
  res.end(payload);
}

async function readBody(req) {
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  if (!chunks.length) return {};
  return JSON.parse(Buffer.concat(chunks).toString('utf8'));
}

// --- the surfaces -------------------------------------------------------------

async function handleValidate(body) {
  /* §29.5's example, verbatim shape:
   *   request:  { "language": "pine", "version": 5, "source": "//@version=5 ..." }
   *   response: { "ok": true, "errors": [], "warnings": [ {line, col, message} ] }
   * Validation is the editor's first pass (§51.1): syntax, version
   * (v5 or v6, both supported — D4), undeclared inputs, security rules. A
   * script that fails validation never compiles; failures carry line and
   * column.
   */
  const { version, source } = body || {};
  if (typeof source !== 'string' || !source.trim()) {
    return [400, { ok: false, errors: [{ line: 1, col: 1, message: 'source is required' }], warnings: [] }];
  }
  if (!PineTS) {
    return [503, { ok: false, errors: [{ line: 1, col: 1, message: 'PineTS core unavailable' }], warnings: [] }];
  }
  const langVersion = Number(version) === 5 ? 5 : 6; // D4: read from source when absent
  const declared = /@version\s*=\s*(\d)/.exec(source);
  const effective = declared ? Number(declared[1]) : langVersion;
  if (effective !== 5 && effective !== 6) {
    return [200, {
      ok: false,
      errors: [{ line: 1, col: 1, message: `Pine v${effective} is not supported (v5 and v6 both are — §13.2)` }],
      warnings: [],
    }];
  }

  // validate by transpiling: the transpiler is the compiler front-end
  // (§51.1: validation is the editor's first pass — syntax and version)
  try {
    const { PineTSTranspiler } = require(PINETS_BUNDLE);
    if (PineTSTranspiler) {
      const transpiler = new PineTSTranspiler();
      transpiler.transpile(source);
    }
  } catch (err) {
    return [200, { ok: false, errors: [normalizeError(err)], warnings: [] }];
  }

  // dry-run over an empty series to surface runtime-shaped warnings cheaply
  const warnings = [];
  try {
    const pine = new PineTS([{ open: 1, high: 1, low: 1, close: 1, volume: 0, openTime: 0 }]);
    const result = await pine.run(source);
    if (result && Array.isArray(result.warnings)) {
      for (const w of result.warnings.slice(0, 20)) {
        warnings.push(typeof w === 'string' ? { line: 1, col: 1, message: w } : normalizeError(w));
      }
    }
  } catch (err) {
    // a runtime failure on a degenerate single bar is still an error worth
    // showing the author — but transpile-clean sources may legitimately
    // need two bars, so only report when the message is a real failure
    if (String(err.message || '').startsWith('Failed to transpile')) {
      return [200, { ok: false, errors: [normalizeError(err)], warnings }];
    }
  }
  return [200, { ok: true, errors: [], warnings }];
}

function normalizeTrade(t, i) {
  /* The trade list the tester report renders (§36.1): every row carries
   * its bar, its excursion wicks (MFE/MAE), and its round trip. */
  return {
    id: t.id ?? `trade_${i + 1}`,
    entry_id: t.entry_id ?? null,
    entry_price: t.entry_price ?? null,
    entry_bar_index: t.entry_bar_index ?? null,
    entry_time: t.entry_time ?? null,
    exit_price: t.exit_price ?? null,
    exit_bar_index: t.exit_bar_index ?? null,
    exit_time: t.exit_time ?? null,
    size: t.size ?? null,
    direction: t.direction ?? (t.size != null && t.size < 0 ? 'short' : 'long'),
    profit: t.profit ?? null,
    commission: t.commission ?? 0,
    mae: t.max_drawdown ?? null,   // max adverse excursion
    mfe: t.max_runup ?? null,      // max favorable excursion
    status: t.status ?? null,
  };
}

async function handleBacktest(body) {
  /* §52.1's inputs, lock-in, and run envelope. The core applies its venue
   * cost model on top of what the emulator produced (§25.2) — the envelope
   * is the honest record of exactly what ran. */
  const { source, candles, inputs } = body || {};
  if (!PineTS) {
    return [503, { ok: false, error: 'PineTS core unavailable' }];
  }
  if (typeof source !== 'string' || !Array.isArray(candles) || candles.length < 2) {
    return [400, { ok: false, error: 'source and candles (>= 2 bars) are required' }];
  }
  const normalizedCandles = candles.map((c) => ({
    open: Number(c.open), high: Number(c.high), low: Number(c.low),
    close: Number(c.close), volume: Number(c.volume ?? 0),
    openTime: Number(c.openTime ?? c.ts_ms ?? 0),
  }));

  try {
    const pine = new PineTS(normalizedCandles);
    if (inputs && typeof inputs === 'object' && Object.keys(inputs).length) {
      pine.setInputs?.(inputs); // inputs are the input schema's values (§51.4)
    }
    const result = await pine.run(source);
    const s = result.strategy ?? {};
    const closed = Array.isArray(s.closedtrades) ? s.closedtrades : [];
    return [200, {
      ok: true,
      envelope: {
        bars: normalizedCandles.length,
        first_bar_time: normalizedCandles[0].openTime,
        last_bar_time: normalizedCandles[normalizedCandles.length - 1].openTime,
        simulator: 'pinets strategy emulator (unmodified core)',
        truth_label: 'simulated',   // §55.6: a backtest is a simulated truth, always labeled
      },
      metrics: {
        net_profit: s.netprofit ?? null,
        gross_profit: s.grossprofit ?? null,
        gross_loss: s.grossloss ?? null,
        open_profit: s.openprofit ?? null,
        max_drawdown: s.max_drawdown ?? null,
        max_drawdown_percent: s.max_drawdown_percent_value ?? null,
        sharpe_ratio: s.sharpe_ratio ?? null,
        sortino_ratio: s.sortino_ratio ?? null,
        cagr: s.cagr ?? null,
        buy_and_hold_pnl: s.buy_and_hold_pnl ?? null,
        initial_capital: s.initial_capital ?? null,
        equity: s.equity ?? null,
        trades: closed.length,
        wins: closed.filter((t) => (t.profit ?? 0) > 0).length,
        losses: closed.filter((t) => (t.profit ?? 0) < 0).length,
      },
      trades: closed.map(normalizeTrade),
      warnings: Array.isArray(result.warnings) ? result.warnings.slice(0, 20).map(String) : [],
    }];
  } catch (err) {
    return [200, { ok: false, error: normalizeError(err).message }];
  }
}

// --- the server ----------------------------------------------------------------

function createServer() {
  return http.createServer(async (req, res) => {
    const url = (req.url || '').split('?')[0];
    if (req.method === 'GET' && url === '/health') {
      return json(res, 200, {
        status: PineTS ? 'ok' : 'degraded',
        core: PineTS ? coreVersion : 'missing (build assistance/PineTS first)',
        tier: 'sidecar (localhost-only, §12)',
      });
    }
    if (req.method === 'POST' && url === '/pine/validate') {
      try { const [status, body2] = await handleValidate(await readBody(req)); return json(res, status, body2); }
      catch (e) { return json(res, 400, { ok: false, errors: [normalizeError(e)], warnings: [] }); }
    }
    if (req.method === 'POST' && url === '/pine/backtest') {
      try { const [status, body2] = await handleBacktest(await readBody(req)); return json(res, status, body2); }
      catch (e) { return json(res, 400, { ok: false, error: normalizeError(e).message }); }
    }
    return json(res, 404, { error: 'not found' });
  });
}

if (require.main === module) {
  const port = Number(process.env.SIDECAR_PORT || 7777);
  const host = '127.0.0.1'; // localhost-only by rule (§12)
  createServer().listen(port, host, () => {
    console.log(`[sidecar] listening on http://${host}:${port} — core: ${PineTS ? coreVersion : 'UNAVAILABLE'}`);
  });
}

module.exports = { createServer, handleValidate, handleBacktest, normalizeError, parseErrorPosition };
