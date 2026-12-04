//+------------------------------------------------------------------+
//|                                              EmporionChronos.mq5 |
//|          Chronos Bridge EA for MetaTrader 5 (Emporion-Chronos v3) |
//+------------------------------------------------------------------+
//| INSTALLATION                                                     |
//|   1. Copy this file to <Data Folder>\MQL5\Experts\EmporionChronos.mq5 |
//|      (File > Open Data Folder in the terminal).                  |
//|   2. IMPORTANT — whitelist the bridge URL (WebRequest can only   |
//|      reach whitelisted URLs):                                    |
//|      Tools > Options > Expert Advisors > check                   |
//|      "Allow WebRequest for listed URL" and add the host of       |
//|      InpBridgeUrl, e.g.  http://localhost:8000                   |
//|      (add the exact scheme+host+port you deploy, e.g.            |
//|       https://bridge.your-domain.com).                           |
//|   3. Compile in MetaEditor (F7) — no external includes needed:   |
//|      the EA ships its own minimal JSON parser.                   |
//|   4. Attach to ANY chart (symbol/timeframe are irrelevant — the  |
//|      EA trades every symbol it is commanded to).                 |
//|   5. Set InpToken to the backend's settings.bridge_token         |
//|      (EMPORION_BRIDGE_TOKEN env var). Leave empty only for       |
//|      localhost development.                                      |
//|                                                                  |
//| PROTOCOL (see backend/app/bridges/README.md)                     |
//|   OnTimer (every InpPollMs):                                     |
//|     POST {url}/poll  {account_ref}  -> commands[]                |
//|     execute each command via OrderSend (market/limit/stop open,  |
//|     SL/TP modify, PositionClosePartial, PositionClose, close-all)|
//|     POST {url}/ack   {request_id, ok, ticket, retcode, detail}   |
//|     POST {url}/events account + positions + orders snapshot,     |
//|                  queued order_update events, new deals.          |
//|   OnTradeTransaction queues order_update events for the next     |
//|   flush.  All timestamps are TimeGMT() (UTC).  All prices in     |
//|   commands are ABSOLUTE prices (never points).                   |
//|   CLOSE with the ticket of a PENDING order cancels that order.   |
//|   CLOSE_ALL closes the EA's own positions only (magic filter).   |
//|                                                                  |
//| RECONNECT/BACKOFF: on WebRequest failure the EA skips cycles     |
//| (fail_streak * poll interval, capped at 20 cycles ~ 5 s at 250ms)|
//| and re-HELLOs at most every 300 s.                               |
//+------------------------------------------------------------------+
#property copyright   "Emporion-Chronos v3"
#property link        "https://github.com/emporion-chronos"
#property version     "3.00"
#property description "Chronos Bridge: connects this MetaTrader 5 terminal to the"
#property description "Emporion-Chronos backend via HTTP+JSON polling (own bridge,"
#property description "no third-party MT5 HTTP API)."
#property strict

//--- inputs ---------------------------------------------------------------
input string InpBridgeUrl    = "http://localhost:8000/bridges/mt5/v1"; // Bridge base URL
input string InpToken        = "";        // Shared token (settings.bridge_token)
input int    InpPollMs       = 250;       // Poll interval (ms)
input string InpSymbolSuffix = "";        // Broker symbol suffix (e.g. ".m", ".pro")
input long   InpMagic        = 777001;    // Magic number for EA orders
input int    InpTimeoutMs    = 5000;      // WebRequest timeout (ms)
input int    InpDeviation    = 20;        // Max slippage (points)

//--- constants ------------------------------------------------------------
#define CHRONOS_MAX_UPDATES  256          // queued order_update deals per flush
#define CHRONOS_MAX_DEPTH    32           // JSON parser nesting guard
#define CHRONOS_REHELLO_SEC  300          // re-hello at most every 5 minutes

//--- globals --------------------------------------------------------------
string   g_base_url   = "";               // InpBridgeUrl without trailing '/'
int      g_poll_ms    = 250;              // server-adjustable poll interval
int      g_skip_cycles = 0;               // backoff: cycles to skip
int      g_fail_streak = 0;               // consecutive WebRequest failures
datetime g_last_hello = 0;                // last successful hello (UTC)
datetime g_last_deal_flush = 0;           // deals are flushed incrementally
ulong    g_upd_deals[];                   // queued deal tickets (order_update)
int      g_upd_count = 0;
bool     g_json_warned = false;           // log malformed server payloads once

