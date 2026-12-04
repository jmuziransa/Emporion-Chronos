# Emporion Chronos — Frontend

Next.js 16 (App Router) · TypeScript · Tailwind CSS 4 · shadcn/ui · Recharts · Zustand

```bash
bun install          # or npm install
cp .env.example .env # BACKEND_URL=http://localhost:8000
bun run dev          # http://localhost:3000
```

Scripts: `dev` · `build` · `start` · `lint` · `typecheck`

## Security model

- The browser **never sees a JWT**. `src/app/api/auth/*` route handlers log in against
  the FastAPI backend and store tokens in **httpOnly cookies**.
- Every data call goes through `src/app/api/proxy/[...path]/route.ts`, which forwards
  to the backend with the cookie token (and transparently refreshes it once on 401).
- The dashboard is a single-page app (`src/app/page.tsx`): landing → auth → shell with
  client-side view switching.

## Views

| View | What it does |
|---|---|
| Landing | Product marketing (hero, features, pricing) |
| Auth | Sign in / register + one-click demo login (paper environment) |
| Overview | Portfolio stats, equity curve, account & copier summaries, live event feed |
| Accounts | Bind/sync/delete broker accounts (paper, MT5 via mt5-httpapi, TradeLocker, Match-Trader) |
| Copiers | Create & manage copiers — master/followers, 5 risk types, filters, symbol mapping, trading hours, equity protection; pause/resume, copy-existing, logs |
| Trade | Order ticket (market/limit/stop, SL/TP, idempotency) + positions (close, partial close, modify, reverse) + order history |
| Analyzer | ROI / win rate / drawdown / profit factor per account, equity curves |
| Market | Live sentiments (from platform positions), economic calendar, news (seed data) |
| Admin | Global kill switch, users, all copiers, engine health (role-gated) |

## Live events

The event feed polls `/api/proxy/events/recent` every 2.5 s (robust everywhere).
The backend also exposes `WS /events/ws` with one-time tickets for sub-second
pushes if you front it with your own proxy.
