import { useEffect, useRef } from "react";
import cytoscape, { type Core } from "cytoscape";
import type { GraphEdge } from "../api/types";
import { txu, utc } from "../lib/format";

interface Props {
  edges: GraphEdge[];
  focusWallet: string;
  visibleUntil: number; // index into time-sorted edges; later edges are dimmed (replay)
  selected: Set<string>;
  onSelectEdge: (id: string) => void;
  onSelectWallet: (id: string) => void;
}

const style: cytoscape.StylesheetJson = [
  { selector: "node", style: {
      "background-color": "#2e323a", "border-color": "#8a909c", "border-width": 1.5, label: "data(id)", color: "#f3eddf",
      "font-family": "Consolas, monospace", "font-size": 13, "text-valign": "bottom", "text-margin-y": 6, width: 30, height: 30 } },
  { selector: "node.focus", style: { "background-color": "#16171b", "border-color": "#5fd0d8", "border-width": 3, width: 40, height: 40 } },
  { selector: "edge", style: {
      width: 2, "line-color": "#9a2f35", "target-arrow-color": "#9a2f35", "target-arrow-shape": "triangle", "arrow-scale": 1.1,
      "curve-style": "bezier", "control-point-step-size": 46, label: "data(label)", "font-family": "Consolas, monospace",
      "font-size": 11, color: "#d6d9de", "text-background-color": "#16171b", "text-background-opacity": 0.85,
      "text-background-padding": "2px", "text-rotation": "autorotate" } },
  { selector: "edge.future", style: { opacity: 0.12, label: "" } },
  { selector: "edge.selected", style: { "line-color": "#5fd0d8", "target-arrow-color": "#5fd0d8", width: 4, color: "#8be3e8", "z-index": 10 } },
  { selector: "node.selected", style: { "border-color": "#5fd0d8", "border-width": 3 } },
];

export function TransferGraph({ edges, focusWallet, visibleUntil, selected, onSelectEdge, onSelectWallet }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const cy = useRef<Core | null>(null);
  const handlers = useRef({ onSelectEdge, onSelectWallet });
  handlers.current = { onSelectEdge, onSelectWallet };

  // (Re)build when the edge set changes; layout is deterministic (no random seeds).
  useEffect(() => {
    if (!host.current) return;
    const nodes = new Set<string>();
    edges.forEach((e) => { nodes.add(e.source); nodes.add(e.target); });
    if (focusWallet) nodes.add(focusWallet);
    const inbound = new Set(edges.map((e) => e.target));
    const roots = [...nodes].filter((n) => !inbound.has(n));
    const instance = cytoscape({
      container: host.current,
      elements: [
        ...[...nodes].sort().map((id) => ({ data: { id }, classes: id === focusWallet ? "focus" : "" })),
        ...edges.map((e) => ({ data: { id: e.id, source: e.source, target: e.target, label: `${e.id} · ${txu(e.amount_minor)} · ${utc(e.timestamp_utc, false)}` } })),
      ],
      style,
      layout: edges.length <= 40
        ? { name: "breadthfirst", directed: true, roots: roots.length ? roots : undefined, spacingFactor: 1.25, padding: 30, animate: false }
        : { name: "concentric", concentric: (n: cytoscape.NodeSingular) => n.degree(false), levelWidth: () => 2, padding: 20, animate: false },
      wheelSensitivity: 0.25,
      minZoom: 0.2,
      maxZoom: 3,
    });
    instance.on("tap", "edge", (ev) => handlers.current.onSelectEdge(ev.target.id()));
    instance.on("tap", "node", (ev) => handlers.current.onSelectWallet(ev.target.id()));
    cy.current = instance;
    return () => { instance.destroy(); cy.current = null; };
  }, [edges, focusWallet]);

  // Replay + selection are class toggles, no rebuild.
  useEffect(() => {
    const c = cy.current;
    if (!c) return;
    c.batch(() => {
      edges.forEach((e, i) => {
        const el = c.getElementById(e.id);
        el.toggleClass("future", i >= visibleUntil);
        el.toggleClass("selected", selected.has(e.id));
      });
      c.nodes().forEach((n) => { n.toggleClass("selected", selected.has(n.id())); });
    });
  }, [edges, visibleUntil, selected]);

  return (
    <div
      ref={host}
      className="h-full min-h-[420px] w-full"
      role="img"
      aria-label={`Transfer graph: ${edges.length} transfers. Arrows point from sender to receiver; parallel transfers are drawn as separate curved edges. Use the table view for a text alternative.`}
    />
  );
}