//+------------------------------------------------------------------+
//| Minimal JSON parser — flat key/value store with dot-joined paths  |
//| (no external includes; handles objects, arrays, strings, numbers, |
//| true/false/null and \" \\ \/ \n \t \r \b \f \uXXXX escapes).      |
//| Query examples:                                                  |
//|   Get("commands.0.action")  ->  "OPEN"                           |
//|   GetNum("commands.0.volume") -> 0.1                             |
//|   Count("commands")         -> 3                                 |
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
   int               m_depth;

   //--- current character (0 at end of input)
   ushort            Cur(void)
     {
      if(m_pos < m_len)
         return StringGetCharacter(m_src, m_pos);
      return 0;
     }
   //--- skip whitespace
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
   //--- consume a literal character (after whitespace)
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
   //--- parse a JSON string (assumes Cur()=='"'); returns unescaped text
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
   //--- "1A2B" -> 0x1A2B (per-nibble; invalid digits count as 0)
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
   //--- parse a number literal into a string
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
   //--- parse any value into the flat store under `path`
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
   //--- append a key/value pair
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
      m_depth = 0;
      ArrayResize(m_keys, 0);
      ArrayResize(m_vals, 0);
     }
   //--- parse a JSON document; false on malformed input
   bool              Parse(const string src)
     {
      m_src = src;
      m_len = StringLen(src);
      m_pos = 0;
      m_n = 0;
      m_depth = 0;
      if(m_len == 0)
         return false;
      return ParseValue("", 0);
     }
   //--- string value by path (default when missing)
   string            Get(const string path, const string def = "") const
     {
      for(int i = 0; i < m_n; i++)
         if(m_keys[i] == path)
            return m_vals[i];
      return def;
     }
   //--- numeric value by path
   double            GetNum(const string path, const double def = 0.0) const
     {
      string v = Get(path, "");
      if(v == "" || v == "null")
         return def;
      return StringToDouble(v);
     }
   //--- boolean value by path ("true"/"false" literals)
   bool              GetBool(const string path, const bool def = false) const
     {
      string v = Get(path, "");
      if(v == "true")
         return true;
      if(v == "false")
         return false;
      return def;
     }
   //--- array length: highest consecutive index found under `path`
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
   //--- number of stored pairs (sanity/logging)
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
//--- number -> JSON literal (no exponent surprises, fixed digits)
string JNum(const double v, const int digits = 8)
  {
   return DoubleToString(v, digits);
  }
//--- datetime -> "YYYY-MM-DDTHH:MM:SSZ" (UTC)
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
//| Returns true on HTTP 2xx.  `status` receives the HTTP code (-1 on |
//| transport error — check Tools > Options > EA > WebRequest URL!).  |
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
      if(!g_json_warned || err != 0)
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
//| Volume normalisation to the symbol's lot constraints             |
//+------------------------------------------------------------------+
double NormalizeVolume(const string sym, const double volume)
  {
   double step = SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP);
   double vmin = SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN);
   double vmax = SymbolInfoDouble(sym, SYMBOL_VOLUME_MAX);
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
//| Command execution                                                 |
//+------------------------------------------------------------------+
//--- send the ack for one executed command
void SendAck(const string request_id, const bool ok, const ulong ticket,
             const int retcode, const string detail, const double price,
             const double volume)
  {
   string body = "{\"request_id\":\"" + JsonEscape(request_id) + "\"" +
                 ",\"ok\":" + (ok ? "true" : "false") +
                 ",\"ticket\":\"" + IntegerToString((long)ticket) + "\"" +
                 ",\"retcode\":" + IntegerToString(retcode) +
                 ",\"detail\":\"" + JsonEscape(detail) + "\"" +
                 ",\"price\":" + JNum(price) +
                 ",\"volume\":" + JNum(volume, 2) + "}";
   string resp = "";
   int status = 0;
   if(!HttpPost(g_base_url + "/ack", body, resp, status))
      PrintFormat("Chronos: ack POST failed (HTTP %d) for %s", status, request_id);
  }

