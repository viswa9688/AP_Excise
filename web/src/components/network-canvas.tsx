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
    const read = () =>
      setAppearance(`${root.dataset.contrast ?? ""}:${root.dataset.fontScale ?? ""}`);
    read();
    const observer = new MutationObserver(read);
    observer.observe(root, {
      attributes: true,
      attributeFilter: ["data-contrast", "data-font-scale"],
    });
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
      const root = getComputedStyle(document.documentElement);
      const token = (name: string, fallback: string) =>
        root.getPropertyValue(name).trim() || fallback;
      const line = token("--input", ink);
      const fill = token("--card", colors.backgroundColor);
      const kindColor = {
        person: token("--primary", ink),
        phone: token("--info-border", ink),
        vehicle: token("--warning-border", ink),
        case: token("--success-border", ink),
      };
      const highlight = token("--brand", ink);
      const font = colors.fontFamily;
      const fontSize = Math.max(14, Number.parseFloat(colors.fontSize) || 16);
      const elements: ElementDefinition[] = [
        ...nodes.map((node) => ({
          data: {
            id: node.id,
            label: node.label,
            shape: SHAPE[node.kind],
            color: kindColor[node.kind],
            key: node.most_connected ? "yes" : "no",
          },
        })),
        ...edges.map((edge) => ({
          data: {
            id: edge.id,
            source: edge.source,
            target: edge.target,
            possible: edge.possible ? "yes" : "no",
          },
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
              "background-color": fill,
              "border-width": 3,
              "border-color": "data(color)",
              color: ink,
              "font-family": font,
              "font-size": `${fontSize}px`,
              "text-valign": "bottom",
              "text-margin-y": 8,
              "text-background-color": fill,
              "text-background-opacity": 0.85,
              "text-background-padding": "2px",
              "text-background-shape": "roundrectangle",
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
          {
            selector: 'node[key = "yes"]',
            style: { "border-width": 5, width: 38, height: 38, "background-color": "data(color)" },
          },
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
            style: {
              "border-width": 6,
              "border-color": highlight,
              "overlay-color": highlight,
              "overlay-opacity": 0.15,
              "overlay-padding": 6,
            },
          },
          {
            selector: "edge:selected",
            style: { width: 4, "line-color": highlight },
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

  return (
    <div
      ref={host}
      className="surface h-[30rem] w-full bg-[radial-gradient(var(--border)_1px,transparent_1px)] bg-[size:1.25rem_1.25rem] in-data-[contrast=high]:bg-none"
    />
  );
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
