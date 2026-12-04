//+------------------------------------------------------------------+
//|                                              EmporionChronos.mq4 |
//|          Chronos Bridge EA for MetaTrader 4 (Emporion-Chronos v3) |
//+------------------------------------------------------------------+
//| INSTALLATION                                                     |
//|   1. Copy this file to <Data Folder>\MQL4\Experts\EmporionChronos.mq4 |
//|      (File > Open Data Folder in the terminal).                  |
//|   2. IMPORTANT — whitelist the bridge URL (WebRequest can only   |
//|      reach whitelisted URLs):                                    |
//|      Tools > Options > Expert Advisors > check                   |
//|      "Allow WebRequest for listed URL" and add the host of       |
//|      InpBridgeUrl, e.g.  http://localhost:8000                   |
//|   3. Compile in MetaEditor (F7) — no external includes needed:   |
//|      the EA ships its own minimal JSON parser.                   |
//|   4. Attach to ANY chart; enable "Allow live trading" if the     |
//|      account requires it (AutoTrading button on).                |
//|   5. Set InpToken to the backend's settings.bridge_token         |
//|      (EMPORION_BRIDGE_TOKEN env var). Leave empty only for       |
//|      localhost development.                                      |
//|                                                                  |
//| PROTOCOL (see backend/app/bridges/README.md) — identical to the  |
//| MT5 EA except for the MQL4 trade API:                            |
//|   OnTimer (every InpPollMs):                                     |
//|     POST {url}/poll  {account_ref}  -> commands[]                |
//|     execute via OrderSend / OrderModify / OrderClose (partial    |
//|     close = OrderClose with a reduced lots parameter) /          |
//|     OrderDelete (pending cancel) / close-all loop                |
//|     POST {url}/ack   {request_id, ok, ticket, retcode, detail}   |
//|     POST {url}/events account + positions (open market orders)   |
//|                  + orders (pending) + closed-trade deals.        |
//|   MQL4 has no OnTradeTransaction — events are purely poll-based. |
//|   All timestamps are TimeGMT() (UTC).  All prices are ABSOLUTE   |
//|   (never points).  Volumes are LOTS.                             |
//|                                                                  |
//| MT4 NUANCES                                                      |
//|   * Netting assumption: the bridge tracks one netted position    |
//|     per symbol (the classic MT4 statement view).  On hedging     |
//|     MT4 brokers several tickets per symbol can exist — every     |
//|     ticket is mirrored individually, but copy/sizing logic       |
//|     should assume netted semantics.                              |
//|   * Partial close: OrderClose(ticket, lots, ...) — on most       |
//|     brokers the REMAINDER receives a new ticket (comment         |
//|     "from #<old>").  The EA reports the new ticket in the ack    |
//|     detail and the next positions event carries it.              |
//|   * CLOSE with the ticket of a PENDING order cancels the order.  |
//|   * CLOSE_ALL closes the EA's own orders only (magic filter).    |
//|                                                                  |
//| RECONNECT/BACKOFF: on WebRequest failure the EA skips cycles     |
//| (fail_streak * poll interval, capped at 20 cycles).              |
//+------------------------------------------------------------------+
#property copyright   "Emporion-Chronos v3"
#property link        "https://github.com/emporion-chronos"
#property version     "3.00"
#property description "Chronos Bridge: connects this MetaTrader 4 terminal to the"
#property description "Emporion-Chronos backend via HTTP+JSON polling (own bridge,"
#property description "no third-party MT4 bridge)."
#property strict

//--- inputs ---------------------------------------------------------------
input string InpBridgeUrl    = "http://localhost:8000/bridges/mt4/v1"; // Bridge base URL
input string InpToken        = "";        // Shared token (settings.bridge_token)
input int    InpPollMs       = 250;       // Poll interval (ms)
input string InpSymbolSuffix = "";        // Broker symbol suffix (e.g. ".m", ".r")
input int    InpMagic        = 777001;    // Magic number for EA orders
input int    InpTimeoutMs    = 5000;      // WebRequest timeout (ms)
input int    InpSlippage     = 20;        // Max slippage (points)

//--- constants ------------------------------------------------------------
#define CHRONOS_MAX_DEPTH    32           // JSON parser nesting guard
#define CHRONOS_REHELLO_SEC  300          // re-hello at most every 5 minutes

//--- globals --------------------------------------------------------------
string   g_base_url     = "";             // InpBridgeUrl without trailing '/'
int      g_poll_ms      = 250;            // server-adjustable poll interval
int      g_skip_cycles  = 0;              // backoff: cycles to skip
int      g_fail_streak  = 0;              // consecutive WebRequest failures
datetime g_last_hello   = 0;              // last successful hello (UTC)
datetime g_last_deal_flush = 0;           // closed trades flushed up to here
bool     g_json_warned  = false;          // log malformed payloads once

