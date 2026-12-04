"use client";

import React, { useState } from "react";
import { cn } from "@/lib/utils";
import {
  Wallet,
  Plus,
  Download,
  Copy,
  ExternalLink,
  X,
  Check,
  ChevronDown,
  Eye,
  EyeOff,
  RefreshCw,
  Shield,
  TrendingUp,
  TrendingDown,
  Loader2,
  Search,
  MoreVertical,
  Send,
  ArrowRightLeft,
  Trash2,
  Key,
} from "lucide-react";

// ── Chain definitions ──────────────────────────────────────────────────────────
const CHAINS = [
  { id: "ethereum", name: "Ethereum", symbol: "ETH", color: "#627EEA", short: "ETH" },
  { id: "solana", name: "Solana", symbol: "SOL", color: "#9945FF", short: "SOL" },
  { id: "bitcoin", name: "Bitcoin", symbol: "BTC", color: "#F7931A", short: "BTC" },
  { id: "polygon", name: "Polygon", symbol: "MATIC", color: "#8247E5", short: "POLY" },
  { id: "arbitrum", name: "Arbitrum", symbol: "ARB", color: "#28A0F0", short: "ARB" },
  { id: "bsc", name: "BSC", symbol: "BNB", color: "#F0B90B", short: "BSC" },
  { id: "avalanche", name: "Avalanche", symbol: "AVAX", color: "#E84142", short: "AVAX" },
  { id: "base", name: "Base", symbol: "ETH", color: "#0052FF", short: "BASE" },
] as const;

type ChainId = (typeof CHAINS)[number]["id"];

// ── Token type ─────────────────────────────────────────────────────────────────
interface Token {
  symbol: string;
  name: string;
  balance: string;
  usdValue: number;
  change24h: number;
  icon: string;
}

interface WalletData {
  id: string;
  name: string;
  address: string;
  chain: ChainId;
  isScanning: boolean;
  tokens: Token[];
}

// ── Mock wallets ───────────────────────────────────────────────────────────────
const INITIAL_WALLETS: WalletData[] = [
  {
    id: "w1",
    name: "Main Trading",
    address: "0x742d35Cc6634C0532925a3b844Bc9e7595f2bD18",
    chain: "ethereum",
    isScanning: false,
    tokens: [
      { symbol: "ETH", name: "Ethereum", balance: "12.4521", usdValue: 48163.63, change24h: 3.24, icon: "Ξ" },
      { symbol: "USDT", name: "Tether", balance: "25,430.00", usdValue: 25430.0, change24h: 0.01, icon: "₮" },
      { symbol: "LINK", name: "Chainlink", balance: "1,250.00", usdValue: 22187.5, change24h: -1.85, icon: "⬡" },
      { symbol: "UNI", name: "Uniswap", balance: "890.50", usdValue: 10686.0, change24h: 5.42, icon: "🦄" },
      { symbol: "AAVE", name: "Aave", balance: "45.25", usdValue: 13552.88, change24h: 2.17, icon: "👻" },
    ],
  },
  {
    id: "w2",
    name: "DeFi Yield",
    address: "7nYB3wKdPzHEEaJ4SLk2pDdTzqRNnJx8T8fXCbvPump",
    chain: "solana",
    isScanning: true,
    tokens: [
      { symbol: "SOL", name: "Solana", balance: "324.18", usdValue: 56731.5, change24h: 7.82, icon: "◎" },
      { symbol: "RAY", name: "Raydium", balance: "4,500.00", usdValue: 12150.0, change24h: -3.41, icon: "☀" },
      { symbol: "JTO", name: "Jito", balance: "2,100.00", usdValue: 8610.0, change24h: 12.35, icon: "⚡" },
      { symbol: "BONK", name: "Bonk", balance: "45,000,000", usdValue: 1215.0, change24h: -8.72, icon: "🐕" },
    ],
  },
  {
    id: "w3",
    name: "BTC Vault",
    address: "bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh",
    chain: "bitcoin",
    isScanning: false,
    tokens: [
      { symbol: "BTC", name: "Bitcoin", balance: "1.84520", usdValue: 196243.28, change24h: 1.56, icon: "₿" },
    ],
  },
  {
    id: "w4",
    name: "L2 Farming",
    address: "0x1f9840a85d5aF5bf1D1762F925BDADdC4201F984",
    chain: "arbitrum",
    isScanning: true,
    tokens: [
      { symbol: "ETH", name: "Ethereum", balance: "5.7800", usdValue: 22398.52, change24h: 3.24, icon: "Ξ" },
      { symbol: "ARB", name: "Arbitrum", balance: "12,450.00", usdValue: 15437.0, change24h: -2.19, icon: "🔵" },
      { symbol: "GMX", name: "GMX", balance: "185.40", usdValue: 8193.18, change24h: 4.55, icon: "🟢" },
      { symbol: "MAGIC", name: "Magic", balance: "8,200.00", usdValue: 5248.0, change24h: -5.63, icon: "✨" },
      { symbol: "RDNT", name: "Radiant", balance: "45,000.00", usdValue: 3150.0, change24h: 1.23, icon: "💫" },
    ],
  },
];

