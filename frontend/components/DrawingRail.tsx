"use client";

/**
 * The drawing rail (Plan §35.6, after the TradeLocker references) — the
 * vertical tool column beside the chart: cursor, trendline, horizontal
 * level, rectangle, and the trash that clears the session's objects.
 * The objects themselves are anchored by {time, price} on the chart and
 * ride into an idea's chart snapshot (§37.3).
 */

export type Tool = "cursor" | "trend" | "hline" | "rect" | "trash";

function Glyph({ tool }: { tool: Tool }) {
  const common = {
    width: 17, height: 17, viewBox: "0 0 24 24", fill: "none",
    stroke: "currentColor", strokeWidth: 1.6, strokeLinecap: "round" as const,
  };
  switch (tool) {
    case "cursor":
      return (
        <svg {...common}>
          <path d="M5 3l14 8-6 2-2 6z" />
        </svg>
      );
    case "trend":
      return (
        <svg {...common}>
          <path d="M4 20L20 4" /><circle cx="4" cy="20" r="1.6" /><circle cx="20" cy="4" r="1.6" />
        </svg>
      );
    case "hline":
      return (
        <svg {...common}>
          <path d="M3 12h18" /><path d="M12 4v4M12 16v4" />
        </svg>
      );
    case "rect":
      return (
        <svg {...common}>
          <rect x="4" y="6" width="16" height="12" rx="1" />
        </svg>
      );
    case "trash":
      return (
        <svg {...common}>
          <path d="M4 7h16" /><path d="M9 7V4h6v3" />
          <path d="M6 7l1 13h10l1-13" /><path d="M10 11v6M14 11v6" />
        </svg>
      );
  }
}

export default function DrawingRail({
  tool, onTool,
}: { tool: Tool; onTool: (t: Tool) => void }) {
  return (
    <div className="drawing-rail" aria-label="drawing tools">
      {(["cursor", "trend", "hline", "rect"] as const).map((t) => (
        <button key={t} className={tool === t ? "active" : ""}
                title={t === "cursor" ? "cursor (crosshair)" : t === "trend"
                  ? "trendline — drag between two points"
                  : t === "hline" ? "horizontal level — click a price" : "rectangle — drag an area"}
                onClick={() => onTool(t)}>
          <Glyph tool={t} />
        </button>
      ))}
      <span style={{ height: 1, background: "var(--border)", margin: "4px 2px" }} />
      <button title="clear this symbol's drawings" onClick={() => onTool("trash")}>
        <Glyph tool="trash" />
      </button>
    </div>
  );
}