//+------------------------------------------------------------------+
//| Minimal JSON parser — flat key/value store with dot-joined paths  |
//| (identical to the MQL5 EA version; no external includes)         |
//+------------------------------------------------------------------+
class CChronosJson
  {
private:
   string            m_keys[];
   string            m_vals[];
   int               m_n;
   string            m_src;
   int               m_pos;
   int               m_len;

   ushort            Cur(void)
     {
      if(m_pos < m_len)
         return StringGetCharacter(m_src, m_pos);
      return 0;
     }
   void              SkipWs(void)
     {
      while(m_pos < m_len)
        {
         ushort c = Cur();
         if(c == ' ' || c == '\t' || c == '\n' || c == '\r')
            m_pos++;
         else
            break;
        }
     }
   bool              Eat(ushort c)
     {
      SkipWs();
      if(Cur() == c)
        {
         m_pos++;
         return true;
        }
      return false;
     }
   string            ParseString(void)
     {
      string out = "";
      if(Cur() != '"')
         return out;
      m_pos++;
      while(m_pos < m_len)
        {
         ushort c = StringGetCharacter(m_src, m_pos);
         m_pos++;
         if(c == '"')
            return out;
         if(c == '\\' && m_pos < m_len)
           {
            ushort e = StringGetCharacter(m_src, m_pos);
            m_pos++;
            if(e == 'n')
               out += "\n";
            else if(e == 't')
               out += "\t";
            else if(e == 'r')
               out += "\r";
            else if(e == 'b')
               out += CharToString(8);
            else if(e == 'f')
               out += CharToString(12);
            else if(e == '"')
               out += "\"";
            else if(e == '\\')
               out += "\\";
            else if(e == '/')
               out += "/";
            else if(e == 'u' && m_pos + 4 <= m_len)
              {
               string hex = StringSubstr(m_src, m_pos, 4);
               m_pos += 4;
               out += ShortToString(HexToShort(hex));
              }
            else
               out += ShortToString(e);
           }
         else
            out += ShortToString(c);
        }
      return out; // unterminated — tolerate
     }
   ushort            HexToShort(const string hex)
     {
      int v = 0;
      for(int i = 0; i < StringLen(hex); i++)
        {
         ushort c = StringGetCharacter(hex, i);
         int d = 0;
         if(c >= '0' && c <= '9')
            d = c - '0';
         else if(c >= 'a' && c <= 'f')
            d = 10 + c - 'a';
         else if(c >= 'A' && c <= 'F')
            d = 10 + c - 'A';
         v = (v << 4) | d;
        }
      return (ushort)v;
     }
   string            ParseNumber(void)
     {
      string out = "";
      while(m_pos < m_len)
        {
         ushort c = Cur();
         if((c >= '0' && c <= '9') || c == '-' || c == '+' || c == '.' ||
            c == 'e' || c == 'E')
           {
            out += ShortToString(c);
            m_pos++;
           }
         else
            break;
        }
      return out;
     }
   bool              ParseValue(const string path, const int depth)
     {
      if(depth > CHRONOS_MAX_DEPTH)
         return false;
      SkipWs();
      ushort c = Cur();
      if(c == '{')
        {
         m_pos++;
         if(Eat('}'))
            return true;
         while(m_pos < m_len)
           {
            SkipWs();
            if(Cur() != '"')
               return false;
            string key = ParseString();
            if(!Eat(':'))
               return false;
            string child = (path == "") ? key : path + "." + key;
            if(!ParseValue(child, depth + 1))
               return false;
            if(Eat(','))
               continue;
            if(Eat('}'))
               return true;
            return false;
           }
         return false;
        }
      if(c == '[')
        {
         m_pos++;
         if(Eat(']'))
            return true;
         int idx = 0;
         while(m_pos < m_len)
           {
            string child = (path == "") ? IntegerToString(idx)
                                        : path + "." + IntegerToString(idx);
            if(!ParseValue(child, depth + 1))
               return false;
            idx++;
            if(Eat(','))
               continue;
            if(Eat(']'))
               return true;
            return false;
           }
         return false;
        }
      if(c == '"')
        {
         string v = ParseString();
         Add(path, v);
         return true;
        }
      if(c == 't')
        {
         if(StringSubstr(m_src, m_pos, 4) == "true")
           {
            m_pos += 4;
            Add(path, "true");
            return true;
           }
         return false;
        }
      if(c == 'f')
        {
         if(StringSubstr(m_src, m_pos, 5) == "false")
           {
            m_pos += 5;
            Add(path, "false");
            return true;
           }
         return false;
        }
      if(c == 'n')
        {
         if(StringSubstr(m_src, m_pos, 4) == "null")
           {
            m_pos += 4;
            Add(path, "null");
            return true;
           }
         return false;
        }
      string num = ParseNumber();
      if(num == "")
         return false;
      Add(path, num);
      return true;
     }
   void              Add(const string key, const string val)
     {
      if(m_n >= ArraySize(m_keys))
        {
         int cap = ArraySize(m_keys) * 2;
         if(cap < 64)
            cap = 64;
         ArrayResize(m_keys, cap);
         ArrayResize(m_vals, cap);
        }
      m_keys[m_n] = key;
      m_vals[m_n] = val;
      m_n++;
     }

public:
                     CChronosJson(void)
     {
      m_n = 0;
      m_pos = 0;
      m_len = 0;
      ArrayResize(m_keys, 0);
      ArrayResize(m_vals, 0);
     }
   bool              Parse(const string src)
     {
      m_src = src;
      m_len = StringLen(src);
      m_pos = 0;
      m_n = 0;
      if(m_len == 0)
         return false;
      return ParseValue("", 0);
     }
   string            Get(const string path, const string def = "") const
     {
      for(int i = 0; i < m_n; i++)
         if(m_keys[i] == path)
            return m_vals[i];
      return def;
     }
   double            GetNum(const string path, const double def = 0.0) const
     {
      string v = Get(path, "");
      if(v == "" || v == "null")
         return def;
      return StringToDouble(v);
     }
   bool              GetBool(const string path, const bool def = false) const
     {
      string v = Get(path, "");
      if(v == "true")
         return true;
      if(v == "false")
         return false;
      return def;
     }
   int               Count(const string path) const
     {
      int best = 0;
      string prefix = path + ".";
      int plen = StringLen(prefix);
      for(int i = 0; i < m_n; i++)
        {
         if(StringLen(m_keys[i]) <= plen)
            continue;
         if(StringSubstr(m_keys[i], 0, plen) != prefix)
            continue;
         string rest = StringSubstr(m_keys[i], plen);
         int dot = StringFind(rest, ".");
         if(dot > 0)
            rest = StringSubstr(rest, 0, dot);
         int idx = (int)StringToInteger(rest);
         if(idx + 1 > best)
            best = idx + 1;
        }
      return best;
     }
   int               Size(void) const
     {
      return m_n;
     }
  };

