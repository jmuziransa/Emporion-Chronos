"use client"

import { useState } from "react"
import { cn } from "@/lib/utils"
import {
  Search,
  Save,
  Upload,
  Play,
  Filter,
  TrendingUp,
  TrendingDown,
  Minus,
  Plus,
  X,
  SlidersHorizontal,
  Clock,
} from "lucide-react"

interface ScanCriteria {
  priceMin: string
  priceMax: string
  volumeMin: string
  rsiMin: string
  rsiMax: string
  pattern: string
}

interface ScanResult {
  symbol: string
  name: string
  price: number
  change: number
  volume: number
  rsi: number
  pattern: string
  signal: "buy" | "sell" | "neutral"
}

interface ScanPreset {
  id: string
  name: string
  criteria: ScanCriteria
}

const patterns = [
  "Any",
  "Bull Flag",
  "Bear Flag",
  "Ascending Triangle",
  "Descending Triangle",
  "Double Top",
  "Double Bottom",
  "Head & Shoulders",
  "Inverse H&S",
  "Cup & Handle",
  "Wedge",
  "Channel Breakout",
]

const mockResults: ScanResult[] = [
  { symbol: "BTC/USD", name: "Bitcoin", price: 67450, change: 1.89, volume: 28500000000, rsi: 62, pattern: "Bull Flag", signal: "buy" },
  { symbol: "ETH/USD", name: "Ethereum", price: 3450, change: -2.41, volume: 15200000000, rsi: 38, pattern: "Double Bottom", signal: "buy" },
  { symbol: "SOL/USD", name: "Solana", price: 142.8, change: 3.85, volume: 4800000000, rsi: 71, pattern: "Ascending Triangle", signal: "neutral" },
  { symbol: "DOGE/USD", name: "Dogecoin", price: 0.124, change: 6.9, volume: 1800000000, rsi: 78, pattern: "Bull Flag", signal: "sell" },
  { symbol: "ADA/USD", name: "Cardano", price: 0.48, change: -4.0, volume: 850000000, rsi: 29, pattern: "Inverse H&S", signal: "buy" },
  { symbol: "AAPL", name: "Apple Inc.", price: 198.5, change: 0.61, volume: 52000000, rsi: 55, pattern: "Cup & Handle", signal: "neutral" },
  { symbol: "TSLA", name: "Tesla Inc.", price: 245.3, change: -3.42, volume: 89000000, rsi: 33, pattern: "Double Bottom", signal: "buy" },
  { symbol: "NVDA", name: "NVIDIA Corp.", price: 875.2, change: 2.15, volume: 45000000, rsi: 65, pattern: "Bull Flag", signal: "neutral" },
  { symbol: "EUR/USD", name: "Euro / US Dollar", price: 1.0825, change: 0.11, volume: 125000000000, rsi: 48, pattern: "Descending Triangle", signal: "sell" },
  { symbol: "GBP/USD", name: "Pound / US Dollar", price: 1.2689, change: -0.28, volume: 89000000000, rsi: 44, pattern: "Wedge", signal: "neutral" },
  { symbol: "XAU/USD", name: "Gold", price: 2345.6, change: 0.85, volume: 25000000000, rsi: 58, pattern: "Channel Breakout", signal: "buy" },
  { symbol: "USOIL", name: "Crude Oil", price: 78.4, change: -1.2, volume: 350000000, rsi: 41, pattern: "Bear Flag", signal: "sell" },
]

const initialPresets: ScanPreset[] = [
  { id: "1", name: "Oversold Bounce", criteria: { priceMin: "10", priceMax: "1000", volumeMin: "1000000", rsiMin: "20", rsiMax: "35", pattern: "Any" } },
  { id: "2", name: "Bull Flag Breakout", criteria: { priceMin: "1", priceMax: "50000", volumeMin: "500000", rsiMin: "50", rsiMax: "75", pattern: "Bull Flag" } },
  { id: "3", name: "High Volume Movers", criteria: { priceMin: "1", priceMax: "100000", volumeMin: "10000000", rsiMin: "30", rsiMax: "70", pattern: "Any" } },
]

