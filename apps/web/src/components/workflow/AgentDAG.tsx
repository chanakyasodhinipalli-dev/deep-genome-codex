"use client";

import { useMemo, useCallback } from "react";
import { cn } from "@/lib/utils";

export type NodeStatus = "pending" | "running" | "complete" | "error";

export interface DAGNode {
  id: string;
  label: string;
  agentType: string;
  status: NodeStatus;
  durationMs: number | null;
  depth: number;
  lane: number;
}

export interface DAGEdge {
  id: string;
  source: string;
  target: string;
  label?: string;
}

interface AgentDAGProps {
  nodes: DAGNode[];
  edges: DAGEdge[];
  onNodeClick: (nodeId: string) => void;
  selectedNodeId?: string;
  className?: string;
}

const NODE_WIDTH = 180;
const NODE_HEIGHT = 64;
const HORIZONTAL_GAP = 60;
const VERTICAL_GAP = 80;
const PADDING = 40;

const STATUS_COLORS: Record<NodeStatus, { fill: string; stroke: string; text: string }> = {
  pending: { fill: "#e5e7eb", stroke: "#9ca3af", text: "#6b7280" },
  running: { fill: "#dbeafe", stroke: "#3b82f6", text: "#1d4ed8" },
  complete: { fill: "#dcfce7", stroke: "#22c55e", text: "#15803d" },
  error: { fill: "#fee2e2", stroke: "#ef4444", text: "#b91c1c" },
};

function topologicalLayout(nodes: DAGNode[], edges: DAGEdge[]) {
  if (nodes.length === 0) return { positioned: [], width: 0, height: 0 };

  const adjacency = new Map<string, string[]>();
  const inDegree = new Map<string, number>();
  const nodeMap = new Map<string, DAGNode>();

  for (const node of nodes) {
    adjacency.set(node.id, []);
    inDegree.set(node.id, 0);
    nodeMap.set(node.id, node);
  }

  for (const edge of edges) {
    adjacency.get(edge.source)?.push(edge.target);
    inDegree.set(edge.target, (inDegree.get(edge.target) ?? 0) + 1);
  }

  // BFS topological sort to assign depths
  const queue: string[] = [];
  const depthMap = new Map<string, number>();

  for (const [id, deg] of inDegree) {
    if (deg === 0) {
      queue.push(id);
      depthMap.set(id, 0);
    }
  }

  while (queue.length > 0) {
    const current = queue.shift()!;
    const currentDepth = depthMap.get(current) ?? 0;
    for (const neighbor of adjacency.get(current) ?? []) {
      const newDeg = (inDegree.get(neighbor) ?? 1) - 1;
      inDegree.set(neighbor, newDeg);
      const existingDepth = depthMap.get(neighbor) ?? -1;
      depthMap.set(neighbor, Math.max(existingDepth, currentDepth + 1));
      if (newDeg === 0) {
        queue.push(neighbor);
      }
    }
  }

  // Group by depth
  const depthGroups = new Map<number, DAGNode[]>();
  let maxDepth = 0;

  for (const node of nodes) {
    const depth = depthMap.get(node.id) ?? 0;
    maxDepth = Math.max(maxDepth, depth);
    if (!depthGroups.has(depth)) depthGroups.set(depth, []);
    depthGroups.get(depth)!.push(node);
  }

  // Position nodes
  let maxLaneCount = 0;
  const positioned: Array<DAGNode & { x: number; y: number }> = [];

  for (let d = 0; d <= maxDepth; d++) {
    const group = depthGroups.get(d) ?? [];
    maxLaneCount = Math.max(maxLaneCount, group.length);
    for (let lane = 0; lane < group.length; lane++) {
      const node = group[lane];
      positioned.push({
        ...node,
        depth: d,
        lane,
        x: PADDING + lane * (NODE_WIDTH + HORIZONTAL_GAP),
        y: PADDING + d * (NODE_HEIGHT + VERTICAL_GAP),
      });
    }
  }

  // Center narrower rows relative to the widest row
  for (let d = 0; d <= maxDepth; d++) {
    const group = positioned.filter((n) => n.depth === d);
    const groupWidth =
      group.length * NODE_WIDTH + (group.length - 1) * HORIZONTAL_GAP;
    const maxWidth =
      maxLaneCount * NODE_WIDTH + (maxLaneCount - 1) * HORIZONTAL_GAP;
    const offset = (maxWidth - groupWidth) / 2;
    for (const node of group) {
      node.x += offset;
    }
  }

  const totalWidth =
    maxLaneCount * NODE_WIDTH +
    (maxLaneCount - 1) * HORIZONTAL_GAP +
    PADDING * 2;
  const totalHeight =
    (maxDepth + 1) * NODE_HEIGHT +
    maxDepth * VERTICAL_GAP +
    PADDING * 2;

  return { positioned, width: totalWidth, height: totalHeight };
}