//+------------------------------------------------------------------+
//| JSON building helpers                                             |
//+------------------------------------------------------------------+
string JsonEscape(const string s)
  {
   string out = "";
   int n = StringLen(s);
   for(int i = 0; i < n; i++)
     {
      ushort c = StringGetCharacter(s, i);
      if(c == '"')
         out += "\\\"";
      else if(c == '\\')
         out += "\\\\";
      else if(c == '\n')
         out += "\\n";
      else if(c == '\r')
         out += "\\r";
      else if(c == '\t')
         out += "\\t";
      else if(c < 32)
         out += " ";
      else
         out += ShortToString(c);
     }
   return out;
  }
string JNum(const double v, const int digits = 8)
  {
   return DoubleToString(v, digits);
  }
string IsoUtc(const datetime t)
  {
   string s = TimeToString(t, TIME_DATE | TIME_SECONDS); // "YYYY.MM.DD HH:MM:SS"
   string out = "";
   int n = StringLen(s);
   for(int i = 0; i < n; i++)
     {
      ushort c = StringGetCharacter(s, i);
      if(c == '.')
         out += "-";
      else if(c == ' ')
         out += "T";
      else
         out += ShortToString(c);
     }
   return out + "Z";
  }

//+------------------------------------------------------------------+
//| Symbol mapping: bridge "EURUSD" <-> terminal "EURUSD.m"           |
//+------------------------------------------------------------------+
string BridgeToTerminal(const string bridge_symbol)
  {
   if(StringLen(InpSymbolSuffix) == 0)
      return bridge_symbol;
   return bridge_symbol + InpSymbolSuffix;
  }
string TerminalToBridge(const string terminal_symbol)
  {
   int slen = StringLen(InpSymbolSuffix);
   if(slen == 0)
      return terminal_symbol;
   int tlen = StringLen(terminal_symbol);
   if(tlen > slen &&
      StringSubstr(terminal_symbol, tlen - slen, slen) == InpSymbolSuffix)
      return StringSubstr(terminal_symbol, 0, tlen - slen);
   return terminal_symbol;
  }

