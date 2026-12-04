"use client";

import { useState, useRef, useEffect } from "react";
import { cn } from "@/lib/utils";
import {
  MessageSquareCode, Send, Sparkles, Bot, User,
  TrendingUp, TrendingDown, Clock, Copy, Check,
  ChevronDown, Settings, Trash2, BarChart3, Activity
} from "lucide-react";

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  timestamp: Date;
}

const WELCOME_MSG: ChatMessage = {
  role: "assistant",
  content: "Hello! I'm your AI financial analyst. I can help you analyze markets, identify patterns, and optimize your trading strategies. Try asking me about:\n\n• Current market conditions for BTCUSD\n• ICT order block analysis\n• Portfolio risk assessment\n• Strategy optimization suggestions",
  timestamp: new Date(),
};

const RESPONSES = [
  "Based on my analysis of BTCUSD on the 4H timeframe:\n\n**Market Structure:**\n• Bullish order block identified at $67,200-$67,500\n• Fair value gap (FVG) noted between $68,100-$68,400\n• Price is currently trading above the daily premium zone\n\n**Key Levels:**\n• Resistance: $68,500 (previous day high)\n• Support: $66,800 (liquidity sweep target)\n\n**Recommendation:**\nWatch for a retest of the $67,200 order block for a potential long entry. Stop loss below $66,800.",
  
  "**Portfolio Risk Assessment:**\n\n• Current Drawdown: 4.2% (within limits ✅)\n• Portfolio Beta: 1.15 (moderate market correlation)\n• VaR (95%): $1,240 daily\n• Sharpe Ratio: 1.42 (good risk-adjusted returns)\n\n**Risk Alerts:**\n⚠️ Concentration risk: BTC exposure at 42% of portfolio\n⚠️ Leverage ratio: 3.2x (consider reducing to 2x)\n\n**Suggestion:** Diversify into ETH and SOL to reduce concentration risk.",
  
  "**ICT Market Analysis for EUR/USD:**\n\n• Killzone: London session (3-5 AM EST) shows high probability setups\n• Liquidity: Buyside liquidity above 1.0950, sellside below 1.0800\n• Order Flow: Imbalance detected at 1.0850 area\n\n**Setup:**\n🔴 Sell limit at 1.0920 (near previous day high)\n🎯 Target 1: 1.0850\n🎯 Target 2: 1.0800\n🛑 Stop: 1.0950\n\n**Confidence:** 72%",
];

