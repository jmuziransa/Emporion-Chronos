"use client"

import { useState } from "react"
import { cn } from "@/lib/utils"
import {
  User,
  Shield,
  Bell,
  Key,
  Palette,
  Eye,
  EyeOff,
  Copy,
  Check,
  Moon,
  Sun,
  Trash2,
  Plus,
  Smartphone,
  Mail,
  MessageSquare,
  Globe,
  Clock,
  Monitor,
} from "lucide-react"

type SettingsTab = "profile" | "security" | "notifications" | "api-keys" | "appearance"

const tabs: { id: SettingsTab; label: string; icon: React.ElementType }[] = [
  { id: "profile", label: "Profile", icon: User },
  { id: "security", label: "Security", icon: Shield },
  { id: "notifications", label: "Notifications", icon: Bell },
  { id: "api-keys", label: "API Keys", icon: Key },
  { id: "appearance", label: "Appearance", icon: Palette },
]

const timezones = [
  "UTC-12:00", "UTC-11:00", "UTC-10:00", "UTC-09:00", "UTC-08:00", "UTC-07:00",
  "UTC-06:00", "UTC-05:00", "UTC-04:00", "UTC-03:00", "UTC-02:00", "UTC-01:00",
  "UTC+00:00", "UTC+01:00", "UTC+02:00", "UTC+03:00", "UTC+04:00", "UTC+05:00",
  "UTC+06:00", "UTC+07:00", "UTC+08:00", "UTC+09:00", "UTC+10:00", "UTC+11:00", "UTC+12:00",
]

const mockSessions = [
  { id: "1", device: "Chrome on Windows", ip: "192.168.1.100", lastActive: "2 min ago", current: true },
  { id: "2", device: "Safari on macOS", ip: "10.0.0.45", lastActive: "2 hours ago", current: false },
  { id: "3", device: "TradingView Desktop", ip: "172.16.0.88", lastActive: "1 day ago", current: false },
]

const mockApiKeys = [
  { id: "1", name: "Trading Bot v3", key: "tb_sk_••••••••••••a3f8", created: "2024-11-15", lastUsed: "2 min ago", enabled: true },
  { id: "2", name: "Analytics Pipeline", key: "tb_sk_••••••••••••b4c2", created: "2024-10-20", lastUsed: "3 days ago", enabled: true },
  { id: "3", name: "Development", key: "tb_sk_••••••••••••c7e9", created: "2024-09-01", lastUsed: "Never", enabled: false },
]

