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
  group_id: string | null;
  status: "active" | "monitor" | "paused";
  paused_until: string | null;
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
  symbol_overrides: Record<string, { risk_type?: RiskType; risk_params?: Record<string, number>; reverse_mode?: boolean }>;
  magic_filter: { mode: "all" | "include" | "exclude" | "nonzero"; list: string[] };
  comment_filter: { mode: "all" | "include" | "exclude"; list: string[] };
  delay_min_sec: number;
  delay_max_sec: number;
  created_at: string;
  updated_at: string;
  followers: CopierFollower[];
  stats: Record<string, number>;
}

export interface CopierTemplate {
  id: string;
  name: string;
  config: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface SharedAccount {
  share_id: string;
  account_id: string;
  scope: "view" | "manage";
  label: string;
  platform: string;
  balance: number | null;
  equity: number | null;
  currency: string;
  owner_user_id: string;
  shared_at: string;
}

export interface AccountShare {
  id: string;
  account_id: string;
  owner_user_id: string;
  grantee_user_id: string;
  grantee_email?: string;
  scope: "view" | "manage";
  revoked_at: string | null;
  created_at: string;
}

export interface FeatureRequest {
  id: string;
  title: string;
  body: string;
  status: "open" | "planned" | "shipped" | "declined";
  author: string;
  votes: number;
  voted: boolean;
  created_at: string;
  updated_at: string;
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

// ---------------------------------------------------------------- groups
export interface GroupMember {
  id: string;
  label: string;
  platform: string;
  status: string;
  balance: number;
  equity: number;
  added_at: string;
}

export interface Group {
  id: string;
  name: string;
  description: string;
  leader_account_id: string | null;
  status: string;
  created_at: string;
  updated_at: string;
  leader: { id: string; label: string; platform: string; status: string; balance: number; equity: number } | null;
  members: GroupMember[];
  copier_id: string | null;
}

export interface GroupSummary {
  id: string;
  name: string;
  description: string;
  leader_account_id: string | null;
  leader_label: string | null;
  status: string;
  member_count: number;
  copier_id: string | null;
  copier_status: string | null;
}

// ---------------------------------------------------------------- strategies
export interface Strategy {
  id: string;
  name: string;
  description: string;
  account_id: string;
  group_id: string | null;
  symbols: string[];
  rules: Record<string, unknown>;
  risk: Record<string, unknown>;
  execution: Record<string, unknown>;
  status: "active" | "paused";
  last_signal_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface StrategySignal {
  id: number;
  strategy_id: string;
  ts: string;
  symbol: string;
  side: "buy" | "sell";
  volume: number;
  reason: string | null;
  order_id: string | null;
  position_id: string | null;
  status: string;
  detail: string | null;
}

// ---------------------------------------------------------------- smart orders
export interface SmartOrder {
  id: string;
  account_id: string;
  position_id: string | null;
  kind: "trailing_stop" | "tp_ladder" | "twap";
  config: Record<string, unknown>;
  state: Record<string, unknown>;
  status: "active" | "done" | "canceled" | "failed";
  created_at: string;
  updated_at: string;
}

// ---------------------------------------------------------------- monitoring
export interface EngineStatus {
  engine: string;
  running: boolean;
  cycles: number;
  started_at: string | null;
  last_cycle_at: string | null;
  last_error: string | null;
  [k: string]: unknown;
}

export interface MonitorAccount {
  id: string;
  label: string;
  platform: string;
  status: string;
  balance: number;
  equity: number;
  open_positions: number;
  floating_pnl: number;
  latency_ms: number | null;
  last_synced_at: string | null;
}

export interface MonitorCopier {
  id: string;
  name: string;
  status: string;
  group_id: string | null;
  master_account_id: string;
  followers: number;
  open_links: number;
  failures_1h: number;
}

export interface MonitorStrategy {
  id: string;
  name: string;
  status: string;
  account_id: string;
  symbols: string[];
  last_signal_at: string | null;
  last_signal: { ts: string; symbol: string; side: string; volume: number; status: string } | null;
}

export interface MonitorAlert {
  id: number;
  severity: "info" | "warning" | "critical";
  source: string;
  code: string;
  message: string;
  created_at: string;
  resolved_at: string | null;
}

export interface MonitorOverview {
  engines: Record<string, EngineStatus>;
  accounts: MonitorAccount[];
  copiers: MonitorCopier[];
  strategies: MonitorStrategy[];
  smart_orders: Array<{ id: string; kind: string; account_id: string; position_id: string | null; created_at: string }>;
  alerts_1h: number;
  generated_at: string;
}

// ---------------------------------------------------------------- market quotes
export interface Quote {
  symbol: string;
  name: string;
  price: number;
  change: number | null;
  change_pct: number | null;
}

export interface MarketQuotes {
  as_of: string;
  source: string;
  indices: Quote[];
  commodities: Quote[];
  fx: Quote[];
  crypto: Quote[];
  fear_greed: { value: number; label: string; source: string } | null;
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
