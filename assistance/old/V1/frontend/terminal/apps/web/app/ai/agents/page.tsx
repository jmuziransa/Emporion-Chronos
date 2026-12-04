"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";
import {
  Sparkles, Bot, Brain, Activity, Shield, BarChart3,
  Zap, Play, Square, Settings, Terminal, Clock,
  CheckCircle2, XCircle, AlertTriangle, MoreHorizontal,
  Plus, MessageSquare, TrendingUp, TrendingDown
} from "lucide-react";

interface Agent {
  id: string;
  name: string;
  type: "sentiment" | "signal" | "risk" | "portfolio" | "executor";
  status: "running" | "stopped" | "error" | "starting";
  description: string;
  model: string;
  lastActive: string;
  accuracy: number;
  totalPredictions: number;
}

const AGENTS: Agent[] = [
  { id: "ag-1", name: "Sentiment Analyzer", type: "sentiment", status: "running", description: "Analyzes news and social media sentiment for market impact", model: "GPT-4o", lastActive: "2s ago", accuracy: 78, totalPredictions: 12843 },
  { id: "ag-2", name: "Signal Generator", type: "signal", status: "running", description: "Generates BUY/SELL signals from multi-timeframe analysis", model: "Claude 4", lastActive: "5s ago", accuracy: 72, totalPredictions: 34521 },
  { id: "ag-3", name: "Risk Monitor", type: "risk", status: "stopped", description: "Monitors portfolio risk, drawdown limits, and volatility", model: "GPT-4o mini", lastActive: "2h ago", accuracy: 94, totalPredictions: 8921 },
  { id: "ag-4", name: "Portfolio Optimizer", type: "portfolio", status: "running", description: "Optimizes allocation across assets using modern portfolio theory", model: "Custom ML", lastActive: "1m ago", accuracy: 85, totalPredictions: 4521 },
  { id: "ag-5", name: "Execution Bot", type: "executor", status: "error", description: "Executes trades with smart order routing and slippage management", model: "Rule Engine", lastActive: "30m ago", accuracy: 99, totalPredictions: 18234 },
];

const AGENT_ICONS = {
  sentiment: MessageSquare,
  signal: TrendingUp,
  risk: Shield,
  portfolio: BarChart3,
  executor: Zap,
};

const STATUS_CONFIG = {
  running: { color: "text-emerald-400", bg: "bg-emerald-500/10 border-emerald-500/30", icon: Activity },
  stopped: { color: "text-zinc-400", bg: "bg-zinc-500/10 border-zinc-500/30", icon: Square },
  error: { color: "text-red-400", bg: "bg-red-500/10 border-red-500/30", icon: AlertTriangle },
  starting: { color: "text-blue-400", bg: "bg-blue-500/10 border-blue-500/30", icon: Clock },
};

