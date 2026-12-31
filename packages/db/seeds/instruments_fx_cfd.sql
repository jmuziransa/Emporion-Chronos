-- Seed: FX / CFD instruments on the paper-sim venue (lot semantics match
-- the worked risk fixture: EURUSD 100,000 units/lot, 0.01-lot step) and a
-- units-native OANDA set. Idempotent on (venue_id, symbol).
--
-- All metadata is instrument units (§45.12): lot conversion happens once,
-- at venue wire encoding / display.

INSERT INTO instruments (id, venue_id, symbol, asset_class, base_currency, quote_currency,
                         tick_size, pip_size, contract_size, lot_step_units, min_qty, max_qty, margin_rate, description) VALUES
  ('11111111-0000-4000-8000-00000000e001', 'paper-sim', 'EURUSD', 'fx', 'EUR', 'USD', 0.00001, 0.0001, 100000, 1000, 1000, 5000000, 0.0333, 'Euro / US Dollar'),
  ('11111111-0000-4000-8000-00000000e002', 'paper-sim', 'GBPUSD', 'fx', 'GBP', 'USD', 0.00001, 0.0001, 100000, 1000, 1000, 5000000, 0.0333, 'British Pound / US Dollar'),
  ('11111111-0000-4000-8000-00000000e003', 'paper-sim', 'USDJPY', 'fx', 'USD', 'JPY', 0.001,   0.01,   100000, 1000, 1000, 5000000, 0.0333, 'US Dollar / Japanese Yen'),
  ('11111111-0000-4000-8000-00000000e004', 'paper-sim', 'AUDUSD', 'fx', 'AUD', 'USD', 0.00001, 0.0001, 100000, 1000, 1000, 5000000, 0.0333, 'Australian Dollar / US Dollar'),
  ('11111111-0000-4000-8000-00000000e005', 'paper-sim', 'USDCHF', 'fx', 'USD', 'CHF', 0.00001, 0.0001, 100000, 1000, 1000, 5000000, 0.0333, 'US Dollar / Swiss Franc'),
  ('11111111-0000-4000-8000-00000000e006', 'paper-sim', 'USDCAD', 'fx', 'USD', 'CAD', 0.00001, 0.0001, 100000, 1000, 1000, 5000000, 0.0333, 'US Dollar / Canadian Dollar'),
  ('11111111-0000-4000-8000-00000000e007', 'paper-sim', 'NZDUSD', 'fx', 'NZD', 'USD', 0.00001, 0.0001, 100000, 1000, 1000, 5000000, 0.0333, 'New Zealand Dollar / US Dollar'),
  ('11111111-0000-4000-8000-00000000e008', 'paper-sim', 'XAUUSD', 'cfd', 'XAU', 'USD', 0.01,    0.01,   100,    1,    1,    500,      0.05,   'Gold / US Dollar'),
  ('11111111-0000-4000-8000-00000000e009', 'paper-sim', 'XAGUSD', 'cfd', 'XAG', 'USD', 0.001,   0.001,  5000,   50,   50,   25000,    0.05,   'Silver / US Dollar'),
  ('11111111-0000-4000-8000-00000000e00a', 'paper-sim', 'US500',  'cfd', 'US500', 'USD', 0.1, 0.1, 1, 0.1, 0.1, 500, 0.01, 'S&P 500 index CFD'),
  ('11111111-0000-4000-8000-00000000e00b', 'paper-sim', 'NAS100', 'cfd', 'NAS100', 'USD', 0.1, 0.1, 1, 0.1, 0.1, 500, 0.01, 'Nasdaq 100 index CFD'),
  -- OANDA is units-native: 1-unit steps, no lot conversion.
  ('11111111-0000-4000-8000-00000000e00c', 'oanda', 'EURUSD', 'fx', 'EUR', 'USD', 0.00001, 0.0001, 1, 1, 1, 10000000, 0.0333, 'Euro / US Dollar (units)'),
  ('11111111-0000-4000-8000-00000000e00d', 'oanda', 'GBPUSD', 'fx', 'GBP', 'USD', 0.00001, 0.0001, 1, 1, 1, 10000000, 0.0333, 'British Pound / US Dollar (units)'),
  ('11111111-0000-4000-8000-00000000e00e', 'oanda', 'USDJPY', 'fx', 'USD', 'JPY', 0.001,   0.01,   1, 1, 1, 10000000, 0.0333, 'US Dollar / Japanese Yen (units)'),
  ('11111111-0000-4000-8000-00000000e00f', 'oanda', 'XAU_USD', 'cfd', 'XAU', 'USD', 0.01, 0.01, 1, 1, 1, 10000, 0.05, 'Gold / US Dollar (units)')
ON CONFLICT (venue_id, symbol) DO NOTHING;

-- Per-venue sessions (no global trading day, D47/D50): FX Mon–Fri 24h UTC
-- on paper-sim; crypto venues 24/7.
INSERT INTO venue_calendars (venue_id, day_of_week, open_minute_utc, close_minute_utc) VALUES
  ('paper-sim', 1, 0, 1440),
  ('paper-sim', 2, 0, 1440),
  ('paper-sim', 3, 0, 1440),
  ('paper-sim', 4, 0, 1440),
  ('paper-sim', 5, 0, 1440),
  ('oanda', 1, 0, 1440),
  ('oanda', 2, 0, 1440),
  ('oanda', 3, 0, 1440),
  ('oanda', 4, 0, 1440),
  ('oanda', 5, 0, 1440),
  ('binance', 0, 0, 1440),
  ('binance', 1, 0, 1440),
  ('binance', 2, 0, 1440),
  ('binance', 3, 0, 1440),
  ('binance', 4, 0, 1440),
  ('binance', 5, 0, 1440),
  ('binance', 6, 0, 1440),
  ('bybit', 0, 0, 1440),
  ('bybit', 1, 0, 1440),
  ('bybit', 2, 0, 1440),
  ('bybit', 3, 0, 1440),
  ('bybit', 4, 0, 1440),
  ('bybit', 5, 0, 1440),
  ('bybit', 6, 0, 1440),
  ('hyperliquid', 0, 0, 1440),
  ('hyperliquid', 1, 0, 1440),
  ('hyperliquid', 2, 0, 1440),
  ('hyperliquid', 3, 0, 1440),
  ('hyperliquid', 4, 0, 1440),
  ('hyperliquid', 5, 0, 1440),
  ('hyperliquid', 6, 0, 1440)
ON CONFLICT DO NOTHING;

INSERT INTO symbol_universe (venue_id, symbol, status)
SELECT venue_id, symbol, 'active' FROM instruments
ON CONFLICT (venue_id, symbol) DO NOTHING;