//--- OPEN: market / limit / stop with absolute SL/TP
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

   if(!SymbolSelect(sym, true))
     {
      SendAck(request_id, false, 0, 10013, "unknown symbol " + sym, 0, 0);
      return;
     }
   volume = NormalizeVolume(sym, volume);
   bool is_buy = (side == "buy");

   MqlTradeRequest req;
   MqlTradeResult res;
   ZeroMemory(req);
   ZeroMemory(res);
   req.magic = (ulong)InpMagic;
   req.symbol = sym;
   req.deviation = (ulong)InpDeviation;
   req.comment = StringLen(coid) > 0 ? StringSubstr(coid, 0, 31)
                                     : StringSubstr(comment, 0, 31);
   if(otype == "market")
     {
      req.action = TRADE_ACTION_DEAL;
      req.type = is_buy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
      req.price = SymbolInfoDouble(sym, is_buy ? SYMBOL_ASK : SYMBOL_BID);
      req.volume = volume;
     }
   else if(otype == "limit" || otype == "stop")
     {
      if(price <= 0.0)
        {
         SendAck(request_id, false, 0, 10013, otype + " order requires price", 0, 0);
         return;
        }
      req.action = TRADE_ACTION_PENDING;
      if(is_buy && otype == "limit")
         req.type = ORDER_TYPE_BUY_LIMIT;
      else if(is_buy && otype == "stop")
         req.type = ORDER_TYPE_BUY_STOP;
      else if(!is_buy && otype == "limit")
         req.type = ORDER_TYPE_SELL_LIMIT;
      else
         req.type = ORDER_TYPE_SELL_STOP;
      req.price = price;
      req.volume = volume;
     }
   else
     {
      SendAck(request_id, false, 0, 10013, "bad order_type '" + otype + "'", 0, 0);
      return;
     }
   if(sl > 0.0)
      req.sl = sl;                                   // ABSOLUTE price
   if(tp > 0.0)
      req.tp = tp;                                   // ABSOLUTE price

   if(!OrderSend(req, res))
     {
      PrintFormat("Chronos: OPEN OrderSend failed retcode=%u comment=%s",
                  res.retcode, res.comment);
      SendAck(request_id, false, res.order, (int)res.retcode, res.comment, res.price, 0);
      return;
     }
   bool ok = (res.retcode == TRADE_RETCODE_DONE ||
              res.retcode == TRADE_RETCODE_PLACED ||
              res.retcode == TRADE_RETCODE_DONE_PARTIAL);
   // position ticket: on netting/hedging the deal knows the position id
   ulong pos_ticket = res.order;
   if(res.deal > 0 && HistoryDealSelect(res.deal))
     {
      long pos_id = HistoryDealGetInteger(res.deal, DEAL_POSITION_ID);
      if(pos_id > 0)
         pos_ticket = (ulong)pos_id;
     }
   PrintFormat("Chronos: OPEN %s %s %.2f -> ticket %I64u retcode %u",
               side, sym, volume, pos_ticket, res.retcode);
   SendAck(request_id, ok, pos_ticket, (int)res.retcode, res.comment,
           res.price, res.volume);
  }

//--- MODIFY: SL/TP of a position (or pending order); 0 removes the level
void ExecModify(CChronosJson &j, const string p, const string request_id)
  {
   ulong ticket = (ulong)StringToInteger(j.Get(p + "ticket"));
   double sl = j.GetNum(p + "sl", -1.0);   // -1 = not provided (keep current)
   double tp = j.GetNum(p + "tp", -1.0);

   MqlTradeRequest req;
   MqlTradeResult res;
   ZeroMemory(req);
   ZeroMemory(res);

   if(ticket > 0 && PositionSelectByTicket(ticket))
     {
      string sym = PositionGetString(POSITION_SYMBOL);
      double cur_sl = PositionGetDouble(POSITION_SL);
      double cur_tp = PositionGetDouble(POSITION_TP);
      req.action = TRADE_ACTION_SLTP;
      req.position = ticket;
      req.symbol = sym;
      req.sl = (sl < 0.0) ? cur_sl : sl;
      req.tp = (tp < 0.0) ? cur_tp : tp;
      if(!OrderSend(req, res))
        {
         SendAck(request_id, false, ticket, (int)res.retcode, res.comment, 0, 0);
         return;
        }
      bool ok = (res.retcode == TRADE_RETCODE_DONE);
      SendAck(request_id, ok, ticket, (int)res.retcode, res.comment, 0, 0);
      return;
     }
   if(ticket > 0 && OrderSelect(ticket)) // pending order: modify sl/tp only
     {
      req.action = TRADE_ACTION_MODIFY;
      req.order = ticket;
      req.symbol = OrderGetString(ORDER_SYMBOL);
      req.price = OrderGetDouble(ORDER_PRICE_OPEN); // price unchanged
      req.sl = (sl < 0.0) ? OrderGetDouble(ORDER_SL) : sl;
      req.tp = (tp < 0.0) ? OrderGetDouble(ORDER_TP) : tp;
      if(!OrderSend(req, res))
        {
         SendAck(request_id, false, ticket, (int)res.retcode, res.comment, 0, 0);
         return;
        }
      bool ok = (res.retcode == TRADE_RETCODE_DONE);
      SendAck(request_id, ok, ticket, (int)res.retcode, res.comment, 0, 0);
      return;
     }
   SendAck(request_id, false, ticket, 10036, "ticket not found", 0, 0);
  }

