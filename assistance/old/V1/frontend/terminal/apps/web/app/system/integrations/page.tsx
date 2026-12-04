"use client"

import { useState } from "react"
import { cn } from "@/lib/utils"
import {
  Link2,
  Unlink,
  Copy,
  Check,
  RefreshCw,
  ExternalLink,
  Plug,
  Webhook,
  Server,
  AlertCircle,
  CheckCircle2,
} from "lucide-react"

interface Integration {
  id: string
  name: string
  description: string
  icon: string
  status: "connected" | "disconnected" | "error"
  lastSync: string
  apiEndpoint: string
  webhookUrl: string
}

const initialIntegrations: Integration[] = [
  {
    id: "binance",
    name: "Binance",
    description: "Spot & Futures trading",
    icon: "₿",
    status: "connected",
    lastSync: "2 min ago",
    apiEndpoint: "https://api.binance.com/api/v3",
    webhookUrl: "https://api.tradingbot.com/webhooks/binance",
  },
  {
    id: "mt5",
    name: "MetaTrader 5",
    description: "MT5 terminal bridge",
    icon: "M",
    status: "connected",
    lastSync: "5 min ago",
    apiEndpoint: "https://api.tradingbot.com/mt5/v1",
    webhookUrl: "https://api.tradingbot.com/webhooks/mt5",
  },
  {
    id: "exness",
    name: "Exness",
    description: "Forex & CFDs broker",
    icon: "E",
    status: "disconnected",
    lastSync: "Never",
    apiEndpoint: "https://api.exness.com/v1",
    webhookUrl: "https://api.tradingbot.com/webhooks/exness",
  },
  {
    id: "tradingview",
    name: "TradingView",
    description: "Chart alerts & webhooks",
    icon: "TV",
    status: "connected",
    lastSync: "1 min ago",
    apiEndpoint: "https://www.tradingview.com/webhook",
    webhookUrl: "https://api.tradingbot.com/webhooks/tradingview",
  },
  {
    id: "discord",
    name: "Discord",
    description: "Trade notifications",
    icon: "D",
    status: "connected",
    lastSync: "10 min ago",
    apiEndpoint: "https://discord.com/api/v10",
    webhookUrl: "https://api.tradingbot.com/webhooks/discord",
  },
  {
    id: "telegram",
    name: "Telegram",
    description: "Bot alerts & commands",
    icon: "T",
    status: "disconnected",
    lastSync: "2 days ago",
    apiEndpoint: "https://api.telegram.org/bot",
    webhookUrl: "https://api.tradingbot.com/webhooks/telegram",
  },
]

function getStatusColor(status: Integration["status"]) {
  switch (status) {
    case "connected":
      return {
        dot: "bg-green-500",
        badge: "bg-green-500/10 text-green-500 border-green-500/20",
        icon: CheckCircle2,
      }
    case "disconnected":
      return {
        dot: "bg-muted-foreground/40",
        badge: "bg-muted text-muted-foreground border-muted-foreground/20",
        icon: AlertCircle,
      }
    case "error":
      return {
        dot: "bg-red-500",
        badge: "bg-red-500/10 text-red-500 border-red-500/20",
        icon: AlertCircle,
      }
  }
}

function getStatusLabel(status: Integration["status"]) {
  switch (status) {
    case "connected":
      return "Connected"
    case "disconnected":
      return "Disconnected"
    case "error":
      return "Error"
  }
}

