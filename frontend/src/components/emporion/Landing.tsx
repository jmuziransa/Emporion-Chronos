"use client";

import { useState } from "react";
import { Clock3, ArrowRight, Check } from "lucide-react";

const FEATURES = [
  {
    title: "Trade Copier",
    text: "Fire one trade — every follower account mirrors it in the same engine cycle. Master → followers, any platform.",
  },
  {
    title: "5 Risk Types",
    text: "Fixed lot, lot multiplier, balance multiplier, fixed balance multiplier, and fixed % risk with master-SL sizing.",
  },
  {
    title: "Equity Protection",
    text: "24/7 equity floor and max-daily-loss guard per follower. Breach → close all, pause, alert — automatically.",
  },
  {
    title: "Auto Symbol Mapping",
    text: "Matching symbols sync automatically; map the mismatches (EURUSD.a → EURUSD) per copier.",
  },
  {
    title: "Trade Filters",
    text: "Include/exclude symbols, UTC trading-hours windows, copy expiry, strict close, reverse mode.",
  },
  {
    title: "Copier Logs",
    text: "Every copy, skip and failure recorded with reasons — full audit trail for every leg.",
  },
  {
    title: "Analyzer",
    text: "ROI, win rate, drawdown, profit factor per account and across the whole portfolio.",
  },
  {
    title: "Cross-Platform",
    text: "MetaTrader 5 (via mt5-httpapi), TradeLocker, Match-Trader — plus a built-in paper broker.",
  },
  {
    title: "Kill Switch",
    text: "One switch blocks every new order platform-wide. Prop-firm safe, instantly.",
  },
];

const PLATFORMS = ["MetaTrader 5", "TradeLocker", "Match-Trader", "Paper (built-in)"];

const PLANS = [
  {
    name: "Self-Hosted",
    price: "Free",
    note: "run it on your own hardware",
    features: ["Unlimited accounts", "All copier features", "Paper broker included", "Community support"],
  },
  {
    name: "Dedicated",
    price: "$29",
    note: "per month · your own environment",
    features: [
      "Unique IP & machine ID",
      "mt5-httpapi VM included",
      "Priority engine interval",
      "Everything in Self-Hosted",
    ],
    highlight: true,
  },
  {
    name: "Analyzer+",
    price: "$49",
    note: "per month · analytics add-on",
    features: ["Extended analytics history", "Drawdown heatmaps", "Alert routing (email/Telegram)", "Everything in Dedicated"],
  },
];