//--- CLOSE: full close of a position (or DELETE when ticket = pending order)
void ExecClose(CChronosJson &j, const string p, const string request_id)
  {
   ulong ticket = (ulong)StringToInteger(j.Get(p + "ticket"));

   // pending order? -> cancel (delete) it
   if(ticket > 0 && OrderSelect(ticket))
     {
      MqlTradeRequest req;
      MqlTradeResult res;
      ZeroMemory(req);
      ZeroMemory(res);
      req.action = TRADE_ACTION_REMOVE;
      req.order = ticket;
      if(!OrderSend(req, res))
        {
         SendAck(request_id, false, ticket, (int)res.retcode, res.comment, 0, 0);
         return;
        }
      SendAck(request_id, res.retcode == TRADE_RETCODE_DONE, ticket,
              (int)res.retcode, "pending order canceled", 0, 0);
      return;
     }
   if(ticket == 0 || !PositionSelectByTicket(ticket))
     {
      SendAck(request_id, false, ticket, 10036, "ticket not found", 0, 0);
      return;
     }
   ClosePositionVolume(ticket, PositionGetDouble(POSITION_VOLUME), request_id, "close");
  }

//--- CLOSE_PARTIAL: PositionClosePartial equivalent (raw OrderSend)
void ExecClosePartial(CChronosJson &j, const string p, const string request_id)
  {
   ulong ticket = (ulong)StringToInteger(j.Get(p + "ticket"));
   double close_volume = j.GetNum(p + "close_volume");
   if(ticket == 0 || !PositionSelectByTicket(ticket))
     {
      SendAck(request_id, false, ticket, 10036, "ticket not found", 0, 0);
      return;
     }
   string sym = PositionGetString(POSITION_SYMBOL);
   close_volume = NormalizeVolume(sym, close_volume);
   double pos_volume = PositionGetDouble(POSITION_VOLUME);
   if(close_volume >= pos_volume)
     {
      ClosePositionVolume(ticket, pos_volume, request_id, "close (>= full volume)");
      return;
     }
   ClosePositionVolume(ticket, close_volume, request_id, "partial close");
  }

//--- close `volume` lots of an open position (raw OrderSend, opposite deal)
void ClosePositionVolume(const ulong ticket, const double volume,
                         const string request_id, const string what)
  {
   if(!PositionSelectByTicket(ticket))
     {
      SendAck(request_id, false, ticket, 10036, "ticket not found", 0, 0);
      return;
     }
   string sym = PositionGetString(POSITION_SYMBOL);
   long ptype = PositionGetInteger(POSITION_TYPE);

   MqlTradeRequest req;
   MqlTradeResult res;
   ZeroMemory(req);
   ZeroMemory(res);
   req.action = TRADE_ACTION_DEAL;
   req.position = ticket;                            // identifies the position
   req.symbol = sym;
   req.volume = NormalizeVolume(sym, volume);
   req.deviation = (ulong)InpDeviation;
   req.magic = (ulong)InpMagic;
   req.type = (ptype == POSITION_TYPE_BUY) ? ORDER_TYPE_SELL : ORDER_TYPE_BUY;
   req.price = SymbolInfoDouble(sym,
                                (req.type == ORDER_TYPE_BUY) ? SYMBOL_ASK : SYMBOL_BID);
   if(!OrderSend(req, res))
     {
      PrintFormat("Chronos: %s OrderSend failed retcode=%u comment=%s",
                  what, res.retcode, res.comment);
      SendAck(request_id, false, ticket, (int)res.retcode, res.comment, res.price, 0);
      return;
     }
   bool ok = (res.retcode == TRADE_RETCODE_DONE ||
              res.retcode == TRADE_RETCODE_DONE_PARTIAL);
   // remaining volume after the partial close (0 when fully closed)
   double remaining = 0.0;
   if(ok && PositionSelectByTicket(ticket))
      remaining = PositionGetDouble(POSITION_VOLUME);
   PrintFormat("Chronos: %s ticket %I64u vol %.2f remaining %.2f retcode %u",
               what, ticket, req.volume, remaining, res.retcode);
   SendAck(request_id, ok, ticket, (int)res.retcode,
           res.comment + " remaining " + DoubleToString(remaining, 2),
           res.price, res.volume);
  }

