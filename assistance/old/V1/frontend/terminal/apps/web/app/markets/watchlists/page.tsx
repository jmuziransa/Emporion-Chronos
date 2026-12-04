"use client"

import { useState } from "react"
import { cn } from "@/lib/utils"
import {
  Plus,
  Search,
  ChevronUp,
  ChevronDown,
  Star,
  TrendingUp,
  TrendingDown,
  Minus,
  X,
  LineChart,
} from "lucide-react"

interface WatchlistItem {
  symbol: string
  name: string
  price: number
  change: number
  changePercent: number
  volume: number
  marketCap?: string
}

interface Watchlist {
  id: string
  name: string
  items: WatchlistItem[]
}

const initialWatchlists: Watchlist[] = [
  {
    id: "default",
    name: "Default Watchlist",
    items: [
      { symbol: "BTC/USD", name: "Bitcoin", price: 67450, change: 1250, changePercent: 1.89, volume: 28500000000, marketCap: "1.32T" },
      { symbol: "ETH/USD", name: "Ethereum", price: 3450, change: -85, changePercent: -2.41, volume: 15200000000, marketCap: "415B" },
      { symbol: "SOL/USD", name: "Solana", price: 142.8, change: 5.3, changePercent: 3.85, volume: 4800000000, marketCap: "62B" },
      { symbol: "AAPL", name: "Apple Inc.", price: 198.5, change: 1.2, changePercent: 0.61, volume: 52000000, marketCap: "3.08T" },
      { symbol: "TSLA", name: "Tesla Inc.", price: 245.3, change: -8.7, changePercent: -3.42, volume: 89000000, marketCap: "780B" },
    ],
  },
  {
    id: "crypto",
    name: "Crypto Majors",
    items: [
      { symbol: "BTC/USD", name: "Bitcoin", price: 67450, change: 1250, changePercent: 1.89, volume: 28500000000, marketCap: "1.32T" },
      { symbol: "ETH/USD", name: "Ethereum", price: 3450, change: -85, changePercent: -2.41, volume: 15200000000, marketCap: "415B" },
      { symbol: "SOL/USD", name: "Solana", price: 142.8, change: 5.3, changePercent: 3.85, volume: 4800000000, marketCap: "62B" },
      { symbol: "DOGE/USD", name: "Dogecoin", price: 0.124, change: 0.008, changePercent: 6.9, volume: 1800000000, marketCap: "17.8B" },
      { symbol: "ADA/USD", name: "Cardano", price: 0.48, change: -0.02, changePercent: -4.0, volume: 850000000, marketCap: "17.1B" },
    ],
  },
  {
    id: "forex",
    name: "Forex Pairs",
    items: [
      { symbol: "EUR/USD", name: "Euro / US Dollar", price: 1.0825, change: 0.0012, changePercent: 0.11, volume: 125000000000 },
      { symbol: "GBP/USD", name: "Pound / US Dollar", price: 1.2689, change: -0.0035, changePercent: -0.28, volume: 89000000000 },
      { symbol: "USD/JPY", name: "US Dollar / Yen", price: 151.42, change: 0.85, changePercent: 0.56, volume: 95000000000 },
      { symbol: "USD/CAD", name: "US Dollar / CAD", price: 1.3645, change: -0.0008, changePercent: -0.06, volume: 52000000000 },
      { symbol: "AUD/USD", name: "Australian / US Dollar", price: 0.6567, change: 0.0042, changePercent: 0.64, volume: 41000000000 },
    ],
  },
]

const allSymbols = [
  "BTC/USD", "ETH/USD", "SOL/USD", "DOGE/USD", "ADA/USD",
  "EUR/USD", "GBP/USD", "USD/JPY", "USD/CAD", "AUD/USD",
  "AAPL", "TSLA", "AMZN", "GOOGL", "MSFT",
  "NVDA", "META", "AMD", "COIN", "HOOD",
  "XAU/USD", "XAG/USD", "USOIL", "UKOIL",
]