export default function AIConsolePage() {
  const [messages, setMessages] = useState<ChatMessage[]>([WELCOME_MSG]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSend = () => {
    if (!input.trim() || loading) return;
    const userMsg: ChatMessage = { role: "user", content: input, timestamp: new Date() };
    setMessages(prev => [...prev, userMsg]);
    setInput("");
    setLoading(true);

    setTimeout(() => {
      const response = RESPONSES[messages.length % RESPONSES.length] ?? "Let me analyze that for you.";
      const assistantMsg: ChatMessage = { role: "assistant", content: response, timestamp: new Date() };
      setMessages(prev => [...prev, assistantMsg]);
      setLoading(false);
    }, 1500);
  };

  const handleCopy = (index: number, content: string) => {
    navigator.clipboard.writeText(content).catch(() => {});
    setCopiedId(index);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const handleClear = () => {
    setMessages([WELCOME_MSG]);
  };

  const suggestions = [
    "Analyze BTCUSD 4H structure",
    "Check portfolio risk",
    "Find ICT setups on EURUSD",
    "Optimize my strategy",
  ];

  return (
    <div className="flex flex-col h-full bg-background overflow-hidden">
      <div className="flex items-center justify-between px-4 py-3 border-b border-border bg-card shrink-0">
        <div className="flex items-center gap-3">
          <div className="flex items-center justify-center w-9 h-9 rounded-lg bg-purple-500/10">
            <MessageSquareCode className="h-5 w-5 text-purple-400" />
          </div>
          <div>
            <h1 className="text-lg font-semibold">AI Analysis Console</h1>
            <p className="text-xs text-muted-foreground">Chat with your AI financial analyst</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1.5 text-xs text-muted-foreground bg-muted/50 px-2.5 py-1.5 rounded-lg">
            <Sparkles className="h-3.5 w-3.5 text-purple-400" />
            GPT-4o
            <ChevronDown className="h-3 w-3" />
          </div>
          <button onClick={handleClear} className="p-2 rounded-lg hover:bg-muted transition-colors text-muted-foreground">
            <Trash2 className="h-4 w-4" />
          </button>
          <button className="p-2 rounded-lg hover:bg-muted transition-colors text-muted-foreground">
            <Settings className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="flex-1 flex overflow-hidden">
        {/* Chat Area */}
        <div className="flex-1 flex flex-col">
          <div className="flex-1 overflow-y-auto p-4 space-y-4">
            {messages.map((msg, i) => (
              <div key={i} className={cn("flex gap-3", msg.role === "user" ? "justify-end" : "justify-start")}>
                {msg.role === "assistant" && (
                  <div className="h-8 w-8 rounded-lg bg-purple-500/10 flex items-center justify-center shrink-0 mt-1">
                    <Bot className="h-4 w-4 text-purple-400" />
                  </div>
                )}
                <div className={cn("max-w-[75%] rounded-2xl px-4 py-3", msg.role === "user" ? "bg-primary text-primary-foreground rounded-br-md" : "bg-card border border-border rounded-bl-md")}>
                  <div className={cn("text-xs leading-relaxed whitespace-pre-wrap", msg.role === "user" ? "" : "prose prose-invert prose-sm max-w-none")}>
                    {msg.content.split('\n').map((line, j) => (
                      <span key={j}>
                        {line.startsWith('•') || line.startsWith('🔴') || line.startsWith('🛑') || line.startsWith('🎯') || line.startsWith('⚠️') || line.startsWith('**') ? (
                          <span className={cn(
                            line.startsWith('**') ? "font-bold text-foreground" : "",
                            line.startsWith('•') ? "text-muted-foreground" : "",
                            line.startsWith('🔴') ? "text-red-400" : "",
                            line.startsWith('🛑') ? "text-red-500" : "",
                            line.startsWith('🎯') ? "text-emerald-400" : "",
                            line.startsWith('⚠️') ? "text-amber-400" : "",
                          )}>{line}</span>
                        ) : line}
                        {j < msg.content.split('\n').length - 1 && <br />}
                      </span>
                    ))}
                  </div>
                  <div className="flex items-center justify-between mt-2 pt-1 border-t border-border/30">
                    <span className="text-[9px] text-muted-foreground/50">{msg.timestamp.toLocaleTimeString()}</span>
                    <button onClick={() => handleCopy(i, msg.content)}
                      className="text-muted-foreground/50 hover:text-muted-foreground transition-colors">
                      {copiedId === i ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                    </button>
                  </div>
                </div>
                {msg.role === "user" && (
                  <div className="h-8 w-8 rounded-lg bg-primary/10 flex items-center justify-center shrink-0 mt-1">
                    <User className="h-4 w-4 text-primary" />
                  </div>
                )}
              </div>
            ))}
            {loading && (
              <div className="flex gap-3">
                <div className="h-8 w-8 rounded-lg bg-purple-500/10 flex items-center justify-center">
                  <Bot className="h-4 w-4 text-purple-400" />
                </div>
                <div className="bg-card border border-border rounded-2xl rounded-bl-md px-4 py-3">
                  <div className="flex items-center gap-1.5">
                    <span className="w-1.5 h-1.5 rounded-full bg-purple-400 animate-bounce" style={{ animationDelay: "0ms" }} />
                    <span className="w-1.5 h-1.5 rounded-full bg-purple-400 animate-bounce" style={{ animationDelay: "150ms" }} />
                    <span className="w-1.5 h-1.5 rounded-full bg-purple-400 animate-bounce" style={{ animationDelay: "300ms" }} />
                  </div>
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          {/* Input Area */}
          <div className="shrink-0 border-t border-border p-4 bg-card/50">
            <div className="flex items-center gap-2 max-w-4xl mx-auto">
              <input
                type="text"
                value={input}
                onChange={e => setInput(e.target.value)}
                onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); handleSend(); } }}
                placeholder="Ask about markets, analysis, or strategies..."
                className="flex-1 px-4 py-2.5 bg-muted/50 border border-border rounded-xl text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-purple-500/50 focus:border-purple-500/50 transition-colors"
              />
              <button
                onClick={handleSend}
                disabled={!input.trim() || loading}
                className={cn("p-2.5 rounded-xl transition-all",
                  input.trim() && !loading ? "bg-purple-500 text-white hover:bg-purple-600 shadow-sm" : "bg-muted text-muted-foreground cursor-not-allowed")}>
                <Send className="h-4 w-4" />
              </button>
            </div>
            {/* Suggestions */}
            <div className="flex items-center gap-2 mt-2 max-w-4xl mx-auto">
              {suggestions.map((s, i) => (
                <button key={i} onClick={() => setInput(s)}
                  className="px-2.5 py-1 text-[10px] bg-muted/30 hover:bg-muted/50 text-muted-foreground rounded-lg border border-border/50 transition-colors whitespace-nowrap">
                  {s}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Market Context Sidebar */}
        <div className="w-64 border-l border-border flex flex-col bg-card/30 shrink-0">
          <div className="px-3 py-2 border-b border-border">
            <span className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">Market Context</span>
          </div>
          <div className="flex-1 overflow-y-auto p-3 space-y-3">
            {[
              { symbol: "BTCUSD", price: "68,420.50", change: "+2.34", up: true },
              { symbol: "ETHUSD", price: "3,520.75", change: "+1.87", up: true },
              { symbol: "SOLUSD", price: "178.25", change: "+5.42", up: true },
              { symbol: "XAUUSD", price: "2,345.80", change: "-0.23", up: false },
              { symbol: "EURUSD", price: "1.0845", change: "+0.12", up: true },
            ].map(item => (
              <div key={item.symbol} className="flex items-center justify-between text-xs">
                <span className="font-medium">{item.symbol}</span>
                <div className="text-right">
                  <div className="font-mono tabular-nums">${item.price}</div>
                  <div className={cn("tabular-nums", item.up ? "text-emerald-500" : "text-red-500")}>
                    {item.up ? "+" : ""}{item.change}%
                  </div>
                </div>
              </div>
            ))}
            <div className="border-t border-border pt-3">
              <div className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider mb-2">Positions</div>
              <div className="text-xs text-muted-foreground">
                <div className="flex justify-between"><span>Open Trades</span><span className="font-medium text-foreground">3</span></div>
                <div className="flex justify-between mt-1"><span>Unrealized PnL</span><span className="font-medium text-emerald-500">+$1,639.00</span></div>
                <div className="flex justify-between mt-1"><span>Exposure</span><span className="font-medium text-foreground">$84,250.00</span></div>
              </div>
            </div>
            <div className="border-t border-border pt-3">
              <div className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider mb-2">AI Status</div>
              <div className="flex items-center gap-2 text-xs">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                <span className="text-emerald-500 font-medium">Connected</span>
              </div>
              <div className="text-[10px] text-muted-foreground mt-1">Model: GPT-4o</div>
              <div className="text-[10px] text-muted-foreground">Tokens used: 12,843</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