//--- CLOSE_ALL: close every EA-owned (magic) position
void ExecCloseAll(const string request_id)
  {
   int closed = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0)
         continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic)
         continue;                                   // never touch foreign trades
      if(!PositionSelectByTicket(ticket))
         continue;
      ClosePositionVolume(ticket, PositionGetDouble(POSITION_VOLUME),
                          request_id, "close_all");
      closed++;
     }
   SendAck(request_id, true, 0, TRADE_RETCODE_DONE,
           "closed " + IntegerToString(closed) + " positions", 0, 0);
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
      SendAck(request_id, true, 0, TRADE_RETCODE_DONE, action + " ok", 0, 0);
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
   return IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN));
  }

string BuildAccountEvent(void)
  {
   string data = "{\"login\":\"" + AccountRef() + "\"" +
                 ",\"currency\":\"" + JsonEscape(AccountInfoString(ACCOUNT_CURRENCY)) + "\"" +
                 ",\"balance\":" + JNum(AccountInfoDouble(ACCOUNT_BALANCE), 2) +
                 ",\"equity\":" + JNum(AccountInfoDouble(ACCOUNT_EQUITY), 2) +
                 ",\"leverage\":" + IntegerToString(AccountInfoInteger(ACCOUNT_LEVERAGE)) +
                 ",\"server\":\"" + JsonEscape(AccountInfoString(ACCOUNT_SERVER)) + "\"" +
                 ",\"company\":\"" + JsonEscape(AccountInfoString(ACCOUNT_COMPANY)) + "\"" +
                 ",\"ts\":\"" + IsoUtc(TimeGMT()) + "\"}";
   return "{\"type\":\"account\",\"data\":" + data + "}";
  }

string BuildPositionsEvent(void)
  {
   string items = "";
   int total = PositionsTotal();
   for(int i = 0; i < total; i++)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !PositionSelectByTicket(ticket))
         continue;
      string sym = PositionGetString(POSITION_SYMBOL);
      long ptype = PositionGetInteger(POSITION_TYPE);
      datetime opened = (datetime)PositionGetInteger(POSITION_TIME);
      // broker server time -> UTC using the server/GMT offset
      datetime opened_utc = opened - (TimeCurrent() - TimeGMT());
      string item = "{\"ticket\":\"" + IntegerToString((long)ticket) + "\"" +
                    ",\"symbol\":\"" + JsonEscape(TerminalToBridge(sym)) + "\"" +
                    ",\"side\":\"" + (ptype == POSITION_TYPE_BUY ? "buy" : "sell") + "\"" +
                    ",\"volume\":" + JNum(PositionGetDouble(POSITION_VOLUME), 2) +
                    ",\"open_price\":" + JNum(PositionGetDouble(POSITION_PRICE_OPEN)) +
                    ",\"sl\":" + JNum(PositionGetDouble(POSITION_SL)) +
                    ",\"tp\":" + JNum(PositionGetDouble(POSITION_TP)) +
                    ",\"current_price\":" + JNum(PositionGetDouble(POSITION_PRICE_CURRENT)) +
                    ",\"profit\":" + JNum(PositionGetDouble(POSITION_PROFIT), 2) +
                    ",\"comment\":\"" + JsonEscape(PositionGetString(POSITION_COMMENT)) + "\"" +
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
   int total = OrdersTotal(); // pending orders only in MQL5
   for(int i = 0; i < total; i++)
     {
      ulong ticket = OrderGetTicket(i);
      if(ticket == 0)
         continue;
      long otype = OrderGetInteger(ORDER_TYPE);
      string kind = "limit";
      if(otype == ORDER_TYPE_BUY_STOP || otype == ORDER_TYPE_SELL_STOP)
         kind = "stop";
      string side = (otype == ORDER_TYPE_BUY_LIMIT || otype == ORDER_TYPE_BUY_STOP)
                    ? "buy" : "sell";
      string item = "{\"ticket\":\"" + IntegerToString((long)ticket) + "\"" +
                    ",\"symbol\":\"" + JsonEscape(TerminalToBridge(OrderGetString(ORDER_SYMBOL))) + "\"" +
                    ",\"side\":\"" + side + "\"" +
                    ",\"order_type\":\"" + kind + "\"" +
                    ",\"volume\":" + JNum(OrderGetDouble(ORDER_VOLUME_CURRENT), 2) +
                    ",\"price\":" + JNum(OrderGetDouble(ORDER_PRICE_OPEN)) +
                    ",\"sl\":" + JNum(OrderGetDouble(ORDER_SL)) +
                    ",\"tp\":" + JNum(OrderGetDouble(ORDER_TP)) +
                    ",\"status\":\"placed\"" +
                    ",\"comment\":\"" + JsonEscape(OrderGetString(ORDER_COMMENT)) + "\"}";
      if(items != "")
         items += ",";
      items += item;
     }
   return "{\"type\":\"orders\",\"data\":{\"orders\":[" + items + "]}}";
  }