export default function ScannersPage() {
  const [criteria, setCriteria] = useState<ScanCriteria>({
    priceMin: "",
    priceMax: "",
    volumeMin: "",
    rsiMin: "",
    rsiMax: "",
    pattern: "Any",
  })
  const [results, setResults] = useState<ScanResult[]>([])
  const [isScanning, setIsScanning] = useState(false)
  const [presets, setPresets] = useState(initialPresets)
  const [presetName, setPresetName] = useState("")
  const [showSaveInput, setShowSaveInput] = useState(false)
  const [showLoadPresets, setShowLoadPresets] = useState(false)

  const updateCriteria = (key: keyof ScanCriteria, value: string) => {
    setCriteria((prev) => ({ ...prev, [key]: value }))
  }

  const handleRunScan = () => {
    setIsScanning(true)
    setTimeout(() => {
      let filtered = [...mockResults]
      if (criteria.priceMin) filtered = filtered.filter((r) => r.price >= Number(criteria.priceMin))
      if (criteria.priceMax) filtered = filtered.filter((r) => r.price <= Number(criteria.priceMax))
      if (criteria.volumeMin) filtered = filtered.filter((r) => r.volume >= Number(criteria.volumeMin))
      if (criteria.rsiMin) filtered = filtered.filter((r) => r.rsi >= Number(criteria.rsiMin))
      if (criteria.rsiMax) filtered = filtered.filter((r) => r.rsi <= Number(criteria.rsiMax))
      if (criteria.pattern !== "Any") filtered = filtered.filter((r) => r.pattern === criteria.pattern)
      setResults(filtered)
      setIsScanning(false)
    }, 1500)
  }

  const handleSavePreset = () => {
    if (!presetName.trim()) return
    const newPreset: ScanPreset = { id: Date.now().toString(), name: presetName, criteria: { ...criteria } }
    setPresets((prev) => [...prev, newPreset])
    setPresetName("")
    setShowSaveInput(false)
  }

  const handleLoadPreset = (preset: ScanPreset) => {
    setCriteria({ ...preset.criteria })
    setShowLoadPresets(false)
  }

  const formatVolume = (v: number) => {
    if (v >= 1e9) return `${(v / 1e9).toFixed(1)}B`
    if (v >= 1e6) return `${(v / 1e6).toFixed(1)}M`
    if (v >= 1e3) return `${(v / 1e3).toFixed(1)}K`
    return v.toString()
  }

  return (
    <div className="flex h-full gap-4 p-4">
      <div className="w-72 shrink-0 space-y-4">
        <div className="rounded-lg border bg-card p-4">
          <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold">
            <SlidersHorizontal className="h-4 w-4" />
            Scan Criteria
          </h2>
          <div className="space-y-3">
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">Price Range</label>
              <div className="flex items-center gap-2">
                <input
                  type="number"
                  placeholder="Min"
                  value={criteria.priceMin}
                  onChange={(e) => updateCriteria("priceMin", e.target.value)}
                  className="w-full rounded-md border bg-background px-2.5 py-1.5 text-sm"
                />
                <span className="text-muted-foreground">to</span>
                <input
                  type="number"
                  placeholder="Max"
                  value={criteria.priceMax}
                  onChange={(e) => updateCriteria("priceMax", e.target.value)}
                  className="w-full rounded-md border bg-background px-2.5 py-1.5 text-sm"
                />
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">Min Volume</label>
              <input
                type="number"
                placeholder="e.g. 1000000"
                value={criteria.volumeMin}
                onChange={(e) => updateCriteria("volumeMin", e.target.value)}
                className="w-full rounded-md border bg-background px-2.5 py-1.5 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">RSI Range</label>
              <div className="flex items-center gap-2">
                <input
                  type="number"
                  placeholder="Min"
                  min="0"
                  max="100"
                  value={criteria.rsiMin}
                  onChange={(e) => updateCriteria("rsiMin", e.target.value)}
                  className="w-full rounded-md border bg-background px-2.5 py-1.5 text-sm"
                />
                <span className="text-muted-foreground">to</span>
                <input
                  type="number"
                  placeholder="Max"
                  min="0"
                  max="100"
                  value={criteria.rsiMax}
                  onChange={(e) => updateCriteria("rsiMax", e.target.value)}
                  className="w-full rounded-md border bg-background px-2.5 py-1.5 text-sm"
                />
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">Pattern Type</label>
              <select
                value={criteria.pattern}
                onChange={(e) => updateCriteria("pattern", e.target.value)}
                className="w-full rounded-md border bg-background px-2.5 py-1.5 text-sm"
              >
                {patterns.map((p) => (
                  <option key={p}>{p}</option>
                ))}
              </select>
            </div>
          </div>
        </div>

        <button
          onClick={handleRunScan}
          disabled={isScanning}
          className={cn(
            "flex w-full items-center justify-center gap-2 rounded-lg px-4 py-2.5 text-sm font-semibold transition-all",
            isScanning
              ? "cursor-not-allowed bg-muted text-muted-foreground"
              : "bg-primary text-primary-foreground hover:bg-primary/90",
          )}
        >
          {isScanning ? (
            <>
              <Clock className="h-4 w-4 animate-spin" />
              Scanning...
            </>
          ) : (
            <>
              <Play className="h-4 w-4" />
              Run Scan
            </>
          )}
        </button>

        <div className="flex gap-2">
          {showSaveInput ? (
            <div className="flex flex-1 gap-1">
              <input
                type="text"
                placeholder="Preset name..."
                value={presetName}
                onChange={(e) => setPresetName(e.target.value)}
                className="flex-1 rounded-md border bg-background px-2.5 py-1.5 text-sm"
                autoFocus
                onKeyDown={(e) => e.key === "Enter" && handleSavePreset()}
              />
              <button onClick={handleSavePreset} className="rounded-md bg-primary px-2.5 py-1.5 text-xs font-medium text-primary-foreground">
                Save
              </button>
              <button onClick={() => setShowSaveInput(false)} className="rounded-md border px-2.5 py-1.5 text-xs">
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          ) : (
            <>
              <button
                onClick={() => setShowSaveInput(true)}
                className="flex flex-1 items-center justify-center gap-1.5 rounded-lg border px-3 py-2 text-sm font-medium hover:bg-muted"
              >
                <Save className="h-4 w-4" />
                Save
              </button>
              <button
                onClick={() => setShowLoadPresets(true)}
                className="flex flex-1 items-center justify-center gap-1.5 rounded-lg border px-3 py-2 text-sm font-medium hover:bg-muted"
              >
                <Upload className="h-4 w-4" />
                Load
              </button>
            </>
          )}
        </div>
      </div>

      <div className="flex-1 space-y-4">
        {isScanning ? (
          <div className="flex h-full items-center justify-center rounded-lg border-2 border-dashed">
            <div className="text-center">
              <Search className="mx-auto h-10 w-10 animate-pulse text-primary" />
              <p className="mt-3 text-sm font-medium">Scanning markets...</p>
              <p className="text-xs text-muted-foreground">Checking patterns across all timeframes</p>
            </div>
          </div>
        ) : results.length > 0 ? (
          <div className="rounded-lg border bg-card">
            <div className="flex items-center justify-between border-b px-4 py-2">
              <h3 className="flex items-center gap-2 text-sm font-semibold">
                <Filter className="h-4 w-4" />
                Scan Results
                <span className="rounded-full bg-muted px-2 py-0.5 text-xs tabular-nums">{results.length} matches</span>
              </h3>
              <div className="flex items-center gap-2 text-xs text-muted-foreground">
                <span className="flex items-center gap-1">
                  <span className="h-2 w-2 rounded-full bg-green-500" /> Buy
                </span>
                <span className="flex items-center gap-1">
                  <span className="h-2 w-2 rounded-full bg-amber-500" /> Neutral
                </span>
                <span className="flex items-center gap-1">
                  <span className="h-2 w-2 rounded-full bg-red-500" /> Sell
                </span>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b bg-muted/50 text-xs text-muted-foreground">
                    <th className="px-4 py-2.5 text-left font-medium">Symbol</th>
                    <th className="px-4 py-2.5 text-left font-medium">Name</th>
                    <th className="px-4 py-2.5 text-right font-medium">Price</th>
                    <th className="px-4 py-2.5 text-right font-medium">Change</th>
                    <th className="px-4 py-2.5 text-right font-medium">Volume</th>
                    <th className="px-4 py-2.5 text-right font-medium">RSI</th>
                    <th className="px-4 py-2.5 text-left font-medium">Pattern</th>
                    <th className="px-4 py-2.5 text-left font-medium">Signal</th>
                  </tr>
                </thead>
                <tbody>
                  {results.map((r) => (
                    <tr key={r.symbol} className="border-b last:border-0 hover:bg-muted/30">
                      <td className="px-4 py-2.5 font-medium">{r.symbol}</td>
                      <td className="px-4 py-2.5 text-muted-foreground">{r.name}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums">
                        ${r.price.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                      </td>
                      <td
                        className={cn(
                          "px-4 py-2.5 text-right tabular-nums font-medium",
                          r.change > 0 ? "text-green-500" : r.change < 0 ? "text-red-500" : "",
                        )}
                      >
                        {r.change > 0 ? "+" : ""}
                        {r.change.toFixed(2)}%
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-muted-foreground">
                        {formatVolume(r.volume)}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums">
                        <span
                          className={cn(
                            "rounded px-1.5 py-0.5 text-xs font-medium",
                            r.rsi >= 70
                              ? "bg-red-500/10 text-red-500"
                              : r.rsi <= 30
                                ? "bg-green-500/10 text-green-500"
                                : "bg-muted text-muted-foreground",
                          )}
                        >
                          {r.rsi}
                        </span>
                      </td>
                      <td className="px-4 py-2.5">{r.pattern}</td>
                      <td className="px-4 py-2.5">
                        <span
                          className={cn(
                            "flex items-center gap-1 rounded px-2 py-0.5 text-xs font-medium w-fit",
                            r.signal === "buy"
                              ? "bg-green-500/10 text-green-500"
                              : r.signal === "sell"
                                ? "bg-red-500/10 text-red-500"
                                : "bg-amber-500/10 text-amber-500",
                          )}
                        >
                          {r.signal === "buy" ? (
                            <TrendingUp className="h-3 w-3" />
                          ) : r.signal === "sell" ? (
                            <TrendingDown className="h-3 w-3" />
                          ) : (
                            <Minus className="h-3 w-3" />
                          )}
                          {r.signal.charAt(0).toUpperCase() + r.signal.slice(1)}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : (
          <div className="flex h-full items-center justify-center rounded-lg border-2 border-dashed">
            <div className="text-center">
              <Search className="mx-auto h-12 w-12 text-muted-foreground/50" />
              <p className="mt-2 text-sm text-muted-foreground">Set criteria and run a scan to find trading opportunities</p>
            </div>
          </div>
        )}
      </div>

      {showLoadPresets && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
          <div className="w-80 rounded-lg border bg-card p-4 shadow-lg">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="font-semibold">Load Preset</h3>
              <button onClick={() => setShowLoadPresets(false)} className="rounded p-1 hover:bg-muted">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="space-y-1">
              {presets.length === 0 ? (
                <p className="py-4 text-center text-sm text-muted-foreground">No saved presets</p>
              ) : (
                presets.map((p) => (
                  <button
                    key={p.id}
                    onClick={() => handleLoadPreset(p)}
                    className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-sm hover:bg-muted"
                  >
                    <Filter className="h-3.5 w-3.5 text-muted-foreground" />
                    <span className="font-medium">{p.name}</span>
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
