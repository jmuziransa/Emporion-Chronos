"use client";

import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import {
  Clock3,
  Copy,
  Users,
  BrainCircuit,
  Split,
  ShieldCheck,
  Wallet,
  Globe2,
  Activity,
  ArrowRight,
  GitBranch,
  Zap,
  Check,
} from "lucide-react";

const PILLARS = [
  {
    icon: <Copy className="h-5 w-5 text-amber-400" />,
    title: "Trade Copier",
    text: "Replicate trades across accounts and brokers with TradersConnect-parity controls: 5 risk types, symbol mapping, filters, trading hours, reverse mode, equity guard and live copier logs.",
  },
  {
    icon: <Users className="h-5 w-5 text-amber-400" />,
    title: "Account Groups — Follow the Leader",
    text: "Bundle accounts into a group, pick a leader, and every position opened on the leader — manually, by a strategy, or by a TWAP schedule — is executed on every member automatically.",
  },
  {
    icon: <BrainCircuit className="h-5 w-5 text-amber-400" />,
    title: "Strategies",
    text: "Rule-driven strategies (MA cross, RSI, breakouts, schedules) hooked to your main account. When that account leads a group, the strategy trades for the whole group.",
  },
  {
    icon: <Split className="h-5 w-5 text-amber-400" />,
    title: "Smart Order Routing",
    text: "TWAP slicing to minimise slippage, trailing stop-losses, take-profit ladders with staged partial closes — every order type a serious desk needs.",
  },
  {
    icon: <Wallet className="h-5 w-5 text-amber-400" />,
    title: "Multi-Broker Accounts",
    text: "Connect MetaTrader 5, TradeLocker and Match-Trader accounts alongside a built-in paper broker — one dashboard for every platform you trade.",
  },
  {
    icon: <Globe2 className="h-5 w-5 text-amber-400" />,
    title: "Market Intelligence",
    text: "Live indices, commodities, FX and crypto quotes plus fear & greed — powered by your self-hosted worldmonitor feed, with keyless public sources as fallback.",
  },
  {
    icon: <Activity className="h-5 w-5 text-amber-400" />,
    title: "24/7 Monitoring",
    text: "The monitoring engine watches account health, copier errors, strategy signals and engine liveness — alerts land in the dashboard the moment anything degrades.",
  },
  {
    icon: <ShieldCheck className="h-5 w-5 text-amber-400" />,
    title: "5-Layer Risk Pipeline",
    text: "Kill switch, trading-hours blackout, lot caps, daily-loss limits and hard equity floors guard every order — manual or copied. Nothing executes without passing.",
  },
];

const FLOW = [
  { step: "1", title: "Strategy fires", text: "A rule signal (or your manual trade) lands on the main account." },
  { step: "2", title: "Execution engine", text: "Smart routing fills it — market, or TWAP slices; trailing + ladder attach automatically." },
  { step: "3", title: "Leader detected", text: "The copying engine sees the leader's position within one cycle." },
  { step: "4", title: "Group follows", text: "Every member account executes the same trade, sized by its own risk policy." },
  { step: "5", title: "Monitored", text: "Health, latency, partial closes and alerts stream into Monitoring — via API." },
];