string BuildDealsEvent(void)
  {
   datetime from = g_last_deal_flush;
   datetime to = TimeGMT() + 3600; // cover clock skew
   if(!HistorySelect(from, to))
      return "";
   string items = "";
   int total = HistoryDealsTotal();
   for(int i = 0; i < total; i++)
     {
      ulong deal = HistoryDealGetTicket(i);
      if(deal == 0)
         continue;
      long entry = HistoryDealGetInteger(deal, DEAL_ENTRY);
      if(entry != DEAL_ENTRY_IN && entry != DEAL_ENTRY_OUT &&
         entry != DEAL_ENTRY_INOUT && entry != DEAL_ENTRY_OUT_BY)
         continue;
      long dtype = HistoryDealGetInteger(deal, DEAL_TYPE);
      if(dtype != DEAL_TYPE_BUY && dtype != DEAL_TYPE_SELL)
         continue;                                   // skip balance/credit ops
      datetime dtime = (datetime)HistoryDealGetInteger(deal, DEAL_TIME);
      datetime dtime_utc = dtime - (TimeCurrent() - TimeGMT());
      long pos_id = HistoryDealGetInteger(deal, DEAL_POSITION_ID);
      string item = "{\"ticket\":\"" + IntegerToString((long)deal) + "\"" +
                    ",\"position_ticket\":\"" + IntegerToString(pos_id) + "\"" +
                    ",\"symbol\":\"" + JsonEscape(TerminalToBridge(HistoryDealGetString(deal, DEAL_SYMBOL))) + "\"" +
                    ",\"side\":\"" + (dtype == DEAL_TYPE_BUY ? "buy" : "sell") + "\"" +
                    ",\"volume\":" + JNum(HistoryDealGetDouble(deal, DEAL_VOLUME), 2) +
                    ",\"price\":" + JNum(HistoryDealGetDouble(deal, DEAL_PRICE)) +
                    ",\"profit\":" + JNum(HistoryDealGetDouble(deal, DEAL_PROFIT), 2) +
                    ",\"kind\":\"" + (entry == DEAL_ENTRY_IN ? "entry" : "exit") + "\"" +
                    ",\"ts\":\"" + IsoUtc(dtime_utc) + "\"}";
      if(items != "")
         items += ",";
      items += item;
      if(dtime > g_last_deal_flush)
         g_last_deal_flush = dtime;
     }
   if(items == "")
      return "";
   return "{\"type\":\"deals\",\"data\":{\"deals\":[" + items + "]}}";
  }

