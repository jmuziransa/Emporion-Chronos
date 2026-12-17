# The Emporion Chronos terminal

The Phase 1e frontend (Plan §35): the chart, the ticket with its risk
calculator, the panels, the watchlist, the layouts, the alerts, and the
onboarding — a Next.js app router application with no UI kit: dense,
calm, dark, and honest.

## Run it

```bash
# the core on :8000
cd backend && uvicorn app.main:app --reload

# the terminal on :3100 (proxies /api to the core — D43's same-origin
# posture in production; the proxy in dev)
cd frontend && npm install && npm run dev
```

Open http://localhost:3100 — first run lands on `/onboarding` (the
paper-first flow, §35.1), then the terminal.

## The screens

- `/` — **the terminal**: watchlist (the registry's instruments with live
  quotes; stale symbols say stale), the chart (candles + volume +
  crosshair, M1–D1), the ticket (side/type/qty with the §35.2 risk
  calculator — floored sizing, live from the platform's own math), and
  the panels (positions with §55.6 truth labels, orders with cancels,
  the journal, the alert feed). The kill switch (D8: both switches, one
  tap each, with the reason asked for) sits under the ticket, always
  visible.
- `/onboarding` — the first-run flow: the paper account, the §44.2
  attestations (read-only until attested), and the seven rails named
  before the first order.
- `/copiers` — the copy engine's convergence panel (§49.6): per leg,
  target vs actual vs the engine's book, divergence visible before it
  halts, and resync (confirm-gated) / rebase / halt / resume one click
  away.

## Layouts (§35.4)

Panel arrangement (right tab, timeframe, watchlist) persists per browser
and saves as named layouts (localStorage). Surfaces read state; they
never guess.

## On the chart component

The canvas renderer follows the vendored vela's public data model
(`{ time, open, high, low, close, volume }`, assistance/vela — studied
per the borrowing guide). Keeping the internal renderer on vela's shape
makes swapping in the vendored library a drop-in once its build is wired
to CI; today the terminal ships dependency-free. An empty symbol shows an
empty chart — never a synthesized candle (§35.3).

## Auth

JWT in localStorage (`/api/auth/login`); every API call carries the
bearer header, and SSE streams are read with `fetch` for the same
reason (EventSource cannot send headers).
