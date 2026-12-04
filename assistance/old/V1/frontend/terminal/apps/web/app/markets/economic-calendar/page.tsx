"use client"

import { useState, useEffect } from "react"
import { cn } from "@/lib/utils"
import {
  Calendar,
  Clock,
  Globe,
  TrendingUp,
  TrendingDown,
  Minus,
  AlertCircle,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
} from "lucide-react"

type Impact = "high" | "medium" | "low"

interface EconomicEvent {
  id: string
  time: string
  currency: string
  event: string
  forecast: string
  previous: string
  actual: string
  impact: Impact
  timestamp: number
}

const currencies = ["USD", "EUR", "GBP", "JPY", "AUD", "CAD", "CHF", "NZD"]

const mockEvents: EconomicEvent[] = [
  { id: "1", time: "08:30", currency: "USD", event: "Non-Farm Employment Change", forecast: "220K", previous: "187K", actual: "", impact: "high", timestamp: Date.now() + 3600000 },
  { id: "2", time: "08:30", currency: "USD", event: "Unemployment Rate", forecast: "4.1%", previous: "4.2%", actual: "", impact: "high", timestamp: Date.now() + 3600000 },
  { id: "3", time: "10:00", currency: "EUR", event: "CPI YoY", forecast: "2.3%", previous: "2.4%", actual: "2.2%", impact: "high", timestamp: Date.now() - 7200000 },
  { id: "4", time: "07:50", currency: "JPY", event: "GDP QoQ", forecast: "0.3%", previous: "0.2%", actual: "", impact: "medium", timestamp: Date.now() + 10800000 },
  { id: "5", time: "09:30", currency: "GBP", event: "Services PMI", forecast: "52.1", previous: "51.8", actual: "52.4", impact: "medium", timestamp: Date.now() - 3600000 },
  { id: "6", time: "14:00", currency: "USD", event: "ISM Manufacturing PMI", forecast: "49.8", previous: "50.2", actual: "", impact: "high", timestamp: Date.now() + 18000000 },
  { id: "7", time: "15:30", currency: "USD", event: "Crude Oil Inventories", forecast: "-1.2M", previous: "-0.8M", actual: "", impact: "low", timestamp: Date.now() + 21600000 },
  { id: "8", time: "03:00", currency: "AUD", event: "RBA Interest Rate Decision", forecast: "4.35%", previous: "4.35%", actual: "4.35%", impact: "high", timestamp: Date.now() - 14400000 },
  { id: "9", time: "12:00", currency: "CAD", event: "Building Permits MoM", forecast: "1.5%", previous: "-1.8%", actual: "", impact: "medium", timestamp: Date.now() + 14400000 },
  { id: "10", time: "All Day", currency: "EUR", event: "Eurogroup Meeting", forecast: "", previous: "", actual: "", impact: "low", timestamp: Date.now() + 25200000 },
  { id: "11", time: "09:00", currency: "CHF", event: "SNB Sight Deposits", forecast: "720B", previous: "718B", actual: "721B", impact: "low", timestamp: Date.now() - 7200000 },
  { id: "12", time: "22:45", currency: "NZD", event: "Trade Balance", forecast: "-500M", previous: "-620M", actual: "", impact: "medium", timestamp: Date.now() + 36000000 },
  { id: "13", time: "08:30", currency: "USD", event: "Core PCE Price Index MoM", forecast: "0.2%", previous: "0.3%", actual: "", impact: "high", timestamp: Date.now() + 86400000 },
  { id: "14", time: "12:30", currency: "EUR", event: "ECB President Speech", forecast: "", previous: "", actual: "", impact: "medium", timestamp: Date.now() + 64800000 },
  { id: "15", time: "03:00", currency: "JPY", event: "Industrial Production MoM", forecast: "1.2%", previous: "-0.5%", actual: "", impact: "medium", timestamp: Date.now() + 172800000 },
]

const tabs = ["Today", "Tomorrow", "This Week"]

