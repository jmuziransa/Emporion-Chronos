"use client";

import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import {
  Activity,
  ArrowRight,
  Beaker,
  Check,
  Clock3,
  Copy,
  FlaskConical,
  GitBranch,
  Plug,
  Zap,
} from "lucide-react";

const PILLARS = [
  {
    icon: <Plug className="h-5 w-5 text-warn" aria-hidden="true" />,
    title: "Connect",
    subtitle: "Brokers & exchanges",
    text: "MetaTrader 5, MetaTrader 4, cTrader, TradeLocker, Match-Trader, DXtrade, Interactive Brokers, Alpaca and crypto exchanges — plus a built-in paper broker. Every account, one dashboard.",
  },
  {
    icon: <FlaskConical className="h-5 w-5 text-warn" aria-hidden="true" />,
    title: "Research",
    subtitle: "Strategy lab",
    text: "No-code visual strategy builder, Python and C++ SDKs, TradingView webhook ingestion and external runners — take an idea to a live signal without leaving the platform.",
  },
  {
    icon: <Beaker className="h-5 w-5 text-warn" aria-hidden="true" />,
    title: "Test",
    subtitle: "Backtesting & quant research",
    text: "Vectorized and event-driven backtests with realistic costs, Monte Carlo robustness runs, walk-forward validation, factor analysis and pairs research — before a cent is at risk.",
  },
  {
    icon: <Zap className="h-5 w-5 text-warn" aria-hidden="true" />,
    title: "Automate",
    subtitle: "Execution & AI agents",
    text: "TWAP/VWAP execution algorithms, trailing stops, take-profit ladders and trigger-based automations — with AI committee agents operating inside hard guardrails.",
  },
  {
    icon: <Copy className="h-5 w-5 text-warn" aria-hidden="true" />,
    title: "Copy",
    subtitle: "Social & copy trading",
    text: "Leader/follower account groups, five risk models, symbol mapping, reverse copy and partial-close propagation — share strategies through the built-in marketplace.",
  },
  {
    icon: <Activity className="h-5 w-5 text-warn" aria-hidden="true" />,
    title: "Monitor",
    subtitle: "Risk guardrails & alerts",
    text: "A worldmonitor-backed globe, engine liveness, alerts and notifications — plus kill switch, daily-loss limits and hard equity floors guarding every order.",
  },
];

const STATS = [
  { value: "14", label: "engines behind one hub" },
  { value: "9+", label: "broker platforms" },
  { value: "40+", label: "integrations" },
  { value: "$0", label: "during beta" },
];

const FLOW = [
  {
    step: "1",
    title: "A signal fires",
    text: "A rule strategy, Python/C++ runner, webhook or your manual trade lands on the leader account.",
  },
  {
    step: "2",
    title: "Execution engine",
    text: "Smart routing fills it — market, or TWAP/VWAP slices; trailing + ladder attach automatically.",
  },
  {
    step: "3",
    title: "Leader detected",
    text: "The copying engine sees the leader's position within one cycle.",
  },
  {
    step: "4",
    title: "Group follows",
    text: "Every member account executes the same trade, sized by its own risk policy.",
  },
  {
    step: "5",
    title: "Monitored",
    text: "Health, latency, partial closes and alerts stream into Monitoring — via API.",
  },
];

