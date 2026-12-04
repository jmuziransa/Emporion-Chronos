"use client";

import { useState, useRef, useCallback, useEffect } from "react";
import { cn } from "@/lib/utils";
import { Save, Play, Workflow, Trash2, Link2, Settings, Code } from "lucide-react";
import { StrategyNode } from "../types";
import { NODE_CATEGORIES } from "../data";
import { NodePaletteCategory } from "../components/node-palette";
import { CanvasNode } from "../components/canvas-node";

interface ConnectionWire {
  id: string;
  fromNode: string;
  fromPort: string;
  toNode: string;
  toPort: string;
}

export function BuilderView({ language, onCodeGenerated }: { language: string; onCodeGenerated: (code: string) => void }) {
  const [openCategories, setOpenCategories] = useState<string[]>(["indicators", "ict"]);
  const [canvasNodes, setCanvasNodes] = useState<StrategyNode[]>([]);
  const [connections, setConnections] = useState<ConnectionWire[]>([]);
  const [selectedNode, setSelectedNode] = useState<string | null>(null);
  const [selectedConnection, setSelectedConnection] = useState<string | null>(null);
  const [draggingPort, setDraggingPort] = useState<{ portId: string; nodeId: string; type: "input" | "output" } | null>(null);
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });
  const canvasRef = useRef<HTMLDivElement>(null);

  // Generate code from nodes (effect runs on every change)
  useEffect(() => {
    const lines: string[] = [];
    if (language === "python") {
      lines.push("# MJ Trader Strategy — Auto-generated from visual builder", "");
      lines.push("def initialize():");
      lines.push('    return {"name": "Visual Strategy", "timeframe": "1h", "version": "1.0.0"}', "");
      lines.push("def on_tick(data):");
      for (const node of canvasNodes) {
        const paramStr = node.inputs.map(i => `${i.name}=${i.value}`).join(", ");
        lines.push(`    # ${node.label} (${paramStr})`);
      }
      if (connections.length > 0) {
        lines.push("    # Connections:");
        for (const conn of connections) {
          const from = canvasNodes.find(n => n.id === conn.fromNode);
          const to = canvasNodes.find(n => n.id === conn.toNode);
          if (from && to) lines.push(`    #   ${from.label} → ${to.label}`);
        }
      }
      lines.push('    return {"action": "hold"}');
    } else if (language === "mql5") {
      lines.push("//+------------------------------------------------------------------+");
      lines.push("//| MJ Trader Strategy — Auto-generated from visual builder        |");
      lines.push("//+------------------------------------------------------------------+", "");
      lines.push("int OnInit() {");
      lines.push('   Print("Strategy initialized");');
      lines.push("   return(INIT_SUCCEEDED);");
      lines.push("}", "");
      lines.push("void OnTick() {");
      for (const node of canvasNodes) {
        lines.push(`   // ${node.label}`);
      }
      lines.push("}");
    } else if (language === "javascript") {
      lines.push("// MJ Trader Strategy — Auto-generated");
      lines.push("function initialize() {");
      lines.push('  return { name: "Visual Strategy", timeframe: "1h" };');
      lines.push("}", "");
      lines.push("function onTick(data) {");
      for (const node of canvasNodes) {
        lines.push(`  // ${node.label}`);
      }
      lines.push('  return { action: "hold" };');
      lines.push("}");
    } else if (language === "pinescript") {
      lines.push("//@version=5");
      lines.push('strategy("MJ Visual Strategy", overlay=true)', "");
      lines.push("// Generated from visual builder");
      for (const node of canvasNodes) {
        lines.push(`// ${node.label}`);
      }
      lines.push("if close > open");
      lines.push('    strategy.entry("Long", strategy.long)');
    }
    onCodeGenerated(lines.join("\n"));
  }, [canvasNodes, connections, language]);

  const toggleCategory = (id: string) => {
    setOpenCategories((prev) =>
      prev.includes(id) ? prev.filter((c) => c !== id) : [...prev, id]
    );
  };

  const handleAddNode = useCallback((nodeType: typeof NODE_CATEGORIES[0]["nodes"][0], x: number, y: number) => {
    const newNode: StrategyNode = {
      id: `node-${Date.now()}`,
      type: nodeType.type,
      label: nodeType.label,
      category: NODE_CATEGORIES.find(c => c.nodes.includes(nodeType))?.id === "indicators" ? "indicator" :
                NODE_CATEGORIES.find(c => c.nodes.includes(nodeType))?.id === "ict" ? "ict" :
                NODE_CATEGORIES.find(c => c.nodes.includes(nodeType))?.id === "ml" ? "ml" :
                NODE_CATEGORIES.find(c => c.nodes.includes(nodeType))?.id === "conditions" ? "condition" :
                NODE_CATEGORIES.find(c => c.nodes.includes(nodeType))?.id === "actions" ? "action" : "risk",
      x,
      y,
      inputs: nodeType.inputs,
      outputs: ["output"],
    };
    setCanvasNodes((prev) => [...prev, newNode]);
    setSelectedNode(newNode.id);
  }, []);

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    e.dataTransfer.dropEffect = "copy";
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    if (!canvasRef.current) return;
    const raw = e.dataTransfer.getData("text/plain");
    if (!raw) return;
    try {
      const nodeType = JSON.parse(raw);
      const rect = canvasRef.current.getBoundingClientRect();
      const x = e.clientX - rect.left - 80;
      const y = e.clientY - rect.top - 40;
      handleAddNode(nodeType, Math.max(0, x), Math.max(0, y));
    } catch { /* ignore */ }
  };

  const handlePortMouseDown = (portId: string, nodeId: string, type: "input" | "output") => {
    if (type === "output") {
      setDraggingPort({ portId, nodeId, type });
    }
  };

  const handlePortMouseUp = (portId: string, nodeId: string, type: "input" | "output") => {
    if (draggingPort && type === "input" && draggingPort.nodeId !== nodeId) {
      const exists = connections.some(
        c => c.fromNode === draggingPort.nodeId && c.toNode === nodeId
      );
      if (!exists) {
        setConnections(prev => [...prev, {
          id: `conn-${Date.now()}`,
          fromNode: draggingPort.nodeId,
          fromPort: draggingPort.portId,
          toNode: nodeId,
          toPort: portId,
        }]);
      }
    }
    setDraggingPort(null);
  };

  useEffect(() => {
    const handleMouseMove = (e: MouseEvent) => {
      if (draggingPort && canvasRef.current) {
        const rect = canvasRef.current.getBoundingClientRect();
        setMousePos({ x: e.clientX - rect.left, y: e.clientY - rect.top });
      }
    };
    const handleMouseUp = () => {
      if (draggingPort) setDraggingPort(null);
    };
    window.addEventListener("mousemove", handleMouseMove);
    window.addEventListener("mouseup", handleMouseUp);
    return () => {
      window.removeEventListener("mousemove", handleMouseMove);
      window.removeEventListener("mouseup", handleMouseUp);
    };
  }, [draggingPort]);

  const getNodeCenter = (nodeId: string, portId: string, type: "input" | "output") => {
    const node = canvasNodes.find(n => n.id === nodeId);
    if (!node) return null;
    const WIDTH = 160;
    const HEADER_H = 52;
    if (type === "output") {
      return { x: node.x + WIDTH, y: node.y + HEADER_H + node.inputs.length * 22 + 18 };
    }
    const portIndex = node.inputs.findIndex((_, i) => portId === `in-${nodeId}-${i}`);
    return { x: node.x, y: node.y + HEADER_H + portIndex * 22 + 8 };
  };

  const handleDeleteNode = () => {
    if (!selectedNode) return;
    setCanvasNodes(prev => prev.filter(n => n.id !== selectedNode));
    setConnections(prev => prev.filter(c => c.fromNode !== selectedNode && c.toNode !== selectedNode));
    setSelectedNode(null);
  };

  const handleDeleteConnection = () => {
    if (!selectedConnection) return;
    setConnections(prev => prev.filter(c => c.id !== selectedConnection));
    setSelectedConnection(null);
  };

  const updateNodeInput = (nodeId: string, inputIndex: number, value: string) => {
    setCanvasNodes(prev => prev.map(n => {
      if (n.id !== nodeId) return n;
      const updated = [...n.inputs];
      if (updated[inputIndex]) {
        const current = updated[inputIndex].value;
        if (typeof current === "number") {
          updated[inputIndex] = { ...updated[inputIndex], value: parseFloat(value) || 0 };
        } else {
          updated[inputIndex] = { ...updated[inputIndex], value };
        }
      }
      return { ...n, inputs: updated };
    }));
  };

  const selectedNodeData = canvasNodes.find(n => n.id === selectedNode);

  return (
    <div className="flex-1 flex overflow-hidden">
      <div className="w-56 border-r border-border flex flex-col bg-card/30">
        <div className="p-3 border-b border-border">
          <h3 className="text-xs font-semibold">Node Palette</h3>
          <p className="text-[10px] text-muted-foreground mt-0.5">Drag nodes to the canvas</p>
        </div>
        <div className="flex-1 overflow-y-auto">
          {NODE_CATEGORIES.map((category) => (
            <NodePaletteCategory
              key={category.id}
              category={category}
              isOpen={openCategories.includes(category.id)}
              onToggle={() => toggleCategory(category.id)}
            />
          ))}
        </div>
      </div>

      <div className="flex-1 flex flex-col">
        <div className="flex items-center justify-between px-3 py-2 border-b border-border bg-card/50">
          <div className="flex items-center gap-2">
            <span className="text-sm font-medium">Untitled Strategy</span>
            <span className="text-[10px] px-1.5 py-0.5 bg-amber-500/10 text-amber-400 rounded">Draft</span>
            <span className="text-[10px] text-muted-foreground">{canvasNodes.length} nodes, {connections.length} connections</span>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={handleDeleteNode}
              disabled={!selectedNode}
              className="flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium bg-muted/50 hover:bg-muted rounded transition-colors disabled:opacity-30"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Delete
            </button>
            <button className="flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium bg-muted/50 hover:bg-muted rounded transition-colors">
              <Save className="h-3.5 w-3.5" />
              Save
            </button>
            <button className="flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium bg-primary text-primary-foreground rounded hover:bg-primary/90 transition-colors">
              <Play className="h-3.5 w-3.5" />
              Test
            </button>
          </div>
        </div>
        <div
          ref={canvasRef}
          className="flex-1 relative bg-muted/20 overflow-hidden"
          onDragOver={handleDragOver}
          onDrop={handleDrop}
          onClick={(e) => {
            if (e.target === canvasRef.current) {
              setSelectedNode(null);
              setSelectedConnection(null);
            }
          }}
        >
          <div
            className="absolute inset-0 opacity-30 pointer-events-none"
            style={{
              backgroundImage: `
                linear-gradient(to right, hsl(var(--border)) 1px, transparent 1px),
                linear-gradient(to bottom, hsl(var(--border)) 1px, transparent 1px)
              `,
              backgroundSize: "20px 20px",
            }}
          />

          <svg className="absolute inset-0 pointer-events-none z-10" style={{ width: "100%", height: "100%" }}>
            {connections.map((conn) => {
              const from = getNodeCenter(conn.fromNode, conn.fromPort, "output");
              const to = getNodeCenter(conn.toNode, conn.toPort, "input");
              if (!from || !to) return null;
              const mx = (from.x + to.x) / 2;
              return (
                <path
                  key={conn.id}
                  d={`M ${from.x} ${from.y} C ${mx} ${from.y}, ${mx} ${to.y}, ${to.x} ${to.y}`}
                  fill="none"
                  stroke={selectedConnection === conn.id ? "#22c55e" : "#6366f1"}
                  strokeWidth={selectedConnection === conn.id ? 2.5 : 1.5}
                  opacity={0.8}
                  className="cursor-pointer pointer-events-auto"
                  onClick={(e) => { e.stopPropagation(); setSelectedConnection(conn.id); }}
                />
              );
            })}
            {draggingPort && (() => {
              const fromNode = canvasNodes.find(n => n.id === draggingPort.nodeId);
              if (!fromNode) return null;
              const WIDTH = 160;
              const HEADER_H = 52;
              const from = { x: fromNode.x + WIDTH, y: fromNode.y + HEADER_H + fromNode.inputs.length * 22 + 18 };
              return (
                <line
                  x1={from.x} y1={from.y}
                  x2={mousePos.x} y2={mousePos.y}
                  stroke="#22c55e"
                  strokeWidth={2}
                  strokeDasharray="5,3"
                  opacity={0.7}
                />
              );
            })()}
          </svg>

          {canvasNodes.length === 0 && !draggingPort && (
            <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
              <div className="text-center text-muted-foreground">
                <Workflow className="h-12 w-12 mx-auto mb-3 opacity-30" />
                <p className="text-sm font-medium">Drag nodes here to build your strategy</p>
                <p className="text-xs mt-1">Connect nodes by dragging from output ports to input ports</p>
              </div>
            </div>
          )}

          {canvasNodes.map((node) => (
            <CanvasNode
              key={node.id}
              node={node}
              isSelected={selectedNode === node.id}
              onClick={() => { setSelectedNode(node.id); setSelectedConnection(null); }}
              onPortMouseDown={handlePortMouseDown}
              onPortMouseUp={handlePortMouseUp}
            />
          ))}
        </div>
      </div>

      <div className="w-72 border-l border-border flex flex-col bg-card/30">
        <div className="px-3 py-2 border-b border-border flex items-center justify-between">
          <h3 className="text-xs font-semibold flex items-center gap-1.5">
            <Settings className="h-3.5 w-3.5" />
            Properties
          </h3>
          {selectedNode && (
            <button onClick={handleDeleteNode} className="text-muted-foreground hover:text-red-400 transition-colors">
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
        {selectedNode && selectedNodeData ? (
          <div className="flex-1 overflow-y-auto p-3 space-y-4">
            <div>
              <label className="text-[10px] font-medium text-muted-foreground uppercase mb-1 block">Node Type</label>
              <div className="text-xs font-semibold">{selectedNodeData.label}</div>
              <div className="text-[10px] text-muted-foreground uppercase tracking-wide">{selectedNodeData.category}</div>
            </div>
            <div className="border-t border-border pt-3 space-y-3">
              <label className="text-[10px] font-medium text-muted-foreground uppercase block">Parameters</label>
              {selectedNodeData.inputs.map((input, i) => (
                <div key={i}>
                  <label className="text-[10px] text-muted-foreground block mb-0.5">{input.name}</label>
                  {typeof input.value === "boolean" ? (
                    <button
                      onClick={() => updateNodeInput(selectedNode, i, input.value ? "false" : "true")}
                      className={cn(
                        "px-3 py-1.5 rounded text-[10px] font-medium border transition-colors w-full text-left",
                        input.value ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-400" : "bg-muted/30 border-border text-muted-foreground"
                      )}
                    >
                      {String(input.value)}
                    </button>
                  ) : (
                    <input
                      type={typeof input.value === "number" ? "number" : "text"}
                      defaultValue={input.value}
                      onChange={(e) => updateNodeInput(selectedNode, i, e.target.value)}
                      className="w-full px-2 py-1.5 bg-muted/50 border border-border rounded text-xs font-mono focus:outline-none focus:border-primary/50"
                    />
                  )}
                </div>
              ))}
            </div>
          </div>
        ) : selectedConnection ? (
          <div className="flex-1 p-3">
            <div className="flex items-center justify-between mb-3">
              <span className="text-[10px] font-medium text-muted-foreground uppercase">Connection</span>
              <button onClick={handleDeleteConnection} className="text-muted-foreground hover:text-red-400 transition-colors">
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
            <div className="text-xs text-muted-foreground">
              <span className="font-medium text-foreground">
                {canvasNodes.find(n => n.id === connections.find(c => c.id === selectedConnection)?.fromNode)?.label}
              </span>
              {" → "}
              <span className="font-medium text-foreground">
                {canvasNodes.find(n => n.id === connections.find(c => c.id === selectedConnection)?.toNode)?.label}
              </span>
            </div>
            <div className="mt-3 space-y-2">
              <label className="text-[10px] font-medium text-muted-foreground uppercase block">Rule Condition</label>
              <select className="w-full px-2 py-1.5 bg-muted/50 border border-border rounded text-xs focus:outline-none focus:border-primary/50">
                <option>Always</option>
                <option>On Signal</option>
                <option>On Threshold</option>
                <option>Custom</option>
              </select>
            </div>
          </div>
        ) : (
          <div className="flex-1 flex items-center justify-center text-muted-foreground text-xs">
            <div className="text-center p-4">
              <Link2 className="h-8 w-8 mx-auto mb-2 opacity-30" />
              Select a node or connection to edit
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
