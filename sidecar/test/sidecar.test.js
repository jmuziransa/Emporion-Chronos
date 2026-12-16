'use strict';

/*
 * Sidecar tests — the Phase 0.5 gate's script half (§42.5): "a script
 * validates and paints." Run with: node --test test/
 */

const test = require('node:test');
const assert = require('node:assert');
const http = require('node:http');

const { createServer, handleValidate, handleBacktest } = require('../server.js');

// deterministic synthetic candles
function makeCandles(n = 120) {
  const candles = [];
  let price = 100;
  for (let i = 0; i < n; i++) {
    const open = price;
    const close = price + Math.sin(i / 12) * 0.8;
    candles.push({
      open, high: Math.max(open, close) + 0.2, low: Math.min(open, close) - 0.2,
      close, volume: 1000, openTime: 1704067200000 + i * 3600000,
    });
    price = close;
  }
  return candles;
}

const CROSS = `//@version=6
strategy("MA Cross", overlay=true)
fast = ta.sma(close, 5)
slow = ta.sma(close, 20)
if ta.crossover(fast, slow)
    strategy.entry("L", strategy.long)
if ta.crossunder(fast, slow)
    strategy.close("L")
`;

const INDICATOR = `//@version=5
indicator("EMA 9", overlay=true)
plot(ta.ema(close, 9))
`;

test('health reports the unmodified core', async (t) => {
  const server = createServer().listen(0, '127.0.0.1');
  await new Promise((r) => server.on('listening', r));
  const { port } = server.address();
  const res = await fetch(`http://127.0.0.1:${port}/health`);
  const body = await res.json();
  assert.equal(res.status, 200);
  assert.ok(['ok', 'degraded'].includes(body.status));
  server.close();
});

test('a valid v6 strategy passes validation with zero errors', async () => {
  const [status, body] = await handleValidate({ language: 'pine', version: 6, source: CROSS });
  assert.equal(status, 200);
  assert.equal(body.ok, true);
  assert.deepEqual(body.errors, []);
});

test('a valid v5 indicator passes validation (D4: both versions)', async () => {
  const [status, body] = await handleValidate({ language: 'pine', version: 5, source: INDICATOR });
  assert.equal(status, 200);
  assert.equal(body.ok, true);
});

test('a broken script fails with line and column', async () => {
  const [status, body] = await handleValidate({
    language: 'pine', version: 6,
    source: '//@version=6\nindicator("Broken"\nplot(ta.sma(close))',
  });
  assert.equal(status, 200);
  assert.equal(body.ok, false);
  assert.ok(body.errors.length >= 1);
  assert.ok(typeof body.errors[0].line === 'number');
  assert.ok(typeof body.errors[0].col === 'number');
  assert.ok(body.errors[0].message.length > 0);
});

test('an unsupported pine version is rejected with the reason', async () => {
  const [, body] = await handleValidate({ language: 'pine', version: 4, source: '//@version=4\nindicator("x")\nplot(close)' });
  assert.equal(body.ok, false);
  assert.match(body.errors[0].message, /v5 and v6/);
});

test('missing source is a 400', async () => {
  const [status] = await handleValidate({ language: 'pine', version: 6 });
  assert.equal(status, 400);
});

test('backtest returns the honest envelope with trades and metrics', async () => {
  const [status, body] = await handleBacktest({ source: CROSS, candles: makeCandles(160) });
  assert.equal(status, 200);
  assert.equal(body.ok, true);
  // the envelope states what ran and how it was simulated (§52.1 + §55.6)
  assert.equal(body.envelope.truth_label, 'simulated');
  assert.equal(body.envelope.bars, 160);
  assert.ok(body.envelope.simulator.includes('pinets'));
  // metrics: the tester report's source numbers (§36.1)
  assert.ok(Number.isFinite(body.metrics.trades));
  assert.ok(body.metrics.trades >= 1, 'the MA cross should trade on a sine series');
  assert.ok(typeof body.metrics.net_profit === 'number' || body.metrics.net_profit === null);
  // trades carry their bars and excursions (§36.1's row shape)
  const first = body.trades[0];
  assert.ok(first.entry_bar_index >= 0 && first.exit_bar_index > first.entry_bar_index);
  assert.ok('mae' in first && 'mfe' in first);
});

test('backtest requires candles', async () => {
  const [status] = await handleBacktest({ source: CROSS, candles: [] });
  assert.equal(status, 400);
});

test('a broken strategy reports its error through the envelope', async () => {
  const [status, body] = await handleBacktest({
    source: '//@version=6\nstrategy("Broken"\n', candles: makeCandles(20),
  });
  assert.equal(status, 200);
  assert.equal(body.ok, false);
  assert.ok(body.error.length > 0);
});

test('http end-to-end: validate over the wire', async () => {
  const server = createServer().listen(0, '127.0.0.1');
  await new Promise((r) => server.on('listening', r));
  const { port } = server.address();
  const res = await fetch(`http://127.0.0.1:${port}/pine/validate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ language: 'pine', version: 6, source: CROSS }),
  });
  const body = await res.json();
  assert.equal(res.status, 200);
  assert.equal(body.ok, true);
  // unknown paths 404
  const miss = await fetch(`http://127.0.0.1:${port}/nope`);
  assert.equal(miss.status, 404);
  server.close();
});