//+------------------------------------------------------------------+
//| HTTP POST (JSON) with X-Chronos-Token auth                        |
//+------------------------------------------------------------------+
bool HttpPost(const string url, const string body, string &response, int &status)
  {
   char data[];
   char result_data[];
   string result_headers = "";
   int len = StringToCharArray(body, data, 0, WHOLE_ARRAY, CP_UTF8);
   if(len > 0)
      ArrayResize(data, len - 1); // strip the NUL terminator
   string headers = "Content-Type: application/json\r\n";
   if(StringLen(InpToken) > 0)
      headers += "X-Chronos-Token: " + InpToken + "\r\n";
   ResetLastError();
   status = WebRequest("POST", url, headers, InpTimeoutMs, data, result_data,
                       result_headers);
   if(status == -1)
     {
      int err = GetLastError();
      PrintFormat("Chronos: WebRequest error %d to %s — whitelist the URL in "
                  "Tools > Options > Expert Advisors > 'Allow WebRequest for "
                  "listed URL'", err, url);
      response = "";
      return false;
     }
   response = CharArrayToString(result_data, 0, WHOLE_ARRAY, CP_UTF8);
   return (status >= 200 && status < 300);
  }

//+------------------------------------------------------------------+
//| Volume normalisation (lots) to the symbol's constraints          |
//+------------------------------------------------------------------+
double NormalizeVolume(const string sym, const double volume)
  {
   double step = MarketInfo(sym, MODE_LOTSTEP);
   double vmin = MarketInfo(sym, MODE_MINLOT);
   double vmax = MarketInfo(sym, MODE_MAXLOT);
   if(step <= 0.0)
      step = 0.01;
   double v = MathRound(volume / step) * step;
   if(v < vmin)
      v = vmin;
   if(vmax > 0.0 && v > vmax)
      v = vmax;
   return NormalizeDouble(v, 8);
  }

//+------------------------------------------------------------------+
//| Command execution (MQL4 classic trade API)                        |
//+------------------------------------------------------------------+
void SendAck(const string request_id, const bool ok, const int ticket,
             const int retcode, const string detail, const double price,
             const double volume)
  {
   string body = "{\"request_id\":\"" + JsonEscape(request_id) + "\"" +
                 ",\"ok\":" + (ok ? "true" : "false") +
                 ",\"ticket\":\"" + IntegerToString(ticket) + "\"" +
                 ",\"retcode\":" + IntegerToString(retcode) +
                 ",\"detail\":\"" + JsonEscape(detail) + "\"" +
                 ",\"price\":" + JNum(price) +
                 ",\"volume\":" + JNum(volume, 2) + "}";
   string resp = "";
   int status = 0;
   if(!HttpPost(g_base_url + "/ack", body, resp, status))
      PrintFormat("Chronos: ack POST failed (HTTP %d) for %s", status, request_id);
  }

//--- OPEN: market / limit / stop with absolute SL/TP (volume in lots)
void ExecOpen(CChronosJson &j, const string p, const string request_id)
  {
   string bridge_symbol = j.Get(p + "symbol");
   string side = j.Get(p + "side", "buy");
   string otype = j.Get(p + "order_type", "market");
   double volume = j.GetNum(p + "volume");
   double price = j.GetNum(p + "price");
   double sl = j.GetNum(p + "sl");
   double tp = j.GetNum(p + "tp");
   string coid = j.Get(p + "client_order_id");
   string comment = j.Get(p + "comment");
   string sym = BridgeToTerminal(bridge_symbol);

   if(MarketInfo(sym, MODE_POINT) <= 0.0)
     {
      SendAck(request_id, false, 0, 10013, "unknown symbol " + sym, 0, 0);
      return;
     }
   volume = NormalizeVolume(sym, volume);
   RefreshRates();
   bool is_buy = (side == "buy");
   int cmd = -1;
   double use_price = 0.0;

   if(otype == "market")
     {
      cmd = is_buy ? OP_BUY : OP_SELL;
      use_price = is_buy ? MarketInfo(sym, MODE_ASK) : MarketInfo(sym, MODE_BID);
     }
   else if(otype == "limit")
     {
      cmd = is_buy ? OP_BUYLIMIT : OP_SELLLIMIT;
      use_price = price;
     }
   else if(otype == "stop")
     {
      cmd = is_buy ? OP_BUYSTOP : OP_SELLSTOP;
      use_price = price;
     }
   else
     {
      SendAck(request_id, false, 0, 10013, "bad order_type '" + otype + "'", 0, 0);
      return;
     }
   if(use_price <= 0.0 && cmd != -1)
     {
      SendAck(request_id, false, 0, 10013, "missing price", 0, 0);
      return;
     }
   string use_comment = StringLen(coid) > 0 ? StringSubstr(coid, 0, 31)
                                            : StringSubstr(comment, 0, 31);
   int ticket = OrderSend(sym, cmd, volume, use_price, InpSlippage, sl, tp,
                          use_comment, InpMagic, 0, clrNONE);
   if(ticket < 0)
     {
      int err = GetLastError();
      PrintFormat("Chronos: OPEN OrderSend failed error=%d", err);
      SendAck(request_id, false, 0, err, "OrderSend error " + IntegerToString(err),
              0, 0);
      return;
     }
   bool ok = true;
   double filled = volume;
   if(cmd == OP_BUY || cmd == OP_SELL)
     {
      // market: the order IS the position in MT4
      filled = volume;
     }
   PrintFormat("Chronos: OPEN %s %s %.2f -> ticket %d", side, sym, volume, ticket);
   SendAck(request_id, ok, ticket, 10009,
           (cmd == OP_BUY || cmd == OP_SELL) ? "filled" : "pending placed",
           use_price, filled);
  }

