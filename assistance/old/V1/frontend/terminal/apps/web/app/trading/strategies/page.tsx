"use client";

import { useState, useCallback, useEffect } from "react";
import { cn } from "@/lib/utils";
import { GitBranch, Plus, LayoutGrid, Workflow, History, Code } from "lucide-react";
import { LibraryView } from "./views/library-view";
import { BuilderView } from "./views/builder-view";
import { BacktestView } from "./views/backtest-view";
import { CodeView } from "./views/code-view";

const TABS = [
  { id: "library", label: "Library", icon: LayoutGrid },
  { id: "builder", label: "Builder", icon: Workflow },
  { id: "backtest", label: "Backtest", icon: History },
  { id: "code", label: "Code", icon: Code },
] as const;

type TabId = (typeof TABS)[number]["id"];

const LANGUAGES = ["python", "mql5", "javascript", "pinescript"] as const;
export type StrategyLanguage = (typeof LANGUAGES)[number];

export default function StrategiesPage() {
  const [activeView, setActiveView] = useState<TabId>("library");
  const [generatedCode, setGeneratedCode] = useState("");
  const [selectedLanguage, setSelectedLanguage] = useState<StrategyLanguage>("python");
  const [strategies, setStrategies] = useState<any[]>([]);

  useEffect(() => {
    fetch("http://localhost:8000/api/v1/strategies")
      .then(r => r.json())
      .then(d => setStrategies(d.strategies || []))
      .catch(() => {});
  }, []);

  const handleSaveStrategy = useCallback(async () => {
    try {
      await fetch("http://localhost:8000/api/v1/strategies", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: "Strategy " + Date.now(),
          type: selectedLanguage,
          code: generatedCode,
          is_active: true,
        }),
      });
    } catch {}
  }, [generatedCode, selectedLanguage]);

  return (
    <div className="flex flex-col h-full bg-background overflow-hidden">
      <div className="flex items-center justify-between px-4 py-3 border-b border-border bg-card shrink-0">
        <div className="flex items-center gap-3">
          <div className="flex items-center justify-center w-9 h-9 rounded-lg bg-primary/10">
            <GitBranch className="h-5 w-5 text-primary" />
          </div>
          <div>
            <h1 className="text-lg font-semibold">Strategies Hub</h1>
            <p className="text-xs text-muted-foreground">Design, test, and deploy algorithmic strategies</p>
          </div>
        </div>

        <div className="flex items-center gap-1 bg-muted/50 p-1 rounded-lg">
          {TABS.map((view) => (
            <button key={view.id} onClick={() => setActiveView(view.id)}
              className={cn("flex items-center gap-2 px-3 py-1.5 rounded-md text-sm font-medium transition-colors",
                activeView === view.id ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground hover:bg-muted")}>
              <view.icon className="h-4 w-4" />
              {view.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <select value={selectedLanguage} onChange={e => setSelectedLanguage(e.target.value as StrategyLanguage)}
            className="px-2.5 py-1.5 bg-muted/50 border border-border rounded-lg text-xs font-medium focus:outline-none focus:border-primary/50">
            {LANGUAGES.map(l => <option key={l} value={l}>{l.toUpperCase()}</option>)}
          </select>
          <button onClick={handleSaveStrategy}
            className="flex items-center gap-2 px-3 py-2 bg-primary text-primary-foreground rounded-lg text-sm font-medium hover:bg-primary/90 transition-colors">
            <Plus className="h-4 w-4" />
            Save
          </button>
        </div>
      </div>

      {activeView === "library" && <LibraryView strategies={strategies} />}
      {activeView === "builder" && (
        <BuilderView
          language={selectedLanguage}
          onCodeGenerated={setGeneratedCode}
        />
      )}
      {activeView === "backtest" && <BacktestView />}
      {activeView === "code" && (
        <CodeView
          language={selectedLanguage}
          code={generatedCode}
          onCodeChange={setGeneratedCode}
        />
      )}
    </div>
  );
}
