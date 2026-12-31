-- Seed: venue registry — mirrors VENUE_REGISTRY in @emporion/shared-types.
-- Idempotent on venue id (primary key).
INSERT INTO venues (id, name, asset_classes, demand_gated, build_order) VALUES
  ('paper-sim',           'Paper / Sim (platform)',                        '{fx,cfd,equities,crypto}', false, 'Stage 8 (paper-everywhere default venue)'),
  ('oanda',                'OANDA (v20 REST/stream)',                       '{fx}',                    false, 'Stage 8'),
  ('alpaca',               'Alpaca (paper + live)',                         '{equities}',              false, 'Stage 8'),
  ('match-trader',         'Match-Trader (Trader API)',                     '{cfd}',                   false, 'Stage 13 — Priority 1 prop/CFD'),
  ('tradelocker',          'TradeLocker (REST + JWT + Socket.IO)',          '{cfd}',                   false, 'Stage 13 — Priority 2 (Phase 2 back half)'),
  ('ctrader',              'cTrader (OpenApi, Protobuf over TLS)',          '{cfd}',                   true,  'Stage 13 — demand-gated (Phase 2b)'),
  ('dxtrade',              'DXtrade (REST + mandatory Push API)',            '{cfd}',                   true,  'Stage 13 — demand-gated (Phase 2b)'),
  ('interactive-brokers',  'Interactive Brokers (TWS/Client Portal)',        '{equities,futures,options}', false, 'Stage 13'),
  ('binance',              'Binance (spot/perps)',                          '{crypto}',               false, 'Stage 13'),
  ('hyperliquid',          'Hyperliquid (on-chain perps)',                  '{crypto}',                false, 'Stage 13'),
  ('bybit',                'Bybit',                                        '{crypto}',                false, 'Stage 13 (ccxt)'),
  ('mt5',                  'MetaTrader 5 fleet (Windows bridge)',           '{fx,cfd}',                false, 'Stage 14 (bridge + fleet)'),
  ('capital-com',          'Capital.com (REST, CFDs)',                      '{cfd}',                   false, 'later phase'),
  ('topstep',              'Topstep (ProjectX)',                           '{futures}',               false, 'later phase (broker-sdk + prop-firm-sim)')
ON CONFLICT (id) DO NOTHING;
