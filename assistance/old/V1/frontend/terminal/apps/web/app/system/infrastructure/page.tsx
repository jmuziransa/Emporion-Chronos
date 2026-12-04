"use client";

import { useEffect, useState } from "react";
import { useSystemStats } from "@/hooks/use-system-stats";
import { Server, Cpu, HardDrive, Wifi, Activity, Clock, CheckCircle2, AlertTriangle } from "lucide-react";
import { cn } from "@/lib/utils";

function Gauge({ label, value, icon: Icon, color }: { label: string; value: number; icon: React.ElementType; color: string }) {
  const rotation = (value / 100) * 180;
  return (
    <div className="bg-card border border-border rounded-xl p-5">
      <div className="flex items-center justify-between mb-4">
        <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">{label}</span>
        <Icon className="h-4 w-4 text-muted-foreground" />
      </div>
      <div className="flex flex-col items-center">
        <div className="relative w-24 h-12 overflow-hidden mb-2">
          <div className="absolute inset-0 rounded-t-full border-[6px] border-b-0 border-muted" />
          <div className="absolute inset-0 rounded-t-full border-[6px] border-b-0"
            style={{
              borderColor: "transparent",
              background: `conic-gradient(from 180deg at 50% 100%, transparent 0deg, ${color} ${rotation}deg, transparent ${rotation}deg)`,
              WebkitMask: "radial-gradient(farthest-side at 50% 100%, transparent calc(100% - 6px), black calc(100% - 6px))",
              mask: "radial-gradient(farthest-side at 50% 100%, transparent calc(100% - 6px), black calc(100% - 6px))",
            }}
          />
          <div className="absolute bottom-0 left-1/2 origin-bottom h-10 w-[2px] bg-foreground rounded-full"
            style={{ transform: `translateX(-50%) rotate(${rotation - 90}deg)` }} />
          <div className="absolute bottom-0 left-1/2 -translate-x-1/2 w-2 h-2 rounded-full bg-foreground" />
        </div>
        <span className="text-2xl font-bold tabular-nums" style={{ color }}>{Math.round(value)}%</span>
        <span className="text-xs text-muted-foreground mt-1">
          {value < 50 ? "Healthy" : value < 80 ? "Normal" : "High"}
        </span>
      </div>
    </div>
  );
}

function ServiceCard({ name, status, uptime }: { name: string; status: "healthy" | "warning" | "down"; uptime: string }) {
  return (
    <div className="bg-card border border-border rounded-xl p-4 flex items-center justify-between">
      <div className="flex items-center gap-3">
        <span className={cn("w-2 h-2 rounded-full", status === "healthy" ? "bg-emerald-500" : status === "warning" ? "bg-amber-500" : "bg-red-500")} />
        <div>
          <div className="text-sm font-medium">{name}</div>
          <div className="text-[10px] text-muted-foreground capitalize">{status} · Uptime: {uptime}</div>
        </div>
      </div>
      <span className={cn("text-[10px] px-2 py-1 rounded font-medium", status === "healthy" ? "bg-emerald-500/10 text-emerald-500" : status === "warning" ? "bg-amber-500/10 text-amber-500" : "bg-red-500/10 text-red-500")}>
        {status === "healthy" ? "Operational" : status === "warning" ? "Degraded" : "Down"}
      </span>
    </div>
  );
}

export default function InfrastructurePage() {
  const stats = useSystemStats();
  const [apiStats, setApiStats] = useState<any>(null);

  useEffect(() => {
    fetch("http://localhost:8000/api/v1/system/stats")
      .then(r => r.json())
      .then(d => setApiStats(d))
      .catch(() => {});
  }, []);

  const services = [
    { name: "Ingestion Pipeline", status: "healthy" as const, uptime: "14d 3h 22m" },
    { name: "API Server", status: "healthy" as const, uptime: "30d 12h 45m" },
    { name: "MT5 Terminal (HFT)", status: "healthy" as const, uptime: "7d 8h 10m" },
    { name: "MT5 Terminal (PE)", status: "warning" as const, uptime: "0d 0h 0m" },
    { name: "WebSocket Feeds", status: "healthy" as const, uptime: "14d 3h 22m" },
    { name: "Database", status: "healthy" as const, uptime: "30d 12h 45m" },
  ];

  return (
    <div className="flex flex-col h-full bg-background overflow-hidden">
      <div className="flex items-center justify-between px-4 py-3 border-b border-border bg-card shrink-0">
        <div className="flex items-center gap-3">
          <div className="flex items-center justify-center w-9 h-9 rounded-lg bg-primary/10">
            <Server className="h-5 w-5 text-primary" />
          </div>
          <div>
            <h1 className="text-lg font-semibold">Infrastructure</h1>
            <p className="text-xs text-muted-foreground">System health, resource utilization, and service status</p>
          </div>
        </div>
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          <span className="w-2 h-2 rounded-full bg-emerald-500" />
          All systems operational
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {/* Resource Gauges */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <Gauge label="CPU" value={stats.cpu} icon={Cpu} color="#3b82f6" />
          <Gauge label="Memory" value={stats.memory} icon={HardDrive} color="#22c55e" />
          <Gauge label="Disk" value={stats.disk} icon={Server} color="#a855f7" />
          <Gauge label="Network" value={stats.network} icon={Wifi} color="#f59e0b" />
        </div>

        {/* Services */}
        <div>
          <h2 className="text-sm font-semibold mb-3 flex items-center gap-2">
            <Activity className="h-4 w-4 text-primary" />
            Service Health
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {services.map(s => (
              <ServiceCard key={s.name} name={s.name} status={s.status} uptime={s.uptime} />
            ))}
          </div>
        </div>

        {/* Quick Stats */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {[
            { label: "Candles Today", value: "1,284,532", icon: Activity },
            { label: "Trades Executed", value: "342", icon: Activity },
            { label: "Active Bots", value: "4", icon: Activity },
            { label: "Avg Latency", value: "12ms", icon: Clock },
          ].map((stat, i) => (
            <div key={i} className="bg-card border border-border rounded-lg p-4">
              <div className="flex items-center justify-between mb-1">
                <span className="text-[10px] text-muted-foreground uppercase tracking-wider">{stat.label}</span>
                <stat.icon className="h-3.5 w-3.5 text-muted-foreground" />
              </div>
              <div className="text-xl font-bold tabular-nums">{stat.value}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
