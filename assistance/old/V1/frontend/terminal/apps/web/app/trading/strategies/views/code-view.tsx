"use client";

import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";
import { EditorView, basicSetup } from "codemirror";
import { EditorState } from "@codemirror/state";
import { javascript } from "@codemirror/lang-javascript";
import { python } from "@codemirror/lang-python";
import { oneDark } from "@codemirror/theme-one-dark";
import { keymap } from "@codemirror/view";
import { indentWithTab } from "@codemirror/commands";
import {
  Code, FileText, Save, Play, Copy, Check,
  Plus, FolderOpen, Settings, Trash2
} from "lucide-react";
import type { StrategyLanguage } from "../page";

interface Props {
  language: StrategyLanguage;
  code: string;
  onCodeChange: (code: string) => void;
}

const LANG_EXTENSIONS: Record<string, any> = {
  javascript,
  python,
};

const INITIAL_CODES: Record<string, string> = {
  python: `# MJ Trader Strategy
# Generated from visual builder

def initialize():
    return {
        "name": "My Strategy",
        "timeframe": "1h",
        "version": "1.0.0",
    }

def on_tick(data):
    symbol = data["symbol"]
    price = data["price"]
    # Your logic here
    if price > 50000:
        return {"action": "buy", "symbol": symbol}
    return {"action": "hold"}
`,
  mql5: `//+------------------------------------------------------------------+
//| MJ Trader Strategy - MQL5 Expert Advisor                          |
//+------------------------------------------------------------------+
#property copyright "MJ Trader"
#property link      "https://mjtrader.com"
#property version   "1.00"

// --- Input Parameters ---
input double   InpLotSize        = 0.1;         // Lot size
input int      InpStopLoss       = 500;          // Stop Loss (points)
input int      InpTakeProfit     = 1000;         // Take Profit (points)
input int      InpSlippage       = 30;           // Slippage
input int      InpMagicNumber    = 2024001;      // Magic number

// --- Global Variables ---
int            handleRSI;
double         rsiBuffer[];
int            barsTotal;

//+------------------------------------------------------------------+
//| Expert initialization function                                   |
//+------------------------------------------------------------------+
int OnInit()
{
   handleRSI = iRSI(_Symbol, PERIOD_CURRENT, 14, PRICE_CLOSE);
   if(handleRSI == INVALID_HANDLE)
   {
      Print("Failed to create RSI indicator. Error: ", GetLastError());
      return(INIT_FAILED);
   }
   ArraySetAsSeries(rsiBuffer, true);
   barsTotal = Bars(_Symbol, PERIOD_CURRENT);
   Print("Strategy initialized on ", _Symbol, " (", _Period, ")");
   return(INIT_SUCCEEDED);
}

//+------------------------------------------------------------------+
//| Expert deinitialization function                                 |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   if(handleRSI != INVALID_HANDLE)
      IndicatorRelease(handleRSI);
   Comment("");
}

//+------------------------------------------------------------------+
//| Expert tick function                                             |
//+------------------------------------------------------------------+
void OnTick()
{
   // Check for new bar
   int barsNow = Bars(_Symbol, PERIOD_CURRENT);
   if(barsNow == barsTotal)
      return;
   barsTotal = barsNow;

   // Get indicator values
   if(CopyBuffer(handleRSI, 0, 0, 3, rsiBuffer) < 3)
      return;

   double rsiCurrent = rsiBuffer[0];
   double rsiPrev    = rsiBuffer[1];

   // Current price
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);

   // --- Entry logic ---
   if(rsiPrev < 30 && rsiCurrent > 30)
   {
      // Oversold bounce - Buy
      MqlTradeRequest request = {};
      MqlTradeResult  result  = {};

      request.action    = TRADE_ACTION_DEAL;
      request.symbol    = _Symbol;
      request.volume    = InpLotSize;
      request.type      = ORDER_TYPE_BUY;
      request.price     = ask;
      request.sl        = ask - InpStopLoss * point;
      request.tp        = ask + InpTakeProfit * point;
      request.deviation = InpSlippage;
      request.magic     = InpMagicNumber;
      request.comment   = "RSI Oversold";

      if(!OrderSend(request, result))
         Print("Buy order failed. Error: ", GetLastError());
   }
   else if(rsiPrev > 70 && rsiCurrent < 70)
   {
      // Overbought pullback - Sell
      MqlTradeRequest request = {};
      MqlTradeResult  result  = {};

      request.action    = TRADE_ACTION_DEAL;
      request.symbol    = _Symbol;
      request.volume    = InpLotSize;
      request.type      = ORDER_TYPE_SELL;
      request.price     = bid;
      request.sl        = bid + InpStopLoss * point;
      request.tp        = bid - InpTakeProfit * point;
      request.deviation = InpSlippage;
      request.magic     = InpMagicNumber;
      request.comment   = "RSI Overbought";

      if(!OrderSend(request, result))
         Print("Sell order failed. Error: ", GetLastError());
   }
}
`,
  javascript: `// MJ Trader Strategy
function initialize() {
  return { name: "My Strategy", timeframe: "1h" };
}

function onTick(data) {
  const { symbol, price } = data;
  if (price > 50000) {
    return { action: "buy", symbol };
  }
  return { action: "hold" };
}
`,
  pinescript: `//@version=5
strategy("MJ Trader Strategy", overlay=true, margin_long=100, margin_short=100)

// === Inputs ===
lotSize      = input.float(0.1, "Lot Size", minval=0.01, step=0.01)
stopLossPts  = input.int(500, "Stop Loss (pts)", minval=10)
takeProfitPts = input.int(1000, "Take Profit (pts)", minval=10)
rsiLength    = input.int(14, "RSI Length", minval=2, maxval=100)
oversold     = input.int(30, "Oversold Level", minval=1, maxval=50)
overbought   = input.int(70, "Overbought Level", minval=50, maxval=100)

// === Indicators ===
rsi = ta.rsi(close, rsiLength)

// === Entry Conditions ===
longCondition  = ta.crossover(rsi, oversold)
shortCondition = ta.crossunder(rsi, overbought)

// === Strategy Execution ===
if (longCondition)
    strategy.entry("Long", strategy.long, qty=lotSize)
    strategy.exit("Long Exit", "Long", loss=stopLossPts, profit=takeProfitPts)

if (shortCondition)
    strategy.entry("Short", strategy.short, qty=lotSize)
    strategy.exit("Short Exit", "Short", loss=stopLossPts, profit=takeProfitPts)

// === Visuals ===
hline(oversold, "Oversold", color=color.green, linestyle=hline.style_dashed)
hline(overbought, "Overbought", color=color.red, linestyle=hline.style_dashed)
bgcolor(longCondition ? color.new(color.green, 90) : na)
bgcolor(shortCondition ? color.new(color.red, 90) : na)

plot(rsi, "RSI", color=color.purple)
plot(rsi, "RSI Mid", color=color.gray, editable=false)
hline(50, "Midline", color=color.gray, linestyle=hline.style_dotted)
`,
};