export default function AIAgentsPage() {
  const [agents, setAgents] = useState(AGENTS);
  const [selectedAgent, setSelectedAgent] = useState<Agent | null>(null);
  const [filter, setFilter] = useState<"all" | Agent["type"]>("all");

  const toggleAgent = (id: string) => {
    setAgents(prev => prev.map(a => {
      if (a.id !== id) return a;
      const newStatus = a.status === "running" ? "stopped" : "starting";
      return { ...a, status: newStatus };
    }));
    setTimeout(() => {
      setAgents(prev => prev.map(a => {
        if (a.id !== id || a.status !== "starting") return a;
        return { ...a, status: "running" };
      }));
    }, 2000);
  };

  const filteredAgents = filter === "all" ? agents : agents.filter(a => a.type === filter);
  const activeCount = agents.filter(a => a.status === "running").length;

  return (
    <div className="flex flex-col h-full bg-background overflow-hidden">
      <div className="flex items-center justify-between px-4 py-3 border-b border-border bg-card shrink-0">
        <div className="flex items-center gap-3">
          <div className="flex items-center justify-center w-9 h-9 rounded-lg bg-purple-500/10">
            <Brain className="h-5 w-5 text-purple-400" />
          </div>
          <div>
            <h1 className="text-lg font-semibold">AI Agents</h1>
            <p className="text-xs text-muted-foreground">Orchestrate autonomous AI agents for your trading system</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            <span className="font-medium">{activeCount}/{agents.length}</span> agents active
          </div>
          <button className="flex items-center gap-2 px-3 py-2 bg-primary text-primary-foreground rounded-lg text-sm font-medium hover:bg-primary/90 transition-colors">
            <Plus className="h-4 w-4" />
            Add Agent
          </button>
        </div>
      </div>

      <div className="flex-1 flex overflow-hidden">
        <div className="flex-1 overflow-y-auto p-4">
          {/* Filter tabs */}
          <div className="flex items-center gap-1 p-1 bg-muted/50 rounded-lg w-fit mb-4">
            {[
              { id: "all" as const, label: "All", count: agents.length },
              { id: "sentiment" as const, label: "Sentiment", count: agents.filter(a => a.type === "sentiment").length },
              { id: "signal" as const, label: "Signal", count: agents.filter(a => a.type === "signal").length },
              { id: "risk" as const, label: "Risk", count: agents.filter(a => a.type === "risk").length },
              { id: "portfolio" as const, label: "Portfolio", count: agents.filter(a => a.type === "portfolio").length },
              { id: "executor" as const, label: "Executor", count: agents.filter(a => a.type === "executor").length },
            ].map(tab => (
              <button key={tab.id}
                onClick={() => setFilter(tab.id)}
                className={cn("px-3 py-1.5 rounded-md text-xs font-medium transition-colors",
                  filter === tab.id ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground")}>
                {tab.label}
                <span className="ml-1.5 text-[10px] opacity-60">({tab.count})</span>
              </button>
            ))}
          </div>

          {/* Agent Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {filteredAgents.map(agent => {
              const Icon = AGENT_ICONS[agent.type];
              const statusCfg = STATUS_CONFIG[agent.status];
              const StatusIcon = statusCfg.icon;
              return (
                <div key={agent.id}
                  onClick={() => setSelectedAgent(agent)}
                  className={cn("bg-card border rounded-xl p-4 cursor-pointer transition-all hover:shadow-md",
                    selectedAgent?.id === agent.id ? "border-primary/50 ring-1 ring-primary/30" : "border-border")}>
                  <div className="flex items-start justify-between mb-3">
                    <div className="flex items-center gap-3">
                      <div className="h-10 w-10 rounded-lg bg-purple-500/10 flex items-center justify-center">
                        <Icon className="h-5 w-5 text-purple-400" />
                      </div>
                      <div>
                        <h3 className="text-sm font-semibold">{agent.name}</h3>
                        <span className={cn("text-[10px] rounded px-1.5 py-0.5 font-medium border inline-flex items-center gap-1 mt-0.5", statusCfg.bg, statusCfg.color)}>
                          <StatusIcon className="h-2.5 w-2.5" />
                          {agent.status}
                        </span>
                      </div>
                    </div>
                    <button className="text-muted-foreground hover:text-foreground">
                      <MoreHorizontal className="h-4 w-4" />
                    </button>
                  </div>
                  <p className="text-[11px] text-muted-foreground mb-3 line-clamp-2">{agent.description}</p>
                  <div className="flex items-center gap-3 text-[10px] text-muted-foreground mb-3">
                    <span className="flex items-center gap-1"><Bot className="h-3 w-3" />{agent.model}</span>
                    <span className="flex items-center gap-1"><Clock className="h-3 w-3" />{agent.lastActive}</span>
                  </div>
                  <div className="flex items-center justify-between pt-3 border-t border-border/50">
                    <div className="flex items-center gap-2">
                      <div className="text-xs font-bold tabular-nums text-emerald-500">{agent.accuracy}%</div>
                      <div className="text-[9px] text-muted-foreground">accuracy</div>
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="text-xs font-bold tabular-nums">{agent.totalPredictions.toLocaleString()}</div>
                      <div className="text-[9px] text-muted-foreground">predictions</div>
                    </div>
                    <button onClick={(e) => { e.stopPropagation(); toggleAgent(agent.id); }}
                      className={cn("p-1.5 rounded transition-colors",
                        agent.status === "running" ? "bg-red-500/10 text-red-400 hover:bg-red-500/20" : "bg-emerald-500/10 text-emerald-400 hover:bg-emerald-500/20")}>
                      {agent.status === "running" ? <Square className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Agent Details Sidebar */}
        {selectedAgent && (
          <div className="w-80 border-l border-border flex flex-col bg-card/30">
            <div className="px-4 py-3 border-b border-border flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Brain className="h-4 w-4 text-purple-400" />
                <span className="text-sm font-semibold">{selectedAgent.name}</span>
              </div>
              <button onClick={() => setSelectedAgent(null)} className="text-muted-foreground hover:text-foreground">
                <span className="text-lg leading-none">&times;</span>
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-4 space-y-4">
              <div className="bg-muted/20 rounded-lg p-3 space-y-2">
                <div className="flex justify-between text-xs">
                  <span className="text-muted-foreground">Model</span>
                  <span className="font-medium">{selectedAgent.model}</span>
                </div>
                <div className="flex justify-between text-xs">
                  <span className="text-muted-foreground">Status</span>
                  <span className={cn("font-medium capitalize", selectedAgent.status === "running" ? "text-emerald-400" : selectedAgent.status === "error" ? "text-red-400" : "")}>{selectedAgent.status}</span>
                </div>
                <div className="flex justify-between text-xs">
                  <span className="text-muted-foreground">Accuracy</span>
                  <span className="font-medium text-emerald-500">{selectedAgent.accuracy}%</span>
                </div>
                <div className="flex justify-between text-xs">
                  <span className="text-muted-foreground">Total Predictions</span>
                  <span className="font-medium">{selectedAgent.totalPredictions.toLocaleString()}</span>
                </div>
                <div className="flex justify-between text-xs">
                  <span className="text-muted-foreground">Last Active</span>
                  <span className="font-medium">{selectedAgent.lastActive}</span>
                </div>
              </div>

              <div>
                <h4 className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider mb-2">Configuration</h4>
                <div className="space-y-2">
                  {[
                    { label: "Confidence Threshold", value: "75%" },
                    { label: "Max Signal Age", value: "30s" },
                    { label: "Data Sources", value: "4 connected" },
                    { label: "Update Interval", value: "5s" },
                  ].map(cfg => (
                    <div key={cfg.label} className="flex items-center justify-between text-xs">
                      <span className="text-muted-foreground">{cfg.label}</span>
                      <span className="font-medium">{cfg.value}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h4 className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider mb-2">Recent Activity</h4>
                <div className="space-y-2 text-[10px]">
                  {[
                    { time: "2s ago", msg: "BTC bullish signal detected (confidence: 82%)" },
                    { time: "15s ago", msg: "ETH sentiment shifted to neutral" },
                    { time: "1m ago", msg: "Portfolio rebalance suggested: +5% BTC" },
                    { time: "5m ago", msg: "Volatility spike alert on SOL" },
                  ].map((act, i) => (
                    <div key={i} className="flex items-start gap-2">
                      <div className="w-1 h-1 rounded-full bg-primary mt-1.5 shrink-0" />
                      <div>
                        <p className="text-muted-foreground">{act.msg}</p>
                        <p className="text-muted-foreground/50">{act.time}</p>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="flex gap-2 pt-2">
                <button onClick={() => toggleAgent(selectedAgent.id)}
                  className={cn("flex-1 py-2 rounded text-xs font-medium transition-colors",
                    selectedAgent.status === "running" ? "bg-red-500/10 text-red-400 hover:bg-red-500/20" : "bg-emerald-500/10 text-emerald-400 hover:bg-emerald-500/20")}>
                  {selectedAgent.status === "running" ? "Stop Agent" : "Start Agent"}
                </button>
                <button className="flex-1 py-2 rounded text-xs font-medium bg-muted/30 text-muted-foreground hover:text-foreground transition-colors">
                  Configure
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