export function Landing({ onEnter }: { onEnter: () => void }) {
  const [waitlist, setWaitlist] = useState("");

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100">
      {/* nav */}
      <header className="sticky top-0 z-40 border-b border-zinc-800/60 bg-zinc-950/80 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-2">
            <Clock3 className="h-6 w-6 text-amber-400" />
            <span className="text-lg font-bold tracking-tight">
              Emporion <span className="text-amber-400">Chronos</span>
            </span>
          </div>
          <button
            onClick={onEnter}
            className="flex items-center gap-1.5 rounded-lg bg-amber-500 px-4 py-2 text-sm font-semibold text-zinc-950 transition hover:bg-amber-400"
          >
            Open Platform <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      </header>

      {/* hero */}
      <section className="relative overflow-hidden">
        <div
          className="pointer-events-none absolute inset-0 opacity-30"
          style={{
            background:
              "radial-gradient(60% 50% at 50% 0%, rgba(245,158,11,0.18) 0%, rgba(245,158,11,0) 70%)",
          }}
        />
        <div className="relative mx-auto max-w-6xl px-6 py-24 text-center">
          <div className="mx-auto mb-6 w-fit rounded-full border border-amber-500/30 bg-amber-500/10 px-4 py-1.5 text-xs font-medium text-amber-300">
            Cross-platform trade copier · rebuilt from trading-bot, improved
          </div>
          <h1 className="mx-auto max-w-3xl text-4xl font-extrabold leading-tight tracking-tight sm:text-6xl">
            One trade. Every account.
            <br />
            <span className="text-amber-400">Any platform.</span>
          </h1>
          <p className="mx-auto mt-6 max-w-2xl text-lg leading-relaxed text-zinc-400">
            Emporion Chronos mirrors your trades across every connected account — with full risk
            control, equity protection, and complete transparency on every copied leg.
          </p>
          <div className="mt-10 flex flex-col items-center justify-center gap-3 sm:flex-row">
            <button
              onClick={onEnter}
              className="flex items-center gap-2 rounded-xl bg-amber-500 px-7 py-3.5 font-semibold text-zinc-950 shadow-lg shadow-amber-500/20 transition hover:bg-amber-400"
            >
              Start copying now <ArrowRight className="h-4 w-4" />
            </button>
            <span className="text-sm text-zinc-500">Paper-trading demo included — no signup needed</span>
          </div>
          <div className="mt-14 flex flex-wrap items-center justify-center gap-3">
            {PLATFORMS.map((p) => (
              <span
                key={p}
                className="rounded-lg border border-zinc-800 bg-zinc-900/60 px-4 py-2 text-sm font-medium text-zinc-300"
              >
                {p}
              </span>
            ))}
          </div>
        </div>
      </section>

      {/* features */}
      <section className="border-t border-zinc-800/60 bg-zinc-950">
        <div className="mx-auto max-w-6xl px-6 py-20">
          <h2 className="text-center text-3xl font-bold tracking-tight">
            Copy with precision. Cap your risk.
          </h2>
          <p className="mx-auto mt-3 max-w-xl text-center text-zinc-400">
            Every feature is designed for one thing: replicate your edge across accounts without
            letting one mistake cascade.
          </p>
          <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((f) => (
              <div
                key={f.title}
                className="rounded-2xl border border-zinc-800 bg-zinc-900/40 p-6 transition hover:border-amber-500/40"
              >
                <h3 className="font-semibold text-amber-300">{f.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-zinc-400">{f.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* pricing */}
      <section className="border-t border-zinc-800/60">
        <div className="mx-auto max-w-6xl px-6 py-20">
          <h2 className="text-center text-3xl font-bold tracking-tight">Simple, transparent pricing</h2>
          <p className="mt-3 text-center text-zinc-400">Cancel anytime. No contracts. Self-host forever free.</p>
          <div className="mt-12 grid gap-6 md:grid-cols-3">
            {PLANS.map((p) => (
              <div
                key={p.name}
                className={`rounded-2xl border p-7 ${
                  p.highlight
                    ? "border-amber-500/50 bg-gradient-to-b from-amber-500/10 to-transparent"
                    : "border-zinc-800 bg-zinc-900/40"
                }`}
              >
                <div className="flex items-baseline justify-between">
                  <h3 className="font-semibold text-zinc-100">{p.name}</h3>
                  {p.highlight && (
                    <span className="rounded-full bg-amber-500/15 px-2.5 py-0.5 text-xs font-medium text-amber-300">
                      Recommended
                    </span>
                  )}
                </div>
                <div className="mt-4">
                  <span className="text-4xl font-extrabold">{p.price}</span>
                  <span className="ml-2 text-sm text-zinc-500">{p.note}</span>
                </div>
                <ul className="mt-6 space-y-2.5">
                  {p.features.map((ft) => (
                    <li key={ft} className="flex items-center gap-2 text-sm text-zinc-300">
                      <Check className="h-4 w-4 shrink-0 text-emerald-400" /> {ft}
                    </li>
                  ))}
                </ul>
                <button
                  onClick={onEnter}
                  className={`mt-7 w-full rounded-xl py-2.5 text-sm font-semibold transition ${
                    p.highlight
                      ? "bg-amber-500 text-zinc-950 hover:bg-amber-400"
                      : "border border-zinc-700 text-zinc-200 hover:border-amber-500/50"
                  }`}
                >
                  Get started
                </button>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* cta + footer */}
      <footer className="border-t border-zinc-800/60">
        <div className="mx-auto max-w-6xl px-6 py-14">
          <div className="rounded-2xl border border-zinc-800 bg-zinc-900/40 p-10 text-center">
            <h3 className="text-2xl font-bold">Stop copying trades by hand.</h3>
            <p className="mx-auto mt-2 max-w-md text-sm text-zinc-400">
              Markets move in seconds. Let Chronos mirror every fill while you keep total control.
            </p>
            <div className="mx-auto mt-6 flex max-w-md gap-2">
              <input
                value={waitlist}
                onChange={(e) => setWaitlist(e.target.value)}
                placeholder="you@example.com"
                className="flex-1 rounded-xl border border-zinc-800 bg-zinc-950 px-4 py-2.5 text-sm outline-none placeholder:text-zinc-600 focus:border-amber-500/50"
              />
              <button
                onClick={onEnter}
                className="rounded-xl bg-amber-500 px-5 py-2.5 text-sm font-semibold text-zinc-950 hover:bg-amber-400"
              >
                Launch app
              </button>
            </div>
          </div>
          <div className="mt-10 flex flex-col items-center justify-between gap-4 text-xs text-zinc-600 sm:flex-row">
            <span>© {new Date().getFullYear()} Emporion Chronos — recovered from trading-bot & rebuilt.</span>
            <span>
              Trading involves substantial risk. Paper accounts are simulated; nothing here is
              financial advice.
            </span>
          </div>
        </div>
      </footer>
    </div>
  );
}