function formatDuration(ms: number): string {
  if (ms < 1000) return `${ms}ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

export function AgentDAG({
  nodes,
  edges,
  onNodeClick,
  selectedNodeId,
  className,
}: AgentDAGProps) {
  const { positioned, width, height } = useMemo(
    () => topologicalLayout(nodes, edges),
    [nodes, edges]
  );

  const nodePositionMap = useMemo(() => {
    const map = new Map<string, { x: number; y: number }>();
    for (const node of positioned) {
      map.set(node.id, { x: node.x, y: node.y });
    }
    return map;
  }, [positioned]);

  const handleNodeClick = useCallback(
    (nodeId: string) => {
      onNodeClick(nodeId);
    },
    [onNodeClick]
  );

  if (nodes.length === 0) {
    return (
      <div
        className={cn(
          "flex items-center justify-center rounded-xl border border-dashed border-[var(--dgr-border)] py-16 text-sm text-[var(--dgr-text-secondary)]",
          className
        )}
      >
        No workflow nodes to display
      </div>
    );
  }

  return (
    <div className={cn("overflow-auto rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)]", className)}>
      <svg
        width={Math.max(width, 400)}
        height={Math.max(height, 200)}
        viewBox={`0 0 ${Math.max(width, 400)} ${Math.max(height, 200)}`}
        className="block"
      >
        <defs>
          <marker
            id="arrowhead"
            markerWidth="8"
            markerHeight="6"
            refX="8"
            refY="3"
            orient="auto"
          >
            <polygon points="0 0, 8 3, 0 6" fill="#9ca3af" />
          </marker>
          {/* Pulse animation for running nodes */}
          <filter id="pulse-glow">
            <feGaussianBlur stdDeviation="3" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* Render edges */}
        {edges.map((edge) => {
          const sourcePos = nodePositionMap.get(edge.source);
          const targetPos = nodePositionMap.get(edge.target);
          if (!sourcePos || !targetPos) return null;

          const x1 = sourcePos.x + NODE_WIDTH / 2;
          const y1 = sourcePos.y + NODE_HEIGHT;
          const x2 = targetPos.x + NODE_WIDTH / 2;
          const y2 = targetPos.y;

          const midY = (y1 + y2) / 2;

          return (
            <g key={edge.id}>
              <path
                d={`M ${x1} ${y1} C ${x1} ${midY}, ${x2} ${midY}, ${x2} ${y2}`}
                fill="none"
                stroke="#9ca3af"
                strokeWidth="1.5"
                markerEnd="url(#arrowhead)"
                opacity={0.6}
              />
              {edge.label && (
                <text
                  x={(x1 + x2) / 2}
                  y={midY - 6}
                  textAnchor="middle"
                  fontSize="10"
                  fill="#9ca3af"
                >
                  {edge.label}
                </text>
              )}
            </g>
          );
        })}

        {/* Render nodes */}
        {positioned.map((node) => {
          const colors = STATUS_COLORS[node.status];
          const isSelected = node.id === selectedNodeId;
          const isRunning = node.status === "running";

          return (
            <g
              key={node.id}
              transform={`translate(${node.x}, ${node.y})`}
              onClick={() => handleNodeClick(node.id)}
              className="cursor-pointer"
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  handleNodeClick(node.id);
                }
              }}
            >
              {/* Running node pulse animation */}
              {isRunning && (
                <rect
                  x="-3"
                  y="-3"
                  width={NODE_WIDTH + 6}
                  height={NODE_HEIGHT + 6}
                  rx="10"
                  fill="none"
                  stroke="#3b82f6"
                  strokeWidth="2"
                  opacity="0.4"
                  filter="url(#pulse-glow)"
                >
                  <animate
                    attributeName="opacity"
                    values="0.4;0.1;0.4"
                    dur="2s"
                    repeatCount="indefinite"
                  />
                  <animate
                    attributeName="stroke-width"
                    values="2;4;2"
                    dur="2s"
                    repeatCount="indefinite"
                  />
                </rect>
              )}

              {/* Node background */}
              <rect
                width={NODE_WIDTH}
                height={NODE_HEIGHT}
                rx="8"
                fill={colors.fill}
                stroke={isSelected ? "#6366f1" : colors.stroke}
                strokeWidth={isSelected ? 2.5 : 1.5}
              />

              {/* Status indicator dot */}
              <circle
                cx="16"
                cy={NODE_HEIGHT / 2}
                r="5"
                fill={colors.stroke}
              >
                {isRunning && (
                  <animate
                    attributeName="r"
                    values="4;6;4"
                    dur="1.5s"
                    repeatCount="indefinite"
                  />
                )}
              </circle>

              {/* Node label */}
              <text
                x="28"
                y={NODE_HEIGHT / 2 - 6}
                fontSize="12"
                fontWeight="600"
                fill={colors.text}
              >
                {node.label.length > 18
                  ? node.label.substring(0, 18) + "..."
                  : node.label}
              </text>

              {/* Duration */}
              <text
                x="28"
                y={NODE_HEIGHT / 2 + 10}
                fontSize="10"
                fill={colors.text}
                opacity="0.7"
              >
                {node.durationMs != null
                  ? formatDuration(node.durationMs)
                  : node.status === "running"
                    ? "Running..."
                    : node.status === "pending"
                      ? "Waiting"
                      : ""}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
