//+------------------------------------------------------------------+
//| ChronosBridge.mq5                                                |
//|   The Emporion Chronos terminal agent (Plan §15, decision D16).   |
//|                                                                  |
//|   One Expert Advisor inside the user's MT5 terminal. It connects  |
//|   OUT to the platform's bridge over WebSocket and speaks JSON:    |
//|   the terminal never opens an inbound port, and the platform never |
//|   sees the MT5 password (the terminal already has it).            |
//|                                                                  |
//|   Wire protocol (mirror of backend/app/bridge/protocol.py):       |
//|     EA -> platform: hello, heartbeat, symbols, positions,         |
//|                     order_ack, tick                              |
//|     platform -> EA: hello_ok, order, symbols_req, positions_req,  |
//|                     watch, err                                   |
//|   Every command carries cmd_id; every response echoes it as ref.  |
//|                                                                  |
//|   Auth: the per-terminal token from the fleet page (shown once).  |
//|   Reconnect: exponential-ish backoff, capped; a reconnect costs   |
//|   one hello + a full state push (symbols + positions).            |
//|                                                                  |
//|   NOTE: this file is the reference EA; it is shipped as source    |
//|   and must be compiled with MetaEditor (F7) on the user's machine. |
//+------------------------------------------------------------------+
#property copyright "Emporion Chronos"
#property version   "0.1"
#property strict

#include <Trade\Trade.mqh>

//--- inputs ---------------------------------------------------------------
input string BridgeUrl       = "ws://127.0.0.1:8000/api/fleet/bridge/ws";
input long   TerminalId      = 0;              // the fleet page's terminal id
input string TerminalToken   = "";             // the fleet page's one-time token
input int    HeartbeatSec    = 15;             // negotiated down in hello_ok
input int    ReconnectMaxSec = 60;             // backoff cap

//--- state ----------------------------------------------------------------
CTrade        trade;
int           sock = INVALID_HANDLE;
string        wsHost = "", wsPath = "";
int           wsPort = 80;
bool          wsTls = false;
bool          connected = false;
int           heartbeatMs = 15000;
ulong         lastHeartbeatMs = 0;
ulong         lastReadMs = 0;
int           reconnectSec = 1;
string        watchedSymbols[];                 // the platform's watch list
datetime      lastSymbolsPush = 0;

//+------------------------------------------------------------------+
//| Expert initialization                                             |
//+------------------------------------------------------------------+
int OnInit()
{
   if(TerminalId <= 0 || StringLen(TerminalToken) == 0)
   {
      Print("ChronosBridge: TerminalId and TerminalToken are required");
      return(INIT_PARAMETERS_INCORRECT);
   }
   if(!ParseUrl(BridgeUrl))
      return(INIT_PARAMETERS_INCORRECT);

   EventSetTimer(1);                            // the supervision tick
   Connect();
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   CloseSocket();
}

//+------------------------------------------------------------------+
//| URL parsing (ws:// and wss://)                                    |
//+------------------------------------------------------------------+
bool ParseUrl(string url)
{
   string rest;
   if(StringFind(url, "wss://") == 0)      { wsTls = true;  rest = StringSubstr(url, 6); }
   else if(StringFind(url, "ws://") == 0)  { wsTls = false; rest = StringSubstr(url, 5); }
   else { Print("ChronosBridge: BridgeUrl must be ws:// or wss://"); return(false); }

   int slash = StringFind(rest, "/");
   if(slash < 0) { wsHost = rest; wsPath = "/"; }
   else          { wsHost = StringSubstr(rest, 0, slash); wsPath = StringSubstr(rest, slash); }

   int colon = StringFind(wsHost, ":");
   if(colon > 0)
   {
      wsPort = (int)StringToInteger(StringSubstr(wsHost, colon + 1));
      wsHost = StringSubstr(wsHost, 0, colon);
   }
   else wsPort = wsTls ? 443 : 80;
   return(true);
}