export default function IntegrationsPage() {
  const [integrations, setIntegrations] = useState(initialIntegrations)
  const [copiedId, setCopiedId] = useState<string | null>(null)
  const [connectingId, setConnectingId] = useState<string | null>(null)

  const handleConnect = (id: string) => {
    setConnectingId(id)
    setTimeout(() => {
      setIntegrations((prev) =>
        prev.map((int) => (int.id === id ? { ...int, status: "connected" as const, lastSync: "Just now" } : int)),
      )
      setConnectingId(null)
    }, 2000)
  }

  const handleDisconnect = (id: string) => {
    setIntegrations((prev) =>
      prev.map((int) => (int.id === id ? { ...int, status: "disconnected" as const } : int)),
    )
  }

  const handleCopy = (id: string) => {
    setCopiedId(id)
    setTimeout(() => setCopiedId(null), 2000)
  }

  return (
    <div className="flex h-full flex-col gap-4 p-4">
      <div className="flex items-center justify-between">
        <h1 className="flex items-center gap-2 text-lg font-bold">
          <Plug className="h-5 w-5" />
          Integrations
        </h1>
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          <span className="flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-green-500" /> Connected
          </span>
          <span className="flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-muted-foreground/40" /> Disconnected
          </span>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4">
        {integrations.map((integration) => {
          const statusColors = getStatusColor(integration.status)
          const StatusIcon = statusColors.icon

          return (
            <div key={integration.id} className="rounded-lg border bg-card p-4">
              <div className="flex items-start justify-between">
                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-muted text-lg font-bold">
                    {integration.icon}
                  </div>
                  <div>
                    <h3 className="font-semibold">{integration.name}</h3>
                    <p className="text-xs text-muted-foreground">{integration.description}</p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <span
                    className={cn(
                      "flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium",
                      statusColors.badge,
                    )}
                  >
                    <StatusIcon className="h-3 w-3" />
                    {getStatusLabel(integration.status)}
                  </span>
                  {integration.status === "connected" ? (
                    <button
                      onClick={() => handleDisconnect(integration.id)}
                      className="rounded p-1.5 text-muted-foreground hover:bg-red-500/10 hover:text-red-500"
                    >
                      <Unlink className="h-4 w-4" />
                    </button>
                  ) : (
                    <button
                      onClick={() => handleConnect(integration.id)}
                      disabled={connectingId === integration.id}
                      className={cn(
                        "flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all",
                        connectingId === integration.id
                          ? "bg-muted text-muted-foreground cursor-not-allowed"
                          : "bg-primary text-primary-foreground hover:bg-primary/90",
                      )}
                    >
                      {connectingId === integration.id ? (
                        <>
                          <RefreshCw className="h-3 w-3 animate-spin" />
                          Connecting
                        </>
                      ) : (
                        <>
                          <Link2 className="h-3 w-3" />
                          Connect
                        </>
                      )}
                    </button>
                  )}
                </div>
              </div>

              {integration.status === "connected" && (
                <div className="mt-3 text-xs text-muted-foreground">
                  Last sync: <span className="font-medium text-foreground">{integration.lastSync}</span>
                </div>
              )}

              <div className="mt-3 space-y-2">
                <div>
                  <label className="flex items-center gap-1 text-[10px] text-muted-foreground">
                    <Server className="h-3 w-3" />
                    API Endpoint
                  </label>
                  <div className="mt-0.5 flex items-center gap-1">
                    <code className="flex-1 truncate rounded bg-muted px-2 py-1 font-mono text-xs">
                      {integration.apiEndpoint}
                    </code>
                    <button
                      onClick={() => handleCopy(`api-${integration.id}`)}
                      className="shrink-0 rounded p-1 hover:bg-muted"
                    >
                      {copiedId === `api-${integration.id}` ? (
                        <Check className="h-3 w-3 text-green-500" />
                      ) : (
                        <Copy className="h-3 w-3 text-muted-foreground" />
                      )}
                    </button>
                    <button className="shrink-0 rounded p-1 hover:bg-muted">
                      <ExternalLink className="h-3 w-3 text-muted-foreground" />
                    </button>
                  </div>
                </div>
                <div>
                  <label className="flex items-center gap-1 text-[10px] text-muted-foreground">
                    <Webhook className="h-3 w-3" />
                    Webhook URL
                  </label>
                  <div className="mt-0.5 flex items-center gap-1">
                    <code className="flex-1 truncate rounded bg-muted px-2 py-1 font-mono text-xs">
                      {integration.webhookUrl}
                    </code>
                    <button
                      onClick={() => handleCopy(`webhook-${integration.id}`)}
                      className="shrink-0 rounded p-1 hover:bg-muted"
                    >
                      {copiedId === `webhook-${integration.id}` ? (
                        <Check className="h-3 w-3 text-green-500" />
                      ) : (
                        <Copy className="h-3 w-3 text-muted-foreground" />
                      )}
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
