/** Shared API types (mirror backend/app responses). */

export interface User {
  id: string;
  email: string;
  role: string;
  created_at: string;
}

export interface BrokerAccount {
  id: string;
  platform: "paper" | "mt5" | "tradelocker" | "matchtrader";
  label: string;
  login_ref: string;
  status: string;
  currency: string;
  initial_balance: number;
  balance: number;
  equity: number;
  last_synced_at: string | null;
  created_at: string;
}

export type RiskType =
  | "fixed_lot"
  | "lot_multiplier"
  | "balance_multiplier"
  | "fixed_balance_multiplier"
  | "risk_percent";

export interface EquityGuard {
  enabled?: boolean;
  min_equity?: number;
  max_daily_loss_pct?: number;
  action?: "pause" | "close_all" | "close_all_and_pause";
}

export interface CopierFollower {
  account_id: string;
  label: string;
  platform: string;
  enabled: boolean;
  risk_override?: Record<string, unknown> | null;
}

export interface Copier {
  id: string;
  name: string;
  master_account_id: string;
  master_label: string;
  master_platform: string;
  status: "active" | "paused";
  risk_type: RiskType;
  risk_params: Record<string, number>;
  copy_sl: boolean;
  copy_tp: boolean;
  copy_pending: boolean;
  reverse_mode: boolean;
  min_lot: number | null;
  max_lot: number | null;
  max_deviation: number;
  symbol_map: Record<string, string>;
  symbol_filter: { mode: "all" | "include" | "exclude"; list: string[] };
  trading_hours: Array<{ days?: number[]; from?: string; to?: string }>;
  custom_comment: string | null;
  custom_magic: string | null;
  copy_expiry_min: number;
  strict_close: boolean;
  copy_existing_on_create: boolean;
  equity_guard: EquityGuard;
  created_at: string;
  updated_at: string;
  followers: CopierFollower[];
  stats: Record<string, number>;
}

export interface Order {
  id: string;
  account_id: string;
  client_order_id: string | null;
  symbol: string;
  side: "buy" | "sell";
  order_type: string;
  volume: number;
  price: number | null;
  sl: number | null;
  tp: number | null;
  status: string;
  broker_ticket: string | null;
  filled_price: number | null;
  filled_volume: number | null;
  source: string;
  reason: string | null;
  created_at: string;
}

export interface Position {
  id: string;
  account_id: string;
  broker_ticket: string | null;
  symbol: string;
  side: "buy" | "sell";
  volume: number;
  open_price: number;
  sl: number | null;
  tp: number | null;
  current_price: number | null;
  profit: number;
  status: string;
  close_price: number | null;
  realized: number | null;
  source: string;
  copier_id: string | null;
  opened_at: string;
}

export interface AccountStats {
  account_id: string;
  label: string;
  platform: string;
  currency: string;
  initial_balance: number;
  balance: number;
  equity: number;
  realized_pl: number;
  unrealized_pl: number;
  total_pl: number;
  roi_pct: number;
  win_rate_pct: number;
  trades: number;
  wins: number;
  losses: number;
  profit_factor: number;
  max_drawdown_pct: number;
  open_positions: number;
}

export interface PortfolioOverview {
  accounts: number;
  total_equity: number;
  total_initial: number;
  total_pl: number;
  roi_pct: number;
  win_rate_pct: number;
  trades: number;
  max_drawdown_pct: number;
  open_positions: number;
  per_account: AccountStats[];
}

export interface PlatformEvent {
  id: number;
  type: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface Sentiment {
  symbol: string;
  long_pct: number;
  short_pct: number;
  long_volume: number;
  short_volume: number;
}

export interface CalendarEvent {
  date: string;
  day?: string;
  time?: string;
  event: string;
  impact: string;
  currency: string;
}

export interface NewsItem {
  title: string;
  summary: string;
  source: string;
  tag: string;
}

export interface CopierLogEntry {
  id: number;
  copier_id: string;
  follower_account_id: string | null;
  action: string;
  detail: string | null;
  status: string;
  created_at: string;
}

export interface CopyLink {
  id: string;
  copier_id: string;
  follower_account_id: string;
  master_ref: string;
  master_symbol: string | null;
  master_side: string | null;
  master_volume: number | null;
  symbol: string | null;
  side: string | null;
  volume: number | null;
  status: string;
  detail: string | null;
  created_at: string;
  updated_at: string;
}

export const RISK_TYPES: Array<{ value: RiskType; label: string; hint: string }> = [
  { value: "lot_multiplier", label: "Lot Multiplier", hint: "Master size × multiplier (100% = same size)" },
  { value: "fixed_lot", label: "Fixed Lot", hint: "Copy every trade with a fixed lot size" },
  { value: "balance_multiplier", label: "Balance Multiplier", hint: "Proportional to follower balance vs master" },
  {
    value: "fixed_balance_multiplier",
    label: "Fixed Balance Multiplier",
    hint: "Compounds follower balance — 1 lot per balance_per_lot (overrides master size)",
  },
  {
    value: "risk_percent",
    label: "Fixed % Risk",
    hint: "Risk a % of follower equity using the master stop-loss distance",
  },
];