//+------------------------------------------------------------------+
//| Connection: raw socket + the WebSocket upgrade handshake          |
//+------------------------------------------------------------------+
void Connect()
{
   sock = SocketCreate();
   if(sock == INVALID_HANDLE) { FailConnect("SocketCreate failed"); return; }

   if(!SocketConnect(sock, wsHost, wsPort, 5000))
   { FailConnect("SocketConnect to " + wsHost + " failed"); return; }

   //--- the HTTP upgrade request with a random Sec-WebSocket-Key
   uchar keyBytes[16];
   for(int i = 0; i < 16; i++) keyBytes[i] = (uchar)MathRand();
   string key = Base64Encode(keyBytes, 16);

   string req = "GET " + wsPath + " HTTP/1.1\r\n"
              + "Host: " + wsHost + "\r\n"
              + "Upgrade: websocket\r\n"
              + "Connection: Upgrade\r\n"
              + "Sec-WebSocket-Key: " + key + "\r\n"
              + "Sec-WebSocket-Version: 13\r\n\r\n";
   if(!SocketSendString(req)) { FailConnect("upgrade send failed"); return; }

   //--- read the 101 until the header terminator
   string response = "";
   for(int i = 0; i < 100; i++)
   {
      string chunk = SocketReadString(2000);
      if(chunk == "") break;
      response += chunk;
      if(StringFind(response, "\r\n\r\n") >= 0) break;
   }
   if(StringFind(response, " 101 ") < 0)
   { FailConnect("handshake refused: " + StringSubstr(response, 0, 120)); return; }

   connected = true;
   reconnectSec = 1;
   Print("ChronosBridge: connected to ", BridgeUrl);

   //--- hello + the full state push (§15: discovery, not typing)
   SendHello();
   SendSymbols();
   SendPositions();
}

void FailConnect(string why)
{
   Print("ChronosBridge: ", why, " — retrying in ", reconnectSec, "s");
   CloseSocket();
}

//+------------------------------------------------------------------+
//| Supervision: heartbeat, reconnect, stale-connection detection      |
//+------------------------------------------------------------------+
void OnTimer()
{
   if(!connected)
   {
      // backoff 1,2,4,8... capped — the platform is always on (D50), the
      // terminal comes back to it
      static datetime nextTry = 0;
      if(TimeCurrent() >= nextTry)
      {
         Connect();
         if(!connected)
         {
            nextTry = TimeCurrent() + reconnectSec;
            reconnectSec = MathMin(reconnectSec * 2, ReconnectMaxSec);
         }
      }
      return;
   }

   ulong now = GetTickCount64();
   if(now - lastHeartbeatMs >= (ulong)heartbeatMs)
   {
      SendHeartbeat();
      lastHeartbeatMs = now;
   }
   // the platform sends no application-level pings we must answer, but a
   // silent socket half an hour old is dead: reconnect
   if(lastReadMs > 0 && now - lastReadMs > 3600000)
   {
      Print("ChronosBridge: socket silent too long, reconnecting");
      CloseSocket();
   }
}

//+------------------------------------------------------------------+
//| Inbound frames: read, decode, dispatch                            |
//+------------------------------------------------------------------+
void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam) {}

//--- poll the socket from OnTick (the EA's always-on hook) and the timer
void OnTick()
{
   PumpSocket();
   PushTickIfWatched(_Symbol);
}

void PumpSocket()
{
   if(!connected) return;
   while(true)
   {
      string msg = ReadWsFrame();
      if(msg == "") break;
      HandleMessage(msg);
   }
}

//+------------------------------------------------------------------+
//| Message handling                                                  |
//+------------------------------------------------------------------+
void HandleMessage(string msg)
{
   string type = JsonString(msg, "type");

   if(type == "hello_ok")
   {
      heartbeatMs = (int)MathMax(5, JsonNumber(msg, "heartbeat_s", HeartbeatSec)) * 1000;
      string watch = JsonRaw(msg, "watch");        // accepted; watch updates arrive as "watch"
      Print("ChronosBridge: session ok, heartbeat ", heartbeatMs / 1000, "s");
      return;
   }
   if(type == "heartbeat") return;

   if(type == "symbols_req")  { SendSymbols();   return; }
   if(type == "positions_req"){ SendPositions(); return; }

   if(type == "watch")
   {
      ParseWatchList(JsonRaw(msg, "symbols"));
      return;
   }

   if(type == "order")
   {
      HandleOrder(msg);
      return;
   }
   if(type == "err")
   {
      Print("ChronosBridge: platform error: ", JsonString(msg, "error"));
      return;
   }
   Print("ChronosBridge: unknown message type: ", type);
}