//--- order_update events queued by OnTradeTransaction
string BuildOrderUpdateEvents(void)
  {
   string items = "";
   for(int i = 0; i < g_upd_count; i++)
     {
      ulong deal = g_upd_deals[i];
      if(deal == 0 || !HistoryDealSelect(deal))
         continue;
      long pos_id = HistoryDealGetInteger(deal, DEAL_POSITION_ID);
      long entry = HistoryDealGetInteger(deal, DEAL_ENTRY);
      double vol = HistoryDealGetDouble(deal, DEAL_VOLUME);
      double remaining = 0.0;
      if(pos_id > 0 && PositionSelectByTicket((ulong)pos_id))
         remaining = PositionGetDouble(POSITION_VOLUME);
      string item = "{\"ticket\":\"" + IntegerToString(pos_id) + "\"" +
                    ",\"deal\":\"" + IntegerToString((long)deal) + "\"" +
                    ",\"symbol\":\"" + JsonEscape(TerminalToBridge(HistoryDealGetString(deal, DEAL_SYMBOL))) + "\"" +
                    ",\"side\":\"" + (HistoryDealGetInteger(deal, DEAL_TYPE) == DEAL_TYPE_BUY
                                      ? "buy" : "sell") + "\"" +
                    ",\"volume\":" + JNum(vol, 2) +
                    ",\"price\":" + JNum(HistoryDealGetDouble(deal, DEAL_PRICE)) +
                    ",\"profit\":" + JNum(HistoryDealGetDouble(deal, DEAL_PROFIT), 2) +
                    ",\"kind\":\"" + (entry == DEAL_ENTRY_IN ? "entry" : "exit") + "\"" +
                    ",\"remaining_volume\":" + JNum(remaining, 2) +
                    ",\"status\":\"" + (remaining > 0.0 ? "open" : "closed") + "\"" +
                    ",\"ts\":\"" + IsoUtc(TimeGMT()) + "\"}";
      if(items != "")
         items += ",";
      items += item;
     }
   g_upd_count = 0;
   if(items == "")
      return "";
   return "{\"type\":\"order_update\",\"data\":[" + items + "]}";
  }

//+------------------------------------------------------------------+
//| Protocol cycle: hello / poll+execute / events                     |
//+------------------------------------------------------------------+
void SayHello(void)
  {
   string symbols = "";
   int total = SymbolsTotal(true); // market watch symbols
   int count = 0;
   for(int i = 0; i < total && count < 200; i++)
     {
      string s = SymbolName(i, true);
      if(s == "")
         continue;
      if(symbols != "")
         symbols += ",";
      symbols += "\"" + JsonEscape(TerminalToBridge(s)) + "\"";
      count++;
     }
   string body = "{\"platform\":\"mt5\"" +
                 ",\"account_login\":\"" + AccountRef() + "\"" +
                 ",\"broker\":\"" + JsonEscape(AccountInfoString(ACCOUNT_COMPANY)) + "\"" +
                 ",\"currency\":\"" + JsonEscape(AccountInfoString(ACCOUNT_CURRENCY)) + "\"" +
                 ",\"leverage\":" + IntegerToString(AccountInfoInteger(ACCOUNT_LEVERAGE)) +
                 ",\"symbols\":[" + symbols + "]" +
                 ",\"timezone_utc_offset\":" +
                    IntegerToString((int)(TimeCurrent() - TimeGMT())) + // seconds
                 ",\"terminal_build\":" +
                    IntegerToString(TerminalInfoInteger(TERMINAL_BUILD)) + "}";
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
   string updates = BuildOrderUpdateEvents();
   if(updates != "")
      events += "," + updates;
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
//| MQL5 event handlers                                               |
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
   g_upd_count = 0;
   g_last_deal_flush = TimeGMT();
   ArrayResize(g_upd_deals, CHRONOS_MAX_UPDATES);
   for(int i = 0; i < CHRONOS_MAX_UPDATES; i++)
      g_upd_deals[i] = 0;
   SayHello();
   EventSetMillisecondTimer(g_poll_ms);
   PrintFormat("Chronos: EA started (url=%s poll=%dms magic=%I64d)",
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
   // periodic re-hello keeps the terminal session fresh after restarts
   if(TimeGMT() - g_last_hello > CHRONOS_REHELLO_SEC)
      SayHello();
   PollCycle();
   FlushEvents();
  }

void OnTick(void)
  {
   // nothing — the bridge is timer-driven (works on weekends/holidays too)
  }

//--- queue deal tickets as order_update events for the next flush
void OnTradeTransaction(const MqlTradeTransaction &trans,
                        const MqlTradeRequest &request,
                        const MqlTradeResult &result)
  {
   if(trans.type != TRADE_TRANSACTION_DEAL_ADD)
      return;
   if(trans.deal == 0)
      return;
   if(g_upd_count < CHRONOS_MAX_UPDATES)
     {
      g_upd_deals[g_upd_count] = trans.deal;
      g_upd_count++;
     }
  }
//+------------------------------------------------------------------+