//--- MODIFY: SL/TP of a market order (or pending order)
void ExecModify(CChronosJson &j, const string p, const string request_id)
  {
   int ticket = (int)StringToInteger(j.Get(p + "ticket"));
   double sl = j.GetNum(p + "sl", -1.0);   // -1 = not provided (keep current)
   double tp = j.GetNum(p + "tp", -1.0);
   if(ticket <= 0 || !OrderSelect(ticket, SELECT_BY_TICKET))
     {
      SendAck(request_id, false, ticket, 10036, "ticket not found", 0, 0);
      return;
     }
   double cur_price = OrderOpenPrice();    // pending: keep entry price
   double cur_sl = OrderStopLoss();
   double cur_tp = OrderTakeProfit();
   double new_sl = (sl < 0.0) ? cur_sl : sl;
   double new_tp = (tp < 0.0) ? cur_tp : tp;
   RefreshRates();
   if(!OrderModify(ticket, cur_price, new_sl, new_tp, OrderExpiration(), clrNONE))
     {
      int err = GetLastError();
      SendAck(request_id, false, ticket, err,
              "OrderModify error " + IntegerToString(err), 0, 0);
      return;
     }
   SendAck(request_id, true, ticket, 10009, "sl/tp modified", 0, 0);
  }

//--- CLOSE: full close of a market order (or OrderDelete for pending)
void ExecClose(CChronosJson &j, const string p, const string request_id)
  {
   int ticket = (int)StringToInteger(j.Get(p + "ticket"));
   if(ticket <= 0 || !OrderSelect(ticket, SELECT_BY_TICKET))
     {
      SendAck(request_id, false, ticket, 10036, "ticket not found", 0, 0);
      return;
     }
   if(OrderCloseTime() > 0)
     {
      SendAck(request_id, false, ticket, 10036, "already closed", 0, 0);
      return;
     }
   int otype = OrderType();
   if(otype != OP_BUY && otype != OP_SELL)
     {
      // pending order -> cancel
      if(!OrderDelete(ticket, clrNONE))
        {
         int err = GetLastError();
         SendAck(request_id, false, ticket, err,
                 "OrderDelete error " + IntegerToString(err), 0, 0);
         return;
        }
      SendAck(request_id, true, ticket, 10009, "pending order canceled", 0, 0);
      return;
     }
   CloseOrderVolume(ticket, OrderLots(), request_id, "close");
  }

//--- CLOSE_PARTIAL: OrderClose with a reduced lots parameter
void ExecClosePartial(CChronosJson &j, const string p, const string request_id)
  {
   int ticket = (int)StringToInteger(j.Get(p + "ticket"));
   double close_volume = j.GetNum(p + "close_volume");
   if(ticket <= 0 || !OrderSelect(ticket, SELECT_BY_TICKET))
     {
      SendAck(request_id, false, ticket, 10036, "ticket not found", 0, 0);
      return;
     }
   if(OrderCloseTime() > 0 || (OrderType() != OP_BUY && OrderType() != OP_SELL))
     {
      SendAck(request_id, false, ticket, 10036, "not an open market order", 0, 0);
      return;
     }
   string sym = OrderSymbol();
   close_volume = NormalizeVolume(sym, close_volume);
   if(close_volume >= OrderLots())
     {
      CloseOrderVolume(ticket, OrderLots(), request_id, "close (>= full lots)");
      return;
     }
   CloseOrderVolume(ticket, close_volume, request_id, "partial close");
  }