//+------------------------------------------------------------------+
//| The order path (§45.4): the relay's command becomes an MT5 order   |
//+------------------------------------------------------------------+
void HandleOrder(string msg)
{
   string cmdId = JsonString(msg, "cmd_id");
   string action = JsonString(msg, "action");

   if(action == "place")
   {
      string symbol = JsonString(msg, "symbol");
      string side = JsonString(msg, "side");
      double volume = JsonNumber(msg, "volume", 0.0);
      string orderType = JsonString(msg, "order_type");
      double limitPrice = JsonNumber(msg, "limit_price", 0.0);
      double stopPrice = JsonNumber(msg, "stop_price", 0.0);
      string clientId = JsonString(msg, "client_order_id");

      trade.SetExpertMagicNumber(0);
      trade.SetDeviationInPoints(20);

      bool ok = false;
      ulong ticket = 0;
      double fillPrice = 0.0;
      int retcode = 0;

      if(orderType == "market")
         ok = side == "buy" ? trade.Buy(volume, symbol, 0.0, 0, 0, "chronos:" + clientId)
                            : trade.Sell(volume, symbol, 0.0, 0, 0, "chronos:" + clientId);
      else if(orderType == "limit")
      {
         double price = limitPrice;
         ok = side == "buy" ? trade.BuyLimit(volume, price, symbol, 0, 0, ORDER_TIME_GTC, 0, "chronos:" + clientId)
                            : trade.SellLimit(volume, price, symbol, 0, 0, ORDER_TIME_GTC, 0, "chronos:" + clientId);
      }
      else if(orderType == "stop")
      {
         double price = stopPrice;
         ok = side == "buy" ? trade.BuyStop(volume, price, symbol, 0, 0, ORDER_TIME_GTC, 0, "chronos:" + clientId)
                            : trade.SellStop(volume, price, symbol, 0, 0, ORDER_TIME_GTC, 0, "chronos:" + clientId);
      }
      else
      {
         SendOrderAck(cmdId, false, 0, "unsupported order type " + orderType, "venue-rule");
         return;
      }

      uint result = trade.ResultRetcode();
      retcode = (int)result;
      ok = ok && (result == TRADE_RETCODE_DONE || result == TRADE_RETCODE_PLACED);
      ticket = trade.ResultOrder();
      fillPrice = trade.ResultPrice();
      if(ok && result == TRADE_RETCODE_DONE)
         SendOrderAckFilled(cmdId, ticket, volume, fillPrice, retcode);
      else
         SendOrderAck(cmdId, false, ticket, trade.ResultRetcodeDescription(), NormalizeRetcode(retcode));
      return;
   }

   if(action == "cancel")
   {
      string ticketStr = JsonString(msg, "ticket");
      ulong ticket = (ulong)StringToInteger(ticketStr);
      bool ok = trade.OrderDelete(ticket);
      SendOrderAck(cmdId, ok, ticket, ok ? "" : trade.ResultRetcodeDescription(),
                   NormalizeRetcode((int)trade.ResultRetcode()));
      return;
   }

   if(action == "close")
   {
      string symbol = JsonString(msg, "symbol");
      bool ok = CloseSymbol(symbol);
      SendOrderAck(cmdId, ok, 0, ok ? "" : "no position", ok ? "unknown" : "venue-rule");
      return;
   }

   SendOrderAck(cmdId, false, 0, "unknown action " + action, "venue-rule");
}

bool CloseSymbol(string symbol)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) != symbol) continue;
      long type = PositionGetInteger(POSITION_TYPE);
      double volume = PositionGetDouble(POSITION_VOLUME);
      if(type == POSITION_TYPE_BUY) return trade.Sell(volume, symbol, 0.0, 0, 0, "chronos:close");
      else                          return trade.Buy(volume, symbol, 0.0, 0, 0, "chronos:close");
   }
   return(false);
}