export default function EconomicCalendarPage() {
  const [activeTab, setActiveTab] = useState("Today")
  const [events] = useState(mockEvents)
  const [now, setNow] = useState(Date.now())

  useEffect(() => {
    const interval = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(interval)
  }, [])

  const filteredEvents = events.filter((e) => {
    const eventDate = new Date(e.timestamp)
    const today = new Date()
    const tomorrow = new Date(today)
    tomorrow.setDate(tomorrow.getDate() + 1)
    const weekEnd = new Date(today)
    weekEnd.setDate(weekEnd.getDate() + 7)

    if (activeTab === "Today") return eventDate.toDateString() === today.toDateString()
    if (activeTab === "Tomorrow") return eventDate.toDateString() === tomorrow.toDateString()
    return eventDate >= today && eventDate <= weekEnd
  })

  const impactColors: Record<Impact, string> = {
    high: "bg-red-500",
    medium: "bg-amber-500",
    low: "bg-green-500",
  }

  const impactBg: Record<Impact, string> = {
    high: "bg-red-500/10 border-red-500/20",
    medium: "bg-amber-500/10 border-amber-500/20",
    low: "bg-green-500/10 border-green-500/20",
  }

  const formatCountdown = (target: number) => {
    const diff = target - now
    if (diff <= 0) return "00:00:00"
    const h = Math.floor(diff / 3600000)
    const m = Math.floor((diff % 3600000) / 60000)
    const s = Math.floor((diff % 60000) / 1000)
    return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
  }

  return (
    <div className="flex h-full flex-col gap-4 p-4">
      <div className="flex items-center justify-between">
        <h1 className="flex items-center gap-2 text-lg font-bold">
          <Calendar className="h-5 w-5" />
          Economic Calendar
        </h1>
        <div className="flex gap-1 rounded-lg border bg-card p-0.5">
          {tabs.map((tab) => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab)}
              className={cn(
                "rounded-md px-4 py-1.5 text-sm font-medium transition-colors",
                activeTab === tab ? "bg-primary text-primary-foreground" : "hover:bg-muted",
              )}
            >
              {tab}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-3 gap-3">
        <div className="flex items-center gap-3 rounded-lg border bg-card p-3">
          <div className="rounded-full bg-red-500/10 p-2">
            <AlertCircle className="h-5 w-5 text-red-500" />
          </div>
          <div>
            <p className="text-xs text-muted-foreground">High Impact</p>
            <p className="text-lg font-bold">{filteredEvents.filter((e) => e.impact === "high").length}</p>
          </div>
        </div>
        <div className="flex items-center gap-3 rounded-lg border bg-card p-3">
          <div className="rounded-full bg-amber-500/10 p-2">
            <CalendarDays className="h-5 w-5 text-amber-500" />
          </div>
          <div>
            <p className="text-xs text-muted-foreground">Medium Impact</p>
            <p className="text-lg font-bold">{filteredEvents.filter((e) => e.impact === "medium").length}</p>
          </div>
        </div>
        <div className="flex items-center gap-3 rounded-lg border bg-card p-3">
          <div className="rounded-full bg-green-500/10 p-2">
            <Globe className="h-5 w-5 text-green-500" />
          </div>
          <div>
            <p className="text-xs text-muted-foreground">Low Impact</p>
            <p className="text-lg font-bold">{filteredEvents.filter((e) => e.impact === "low").length}</p>
          </div>
        </div>
      </div>

      <div className="flex-1 space-y-2 overflow-y-auto">
        {filteredEvents.length === 0 ? (
          <div className="flex h-full items-center justify-center">
            <p className="text-sm text-muted-foreground">No events for this period</p>
          </div>
        ) : (
          filteredEvents.map((event) => {
            const isUpcoming = event.timestamp > now
            const hasActual = event.actual !== ""
            return (
              <div
                key={event.id}
                className={cn("rounded-lg border p-4 transition-colors hover:bg-muted/30", impactBg[event.impact])}
              >
                <div className="flex items-start justify-between gap-4">
                  <div className="flex items-start gap-3">
                    <div className={cn("mt-1 h-3 w-3 shrink-0 rounded-full", impactColors[event.impact])} />
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="rounded bg-muted px-1.5 py-0.5 text-xs font-medium">{event.currency}</span>
                        <span className="text-sm text-muted-foreground">{event.time}</span>
                        {isUpcoming && !hasActual && (
                          <span className="flex items-center gap-1 rounded bg-primary/10 px-1.5 py-0.5 text-xs font-medium text-primary">
                            <Clock className="h-3 w-3" />
                            {formatCountdown(event.timestamp)}
                          </span>
                        )}
                      </div>
                      <p className="mt-1 font-medium">{event.event}</p>
                      <div className="mt-2 flex items-center gap-4 text-xs text-muted-foreground">
                        {event.forecast && (
                          <span>
                            Forecast: <span className="font-medium text-foreground">{event.forecast}</span>
                          </span>
                        )}
                        {event.previous && (
                          <span>
                            Previous: <span className="font-medium text-foreground">{event.previous}</span>
                          </span>
                        )}
                        {hasActual && (
                          <span>
                            Actual:{" "}
                            <span
                              className={cn(
                                "font-medium",
                                Number(event.actual) > Number(event.forecast)
                                  ? "text-green-500"
                                  : Number(event.actual) < Number(event.forecast)
                                    ? "text-red-500"
                                    : "text-foreground",
                              )}
                            >
                              {event.actual}
                            </span>
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-1">
                    {hasActual && (
                      <>
                        {Number(event.actual) > Number(event.forecast) ? (
                          <TrendingUp className="h-4 w-4 text-green-500" />
                        ) : Number(event.actual) < Number(event.forecast) ? (
                          <TrendingDown className="h-4 w-4 text-red-500" />
                        ) : (
                          <Minus className="h-4 w-4 text-muted-foreground" />
                        )}
                      </>
                    )}
                    {isUpcoming && (
                      <span className="rounded-full bg-blue-500/10 px-2 py-0.5 text-[10px] font-medium text-blue-500">
                        UPCOMING
                      </span>
                    )}
                  </div>
                </div>
              </div>
            )
          })
        )}
      </div>
    </div>
  )
}
