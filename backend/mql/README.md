# ChronosBridge — the MT5 terminal agent

The reference EA for the Emporion Chronos bridge (Plan §15, decision D16:
WebSocket + JSON). One EA per MT5 terminal; it connects **out** to the
platform, so the user's machine never opens an inbound port.

## Install

1. Copy `ChronosBridge.mq5` into the terminal's `MQL5/Experts/` folder and
   compile it once in MetaEditor (F7). It uses only the standard library
   (`Trade\Trade.mqh`).
2. In the platform: **Fleet → Machines** (registers itself on first
   connect), then **Fleet → New terminal** — copy the machine, the broker
   server exactly as the terminal reports it, and the MT5 login. The
   platform shows the terminal **token once**.
3. Attach the EA to any chart, fill the inputs:
   - `BridgeUrl` — `wss://your-emporion-host/api/fleet/bridge/ws`
     (wss in production; ws only on localhost)
   - `TerminalId` / `TerminalToken` — from the fleet page
4. Allow Algo Trading (the EA places orders through the bridge; the
   platform's rails still gate every intent — the EA is a transport, not a
   privilege).

## What it does

- **hello** on connect (terminal id + token, machine fingerprint),
  then pushes its symbol report and positions immediately.
- **order** commands in: place (market / limit / stop), cancel, close —
  each answered by an **order_ack** echoing the command's `cmd_id`,
  with MT5 retcodes mapped onto the platform's §45.15 taxonomy.
- **positions** reports on every trade transaction (the platform
  reconciles its record to the terminal's own books).
- **tick** pushes for the symbols the platform asks it to watch (the
  watch list rides `hello_ok` / `watch` messages) — the terminal is a
  first-class quote source, gated by §44.7's rate ceilings.
- Heartbeats on the negotiated interval; reconnect with capped backoff —
  a dropped connection costs one hello plus a fresh state push.

## Honest limits

- Compiled with MetaEditor on the target terminal only; this repo does not
  ship a compiled `.ex5` (build artifacts stay on the user's machine).
- `wss://` TLS is requested by URL scheme; if your MetaTrader build
  refuses raw-TLS sockets, front the platform with the same-origin Caddy
  proxy (D43) and keep the EA's URL on the proxy host.
- The EA never holds platform credentials beyond its per-terminal token,
  and the platform never sees the MT5 password.
