"use client";

import cytoscape, { type Core, type ElementDefinition } from "cytoscape";
import { useEffect, useRef, useState } from "react";

import type { GraphEdge, GraphNode } from "@/lib/graph";

const SHAPE = {
  person: "ellipse",
  phone: "rectangle",
  vehicle: "diamond",
  case: "round-rectangle",
} as const;

export function NetworkCanvas({
  nodes,
  edges,
  selected,
  hidden,
  onSelect,
}: {
  nodes: GraphNode[];
  edges: GraphEdge[];
  selected: string;
  hidden: Set<string>;
  onSelect: (id: string) => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const graph = useRef<Core | null>(null);
  const hiddenRef = useRef(hidden);
  const selectedRef = useRef(selected);
  const [appearance, setAppearance] = useState("");
  hiddenRef.current = hidden;
  selectedRef.current = selected;

  useEffect(() => {
    const root = document.documentElement;
    const read = () => setAppearance(`${root.dataset.contrast ?? ""}:${root.dataset.fontScale ?? ""}`);
    read();
    const observer = new MutationObserver(read);
    observer.observe(root, { attributes: true, attributeFilter: ["data-contrast", "data-font-scale"] });
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const element = host.current;
    if (!element) {
      return;
    }
    let cancelled = false;
    void document.fonts.ready.then(() => {
      if (cancelled || !host.current) {
        return;
      }
      const colors = getComputedStyle(document.body);
      const ink = colors.color;
      const line = getComputedStyle(host.current).borderTopColor || ink;
      const font = colors.fontFamily;
      const fontSize = Math.max(14, Number.parseFloat(colors.fontSize) || 16);
      const elements: ElementDefinition[] = [
        ...nodes.map((node) => ({
          data: {
            id: node.id,
            label: node.label,
            shape: SHAPE[node.kind],
            key: node.most_connected ? "yes" : "no",
          },
        })),
        ...edges.map((edge) => ({
          data: { id: edge.id, source: edge.source, target: edge.target, possible: edge.possible ? "yes" : "no" },
        })),
      ];
      const cy = cytoscape({
        container: host.current,
        elements,
        layout: {
          name: "breadthfirst",
          directed: true,
          roots: nodes.filter((node) => node.distance === 0).map((node) => node.id),
          spacingFactor: 1.4,
          animate: false,
        },
        style: [
          {
            selector: "node",
            style: {
              label: "data(label)",
              "background-color": colors.backgroundColor,
              "border-width": 2,
              "border-color": ink,
              color: ink,
              "font-family": font,
              "font-size": `${fontSize}px`,
              "text-valign": "bottom",
              "text-margin-y": 8,
              "text-wrap": "wrap",
              "text-max-width": "140px",
              width: 28,
              height: 28,
            },
          },
          { selector: 'node[shape = "ellipse"]', style: { shape: "ellipse" } },
          { selector: 'node[shape = "rectangle"]', style: { shape: "rectangle" } },
          { selector: 'node[shape = "diamond"]', style: { shape: "diamond" } },
          { selector: 'node[shape = "round-rectangle"]', style: { shape: "round-rectangle" } },
          { selector: 'node[key = "yes"]', style: { "border-width": 5, width: 36, height: 36 } },
          {
            selector: "edge",
            style: {
              width: 2,
              "line-color": line,
              "curve-style": "straight",
            },
          },
          {
            selector: 'edge[possible = "yes"]',
            style: { "line-style": "dashed", "line-dash-pattern": [8, 6] },
          },
          {
            selector: "node:selected",
            style: { "border-width": 6 },
          },
          {
            selector: "edge:selected",
            style: { width: 4 },
          },
        ],
        userZoomingEnabled: true,
        userPanningEnabled: true,
      });
      cy.on("tap", "node, edge", (event) => {
        onSelect(String(event.target.id()));
      });
      graph.current = cy;
      applyVisibility(cy, hiddenRef.current, selectedRef.current);
    });
    return () => {
      cancelled = true;
      graph.current?.destroy();
      graph.current = null;
    };
  }, [appearance, nodes, edges, onSelect]);

  useEffect(() => {
    function onZoom(event: Event) {
      const amount = (event as CustomEvent<number>).detail;
      graph.current?.zoom(graph.current.zoom() * amount);
    }
    function onFit() {
      graph.current?.fit(undefined, 24);
    }
    window.addEventListener("ufir-graph-zoom", onZoom);
    window.addEventListener("ufir-graph-fit", onFit);
    return () => {
      window.removeEventListener("ufir-graph-zoom", onZoom);
      window.removeEventListener("ufir-graph-fit", onFit);
    };
  }, []);

  useEffect(() => {
    const cy = graph.current;
    if (!cy) {
      return;
    }
    applyVisibility(cy, hidden, selected);
  }, [hidden, selected]);

  return <div ref={host} className="h-[28rem] w-full rounded-md border border-border" />;
}

function applyVisibility(cy: Core, hidden: Set<string>, selected: string) {
  cy.elements().style("display", "element");
  cy.elements().forEach((item) => {
    if (hidden.has(String(item.id()))) {
      item.style("display", "none");
    }
  });
  cy.edges().forEach((edge) => {
    if (hidden.has(String(edge.source().id())) || hidden.has(String(edge.target().id()))) {
      edge.style("display", "none");
    }
  });
  cy.elements().unselect();
  if (selected) {
    cy.$id(selected).select();
  }
}
