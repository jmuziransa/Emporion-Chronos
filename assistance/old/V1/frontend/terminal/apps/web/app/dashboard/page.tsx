"use client";

import React, { useEffect, useMemo, useState } from "react";
import { TradingChart } from "@/components/trading-chart";
import { cn } from "@/lib/utils";
import { ArrowUpRight, ArrowDownRight, Activity, DollarSign, Wallet } from "lucide-react";

// Generate some mock candlestick data
function generateData() {
  const data = [];
  let time = new Date("2024-01-01").getTime();
  let currentPrice = 45000;
  for (let i = 0; i < 100; i++) {
    const volatility = currentPrice * 0.01;
    const open = currentPrice;
    const high = open + Math.random() * volatility;
    const low = open - Math.random() * volatility;
    const close = low + Math.random() * (high - low);
    
    data.push({
      time: new Date(time).toISOString().split('T')[0] as string,
      open,
      high,
      low,
      close,
    });
    
    currentPrice = close;
    time += 24 * 60 * 60 * 1000;
  }
  return data;
}

export default function DashboardPage() {
  const chartData = useMemo(() => generateData(), []);
  const [apiStatus, setApiStatus] = useState("checking");
  const recentTrades = useMemo(() => {
    const basePrices = [48520, 48210, 48750, 48380, 48100, 47950, 48420, 48810, 48650, 48030, 47880, 48340, 48590, 48260, 48900, 48440, 48180, 48720, 48310, 48680];
    return basePrices.map((price, i) => ({
      isBuy: i % 3 !== 0,
      price,
      amount: (i % 9) + 1,
      time: new Date(Date.now() - i * 60000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
    }));
  }, []);

  useEffect(() => {
    fetch("http://localhost:8000/api/v1/health")
      .then(r => r.json())
      .then(d => {
        if (d.status === "ok") setApiStatus("connected");
      })
      .catch(() => setApiStatus("disconnected"));
  }, []);

  return (
    <div className="flex flex-col h-full p-4 space-y-4 overflow-y-auto">
      {/* Header */}
      <div className="flex items-center justify-between shrink-0">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Dashboard</h1>
          <p className="text-sm text-muted-foreground">Welcome back, MJ Admin. Here's what's happening.</p>
        </div>
        <div className="flex items-center gap-2">
          <span className={cn("text-xs px-2 py-1 rounded-full font-medium", apiStatus === "connected" ? "bg-emerald-500/10 text-emerald-500" : apiStatus === "disconnected" ? "bg-red-500/10 text-red-500" : "bg-amber-500/10 text-amber-500")}>
            {apiStatus === "checking" ? "..." : apiStatus}
          </span>
        </div>
        <div className="flex gap-2">
          <button className="px-4 py-2 bg-primary text-primary-foreground rounded-md text-sm font-medium shadow-sm hover:bg-primary/90 transition-colors">
            Deposit
          </button>
          <button className="px-4 py-2 bg-card border border-border text-foreground rounded-md text-sm font-medium shadow-sm hover:bg-accent transition-colors">
            Withdraw
          </button>
        </div>
      </div>

      {/* Overview Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 shrink-0">
        {[
          { label: "Total Balance", value: "$124,500.00", change: "+14.5%", up: true, icon: Wallet },
          { label: "24h Volume", value: "$43,200.50", change: "+5.2%", up: true, icon: Activity },
          { label: "Active Bots", value: "8", change: "2 stopped", up: false, icon: DollarSign },
          { label: "Unrealized PNL", value: "+$4,350.20", change: "+2.4%", up: true, icon: ArrowUpRight },
        ].map((stat, i) => (
          <div key={i} className="bg-card border border-border rounded-xl p-4 flex flex-col gap-2 shadow-sm relative overflow-hidden group">
            <div className="absolute inset-0 bg-gradient-to-br from-primary/5 to-transparent opacity-0 group-hover:opacity-100 transition-opacity" />
            <div className="flex items-center justify-between text-muted-foreground">
              <span className="text-sm font-medium">{stat.label}</span>
              <stat.icon className="h-4 w-4" />
            </div>
            <div className="text-2xl font-bold">{stat.value}</div>
            <div className={`text-xs flex items-center font-medium ${stat.up ? 'text-emerald-500' : 'text-red-500'}`}>
              {stat.up ? <ArrowUpRight className="h-3 w-3 mr-1" /> : <ArrowDownRight className="h-3 w-3 mr-1" />}
              {stat.change} from last month
            </div>
          </div>
        ))}
      </div>

      {/* Main Content Area */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 flex-1 min-h-[400px]">
        {/* Chart */}
        <div className="lg:col-span-2 bg-card border border-border rounded-xl flex flex-col shadow-sm overflow-hidden">
          <div className="p-4 border-b border-border flex items-center justify-between shrink-0">
            <div className="font-semibold text-lg flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
              BTC/USD
            </div>
            <div className="flex gap-2">
              {['1H', '4H', '1D', '1W'].map(tf => (
                <button key={tf} className={`px-2 py-1 text-xs font-medium rounded ${tf === '1D' ? 'bg-primary/20 text-primary' : 'text-muted-foreground hover:bg-accent'}`}>
                  {tf}
                </button>
              ))}
            </div>
          </div>
          <div className="flex-1 w-full min-h-[300px] relative">
            <TradingChart data={chartData} />
          </div>
        </div>

        {/* Recent Activity / Orderbook snippet */}
        <div className="bg-card border border-border rounded-xl flex flex-col shadow-sm overflow-hidden">
          <div className="p-4 border-b border-border font-semibold">Recent Trades</div>
          <div className="flex-1 overflow-y-auto p-2">
            <table className="w-full text-sm text-left">
              <thead className="text-xs text-muted-foreground uppercase sticky top-0 bg-card">
                <tr>
                  <th className="pb-2 px-2 font-medium">Price</th>
                  <th className="pb-2 px-2 font-medium text-right">Amount</th>
                  <th className="pb-2 px-2 font-medium text-right">Time</th>
                </tr>
              </thead>
              <tbody className="font-mono text-xs">
                {recentTrades.map((trade, i) => (
                  <tr key={i} className="hover:bg-muted/50 transition-colors">
                    <td className={`py-1.5 px-2 ${trade.isBuy ? 'text-emerald-500' : 'text-red-500'}`}>
                      {trade.price.toFixed(2)}
                    </td>
                    <td className="py-1.5 px-2 text-right">0.{trade.amount}</td>
                    <td className="py-1.5 px-2 text-right text-muted-foreground">{trade.time}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