//+------------------------------------------------------------------+
//| Reports: symbols (§45.3), positions, ticks                        |
//+------------------------------------------------------------------+
void SendSymbols()
{
   // the terminal's own symbol truth — the platform's SymbolCache source
   string out = "{\"type\":\"symbols\",\"symbols\":[";
   int total = SymbolsTotal(false);
   int n = 0;
   for(int i = 0; i < total && n < 400; i++)     // cap the first push; the
   {                                             // platform asks again if it needs more
      string s = SymbolName(i, false);
      if(!SymbolInfoInteger(s, SYMBOL_EXIST)) continue;
      if(!SymbolSelect(s, true)) continue;

      double minVol = SymbolInfoDouble(s, SYMBOL_VOLUME_MIN);
      double step = SymbolInfoDouble(s, SYMBOL_VOLUME_STEP);
      double maxVol = SymbolInfoDouble(s, SYMBOL_VOLUME_MAX);
      double contract = SymbolInfoDouble(s, SYMBOL_TRADE_CONTRACT_SIZE);
      int digits = (int)SymbolInfoInteger(s, SYMBOL_DIGITS);
      long tradeMode = SymbolInfoInteger(s, SYMBOL_TRADE_MODE);

      if(n > 0) out += ",";
      out += "{\"mt5_symbol\":\"" + s + "\",\"platform_symbol\":\"" + s + "\""
           + ",\"contract_size\":" + DoubleToJson(contract)
           + ",\"volume_min\":" + DoubleToJson(minVol)
           + ",\"volume_step\":" + DoubleToJson(step)
           + ",\"volume_max\":" + DoubleToJson(maxVol)
           + ",\"digits\":" + IntegerToString(digits)
           + ",\"trade_allowed\":" + ((tradeMode != SYMBOL_TRADE_MODE_DISABLED) ? "true" : "false")
           + "}";
      n++;
   }
   out += "]}";
   SendWsText(out);
   lastSymbolsPush = TimeCurrent();
}

void SendPositions()
{
   string out = "{\"type\":\"positions\",\"positions\":[";
   for(int i = 0; i < PositionsTotal(); i++)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      string s = PositionGetString(POSITION_SYMBOL);
      long type = PositionGetInteger(POSITION_TYPE);
      double volume = PositionGetDouble(POSITION_VOLUME);
      double open = PositionGetDouble(POSITION_PRICE_OPEN);
      if(i > 0) out += ",";
      out += "{\"mt5_symbol\":\"" + s + "\",\"type\":\"" + (type == POSITION_TYPE_BUY ? "buy" : "sell")
           + "\",\"volume\":" + DoubleToJson(volume)
           + ",\"price_open\":" + DoubleToJson(open)
           + ",\"ticket\":" + IntegerToString((int)ticket) + "}";
   }
   out += "]}";
   SendWsText(out);
}

void OnTradeTransaction(const MqlTradeTransaction &trans,
                        const MqlTradeRequest &request,
                        const MqlTradeResult &result)
{
   // any position change reaches the platform in the same motion (§17.1's
   // spirit): trade event -> fresh report
   if(trans.type == TRADE_TRANSACTION_DEAL_ADD ||
      trans.type == TRADE_TRANSACTION_POSITION ||
      trans.type == TRADE_TRANSACTION_ORDER_DELETE)
      SendPositions();
}

void PushTickIfWatched(string symbol)
{
   for(int i = 0; i < ArraySize(watchedSymbols); i++)
   {
      if(watchedSymbols[i] != symbol) continue;
      MqlTick tick;
      if(!SymbolInfoTick(symbol, tick)) return;
      string out = "{\"type\":\"tick\",\"mt5_symbol\":\"" + symbol + "\""
                 + ",\"bid\":" + DoubleToJson(tick.bid)
                 + ",\"ask\":" + DoubleToJson(tick.ask)
                 + ",\"ts_ms\":" + IntegerToString((long)(tick.time_msc)) + "}";
      SendWsText(out);
      return;
   }
}