export default function SettingsPage() {
  const [activeTab, setActiveTab] = useState<SettingsTab>("profile")
  const [profile, setProfile] = useState({ username: "trader_john", email: "john@example.com", timezone: "UTC+00:00" })
  const [twoFAenabled, setTwoFAenabled] = useState(false)
  const [notifications, setNotifications] = useState({ email: true, push: true, sms: false, tradeAlerts: true, systemAlerts: true, marketing: false })
  const [apiKeys, setApiKeys] = useState(mockApiKeys)
  const [appearance, setAppearance] = useState({ theme: "dark" as "dark" | "light", fontSize: "medium" as "small" | "medium" | "large" })
  const [copiedId, setCopiedId] = useState<string | null>(null)
  const [newKeyName, setNewKeyName] = useState("")
  const [showCreateKey, setShowCreateKey] = useState(false)

  const handleCopy = (id: string) => {
    setCopiedId(id)
    setTimeout(() => setCopiedId(null), 2000)
  }

  const handleRevokeKey = (id: string) => {
    setApiKeys((prev) => prev.filter((k) => k.id !== id))
  }

  const handleCreateKey = () => {
    if (!newKeyName.trim()) return
    const newKey = {
      id: Date.now().toString(),
      name: newKeyName,
      key: `tb_sk_••••••••••••${Math.random().toString(36).slice(2, 6)}`,
      created: new Date().toISOString().slice(0, 10),
      lastUsed: "Never",
      enabled: true,
    }
    setApiKeys((prev) => [newKey, ...prev])
    setNewKeyName("")
    setShowCreateKey(false)
  }

  const fontSizes = { small: "text-sm", medium: "text-base", large: "text-lg" }

  return (
    <div className="flex h-full gap-4 p-4">
      <div className="w-56 shrink-0 space-y-1">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={cn(
              "flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
              activeTab === tab.id ? "bg-primary text-primary-foreground" : "hover:bg-muted",
            )}
          >
            <tab.icon className="h-4 w-4" />
            {tab.label}
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-y-auto">
        {activeTab === "profile" && (
          <div className="space-y-4">
            <h2 className="text-lg font-bold">Profile Settings</h2>
            <div className="space-y-3 rounded-lg border bg-card p-4">
              <div>
                <label className="mb-1 block text-xs text-muted-foreground">Username</label>
                <input
                  type="text"
                  value={profile.username}
                  onChange={(e) => setProfile((p) => ({ ...p, username: e.target.value }))}
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted-foreground">Email</label>
                <input
                  type="email"
                  value={profile.email}
                  onChange={(e) => setProfile((p) => ({ ...p, email: e.target.value }))}
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 flex items-center gap-1.5 text-xs text-muted-foreground">
                  <Globe className="h-3 w-3" />
                  Timezone
                </label>
                <select
                  value={profile.timezone}
                  onChange={(e) => setProfile((p) => ({ ...p, timezone: e.target.value }))}
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                >
                  {timezones.map((tz) => (
                    <option key={tz}>{tz}</option>
                  ))}
                </select>
              </div>
              <div className="pt-2">
                <button className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90">
                  Save Changes
                </button>
              </div>
            </div>
          </div>
        )}

        {activeTab === "security" && (
          <div className="space-y-4">
            <h2 className="text-lg font-bold">Security Settings</h2>
            <div className="rounded-lg border bg-card p-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="font-medium">Two-Factor Authentication</p>
                  <p className="text-xs text-muted-foreground">Add an extra layer of security to your account</p>
                </div>
                <button
                  onClick={() => setTwoFAenabled(!twoFAenabled)}
                  className={cn(
                    "relative h-6 w-11 rounded-full transition-colors",
                    twoFAenabled ? "bg-primary" : "bg-muted-foreground/30",
                  )}
                >
                  <span
                    className={cn(
                      "absolute left-0.5 top-0.5 h-5 w-5 rounded-full bg-white transition-transform",
                      twoFAenabled && "translate-x-5",
                    )}
                  />
                </button>
              </div>
            </div>
            <div className="rounded-lg border bg-card">
              <div className="border-b px-4 py-2">
                <h3 className="font-medium">Active Sessions</h3>
              </div>
              {mockSessions.map((session) => (
                <div key={session.id} className="flex items-center justify-between border-b last:border-0 px-4 py-3">
                  <div className="flex items-center gap-3">
                    <Monitor className="h-4 w-4 text-muted-foreground" />
                    <div>
                      <p className="text-sm font-medium">
                        {session.device}
                        {session.current && (
                          <span className="ml-2 rounded bg-primary/10 px-1.5 py-0.5 text-[10px] text-primary">Current</span>
                        )}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        IP: {session.ip} · {session.lastActive}
                      </p>
                    </div>
                  </div>
                  {!session.current && (
                    <button className="text-xs text-red-500 hover:underline">Revoke</button>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {activeTab === "notifications" && (
          <div className="space-y-4">
            <h2 className="text-lg font-bold">Notification Preferences</h2>
            <div className="space-y-1 rounded-lg border bg-card p-4">
              {[
                { key: "email", label: "Email Notifications", desc: "Receive updates via email", icon: Mail },
                { key: "push", label: "Push Notifications", desc: "Browser push notifications", icon: Bell },
                { key: "sms", label: "SMS Notifications", desc: "Text message alerts", icon: MessageSquare },
              ].map(({ key, label, desc, icon: Icon }) => (
                <div key={key} className="flex items-center justify-between rounded-md px-3 py-2.5 hover:bg-muted/50">
                  <div className="flex items-center gap-3">
                    <Icon className="h-4 w-4 text-muted-foreground" />
                    <div>
                      <p className="text-sm font-medium">{label}</p>
                      <p className="text-xs text-muted-foreground">{desc}</p>
                    </div>
                  </div>
                  <button
                    onClick={() => setNotifications((n) => ({ ...n, [key]: !n[key as keyof typeof n] }))}
                    className={cn(
                      "relative h-6 w-11 rounded-full transition-colors",
                      notifications[key as keyof typeof notifications] ? "bg-primary" : "bg-muted-foreground/30",
                    )}
                  >
                    <span
                      className={cn(
                        "absolute left-0.5 top-0.5 h-5 w-5 rounded-full bg-white transition-transform",
                        notifications[key as keyof typeof notifications] && "translate-x-5",
                      )}
                    />
                  </button>
                </div>
              ))}
            </div>
            <div className="rounded-lg border bg-card p-4">
              <h3 className="mb-3 text-sm font-medium">Alert Types</h3>
              <div className="space-y-2">
                {[
                  { key: "tradeAlerts", label: "Trade Alerts" },
                  { key: "systemAlerts", label: "System Alerts" },
                  { key: "marketing", label: "Marketing & Updates" },
                ].map(({ key, label }) => (
                  <label key={key} className="flex items-center gap-3 text-sm">
                    <input
                      type="checkbox"
                      checked={notifications[key as keyof typeof notifications] as boolean}
                      onChange={() => setNotifications((n) => ({ ...n, [key]: !n[key as keyof typeof n] }))}
                      className="h-4 w-4 rounded border-muted-foreground"
                    />
                    {label}
                  </label>
                ))}
              </div>
            </div>
          </div>
        )}

        {activeTab === "api-keys" && (
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold">API Keys</h2>
              <button
                onClick={() => setShowCreateKey(true)}
                className="flex items-center gap-1.5 rounded-lg bg-primary px-3 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90"
              >
                <Plus className="h-4 w-4" />
                Create Key
              </button>
            </div>
            {showCreateKey && (
              <div className="flex items-center gap-2 rounded-lg border bg-card p-3">
                <input
                  type="text"
                  placeholder="Key name..."
                  value={newKeyName}
                  onChange={(e) => setNewKeyName(e.target.value)}
                  className="flex-1 rounded-md border bg-background px-3 py-1.5 text-sm"
                  autoFocus
                  onKeyDown={(e) => e.key === "Enter" && handleCreateKey()}
                />
                <button onClick={handleCreateKey} className="rounded-md bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground">
                  Create
                </button>
                <button onClick={() => { setShowCreateKey(false); setNewKeyName("") }} className="rounded-md border px-3 py-1.5 text-sm">
                  Cancel
                </button>
              </div>
            )}
            <div className="space-y-2">
              {apiKeys.map((apiKey) => (
                <div key={apiKey.id} className="rounded-lg border bg-card p-4">
                  <div className="flex items-start justify-between">
                    <div>
                      <div className="flex items-center gap-2">
                        <p className="font-medium">{apiKey.name}</p>
                        <span
                          className={cn(
                            "rounded px-1.5 py-0.5 text-[10px] font-medium",
                            apiKey.enabled ? "bg-green-500/10 text-green-500" : "bg-muted text-muted-foreground",
                          )}
                        >
                          {apiKey.enabled ? "Active" : "Disabled"}
                        </span>
                      </div>
                      <div className="mt-1 flex items-center gap-2">
                        <code className="rounded bg-muted px-2 py-0.5 font-mono text-xs">{apiKey.key}</code>
                        <button
                          onClick={() => handleCopy(apiKey.id)}
                          className="rounded p-1 hover:bg-muted"
                        >
                          {copiedId === apiKey.id ? (
                            <Check className="h-3.5 w-3.5 text-green-500" />
                          ) : (
                            <Copy className="h-3.5 w-3.5 text-muted-foreground" />
                          )}
                        </button>
                      </div>
                      <p className="mt-1 text-xs text-muted-foreground">
                        Created: {apiKey.created} · Last used: {apiKey.lastUsed}
                      </p>
                    </div>
                    <button
                      onClick={() => handleRevokeKey(apiKey.id)}
                      className="rounded p-1.5 text-muted-foreground hover:bg-red-500/10 hover:text-red-500"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {activeTab === "appearance" && (
          <div className="space-y-4">
            <h2 className="text-lg font-bold">Appearance</h2>
            <div className="rounded-lg border bg-card p-4">
              <p className="mb-3 text-sm font-medium">Theme</p>
              <div className="flex gap-2">
                {[
                  { value: "dark" as const, label: "Dark", icon: Moon },
                  { value: "light" as const, label: "Light", icon: Sun },
                ].map(({ value, label, icon: Icon }) => (
                  <button
                    key={value}
                    onClick={() => setAppearance((a) => ({ ...a, theme: value }))}
                    className={cn(
                      "flex flex-1 items-center justify-center gap-2 rounded-lg border px-4 py-3 text-sm font-medium transition-colors",
                      appearance.theme === value
                        ? "border-primary bg-primary/10 text-primary"
                        : "hover:bg-muted",
                    )}
                  >
                    <Icon className="h-4 w-4" />
                    {label}
                  </button>
                ))}
              </div>
            </div>
            <div className="rounded-lg border bg-card p-4">
              <p className="mb-3 text-sm font-medium">Font Size</p>
              <div className="flex gap-2">
                {[
                  { value: "small" as const, label: "Small" },
                  { value: "medium" as const, label: "Medium" },
                  { value: "large" as const, label: "Large" },
                ].map(({ value, label }) => (
                  <button
                    key={value}
                    onClick={() => setAppearance((a) => ({ ...a, fontSize: value }))}
                    className={cn(
                      "flex flex-1 items-center justify-center gap-2 rounded-lg border px-4 py-3 text-sm font-medium transition-colors",
                      appearance.fontSize === value
                        ? "border-primary bg-primary/10 text-primary"
                        : "hover:bg-muted",
                    )}
                  >
                    <span className={cn(fontSizes[value])}>Aa</span>
                    {label}
                  </button>
                ))}
              </div>
            </div>
            <div className="rounded-lg border bg-card p-4">
              <div className="flex items-center gap-3">
                <Monitor className="h-4 w-4 text-muted-foreground" />
                <div>
                  <p className="text-sm font-medium">Compact Mode</p>
                  <p className="text-xs text-muted-foreground">Reduce padding and spacing throughout the UI</p>
                </div>
                <button className="ml-auto relative h-6 w-11 rounded-full bg-muted-foreground/30 transition-colors">
                  <span className="absolute left-0.5 top-0.5 h-5 w-5 rounded-full bg-white" />
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