export function Landing() {
  const router = useRouter();

  return (
    <div className="min-h-screen bg-background text-foreground">
      {/* nav */}
      <header className="sticky top-0 z-20 border-b border-border bg-background/80 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-2">
            <Clock3 className="h-6 w-6 text-warn" aria-hidden="true" />
            <span className="text-sm font-bold tracking-tight">
              Emporion <span className="text-warn">Chronos</span>
            </span>
          </div>
          <Button
            onClick={() => router.push("/dashboard")}
            className="bg-amber-500 text-zinc-950 hover:bg-primary"
          >
            Open Dashboard <ArrowRight className="ml-1 h-4 w-4" aria-hidden="true" />
          </Button>
        </div>
      </header>

      {/* hero */}
      <section className="mx-auto max-w-6xl px-6 pb-14 pt-20 text-center">
        <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-warn/30 bg-warn-soft px-3 py-1 text-xs font-medium text-warn">
          <Zap className="h-3 w-3" aria-hidden="true" /> Universal trading platform — self-hosted
        </div>
        <h1 className="mx-auto max-w-4xl text-4xl font-bold leading-tight tracking-tight sm:text-5xl">
          One platform. Every market.
          <span className="block text-warn">Every strategy.</span>
        </h1>
        <p className="mx-auto mt-6 max-w-3xl text-base leading-relaxed text-muted-foreground">
          Connect MetaTrader 5, MetaTrader 4, cTrader, TradeLocker, Match-Trader, DXtrade,
          Interactive Brokers, Alpaca and crypto exchanges — then copy trade across accounts, build
          algorithmic strategies in Python, C++ or no-code, prove them with backtesting and quant
          research, delegate to AI agents, and run it all under risk guardrails with 24/7
          monitoring. One dashboard, one API.
        </p>
        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <Button
            size="lg"
            onClick={() => router.push("/dashboard")}
            className="bg-amber-500 text-zinc-950 hover:bg-primary"
          >
            Launch the Dashboard <ArrowRight className="ml-1 h-4 w-4" aria-hidden="true" />
          </Button>
          <Button
            size="lg"
            variant="outline"
            className="border-input bg-card text-foreground/90 hover:bg-accent"
            onClick={() => router.push("/dashboard")}
          >
            Try the demo account
          </Button>
        </div>
        <p className="mt-3 text-xs text-muted-foreground/60">
          demo@emporion.local · demo1234 — fresh instances seed a leader, followers, a group and a
          strategy.
        </p>

        {/* stats band */}
        <div className="mx-auto mt-12 grid max-w-4xl grid-cols-2 gap-px overflow-hidden rounded-xl border border-border bg-accent/60 md:grid-cols-4">
          {STATS.map((s) => (
            <div key={s.label} className="bg-card/80 px-4 py-5">
              <div className="font-mono text-3xl font-bold text-warn">{s.value}</div>
              <div className="mt-1 text-xs text-muted-foreground">{s.label}</div>
            </div>
          ))}
        </div>
      </section>

      {/* pillars */}
      <section className="border-t border-border bg-card/30 py-16">
        <div className="mx-auto max-w-6xl px-6">
          <div className="mb-3 text-center text-xs font-medium uppercase tracking-widest text-warn">
            Platform
          </div>
          <h2 className="text-center text-2xl font-semibold">Six pillars, one trading desk</h2>
          <p className="mx-auto mt-2 max-w-2xl text-center text-sm text-muted-foreground">
            Not just a copy trader — a full trading operation, and every piece talks to the others.
          </p>
          <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {PILLARS.map((p) => (
              <div
                key={p.title}
                className="group rounded-xl border border-border bg-card/60 p-5 transition hover:border-amber-500/40 hover:bg-card"
              >
                <div className="mb-3 flex items-center gap-3">
                  <span className="flex h-10 w-10 items-center justify-center rounded-lg border border-border bg-background transition group-hover:border-amber-500/40">
                    {p.icon}
                  </span>
                  <div>
                    <h3 className="text-sm font-semibold text-foreground">{p.title}</h3>
                    <div className="text-[11px] uppercase tracking-wider text-muted-foreground">
                      {p.subtitle}
                    </div>
                  </div>
                </div>
                <p className="text-xs leading-relaxed text-muted-foreground">{p.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* follow the leader flow */}
      <section className="py-16">
        <div className="mx-auto max-w-6xl px-6">
          <div className="mb-3 text-center text-xs font-medium uppercase tracking-widest text-warn">
            Pipeline
          </div>
          <h2 className="text-center text-2xl font-semibold">
            How a signal becomes <span className="text-warn">everyone&apos;s trade</span>
          </h2>
          <p className="mx-auto mt-2 max-w-2xl text-center text-sm text-muted-foreground">
            Strategies hook to a main account. If that account leads a group, the platform follows
            the leader — a position opened on the main account is executed on every follower, then
            tracked by the monitoring engine. Any service can drive the same flow via API.
          </p>
          <div className="mt-10 grid gap-4 md:grid-cols-3 xl:grid-cols-5">
            {FLOW.map((f) => (
              <div
                key={f.step}
                className="rounded-xl border border-border bg-card/60 p-4 transition hover:border-amber-500/40"
              >
                <div className="mb-2 flex h-7 w-7 items-center justify-center rounded-full bg-warn-soft text-xs font-bold text-warn">
                  {f.step}
                </div>
                <h4 className="mb-1 text-sm font-semibold">{f.title}</h4>
                <p className="text-xs leading-relaxed text-muted-foreground">{f.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* architecture */}
      <section className="border-t border-border bg-card/30 py-16">
        <div className="mx-auto grid max-w-6xl items-center gap-10 px-6 lg:grid-cols-2">
          <div>
            <div className="mb-3 inline-flex items-center gap-2 text-xs font-medium uppercase tracking-widest text-warn">
              <GitBranch className="h-3.5 w-3.5" aria-hidden="true" /> Engine architecture
            </div>
            <h2 className="text-2xl font-semibold">Fourteen engines, one API</h2>
            <p className="mt-4 text-sm leading-relaxed text-muted-foreground">
              Each engine lives in its own module — copying, execution, strategies, backtesting,
              quant, AI, marketplace, risk, monitoring and more — supervised by a central hub. They
              share one event bus, one database, and every capability is exposed over REST:
            </p>
            <ul className="mt-5 space-y-2 text-sm text-foreground/80">
              {[
                "copiers / groups / strategies / lab / backtests / quant routers",
                "partial-close propagation from leader to followers",
                "idempotent order IDs — retries never double-send",
                "WebSocket event stream for the live dashboard",
                "worldmonitor-backed market data & sentiment endpoints",
              ].map((t) => (
                <li key={t} className="flex items-start gap-2">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-up" aria-hidden="true" />{" "}
                  {t}
                </li>
              ))}
            </ul>
            <Button
              onClick={() => router.push("/dashboard")}
              className="mt-6 bg-amber-500 text-zinc-950 hover:bg-primary"
            >
              See it live <ArrowRight className="ml-1 h-4 w-4" aria-hidden="true" />
            </Button>
          </div>
          <div className="rounded-xl border border-border bg-background p-5 font-mono text-xs leading-relaxed text-muted-foreground">
            <div className="text-muted-foreground/60"># the flow, end to end</div>
            <div>
              <span className="text-warn">strategies</span> ──signal──▶{" "}
              <span className="text-warn">execution</span>
            </div>
            <div className="pl-24">│ TWAP · VWAP · trailing · ladder</div>
            <div className="pl-24">▼ fills on the LEADER account</div>
            <div>
              <span className="text-warn">copying</span> ──group copier──▶ followers
            </div>
            <div className="pl-24">│ open · modify · partial-close · close</div>
            <div className="pl-24">▼</div>
            <div>
              <span className="text-warn">monitoring</span> ──alerts──▶ dashboard + API
            </div>
            <div className="mt-3 text-muted-foreground/60"># every service consumes it via REST</div>
            <div>GET /api/v1/overview · POST /api/smart-orders/twap</div>
            <div>POST /api/groups/{"{id}"}/leader · GET /api/v1/market/sentiment</div>
          </div>
        </div>
      </section>

      {/* final CTA */}
      <section className="py-20 text-center">
        <h2 className="text-3xl font-semibold">Your desk is waiting.</h2>
        <p className="mx-auto mt-3 max-w-xl text-sm text-muted-foreground">
          Open the dashboard to connect accounts, build a strategy, run a backtest and watch the
          engines work.
        </p>
        <Button
          size="lg"
          onClick={() => router.push("/dashboard")}
          className="mt-6 bg-amber-500 text-zinc-950 hover:bg-primary"
        >
          Go to Dashboard <ArrowRight className="ml-1 h-4 w-4" aria-hidden="true" />
        </Button>
      </section>

      <footer className="border-t border-border py-8 text-center text-xs text-muted-foreground/60">
        Emporion Chronos — universal self-hosted trading platform · Chronos Bridge for MetaTrader 5
        / MetaTrader 4 · market data &amp; monitoring via worldmonitor
      </footer>
    </div>
  );
}