void ParseWatchList(string raw)
{
   // raw is like ["EURUSD","XAUUSD"] — the platform tells the EA which
   // symbols to stream; anything else stays quiet (§44.7's rate ceilings)
   ArrayResize(watchedSymbols, 0);
   int pos = 0;
   while(true)
   {
      int a = StringFind(raw, "\"", pos);
      if(a < 0) break;
      int b = StringFind(raw, "\"", a + 1);
      if(b < 0) break;
      string s = StringSubstr(raw, a + 1, b - a - 1);
      if(StringLen(s) > 0)
      {
         int n = ArraySize(watchedSymbols);
         ArrayResize(watchedSymbols, n + 1);
         watchedSymbols[n] = s;
         SymbolSelect(s, true);
      }
      pos = b + 1;
   }
}

//+------------------------------------------------------------------+
//| Outbound envelopes                                                |
//+------------------------------------------------------------------+
void SendHello()
{
   string hello = "{\"type\":\"hello\",\"terminal_id\":" + IntegerToString(TerminalId)
                + ",\"token\":\"" + TerminalToken + "\""
                + ",\"machine\":{\"fingerprint\":\"" + MachineFingerprint() + "\""
                + ",\"name\":\"" + AccountInfoString(ACCOUNT_COMPANY) + "\""
                + ",\"agent_version\":\"0.1\"}"
                + ",\"server\":\"" + AccountInfoString(ACCOUNT_SERVER) + "\""
                + ",\"login\":\"" + IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)) + "\"}";
   SendWsText(hello);
}

string MachineFingerprint()
{
   // stable per terminal install: account + company + build
   return IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)) + "@"
        + AccountInfoString(ACCOUNT_SERVER);
}

void SendHeartbeat()
{
   SendWsText("{\"type\":\"heartbeat\",\"ts\":" + IntegerToString((long)TimeTradeServer()) + "}");
}

void SendOrderAck(string cmdId, bool ok, ulong ticket, string error, string normalized)
{
   string out = "{\"type\":\"order_ack\",\"ref\":\"" + cmdId + "\",\"ok\":" + (ok ? "true" : "false")
              + ",\"ticket\":" + IntegerToString((int)ticket)
              + ",\"status\":\"" + (ok ? "done" : "rejected") + "\""
              + ",\"error\":\"" + EscapeJson(error) + "\""
              + ",\"normalized\":\"" + normalized + "\"}";
   SendWsText(out);
}

void SendOrderAckFilled(string cmdId, ulong ticket, double qty, double price, int retcode)
{
   string out = "{\"type\":\"order_ack\",\"ref\":\"" + cmdId + "\",\"ok\":true"
              + ",\"ticket\":\"" + IntegerToString((int)ticket) + "\""
              + ",\"status\":\"filled\""
              + ",\"fill\":{\"qty\":" + DoubleToJson(qty) + ",\"price\":" + DoubleToJson(price) + "}"
              + ",\"retcode\":" + IntegerToString(retcode) + "}";
   SendWsText(out);
}

//+------------------------------------------------------------------+
//| §45.15's taxonomy: MT5 retcodes -> the platform's vocabulary      |
//+------------------------------------------------------------------+
string NormalizeRetcode(int retcode)
{
   switch(retcode)
   {
      case TRADE_RETCODE_MARKET_CLOSED:   return "market-closed";
      case TRADE_RETCODE_INVALID:
      case TRADE_RETCODE_INVALID_PRICE:
      case TRADE_RETCODE_INVALID_STOPS:   return "invalid-price";
      case TRADE_RETCODE_INVALID_VOLUME:  return "invalid-size";
      case TRADE_RETCODE_NO_MONEY:        return "insufficient-margin";
      case TRADE_RETCODE_TOO_MANY_REQUESTS:
      case TRADE_RETCODE_TOO_MANY_ORDERS: return "rate-limited";
      case TRADE_RETCODE_CONNECTION:      return "auth-expired";
      case TRADE_RETCODE_DONE:
      case TRADE_RETCODE_PLACED:          return "";
      default:                            return "venue-rule";
   }
}

