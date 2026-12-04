export interface StrategyNode {
  id: string;
  type: string;
  label: string;
  category: "indicator" | "condition" | "action" | "risk" | "ml" | "ict";
  x: number;
  y: number;
  inputs: { name: string; value: string | number | boolean }[];
  outputs: string[];
  config?: Record<string, unknown>;
}

export interface Connection {
  id: string;
  from: string;
  to: string;
  fromOutput: string;
  toInput: string;
}

export interface Strategy {
  id: string;
  name: string;
  description: string;
  type: "indicator" | "ict" | "ml" | "hybrid";
  version: string;
  lastModified: string;
  performance: {
    winRate: number;
    profitFactor: number;
    sharpeRatio: number;
    maxDrawdown: number;
    totalTrades: number;
  };
  isActive: boolean;
  nodes?: StrategyNode[];
}