//--- close `lots` of a selected market order; detects the remainder ticket
void CloseOrderVolume(const int ticket, const double lots,
                      const string request_id, const string what)
  {
   if(!OrderSelect(ticket, SELECT_BY_TICKET))
     {
      SendAck(request_id, false, ticket, 10036, "ticket not found", 0, 0);
      return;
     }
   string sym = OrderSymbol();
   int otype = OrderType();
   RefreshRates();
   double close_price = (otype == OP_BUY) ? MarketInfo(sym, MODE_BID)
                                          : MarketInfo(sym, MODE_ASK);
   if(!OrderClose(ticket, lots, close_price, InpSlippage, clrNONE))
     {
      int err = GetLastError();
      PrintFormat("Chronos: %s OrderClose failed error=%d", what, err);
      SendAck(request_id, false, ticket, err,
              "OrderClose error " + IntegerToString(err), 0, 0);
      return;
     }
   // MT4 nuance: partial close gives the REMAINDER a new ticket
   // (broker comment "from #<old>") — find it so the server stays in sync.
   int remainder_ticket = 0;
   double remainder_lots = 0.0;
   string marker = "from #" + IntegerToString(ticket);
   for(int i = OrdersTotal() - 1; i >= 0; i--)
     {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES))
         continue;
      if(OrderSymbol() != sym || OrderMagicNumber() != InpMagic)
         continue;
      if(OrderType() != OP_BUY && OrderType() != OP_SELL)
         continue;
      if(StringFind(OrderComment(), marker) >= 0)
        {
         remainder_ticket = OrderTicket();
         remainder_lots = OrderLots();
         break;
        }
     }
   string detail = what;
   if(remainder_ticket > 0)
      detail = what + "; remainder ticket " + IntegerToString(remainder_ticket) +
               " lots " + DoubleToString(remainder_lots, 2);
   else if(what == "partial close")
      detail = what + "; remainder keeps ticket (netting broker)";
   PrintFormat("Chronos: %s ticket %d lots %.2f (%s)", what, ticket, lots, detail);
   SendAck(request_id, true, remainder_ticket > 0 ? remainder_ticket : ticket,
           10009, detail, close_price, lots);
  }

//--- CLOSE_ALL: close every EA-owned (magic) market order + pending
void ExecCloseAll(const string request_id)
  {
   int closed = 0;
   for(int i = OrdersTotal() - 1; i >= 0; i--)
     {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES))
         continue;
      if(OrderMagicNumber() != InpMagic)
         continue;                                   // never touch foreign trades
      int ticket = OrderTicket();
      int otype = OrderType();
      if(otype == OP_BUY || otype == OP_SELL)
        {
         CloseOrderVolume(ticket, OrderLots(), request_id, "close_all");
         closed++;
        }
      else
        {
         RefreshRates();
         if(OrderDelete(ticket, clrNONE))
            closed++;
        }
     }
   SendAck(request_id, true, 0, 10009,
           "closed " + IntegerToString(closed) + " orders", 0, 0);
  }

//--- dispatch one command from the poll payload (index idx)
void ExecuteCommand(CChronosJson &j, const int idx)
  {
   string p = "commands." + IntegerToString(idx) + ".";
   string request_id = j.Get(p + "request_id");
   string action = j.Get(p + "action");
   PrintFormat("Chronos: command %s %s", action, request_id);

   if(action == "PING" || action == "SYNC")
     {
      SendAck(request_id, true, 0, 10009, action + " ok", 0, 0);
      return;
     }
   if(action == "OPEN")
     {
      ExecOpen(j, p, request_id);
      return;
     }
   if(action == "MODIFY")
     {
      ExecModify(j, p, request_id);
      return;
     }
   if(action == "CLOSE")
     {
      ExecClose(j, p, request_id);
      return;
     }
   if(action == "CLOSE_PARTIAL")
     {
      ExecClosePartial(j, p, request_id);
      return;
     }
   if(action == "CLOSE_ALL")
     {
      ExecCloseAll(request_id);
      return;
     }
   SendAck(request_id, false, 0, 10013, "unsupported action '" + action + "'", 0, 0);
  }

//+------------------------------------------------------------------+
//| Event builders (manual JSON, UTC timestamps)                      |
//+------------------------------------------------------------------+
string AccountRef(void)
  {
   return IntegerToString(AccountNumber());
  }

string BuildAccountEvent(void)
  {
   string data = "{\"login\":\"" + AccountRef() + "\"" +
                 ",\"currency\":\"" + JsonEscape(AccountCurrency()) + "\"" +
                 ",\"balance\":" + JNum(AccountBalance(), 2) +
                 ",\"equity\":" + JNum(AccountEquity(), 2) +
                 ",\"leverage\":" + IntegerToString(AccountLeverage()) +
                 ",\"server\":\"" + JsonEscape(AccountServer()) + "\"" +
                 ",\"company\":\"" + JsonEscape(AccountCompany()) + "\"" +
                 ",\"ts\":\"" + IsoUtc(TimeGMT()) + "\"}";
   return "{\"type\":\"account\",\"data\":" + data + "}";
  }