export default function WatchlistsPage() {
  const [watchlists, setWatchlists] = useState(initialWatchlists)
  const [activeListId, setActiveListId] = useState("default")
  const [showAddModal, setShowAddModal] = useState(false)
  const [searchQuery, setSearchQuery] = useState("")

  const activeList = watchlists.find((w) => w.id === activeListId) ?? watchlists[0]!
  if (!activeList) return null

  const moveItem = (index: number, direction: "up" | "down") => {
    setWatchlists((prev) =>
      prev.map((wl) => {
        if (wl.id !== activeListId) return wl
        const items = [...wl.items]
        const targetIndex = direction === "up" ? index - 1 : index + 1
        if (targetIndex < 0 || targetIndex >= items.length) return wl
        const a = items[index]; const b = items[targetIndex]
        if (!a || !b) return wl
        items[index] = b; items[targetIndex] = a
        return { ...wl, items }
      }),
    )
  }

  const addSymbol = (symbol: string) => {
    setWatchlists((prev) =>
      prev.map((wl) => {
        if (wl.id !== activeListId) return wl
        if (wl.items.some((i) => i.symbol === symbol)) return wl
        const base = allSymbols.includes(symbol) ? { symbol, name: symbol, price: 100 + Math.random() * 500, change: (Math.random() - 0.5) * 20, changePercent: (Math.random() - 0.5) * 8, volume: Math.floor(Math.random() * 100000000) } : { symbol, name: symbol, price: 100 + Math.random() * 500, change: (Math.random() - 0.5) * 20, changePercent: (Math.random() - 0.5) * 8, volume: Math.floor(Math.random() * 100000000) }
        return { ...wl, items: [...wl.items, base] }
      }),
    )
    setShowAddModal(false)
    setSearchQuery("")
  }

  const removeSymbol = (symbol: string) => {
    setWatchlists((prev) =>
      prev.map((wl) => {
        if (wl.id !== activeListId) return wl
        return { ...wl, items: wl.items.filter((i) => i.symbol !== symbol) }
      }),
    )
  }

  const filteredSearch = allSymbols.filter(
    (s) =>
      s.toLowerCase().includes(searchQuery.toLowerCase()) &&
      !activeList?.items.some((i) => i.symbol === s),
  )

  const formatVolume = (v: number) => {
    if (v >= 1e9) return `${(v / 1e9).toFixed(1)}B`
    if (v >= 1e6) return `${(v / 1e6).toFixed(1)}M`
    if (v >= 1e3) return `${(v / 1e3).toFixed(1)}K`
    return v.toString()
  }

  return (
    <div className="flex h-full flex-col gap-4 p-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 overflow-x-auto">
          {watchlists.map((wl) => (
            <button
              key={wl.id}
              onClick={() => setActiveListId(wl.id)}
              className={cn(
                "flex items-center gap-2 whitespace-nowrap rounded-lg border px-3 py-1.5 text-sm font-medium transition-colors",
                activeListId === wl.id
                  ? "border-primary bg-primary/10 text-primary"
                  : "hover:bg-muted",
              )}
            >
              <Star className={cn("h-3.5 w-3.5", activeListId === wl.id && "fill-primary")} />
              {wl.name}
              <span className="rounded-full bg-muted px-1.5 py-0 text-[10px] tabular-nums">{wl.items.length}</span>
            </button>
          ))}
        </div>
        <button
          onClick={() => setShowAddModal(true)}
          className="flex shrink-0 items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground hover:bg-primary/90"
        >
          <Plus className="h-4 w-4" />
          Add Symbol
        </button>
      </div>

      <div className="flex-1 overflow-hidden rounded-lg border bg-card">
        <div className="border-b px-4 py-2">
          <h2 className="text-sm font-semibold">{activeList.name}</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b bg-muted/50 text-xs text-muted-foreground">
                <th className="w-20 px-3 py-2 text-left font-medium"></th>
                <th className="px-3 py-2 text-left font-medium">Symbol</th>
                <th className="px-3 py-2 text-left font-medium">Name</th>
                <th className="px-3 py-2 text-right font-medium">Price</th>
                <th className="px-3 py-2 text-right font-medium">Change</th>
                <th className="px-3 py-2 text-right font-medium">Change %</th>
                <th className="px-3 py-2 text-right font-medium">Volume</th>
                {activeList.items[0]?.marketCap && <th className="px-3 py-2 text-right font-medium">Market Cap</th>}
                <th className="w-24 px-3 py-2 text-right font-medium">Actions</th>
              </tr>
            </thead>
            <tbody>
              {activeList.items.map((item, index) => (
                <tr key={item.symbol} className="border-b last:border-0 hover:bg-muted/30">
                  <td className="px-3 py-2">
                    <div className="flex items-center gap-0.5">
                      <button
                        onClick={() => moveItem(index, "up")}
                        disabled={index === 0}
                        className="rounded p-0.5 text-muted-foreground hover:bg-muted disabled:opacity-20"
                      >
                        <ChevronUp className="h-3.5 w-3.5" />
                      </button>
                      <button
                        onClick={() => moveItem(index, "down")}
                        disabled={index === activeList.items.length - 1}
                        className="rounded p-0.5 text-muted-foreground hover:bg-muted disabled:opacity-20"
                      >
                        <ChevronDown className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </td>
                  <td className="px-3 py-2 font-medium">{item.symbol}</td>
                  <td className="px-3 py-2 text-muted-foreground">{item.name}</td>
                  <td className="px-3 py-2 text-right tabular-nums">
                    ${item.price.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                  </td>
                  <td
                    className={cn(
                      "px-3 py-2 text-right tabular-nums font-medium",
                      item.change > 0 ? "text-green-500" : item.change < 0 ? "text-red-500" : "",
                    )}
                  >
                    {item.change > 0 ? "+" : ""}
                    {item.change.toFixed(item.symbol.includes("/") ? 4 : 2)}
                  </td>
                  <td
                    className={cn(
                      "px-3 py-2 text-right tabular-nums font-medium",
                      item.changePercent > 0 ? "text-green-500" : item.changePercent < 0 ? "text-red-500" : "",
                    )}
                  >
                    <span className="flex items-center justify-end gap-1">
                      {item.changePercent > 0 ? (
                        <TrendingUp className="h-3 w-3" />
                      ) : item.changePercent < 0 ? (
                        <TrendingDown className="h-3 w-3" />
                      ) : (
                        <Minus className="h-3 w-3" />
                      )}
                      {item.changePercent > 0 ? "+" : ""}
                      {item.changePercent.toFixed(2)}%
                    </span>
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums text-muted-foreground">
                    {formatVolume(item.volume)}
                  </td>
                  {item.marketCap && (
                    <td className="px-3 py-2 text-right tabular-nums text-muted-foreground">{item.marketCap}</td>
                  )}
                  <td className="px-3 py-2 text-right">
                    <button
                      onClick={() => removeSymbol(item.symbol)}
                      className="rounded p-1 text-muted-foreground opacity-0 transition-opacity hover:bg-red-500/10 hover:text-red-500 group-hover:opacity-100"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {activeList.items.length === 0 && (
          <div className="flex flex-col items-center justify-center py-16">
            <LineChart className="h-12 w-12 text-muted-foreground/50" />
            <p className="mt-3 text-sm text-muted-foreground">This watchlist is empty</p>
            <button
              onClick={() => setShowAddModal(true)}
              className="mt-2 text-sm font-medium text-primary hover:underline"
            >
              Add symbols
            </button>
          </div>
        )}
      </div>

      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
          <div className="w-96 rounded-lg border bg-card p-4 shadow-lg">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="font-semibold">Add Symbol</h3>
              <button onClick={() => setShowAddModal(false)} className="rounded p-1 hover:bg-muted">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="relative mb-3">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <input
                type="text"
                placeholder="Search symbols..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full rounded-md border bg-background py-2 pl-9 pr-3 text-sm"
                autoFocus
              />
            </div>
            <div className="max-h-60 space-y-1 overflow-y-auto">
              {filteredSearch.length === 0 ? (
                <p className="py-8 text-center text-sm text-muted-foreground">
                  {searchQuery ? "No matching symbols" : "All symbols already added"}
                </p>
              ) : (
                filteredSearch.map((symbol) => (
                  <button
                    key={symbol}
                    onClick={() => addSymbol(symbol)}
                    className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-sm hover:bg-muted"
                  >
                    <Plus className="h-3.5 w-3.5 text-muted-foreground" />
                    <span className="font-medium">{symbol}</span>
                  </button>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