export function CodeView({ language, code, onCodeChange }: Props) {
  const [files, setFiles] = useState(() => [
    { name: `strategy.${language === "python" ? "py" : language === "javascript" ? "js" : language === "mql5" ? "mq5" : "pine"}`, language, content: code || INITIAL_CODES[language] || "" },
  ]);
  const [activeFile, setActiveFile] = useState(0);
  const [showSidebar, setShowSidebar] = useState(true);
  const [copied, setCopied] = useState(false);
  const editorRef = useRef<HTMLDivElement>(null);
  const viewRef = useRef<EditorView | null>(null);

  // Sync external code changes
  useEffect(() => {
    if (code && files[0]?.content !== code && files[0]) {
      setFiles(prev => {
        const first = prev[0];
        if (!first) return prev;
        return [{ ...first, content: code }, ...prev.slice(1)];
      });
    }
  }, [code]);

  useEffect(() => {
    if (!editorRef.current || !files[activeFile]) return;
    if (viewRef.current) {
      viewRef.current.destroy();
      viewRef.current = null;
    }
    const file = files[activeFile];
    const lang = language === "javascript" ? "javascript" : "python";
    const langExt = LANG_EXTENSIONS[lang] || javascript;

    const state = EditorState.create({
      doc: file.content,
      extensions: [
        basicSetup,
        langExt(),
        oneDark,
        keymap.of([indentWithTab]),
        EditorView.updateListener.of((update) => {
          if (update.docChanged) {
            file.content = update.state.doc.toString();
            onCodeChange(file.content);
          }
        }),
        EditorView.theme({
          "&": { backgroundColor: "transparent", height: "100%", fontSize: "13px" },
          ".cm-scroller": { fontFamily: "'JetBrains Mono', 'Fira Code', monospace" },
          ".cm-gutters": { backgroundColor: "transparent", borderRight: "1px solid hsl(var(--border))" },
          ".cm-activeLineGutter": { backgroundColor: "hsl(var(--accent) / 0.3)" },
          ".cm-activeLine": { backgroundColor: "hsl(var(--accent) / 0.1)" },
          ".cm-cursor": { borderLeftColor: "hsl(var(--primary))" },
          ".cm-selectionBackground": { backgroundColor: "hsl(var(--primary) / 0.2)" },
        }),
      ],
    });
    viewRef.current = new EditorView({ state, parent: editorRef.current });
    return () => {
      if (viewRef.current) { viewRef.current.destroy(); viewRef.current = null; }
    };
  }, [activeFile, language]);

  const handleCopy = () => {
    const c = files[activeFile]?.content;
    if (!c) return;
    navigator.clipboard.writeText(c).catch(() => {});
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const langLabel = { python: "PY", mql5: "MQL5", javascript: "JS", pinescript: "PINE" };

  return (
    <div className="flex-1 flex overflow-hidden">
      {showSidebar && (
        <div className="w-52 border-r border-border flex flex-col bg-card/30">
          <div className="px-3 py-2 border-b border-border flex items-center justify-between">
            <span className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">Files</span>
            <button className="text-muted-foreground hover:text-foreground transition-colors"><Plus className="h-3.5 w-3.5" /></button>
          </div>
          <div className="flex-1 overflow-y-auto p-2 space-y-0.5">
            {files.map((file, i) => (
              <button key={file.name} onClick={() => setActiveFile(i)}
                className={cn("w-full flex items-center gap-2 px-2 py-1.5 rounded text-xs transition-colors text-left",
                  activeFile === i ? "bg-primary/10 text-foreground font-medium" : "text-muted-foreground hover:bg-muted/50")}>
                <FileText className="h-3.5 w-3.5 shrink-0" />
                <span className="truncate flex-1">{file.name}</span>
                <span className="text-[9px] px-1 rounded font-medium bg-muted/30">{langLabel[language] || language.toUpperCase()}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="flex-1 flex flex-col">
        <div className="flex items-center justify-between px-3 py-2 border-b border-border bg-card/50">
          <div className="flex items-center gap-2">
            <button onClick={() => setShowSidebar(!showSidebar)} className="p-1 rounded hover:bg-muted transition-colors text-muted-foreground">
              <FolderOpen className="h-3.5 w-3.5" />
            </button>
            <div className="h-4 w-px bg-border" />
            <Code className="h-4 w-4 text-primary" />
            <span className="text-sm font-medium">{files[activeFile]?.name ?? "strategy"}</span>
            <span className="text-[9px] px-1.5 py-0.5 rounded font-medium bg-muted/30">{language.toUpperCase()}</span>
          </div>
          <div className="flex items-center gap-2">
            <button onClick={handleCopy} className="flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium bg-muted/50 hover:bg-muted rounded transition-colors">
              {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              {copied ? "Copied" : "Copy"}
            </button>
            <button className="flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium bg-muted/50 hover:bg-muted rounded transition-colors">
              <Save className="h-3.5 w-3.5" /> Save
            </button>
            <button className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-primary text-primary-foreground rounded hover:bg-primary/90 transition-colors">
              <Play className="h-3.5 w-3.5" /> Run
            </button>
          </div>
        </div>
        <div className="flex-1 overflow-hidden bg-[#1a1b26] relative">
          <div ref={editorRef} className="absolute inset-0" />
        </div>
      </div>
    </div>
  );
}