string BuildPositionsEvent(void)
  {
   string items = "";
   for(int i = 0; i < OrdersTotal(); i++)
     {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES))
         continue;
      int otype = OrderType();
      if(otype != OP_BUY && otype != OP_SELL)
         continue;                                   // pending handled separately
      string sym = OrderSymbol();
      datetime opened = OrderOpenTime();
      datetime opened_utc = opened - (TimeCurrent() - TimeGMT());
      string item = "{\"ticket\":\"" + IntegerToString(OrderTicket()) + "\"" +
                    ",\"symbol\":\"" + JsonEscape(TerminalToBridge(sym)) + "\"" +
                    ",\"side\":\"" + (otype == OP_BUY ? "buy" : "sell") + "\"" +
                    ",\"volume\":" + JNum(OrderLots(), 2) +
                    ",\"open_price\":" + JNum(OrderOpenPrice()) +
                    ",\"sl\":" + JNum(OrderStopLoss()) +
                    ",\"tp\":" + JNum(OrderTakeProfit()) +
                    ",\"current_price\":" + JNum(OrderClosePrice()) +
                    ",\"profit\":" + JNum(OrderProfit() + OrderSwap() +
                                             OrderCommission(), 2) +
                    ",\"comment\":\"" + JsonEscape(OrderComment()) + "\"" +
                    ",\"opened_at\":\"" + IsoUtc(opened_utc) + "\"}";
      if(items != "")
         items += ",";
      items += item;
     }
   return "{\"type\":\"positions\",\"data\":{\"positions\":[" + items + "]}}";
  }

string BuildOrdersEvent(void)
  {
   string items = "";
   for(int i = 0; i < OrdersTotal(); i++)
     {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES))
         continue;
      int otype = OrderType();
      if(otype == OP_BUY || otype == OP_SELL)
         continue;
      string kind = (otype == OP_BUYLIMIT || otype == OP_SELLLIMIT) ? "limit" : "stop";
      string side = (otype == OP_BUYLIMIT || otype == OP_BUYSTOP) ? "buy" : "sell";
      string item = "{\"ticket\":\"" + IntegerToString(OrderTicket()) + "\"" +
                    ",\"symbol\":\"" + JsonEscape(TerminalToBridge(OrderSymbol())) + "\"" +
                    ",\"side\":\"" + side + "\"" +
                    ",\"order_type\":\"" + kind + "\"" +
                    ",\"volume\":" + JNum(OrderLots(), 2) +
                    ",\"price\":" + JNum(OrderOpenPrice()) +
                    ",\"sl\":" + JNum(OrderStopLoss()) +
                    ",\"tp\":" + JNum(OrderTakeProfit()) +
                    ",\"status\":\"placed\"" +
                    ",\"comment\":\"" + JsonEscape(OrderComment()) + "\"}";
      if(items != "")
         items += ",";
      items += item;
     }
   return "{\"type\":\"orders\",\"data\":{\"orders\":[" + items + "]}}";
  }

//--- closed trades in history since the last flush -> deals events
string BuildDealsEvent(void)
  {
   string items = "";
   int total = OrdersHistoryTotal();
   for(int i = 0; i < total; i++)
     {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_HISTORY))
         continue;
      int otype = OrderType();
      if(otype != OP_BUY && otype != OP_SELL)
         continue;                                   // skip balance ops
      datetime closed = OrderCloseTime();
      if(closed <= g_last_deal_flush)
         continue;
      datetime closed_utc = closed - (TimeCurrent() - TimeGMT());
      string item = "{\"ticket\":\"" + IntegerToString(OrderTicket()) + "\"" +
                    ",\"position_ticket\":\"" + IntegerToString(OrderTicket()) + "\"" +
                    ",\"symbol\":\"" + JsonEscape(TerminalToBridge(OrderSymbol())) + "\"" +
                    ",\"side\":\"" + (otype == OP_BUY ? "buy" : "sell") + "\"" +
                    ",\"volume\":" + JNum(OrderLots(), 2) +
                    ",\"price\":" + JNum(OrderClosePrice()) +
                    ",\"profit\":" + JNum(OrderProfit() + OrderSwap() +
                                             OrderCommission(), 2) +
                    ",\"kind\":\"exit\"" +
                    ",\"ts\":\"" + IsoUtc(closed_utc) + "\"}";
      if(items != "")
         items += ",";
      items += item;
      if(closed > g_last_deal_flush)
         g_last_deal_flush = closed;
     }
   if(items == "")
      return "";
   return "{\"type\":\"deals\",\"data\":{\"deals\":[" + items + "]}}";
  }