export function Landing() {
  const router = useRouter();

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100">
      {/* nav */}
      <header className="sticky top-0 z-20 border-b border-zinc-800/60 bg-zinc-950/80 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-2">
            <Clock3 className="h-6 w-6 text-amber-400" />
            <span className="text-sm font-bold tracking-tight">
              Emporion <span className="text-amber-400">Chronos</span>
            </span>
          </div>
          <Button
            onClick={() => router.push("/dashboard")}
            className="bg-amber-500 text-zinc-950 hover:bg-amber-400"
          >
            Open Dashboard <ArrowRight className="ml-1 h-4 w-4" />
          </Button>
        </div>
      </header>

      {/* hero */}
      <section className="mx-auto max-w-6xl px-6 pb-16 pt-20 text-center">
        <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-amber-500/30 bg-amber-500/10 px-3 py-1 text-xs font-medium text-amber-300">
          <Zap className="h-3 w-3" /> One platform for your entire trading operation
        </div>
        <h1 className="mx-auto max-w-4xl text-4xl font-bold leading-tight tracking-tight sm:text-5xl">
          Copy trades. Lead groups. Run strategies.
          <span className="block text-amber-400">Execute everything, everywhere.</span>
        </h1>
        <p className="mx-auto mt-6 max-w-2xl text-base leading-relaxed text-zinc-400">
          Emporion Chronos is a self-hosted trading platform: a cross-broker trade copier,
          follow-the-leader account groups, rule-driven strategies, smart order routing with
          TWAP / trailing / ladders, market intelligence and 24/7 monitoring — all wired
          together through one API.
        </p>
        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <Button
            size="lg"
            onClick={() => router.push("/dashboard")}
            className="bg-amber-500 text-zinc-950 hover:bg-amber-400"
          >
            Launch the Dashboard <ArrowRight className="ml-1 h-4 w-4" />
          </Button>
          <Button
            size="lg"
            variant="outline"
            className="border-zinc-700 bg-zinc-900 text-zinc-200 hover:bg-zinc-800"
            onClick={() => router.push("/dashboard")}
          >
            Try the demo account
          </Button>
        </div>
        <p className="mt-3 text-xs text-zinc-600">
          demo@emporion.local · demo1234 — fresh instances seed a leader, followers, a group and a strategy.
        </p>
      </section>

      {/* pillars */}
      <section className="border-t border-zinc-800/60 bg-zinc-900/30 py-16">
        <div className="mx-auto max-w-6xl px-6">
          <h2 className="text-center text-2xl font-semibold">Everything the platform does</h2>
          <p className="mt-2 text-center text-sm text-zinc-500">
            Not just a copy trader — a full trading desk, and every piece talks to the others.
          </p>
          <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {PILLARS.map((p) => (
              <div
                key={p.title}
                className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-5 transition hover:border-amber-500/40"
              >
                <div className="mb-3">{p.icon}</div>
                <h3 className="mb-2 text-sm font-semibold text-zinc-100">{p.title}</h3>
                <p className="text-xs leading-relaxed text-zinc-500">{p.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* follow the leader flow */}
      <section className="py-16">
        <div className="mx-auto max-w-6xl px-6">
          <h2 className="text-center text-2xl font-semibold">
            How a signal becomes <span className="text-amber-400">everyone&apos;s trade</span>
          </h2>
          <p className="mx-auto mt-2 max-w-2xl text-center text-sm text-zinc-500">
            Strategies hook to a main account. If that account leads a group, the platform
            follows the leader — a position opened on the main account is executed on every
            follower, then tracked by the monitoring engine. Any service can drive the same
            flow via API.
          </p>
          <div className="mt-10 grid gap-4 md:grid-cols-5">
            {FLOW.map((f) => (
              <div key={f.step} className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
                <div className="mb-2 flex h-7 w-7 items-center justify-center rounded-full bg-amber-500/15 text-xs font-bold text-amber-300">
                  {f.step}
                </div>
                <h4 className="mb-1 text-sm font-semibold">{f.title}</h4>
                <p className="text-xs leading-relaxed text-zinc-500">{f.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* architecture */}
      <section className="border-t border-zinc-800/60 bg-zinc-900/30 py-16">
        <div className="mx-auto grid max-w-6xl items-center gap-10 px-6 lg:grid-cols-2">
          <div>
            <div className="mb-3 inline-flex items-center gap-2 text-xs font-medium uppercase tracking-widest text-amber-400">
              <GitBranch className="h-3.5 w-3.5" /> Engine architecture
            </div>
            <h2 className="text-2xl font-semibold">Four engines, one API</h2>
            <p className="mt-4 text-sm leading-relaxed text-zinc-400">
              Each engine lives in its own module — copying, execution, strategies and
              monitoring — supervised by a central hub. They share one event bus, one
              database, and every capability is exposed over REST:
            </p>
            <ul className="mt-5 space-y-2 text-sm text-zinc-300">
              {[
                "copiers / groups / strategies / smart-orders routers",
                "partial-close propagation from leader to followers",
                "idempotent order IDs — retries never double-send",
                "WebSocket event stream for the live dashboard",
                "worldmonitor-backed market data endpoints",
              ].map((t) => (
                <li key={t} className="flex items-start gap-2">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" /> {t}
                </li>
              ))}
            </ul>
            <Button
              onClick={() => router.push("/dashboard")}
              className="mt-6 bg-amber-500 text-zinc-950 hover:bg-amber-400"
            >
              See it live <ArrowRight className="ml-1 h-4 w-4" />
            </Button>
          </div>
          <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-5 font-mono text-xs leading-relaxed text-zinc-400">
            <div className="text-zinc-600"># the flow, end to end</div>
            <div><span className="text-amber-400">strategies</span> ──signal──▶ <span className="text-amber-400">execution</span></div>
            <div className="pl-24">│ TWAP · trailing · ladder</div>
            <div className="pl-24">▼ fills on the LEADER account</div>
            <div><span className="text-amber-400">copying</span> ──group copier──▶ followers</div>
            <div className="pl-24">│ open · modify · partial-close · close</div>
            <div className="pl-24">▼</div>
            <div><span className="text-amber-400">monitoring</span> ──alerts──▶ dashboard + API</div>
            <div className="mt-3 text-zinc-600"># every service consumes it via REST</div>
            <div>GET /api/monitoring/overview · POST /api/smart-orders/twap</div>
            <div>POST /api/groups/{"{id}"}/leader · POST /api/trading/intents</div>
          </div>
        </div>
      </section>

      {/* final CTA */}
      <section className="py-20 text-center">
        <h2 className="text-3xl font-semibold">Your desk is waiting.</h2>
        <p className="mx-auto mt-3 max-w-xl text-sm text-zinc-500">
          Open the dashboard to connect accounts, build a group, start a strategy and watch
          the engines work.
        </p>
        <Button
          size="lg"
          onClick={() => router.push("/dashboard")}
          className="mt-6 bg-amber-500 text-zinc-950 hover:bg-amber-400"
        >
          Go to Dashboard <ArrowRight className="ml-1 h-4 w-4" />
        </Button>
      </section>

      <footer className="border-t border-zinc-800/60 py-8 text-center text-xs text-zinc-600">
        Emporion Chronos — self-hosted trading platform · MT5 via mt5-httpapi · monitoring by worldmonitor
      </footer>
    </div>
  );
}