//+------------------------------------------------------------------+
//| JSON: minimal flat-object helpers (the protocol's shapes are flat)|
//+------------------------------------------------------------------+
string JsonString(string json, string key)
{
   string raw = JsonRaw(json, key);
   StringReplace(raw, "\\\"", "\"");
   return(raw);
}

string JsonRaw(string json, string key)
{
   string needle = "\"" + key + "\"";
   int p = StringFind(json, needle);
   if(p < 0) return("");
   int colon = StringFind(json, ":", p + StringLen(needle));
   if(colon < 0) return("");
   int start = colon + 1;
   while(start < StringLen(json) && StringGetCharacter(json, start) == ' ') start++;
   if(StringGetCharacter(json, start) == '"')
   {
      int end = start + 1;
      while(end < StringLen(json))
      {
         if(StringGetCharacter(json, end) == '"' &&
            StringGetCharacter(json, end - 1) != '\\') break;
         end++;
      }
      return(StringSubstr(json, start + 1, end - start - 1));
   }
   int end2 = start;
   while(end2 < StringLen(json))
   {
      ushort c = StringGetCharacter(json, end2);
      if(c == ',' || c == '}' || c == ']') break;
      end2++;
   }
   return(StringSubstr(json, start, end2 - start));
}

double JsonNumber(string json, string key, double fallback)
{
   string raw = JsonRaw(json, key);
   if(raw == "" || raw == "null") return(fallback);
   return(StringToDouble(raw));
}

string DoubleToJson(double v)
{
   // shortest honest form; MQL has no %g, so trim trailing zeros
   string s = DoubleToString(v, 8);
   int dot = StringFind(s, ".");
   if(dot >= 0)
   {
      int end = StringLen(s);
      while(end > dot + 1 && StringGetCharacter(s, end - 1) == '0') end--;
      if(end > dot + 1) s = StringSubstr(s, 0, end);
      else             s = StringSubstr(s, 0, dot);
   }
   return(s);
}

string EscapeJson(string s)
{
   string out = s;
   StringReplace(out, "\"", "'");
   StringReplace(out, "\\", "/");
   return(out);
}

//+------------------------------------------------------------------+
//| WebSocket framing: client frames MUST be masked (RFC 6455)        |
//+------------------------------------------------------------------+
bool SendWsText(string payload)
{
   if(!connected || sock == INVALID_HANDLE) return(false);
   int len = StringLen(payload);
   uchar body[];
   ArrayResize(body, len);
   for(int i = 0; i < len; i++) body[i] = (uchar)StringGetCharacter(payload, i);

   int headerLen = 2;
   if(len > 125 && len <= 0xFFFF) headerLen = 4;
   else if(len > 0xFFFF)          headerLen = 10;

   uchar mask[4];
   for(int i = 0; i < 4; i++) mask[i] = (uchar)MathRand();

   uchar frame[];
   int total = headerLen + 4 + len;
   ArrayResize(frame, total);
   frame[0] = 0x81;                             // FIN + text opcode
   if(len <= 125)                               frame[1] = (uchar)(0x80 | len);
   else if(len <= 0xFFFF) { frame[1] = 0x80 | 126; frame[2] = (uchar)(len >> 8); frame[3] = (uchar)(len & 0xFF); }
   else                   { frame[1] = 0x80 | 127; /* 64-bit length: MT5 payloads never reach here */ }

   for(int i = 0; i < 4; i++) frame[headerLen + i] = mask[i];
   for(int i = 0; i < len; i++) frame[headerLen + 4 + i] = body[i] ^ mask[i % 4];

   uint sent = SocketWrite(sock, frame, total);
   return(sent == (uint)total);
}