//+------------------------------------------------------------------+
//| Protocol cycle: hello / poll+execute / events                      |
//+------------------------------------------------------------------+
void SayHello(void)
  {
   string symbols = "";
   int count = 0;
   for(int i = 0; i < SymbolsTotal(false) && count < 200; i++)
     {
      string s = SymbolName(i, false);
      if(s == "")
         continue;
      if(symbols != "")
         symbols += ",";
      symbols += "\"" + JsonEscape(TerminalToBridge(s)) + "\"";
      count++;
     }
   string body = "{\"platform\":\"mt4\"" +
                 ",\"account_login\":\"" + AccountRef() + "\"" +
                 ",\"broker\":\"" + JsonEscape(AccountCompany()) + "\"" +
                 ",\"currency\":\"" + JsonEscape(AccountCurrency()) + "\"" +
                 ",\"leverage\":" + IntegerToString(AccountLeverage()) +
                 ",\"symbols\":[" + symbols + "]" +
                 ",\"timezone_utc_offset\":" +
                    IntegerToString((int)(TimeCurrent() - TimeGMT())) + // seconds
                 ",\"terminal_build\":" + IntegerToString(TerminalInfoInteger(TERMINAL_BUILD)) + "}";
   string resp = "";
   int status = 0;
   if(HttpPost(g_base_url + "/hello", body, resp, status))
     {
      g_last_hello = TimeGMT();
      CChronosJson j;
      if(j.Parse(resp))
        {
         int ms = (int)j.GetNum("poll_interval_ms", 0);
         if(ms >= 50 && ms != g_poll_ms)
           {
            g_poll_ms = ms;
            EventSetMillisecondTimer(g_poll_ms);
            PrintFormat("Chronos: server poll interval -> %d ms", g_poll_ms);
           }
        }
      Print("Chronos: hello ok (", AccountRef(), ")");
     }
  }

void PollCycle(void)
  {
   string body = "{\"account_ref\":\"" + AccountRef() + "\"}";
   string resp = "";
   int status = 0;
   if(!HttpPost(g_base_url + "/poll", body, resp, status))
     {
      g_fail_streak++;
      Backoff();
      return;
     }
   g_fail_streak = 0;
   CChronosJson j;
   if(!j.Parse(resp))
     {
      if(!g_json_warned)
        {
         Print("Chronos: malformed /poll payload: ", StringSubstr(resp, 0, 200));
         g_json_warned = true;
        }
      return;
     }
   int n = j.Count("commands");
   for(int i = 0; i < n; i++)
      ExecuteCommand(j, i);
  }

void FlushEvents(void)
  {
   string events = BuildAccountEvent() + "," + BuildPositionsEvent() + "," +
                   BuildOrdersEvent();
   string deals = BuildDealsEvent();
   if(deals != "")
      events += "," + deals;
   string body = "{\"account_ref\":\"" + AccountRef() + "\",\"events\":[" + events + "]}";
   string resp = "";
   int status = 0;
   if(!HttpPost(g_base_url + "/events", body, resp, status))
     {
      g_fail_streak++;
      Backoff();
     }
  }

//--- reconnect/backoff: skip fail_streak cycles (cap 20) after errors
void Backoff(void)
  {
   int skip = g_fail_streak;
   if(skip > 20)
      skip = 20;
   g_skip_cycles = skip;
   if(g_fail_streak == 1 || g_fail_streak % 20 == 0)
      PrintFormat("Chronos: transport trouble — backing off %d cycles (streak %d)",
                  skip, g_fail_streak);
  }

//+------------------------------------------------------------------+
//| MQL4 event handlers                                               |
//+------------------------------------------------------------------+
int OnInit(void)
  {
   g_base_url = InpBridgeUrl;
   while(StringLen(g_base_url) > 0 &&
         StringGetCharacter(g_base_url, StringLen(g_base_url) - 1) == '/')
      g_base_url = StringSubstr(g_base_url, 0, StringLen(g_base_url) - 1);
   g_poll_ms = (InpPollMs < 50) ? 50 : InpPollMs;
   g_skip_cycles = 0;
   g_fail_streak = 0;
   g_last_deal_flush = TimeGMT();
   SayHello();
   EventSetMillisecondTimer(g_poll_ms);
   PrintFormat("Chronos: EA started (url=%s poll=%dms magic=%d)",
               g_base_url, g_poll_ms, InpMagic);
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();
   PrintFormat("Chronos: EA stopped (reason %d)", reason);
  }

void OnTimer(void)
  {
   if(g_skip_cycles > 0)
     {
      g_skip_cycles--;
      return;                                       // backoff: skip this cycle
     }
   if(TimeGMT() - g_last_hello > CHRONOS_REHELLO_SEC)
      SayHello();
   PollCycle();
   FlushEvents();
  }

void OnTick(void)
  {
   // nothing — the bridge is timer-driven (works when the market is closed)
  }
//+------------------------------------------------------------------+