// ── Helper ─────────────────────────────────────────────────────────────────────
function getChain(id: ChainId) {
  return CHAINS.find((c) => c.id === id)!;
}

function truncateAddress(addr: string) {
  return `${addr.slice(0, 6)}...${addr.slice(-4)}`;
}

function walletTotal(w: WalletData) {
  return w.tokens.reduce((sum, t) => sum + t.usdValue, 0);
}

function formatUSD(n: number) {
  return n.toLocaleString("en-US", { style: "currency", currency: "USD", minimumFractionDigits: 2 });
}

// ── Chain badge component ──────────────────────────────────────────────────────
function ChainBadge({ chainId, size = "sm" }: { chainId: ChainId; size?: "sm" | "md" }) {
  const chain = getChain(chainId);
  const sizeClasses = size === "sm" ? "h-5 px-1.5 text-[10px]" : "h-6 px-2 text-xs";
  return (
    <span
      className={cn("inline-flex items-center gap-1 rounded-full font-semibold", sizeClasses)}
      style={{ backgroundColor: chain.color + "22", color: chain.color, border: `1px solid ${chain.color}44` }}
    >
      <span className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: chain.color }} />
      {chain.short}
    </span>
  );
}

// ── Scanning indicator ─────────────────────────────────────────────────────────
function ScanningIndicator() {
  return (
    <div className="flex items-center gap-2 text-xs text-amber-400/90">
      <Loader2 className="h-3 w-3 animate-spin" />
      <span className="animate-pulse">Scanning for assets...</span>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// MAIN COMPONENT
// ═══════════════════════════════════════════════════════════════════════════════
export default function WalletsPage() {
  const [wallets, setWallets] = useState<WalletData[]>(INITIAL_WALLETS);
  const [createOpen, setCreateOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [menuOpen, setMenuOpen] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [showSeedPhrase, setShowSeedPhrase] = useState(false);

  // Create wallet form
  const [newWalletName, setNewWalletName] = useState("");
  const [selectedChains, setSelectedChains] = useState<ChainId[]>([]);

  // Import wallet form
  const [importSecret, setImportSecret] = useState("");
  const [importChain, setImportChain] = useState<ChainId>("ethereum");
  const [importName, setImportName] = useState("");

  const portfolioTotal = wallets.reduce((sum, w) => sum + walletTotal(w), 0);
  const totalChange = 14823.47;
  const totalChangePercent = ((totalChange / (portfolioTotal - totalChange)) * 100).toFixed(2);

  // Copy address handler
  function copyAddress(walletId: string, address: string) {
    navigator.clipboard.writeText(address).catch(() => {});
    setCopiedId(walletId);
    setTimeout(() => setCopiedId(null), 2000);
  }

  // Toggle chain in multi-select
  function toggleChain(chainId: ChainId) {
    setSelectedChains((prev) =>
      prev.includes(chainId) ? prev.filter((c) => c !== chainId) : [...prev, chainId]
    );
  }

  // Create wallet
  function handleCreate() {
    if (!newWalletName.trim() || selectedChains.length === 0) return;
    const newWallets: WalletData[] = selectedChains.map((chainId, i) => ({
      id: `new-${Date.now()}-${i}`,
      name: selectedChains.length > 1 ? `${newWalletName} (${getChain(chainId).name})` : newWalletName,
      address: `0x${Array.from({ length: 40 }, () => Math.floor(Math.random() * 16).toString(16)).join("")}`,
      chain: chainId,
      isScanning: true,
      tokens: [],
    }));
    setWallets((prev) => [...newWallets, ...prev]);
    setCreateOpen(false);
    setNewWalletName("");
    setSelectedChains([]);
  }

  // Import wallet
  function handleImport() {
    if (!importSecret.trim()) return;
    const w: WalletData = {
      id: `imp-${Date.now()}`,
      name: importName.trim() || `Imported ${getChain(importChain).name}`,
      address: `0x${Array.from({ length: 40 }, () => Math.floor(Math.random() * 16).toString(16)).join("")}`,
      chain: importChain,
      isScanning: true,
      tokens: [],
    };
    setWallets((prev) => [w, ...prev]);
    setImportOpen(false);
    setImportSecret("");
    setImportName("");
  }

  // Filter wallets
  const filteredWallets = wallets.filter(
    (w) =>
      w.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      w.address.toLowerCase().includes(searchQuery.toLowerCase()) ||
      getChain(w.chain).name.toLowerCase().includes(searchQuery.toLowerCase())
  );

  return (
    <div className="flex flex-col h-full overflow-hidden">
      {/* ── Header & Portfolio Total ──────────────────────────────────── */}
      <div className="shrink-0 border-b border-border bg-card/40 backdrop-blur-sm">
        <div className="p-6 pb-0">
          <div className="flex items-start justify-between">
            <div>
              <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2.5">
                <Wallet className="h-6 w-6 text-primary" />
                Crypto Wallets
              </h1>
              <p className="text-sm text-muted-foreground mt-1">
                Manage your decentralized portfolios across multiple chains
              </p>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => setImportOpen(true)}
                className="px-4 py-2.5 bg-muted hover:bg-accent text-foreground rounded-lg text-sm font-medium transition-colors flex items-center gap-2 border border-border"
              >
                <Download className="h-4 w-4" />
                Import Wallet
              </button>
              <button
                onClick={() => setCreateOpen(true)}
                className="px-4 py-2.5 bg-primary text-primary-foreground rounded-lg text-sm font-semibold shadow-sm hover:bg-primary/90 transition-colors flex items-center gap-2"
              >
                <Plus className="h-4 w-4" />
                Create Wallet
              </button>
            </div>
          </div>

          {/* Portfolio totals row */}
          <div className="flex items-end gap-8 mt-5 pb-5">
            <div>
              <p className="text-xs font-medium text-muted-foreground uppercase tracking-widest mb-1">
                Combined Portfolio
              </p>
              <div className="text-4xl font-bold tabular-nums tracking-tight">
                {formatUSD(portfolioTotal)}
              </div>
            </div>
            <div className="flex items-center gap-1.5 pb-1">
              <TrendingUp className="h-4 w-4 text-emerald-500" />
              <span className="text-sm font-semibold text-emerald-500 tabular-nums">
                +{formatUSD(totalChange)} ({totalChangePercent}%)
              </span>
              <span className="text-xs text-muted-foreground ml-1">24h</span>
            </div>
            <div className="flex items-center gap-3 ml-auto pb-1">
              <div className="text-center">
                <p className="text-xs text-muted-foreground">Wallets</p>
                <p className="text-lg font-bold tabular-nums">{wallets.length}</p>
              </div>
              <div className="w-px h-8 bg-border" />
              <div className="text-center">
                <p className="text-xs text-muted-foreground">Chains</p>
                <p className="text-lg font-bold tabular-nums">
                  {new Set(wallets.map((w) => w.chain)).size}
                </p>
              </div>
              <div className="w-px h-8 bg-border" />
              <div className="text-center">
                <p className="text-xs text-muted-foreground">Assets</p>
                <p className="text-lg font-bold tabular-nums">
                  {wallets.reduce((s, w) => s + w.tokens.length, 0)}
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* ── Search bar ───────────────────────────────────────────────── */}
      <div className="shrink-0 px-6 py-3 border-b border-border">
        <div className="relative max-w-md">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <input
            type="text"
            placeholder="Search wallets, addresses, or chains..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-4 py-2 bg-muted/50 border border-border rounded-lg text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
          />
        </div>
      </div>

      {/* ── Wallet Cards ─────────────────────────────────────────────── */}
      <div className="flex-1 overflow-y-auto p-6 space-y-4">
        {filteredWallets.map((wallet) => {
          const chain = getChain(wallet.chain);
          const subtotal = walletTotal(wallet);

          return (
            <div
              key={wallet.id}
              className="bg-card border border-border rounded-xl overflow-hidden hover:border-primary/20 transition-colors group"
            >
              {/* Card header */}
              <div className="flex items-center justify-between px-5 py-4 border-b border-border/60">
                <div className="flex items-center gap-3">
                  <div
                    className="h-10 w-10 rounded-lg flex items-center justify-center text-white font-bold text-sm shadow-md"
                    style={{ background: `linear-gradient(135deg, ${chain.color}, ${chain.color}99)` }}
                  >
                    {wallet.name.charAt(0)}
                  </div>
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-sm">{wallet.name}</span>
                      <ChainBadge chainId={wallet.chain} />
                    </div>
                    <div className="flex items-center gap-2 mt-0.5">
                      <code className="text-xs text-muted-foreground font-mono">
                        {truncateAddress(wallet.address)}
                      </code>
                      <button
                        onClick={() => copyAddress(wallet.id, wallet.address)}
                        className="text-muted-foreground hover:text-foreground transition-colors"
                        title="Copy address"
                      >
                        {copiedId === wallet.id ? (
                          <Check className="h-3 w-3 text-emerald-500" />
                        ) : (
                          <Copy className="h-3 w-3" />
                        )}
                      </button>
                      <a
                        href="#"
                        className="text-muted-foreground hover:text-foreground transition-colors"
                        title="View on explorer"
                      >
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-4">
                  {wallet.isScanning && <ScanningIndicator />}
                  <div className="text-right">
                    <p className="text-lg font-bold tabular-nums">{formatUSD(subtotal)}</p>
                    <p className="text-xs text-muted-foreground">{wallet.tokens.length} assets</p>
                  </div>
                  <div className="relative">
                    <button
                      onClick={() => setMenuOpen(menuOpen === wallet.id ? null : wallet.id)}
                      className="p-1.5 rounded-md hover:bg-muted transition-colors text-muted-foreground hover:text-foreground"
                    >
                      <MoreVertical className="h-4 w-4" />
                    </button>
                    {menuOpen === wallet.id && (
                      <div className="absolute right-0 top-full mt-1 w-44 bg-card border border-border rounded-lg shadow-xl z-20 py-1">
                        <button className="w-full px-3 py-2 text-left text-sm hover:bg-muted transition-colors flex items-center gap-2">
                          <Send className="h-3.5 w-3.5" /> Send
                        </button>
                        <button className="w-full px-3 py-2 text-left text-sm hover:bg-muted transition-colors flex items-center gap-2">
                          <ArrowRightLeft className="h-3.5 w-3.5" /> Swap
                        </button>
                        <button className="w-full px-3 py-2 text-left text-sm hover:bg-muted transition-colors flex items-center gap-2">
                          <RefreshCw className="h-3.5 w-3.5" /> Refresh
                        </button>
                        <button className="w-full px-3 py-2 text-left text-sm hover:bg-muted transition-colors flex items-center gap-2">
                          <Key className="h-3.5 w-3.5" /> Export Key
                        </button>
                        <div className="border-t border-border my-1" />
                        <button className="w-full px-3 py-2 text-left text-sm hover:bg-destructive/10 text-destructive transition-colors flex items-center gap-2">
                          <Trash2 className="h-3.5 w-3.5" /> Remove
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              </div>

              {/* Token list */}
              {wallet.tokens.length > 0 && (
                <div className="divide-y divide-border/40">
                  {/* Table header */}
                  <div className="grid grid-cols-12 gap-4 px-5 py-2 text-[11px] font-medium text-muted-foreground uppercase tracking-wider bg-muted/30">
                    <div className="col-span-4">Asset</div>
                    <div className="col-span-3 text-right">Balance</div>
                    <div className="col-span-3 text-right">USD Value</div>
                    <div className="col-span-2 text-right">24h</div>
                  </div>
                  {wallet.tokens.map((token) => (
                    <div
                      key={token.symbol}
                      className="grid grid-cols-12 gap-4 px-5 py-3 items-center hover:bg-muted/20 transition-colors"
                    >
                      <div className="col-span-4 flex items-center gap-3">
                        <div className="h-8 w-8 rounded-full bg-muted flex items-center justify-center text-sm shrink-0">
                          {token.icon}
                        </div>
                        <div className="min-w-0">
                          <p className="text-sm font-semibold truncate">{token.symbol}</p>
                          <p className="text-xs text-muted-foreground truncate">{token.name}</p>
                        </div>
                      </div>
                      <div className="col-span-3 text-right">
                        <p className="text-sm font-medium tabular-nums">{token.balance}</p>
                        <p className="text-xs text-muted-foreground">{token.symbol}</p>
                      </div>
                      <div className="col-span-3 text-right">
                        <p className="text-sm font-semibold tabular-nums">{formatUSD(token.usdValue)}</p>
                      </div>
                      <div className="col-span-2 text-right">
                        <span
                          className={cn(
                            "inline-flex items-center gap-0.5 text-xs font-medium tabular-nums",
                            token.change24h >= 0 ? "text-emerald-500" : "text-red-500"
                          )}
                        >
                          {token.change24h >= 0 ? (
                            <TrendingUp className="h-3 w-3" />
                          ) : (
                            <TrendingDown className="h-3 w-3" />
                          )}
                          {token.change24h >= 0 ? "+" : ""}
                          {token.change24h.toFixed(2)}%
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Empty state */}
              {wallet.tokens.length === 0 && (
                <div className="px-5 py-8 text-center">
                  <Loader2 className="h-6 w-6 animate-spin text-muted-foreground mx-auto mb-2" />
                  <p className="text-sm text-muted-foreground">Scanning blockchain for assets...</p>
                </div>
              )}
            </div>
          );
        })}

        {filteredWallets.length === 0 && (
          <div className="text-center py-20 text-muted-foreground">
            <Wallet className="h-12 w-12 mx-auto mb-3 opacity-40" />
            <p className="text-lg font-medium">No wallets found</p>
            <p className="text-sm mt-1">Try a different search or create a new wallet.</p>
          </div>
        )}
      </div>

      {/* ═══════════════════════════════════════════════════════════════════ */}
      {/* CREATE WALLET MODAL                                                */}
      {/* ═══════════════════════════════════════════════════════════════════ */}
      {createOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center">
          <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={() => setCreateOpen(false)} />
          <div className="relative bg-card border border-border rounded-2xl shadow-2xl w-full max-w-lg mx-4 overflow-hidden">
            {/* Modal header */}
            <div className="flex items-center justify-between px-6 py-4 border-b border-border">
              <div className="flex items-center gap-2.5">
                <div className="h-9 w-9 rounded-lg bg-primary/10 flex items-center justify-center">
                  <Plus className="h-5 w-5 text-primary" />
                </div>
                <div>
                  <h2 className="text-lg font-semibold">Create Wallet</h2>
                  <p className="text-xs text-muted-foreground">Generate a new wallet on one or more chains</p>
                </div>
              </div>
              <button
                onClick={() => setCreateOpen(false)}
                className="p-1.5 rounded-md hover:bg-muted transition-colors text-muted-foreground"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {/* Modal body */}
            <div className="px-6 py-5 space-y-5">
              {/* Wallet name */}
              <div>
                <label className="block text-sm font-medium mb-1.5">Wallet Name</label>
                <input
                  type="text"
                  placeholder="e.g. Trading Wallet"
                  value={newWalletName}
                  onChange={(e) => setNewWalletName(e.target.value)}
                  className="w-full px-3.5 py-2.5 bg-muted/50 border border-border rounded-lg text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
                />
              </div>

              {/* Chain selection */}
              <div>
                <label className="block text-sm font-medium mb-2">Select Chains</label>
                <div className="grid grid-cols-4 gap-2">
                  {CHAINS.map((chain) => {
                    const isSelected = selectedChains.includes(chain.id);
                    return (
                      <button
                        key={chain.id}
                        onClick={() => toggleChain(chain.id)}
                        className={cn(
                          "flex flex-col items-center gap-1.5 p-3 rounded-lg border text-xs font-medium transition-all",
                          isSelected
                            ? "border-primary/50 bg-primary/10 text-foreground shadow-sm"
                            : "border-border bg-muted/30 text-muted-foreground hover:bg-muted hover:text-foreground"
                        )}
                      >
                        <div
                          className={cn("h-8 w-8 rounded-full flex items-center justify-center text-white text-[10px] font-bold transition-transform", isSelected && "scale-110")}
                          style={{ backgroundColor: chain.color }}
                        >
                          {chain.symbol.slice(0, 2)}
                        </div>
                        {chain.name}
                        {isSelected && (
                          <Check className="h-3 w-3 text-emerald-500 absolute -top-0.5 -right-0.5" />
                        )}
                      </button>
                    );
                  })}
                </div>
                <p className="text-xs text-muted-foreground mt-2">
                  {selectedChains.length === 0
                    ? "Select at least one chain"
                    : `${selectedChains.length} chain${selectedChains.length > 1 ? "s" : ""} selected`}
                </p>
              </div>

              {/* Security notice */}
              <div className="flex items-start gap-2.5 p-3 rounded-lg bg-amber-500/5 border border-amber-500/20">
                <Shield className="h-4 w-4 text-amber-500 shrink-0 mt-0.5" />
                <p className="text-xs text-amber-500/90 leading-relaxed">
                  Your private keys will be encrypted and stored locally. Never share your seed phrase with anyone.
                </p>
              </div>
            </div>

            {/* Modal footer */}
            <div className="px-6 py-4 border-t border-border flex items-center justify-end gap-3 bg-muted/20">
              <button
                onClick={() => setCreateOpen(false)}
                className="px-4 py-2.5 rounded-lg text-sm font-medium text-muted-foreground hover:text-foreground hover:bg-muted transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={handleCreate}
                disabled={!newWalletName.trim() || selectedChains.length === 0}
                className={cn(
                  "px-6 py-2.5 rounded-lg text-sm font-semibold transition-all flex items-center gap-2",
                  newWalletName.trim() && selectedChains.length > 0
                    ? "bg-primary text-primary-foreground hover:bg-primary/90 shadow-sm"
                    : "bg-muted text-muted-foreground cursor-not-allowed"
                )}
              >
                <Plus className="h-4 w-4" />
                Generate Wallet{selectedChains.length > 1 ? "s" : ""}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ═══════════════════════════════════════════════════════════════════ */}
      {/* IMPORT WALLET MODAL                                                */}
      {/* ═══════════════════════════════════════════════════════════════════ */}
      {importOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center">
          <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={() => setImportOpen(false)} />
          <div className="relative bg-card border border-border rounded-2xl shadow-2xl w-full max-w-lg mx-4 overflow-hidden">
            {/* Modal header */}
            <div className="flex items-center justify-between px-6 py-4 border-b border-border">
              <div className="flex items-center gap-2.5">
                <div className="h-9 w-9 rounded-lg bg-primary/10 flex items-center justify-center">
                  <Download className="h-5 w-5 text-primary" />
                </div>
                <div>
                  <h2 className="text-lg font-semibold">Import Wallet</h2>
                  <p className="text-xs text-muted-foreground">Import using private key or seed phrase</p>
                </div>
              </div>
              <button
                onClick={() => setImportOpen(false)}
                className="p-1.5 rounded-md hover:bg-muted transition-colors text-muted-foreground"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {/* Modal body */}
            <div className="px-6 py-5 space-y-5">
              {/* Wallet name */}
              <div>
                <label className="block text-sm font-medium mb-1.5">Wallet Name (optional)</label>
                <input
                  type="text"
                  placeholder="e.g. My Imported Wallet"
                  value={importName}
                  onChange={(e) => setImportName(e.target.value)}
                  className="w-full px-3.5 py-2.5 bg-muted/50 border border-border rounded-lg text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors"
                />
              </div>

              {/* Secret input */}
              <div>
                <label className="block text-sm font-medium mb-1.5">Private Key or Seed Phrase</label>
                <div className="relative">
                  <textarea
                    rows={3}
                    placeholder="Enter your private key or 12/24-word seed phrase..."
                    value={importSecret}
                    onChange={(e) => setImportSecret(e.target.value)}
                    className={cn(
                      "w-full px-3.5 py-2.5 bg-muted/50 border border-border rounded-lg text-sm font-mono placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50 transition-colors resize-none pr-10",
                      !showSeedPhrase && importSecret && "text-security-disc [-webkit-text-security:disc]"
                    )}
                  />
                  <button
                    onClick={() => setShowSeedPhrase(!showSeedPhrase)}
                    className="absolute right-3 top-3 text-muted-foreground hover:text-foreground transition-colors"
                  >
                    {showSeedPhrase ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
              </div>

              {/* Chain selection */}
              <div>
                <label className="block text-sm font-medium mb-2">Chain</label>
                <div className="grid grid-cols-4 gap-2">
                  {CHAINS.map((chain) => (
                    <button
                      key={chain.id}
                      onClick={() => setImportChain(chain.id)}
                      className={cn(
                        "flex flex-col items-center gap-1 p-2.5 rounded-lg border text-xs font-medium transition-all",
                        importChain === chain.id
                          ? "border-primary/50 bg-primary/10 text-foreground"
                          : "border-border bg-muted/30 text-muted-foreground hover:bg-muted"
                      )}
                    >
                      <div
                        className="h-7 w-7 rounded-full flex items-center justify-center text-white text-[10px] font-bold"
                        style={{ backgroundColor: chain.color }}
                      >
                        {chain.symbol.slice(0, 2)}
                      </div>
                      {chain.name}
                    </button>
                  ))}
                </div>
              </div>

              {/* Security notice */}
              <div className="flex items-start gap-2.5 p-3 rounded-lg bg-red-500/5 border border-red-500/20">
                <Shield className="h-4 w-4 text-red-500 shrink-0 mt-0.5" />
                <p className="text-xs text-red-400/90 leading-relaxed">
                  Your private key or seed phrase will be encrypted locally. MJ Trader never transmits your keys to any server.
                </p>
              </div>
            </div>

            {/* Modal footer */}
            <div className="px-6 py-4 border-t border-border flex items-center justify-end gap-3 bg-muted/20">
              <button
                onClick={() => setImportOpen(false)}
                className="px-4 py-2.5 rounded-lg text-sm font-medium text-muted-foreground hover:text-foreground hover:bg-muted transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={handleImport}
                disabled={!importSecret.trim()}
                className={cn(
                  "px-6 py-2.5 rounded-lg text-sm font-semibold transition-all flex items-center gap-2",
                  importSecret.trim()
                    ? "bg-primary text-primary-foreground hover:bg-primary/90 shadow-sm"
                    : "bg-muted text-muted-foreground cursor-not-allowed"
                )}
              >
                <Download className="h-4 w-4" />
                Import Wallet
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