//--- one decoded text frame, or "" when the socket is quiet
string ReadWsFrame()
{
   uchar header[2];
   uint got = SocketReadRaw(header, 2, 0);
   if(got < 2) return("");
   lastReadMs = GetTickCount64();

   bool fin  = (header[0] & 0x80) != 0;
   int opcode = header[0] & 0x0F;
   bool masked = (header[1] & 0x80) != 0;
   int len = header[1] & 0x7F;
   uchar mask[4];

   if(len == 126)
   {
      uchar ext[2];
      if(SocketReadRaw(ext, 2, 100) < 2) return("");
      len = (ext[0] << 8) | ext[1];
   }
   else if(len == 127)
   {
      uchar ext[8];
      if(SocketReadRaw(ext, 8, 100) < 8) return("");
      len = 0;
      for(int i = 0; i < 8; i++) len = len * 256 + ext[i];   // practical cap: 2^31
   }
   if(len > 1 << 20) { CloseSocket(); return(""); }          // 1 MiB guard

   if(masked && SocketReadRaw(mask, 4, 100) < 4) return("");

   uchar body[];
   ArrayResize(body, len);
   if(SocketReadRaw(body, len, 500) < (uint)len) return("");

   if(masked) for(int i = 0; i < len; i++) body[i] ^= mask[i % 4];

   if(opcode == 0x8) { CloseSocket(); return(""); }           // close
   if(opcode == 0x9)                                           // ping -> pong
   {
      // pong: same payload, opcode 0xA, masked
      string ignored = "";
      SendWsControl(0xA, body, len);
      return(ignored);
   }
   if(opcode != 0x1) return("");                               // text only

   string out = "";
   for(int i = 0; i < len; i++) out += ShortToString(body[i]);
   return(out);
}

void SendWsControl(int opcode, uchar &body[], int len)
{
   uchar mask[4];
   for(int i = 0; i < 4; i++) mask[i] = (uchar)MathRand();
   uchar frame[];
   ArrayResize(frame, 2 + 4 + len);
   frame[0] = (uchar)(0x80 | opcode);
   frame[1] = (uchar)(0x80 | len);
   for(int i = 0; i < 4; i++) frame[2 + i] = mask[i];
   for(int i = 0; i < len; i++) frame[6 + i] = body[i] ^ mask[i % 4];
   SocketWrite(sock, frame, 2 + 4 + len);
}

//+------------------------------------------------------------------+
//| Socket helpers                                                    |
//+------------------------------------------------------------------+
uint SocketReadRaw(uchar &buffer[], int want, int timeoutMs)
{
   // SocketRead(socket, buffer, maxlen, startindex, timeout_ms) returns 0
   // on timeout — loop only for partial reads
   int have = 0;
   while(have < want)
   {
      uint got = SocketRead(sock, buffer, want - have, have, timeoutMs);
      if(got == 0) break;
      have += got;
   }
   return((uint)have);
}

bool SocketSendString(string s)
{
   uchar buf[];
   int len = StringLen(s);
   ArrayResize(buf, len);
   for(int i = 0; i < len; i++) buf[i] = (uchar)StringGetCharacter(s, i);
   return(SocketWrite(sock, buf, len) == (uint)len);
}

string SocketReadString(int timeoutMs)
{
   uchar buf[512];
   uint got = SocketReadRaw(buf, 512, timeoutMs);
   if(got == 0) return("");
   string out = "";
   for(uint i = 0; i < got; i++) out += ShortToString(buf[i]);
   return(out);
}

void CloseSocket()
{
   if(sock != INVALID_HANDLE) SocketClose(sock);
   sock = INVALID_HANDLE;
   connected = false;
}

//+------------------------------------------------------------------+
//| Base64 (the WebSocket handshake key)                              |
//+------------------------------------------------------------------+
string Base64Encode(const uchar &data[], int len)
{
   static const string table = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
   string out = "";
   for(int i = 0; i < len; i += 3)
   {
      int b0 = data[i];
      int b1 = (i + 1 < len) ? data[i + 1] : 0;
      int b2 = (i + 2 < len) ? data[i + 2] : 0;
      out += StringSubstr(table, (b0 >> 2) & 0x3F, 1);
      out += StringSubstr(table, ((b0 & 0x03) << 4) | ((b1 >> 4) & 0x0F), 1);
      out += (i + 1 < len) ? StringSubstr(table, ((b1 & 0x0F) << 2) | ((b2 >> 6) & 0x03), 1) : "=";
      out += (i + 2 < len) ? StringSubstr(table, b2 & 0x3F, 1) : "=";
   }
   return(out);
}
//+------------------------------------------------------------------+
