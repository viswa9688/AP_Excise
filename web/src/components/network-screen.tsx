"use client";

import { ArrowLeft, Maximize2, Plus, Share2, ZoomIn, ZoomOut } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";

import { HistoryStrip } from "@/components/history-strip";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { PageHeader } from "@/components/ui/page-header";
import { ApiError, getPersonNetwork } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import type { GraphEdge, GraphNode, PersonNetwork } from "@/lib/graph";
import { formatPhone, formatVehicle } from "@/lib/identifiers";

const NetworkCanvas = dynamic(
  () => import("@/components/network-canvas").then((mod) => mod.NetworkCanvas),
  { ssr: false },
);

const STEP = 40;

export function NetworkScreen({ id }: { id: string }) {
  const { t, i18n } = useTranslation();
  const [view, setView] = useState<PersonNetwork | null>(null);
  const [error, setError] = useState("");
  const [limit, setLimit] = useState(STEP);
  const [expanded, setExpanded] = useState<string[]>([]);
  const [selected, setSelected] = useState("");
  const [showPhones, setShowPhones] = useState(true);
  const [showVehicles, setShowVehicles] = useState(true);
  const [showCases, setShowCases] = useState(true);
  const [showPossible, setShowPossible] = useState(true);
  const language = i18n.language.startsWith("te") ? "te" : "en";

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    getPersonNetwork(token, id, { limit, expand: expanded })
      .then((next) => {
        if (!cancelled) {
          setView(next);
          setError("");
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setError(caught instanceof ApiError ? t("people.failed") : t("people.failed"));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [expanded, id, limit, t]);

  const choose = useCallback((next: string) => {
    setSelected(next);
  }, []);

  const hidden = useMemo(() => {
    const ids = new Set<string>();
    if (!view) {
      return ids;
    }
    for (const node of view.nodes) {
      if (
        (node.kind === "phone" && !showPhones) ||
        (node.kind === "vehicle" && !showVehicles) ||
        (node.kind === "case" && !showCases)
      ) {
        ids.add(node.id);
      }
    }
    if (!showPossible) {
      for (const edge of view.edges) {
        if (edge.possible) {
          ids.add(edge.id);
        }
      }
    }
    return ids;
  }, [showCases, showPhones, showPossible, showVehicles, view]);

  const nodes = displayNodes(view?.nodes ?? []);
  const edges = view?.edges ?? [];
  const focus = nodes.find((node) => node.distance === 0);
  const currentNode = nodes.find((node) => node.id === selected);
  const currentEdge = edges.find((edge) => edge.id === selected);
  const reasonKey = currentEdge?.reason ?? currentNode?.reason ?? "";
  const reason = reasonKey ? t(`graph.reasons.${reasonKey}`) : "";
  const label = currentEdge
    ? `${nodeLabel(nodes, currentEdge.source)} — ${nodeLabel(nodes, currentEdge.target)}`
    : (currentNode?.label ?? "");
  const sources = currentEdge?.sources ?? [];

  function onKeys(event: KeyboardEvent<HTMLDivElement>) {
    const items = [...nodes.map((node) => node.id), ...edges.map((edge) => edge.id)].filter(
      (item) => !hidden.has(item),
    );
    if (items.length === 0) {
      return;
    }
    const index = Math.max(0, items.indexOf(selected));
    if (event.key === "ArrowDown" || event.key === "ArrowRight") {
      event.preventDefault();
      setSelected(items[(index + 1) % items.length]);
    }
    if (event.key === "ArrowUp" || event.key === "ArrowLeft") {
      event.preventDefault();
      setSelected(items[(index - 1 + items.length) % items.length]);
    }
  }

  return (
    <section className="flex flex-col gap-6">
      <PageHeader
        title={focus?.label || t("people.network")}
        icon={Share2}
        crumbs={
          <Link
            href={`/people/${id}`}
            className="inline-flex min-h-9 items-center gap-1.5 font-medium text-primary hover:underline"
          >
            <ArrowLeft aria-hidden="true" className="size-4" />
            {t("people.back")}
          </Link>
        }
      >
        <Notice>{t("graph.notice")}</Notice>
      </PageHeader>
      {error ? <p role="alert">{error}</p> : null}
      {!view && !error ? <p className="text-muted-foreground">{t("people.loading")}</p> : null}
      {view ? <HistoryStrip history={view.history} /> : null}
      <div className="surface flex flex-col gap-4 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="outline"
            className="h-11 min-h-11 gap-2 px-3.5"
            onClick={() => zoom(1.2)}
          >
            <ZoomIn aria-hidden="true" />
            {t("graph.zoomIn")}
          </Button>
          <Button
            type="button"
            variant="outline"
            className="h-11 min-h-11 gap-2 px-3.5"
            onClick={() => zoom(1 / 1.2)}
          >
            <ZoomOut aria-hidden="true" />
            {t("graph.zoomOut")}
          </Button>
          <Button
            type="button"
            variant="outline"
            className="h-11 min-h-11 gap-2 px-3.5"
            onClick={() => fit()}
          >
            <Maximize2 aria-hidden="true" />
            {t("graph.fit")}
          </Button>
          {view && view.omitted > 0 ? (
            <Button
              type="button"
              className="h-11 min-h-11 gap-2 px-4"
              onClick={() => setLimit(limit + STEP)}
            >
              <Plus aria-hidden="true" />
              {t("graph.showMore")}
            </Button>
          ) : null}
          {view && view.omitted > 0 ? (
            <p className="text-sm text-muted-foreground">
              {t("graph.omitted", { count: view.omitted })}
            </p>
          ) : null}
        </div>
        <fieldset className="flex flex-wrap items-center gap-2">
          <legend className="mb-2 text-sm font-semibold">{t("graph.filters")}</legend>
          <Filter label={t("graph.phones")} checked={showPhones} onChange={setShowPhones} />
          <Filter label={t("graph.vehicles")} checked={showVehicles} onChange={setShowVehicles} />
          <Filter label={t("graph.cases")} checked={showCases} onChange={setShowCases} />
          <Filter label={t("graph.possible")} checked={showPossible} onChange={setShowPossible} />
        </fieldset>
        <div
          tabIndex={0}
          aria-label={t("graph.picture")}
          className="rounded-md focus-visible:outline-2 focus-visible:outline-offset-2"
          onKeyDown={onKeys}
        >
          <p role="status" className="sr-only">
            {label ? t("graph.selected", { label, reason }) : ""}
          </p>
          {view ? (
            <NetworkCanvas
              nodes={nodes}
              edges={edges}
              selected={selected}
              hidden={hidden}
              onSelect={choose}
            />
          ) : null}
        </div>
        <Legend />
      </div>
      {currentNode?.most_connected ? (
        <p>
          {t("graph.mostConnected")}. {t("graph.connections", { count: currentNode.connections })}
        </p>
      ) : null}
      {currentNode && currentNode.connections > 0 && !currentNode.most_connected ? (
        <p>{t("graph.connections", { count: currentNode.connections })}</p>
      ) : null}
      {currentNode?.widely_shared ? <p>{t("graph.widelyShared")}</p> : null}
      {currentNode?.collapsed ? (
        <Button
          type="button"
          className="h-11 min-h-11 w-fit px-4"
          onClick={() => setExpanded([...expanded, currentNode.id])}
        >
          {t("graph.expand")}
        </Button>
      ) : null}
      {currentNode && currentNode.hidden.count > 0 ? (
        <p>
          {t("graph.hidden", {
            count: currentNode.hidden.count,
            districts: currentNode.hidden.districts
              .map((district) => (language === "te" ? district.name_te : district.name_en))
              .join(", "),
          })}
        </p>
      ) : null}
      {currentEdge?.possible ? <p>{t("graph.unconfirmed")}</p> : null}
      {reason ? <p>{reason}</p> : null}
      {selected ? (
        <div>
          <h2 className="section-title">{t("graph.sources")}</h2>
          {sources.length === 0 ? <p>{t("graph.noSources")}</p> : null}
          <ul className="list-disc ps-5">
            {sources.map((source) => (
              <li key={source.document_id}>
                <Link href={`/upload/${source.document_id}`} className="underline">
                  {source.filename}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      <TextView
        nodes={nodes}
        edges={edges}
        hidden={hidden}
        selected={selected}
        onSelect={choose}
        onExpand={(nodeId) => setExpanded([...expanded, nodeId])}
      />
    </section>
  );
}

function Filter({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (value: boolean) => void;
}) {
  return (
    <label className="flex min-h-11 cursor-pointer items-center gap-2 rounded-full border border-border bg-surface-raised px-3.5 text-sm font-medium transition-colors has-checked:border-primary/40 has-checked:bg-secondary has-checked:text-secondary-foreground">
      <input
        type="checkbox"
        className="size-4 accent-[var(--primary)]"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
      />
      {label}
    </label>
  );
}

function Legend() {
  const { t } = useTranslation();
  return (
    <section aria-labelledby="legend-title" className="flex flex-wrap items-center gap-x-5 gap-y-2">
      <h2 id="legend-title" className="text-sm font-semibold">
        {t("graph.legend")}
      </h2>
      <ul className="flex list-none flex-wrap gap-x-5 gap-y-2 p-0 text-sm">
        <li className="flex items-center gap-2">
          <span aria-hidden="true" className="size-3.5 rounded-full border-[3px] border-primary" />
          {t("graph.person")}
        </li>
        <li className="flex items-center gap-2">
          <span aria-hidden="true" className="size-3.5 border-[3px] border-info-border" />
          {t("graph.phone")}
        </li>
        <li className="flex items-center gap-2">
          <span
            aria-hidden="true"
            className="size-3 rotate-45 border-[3px] border-warning-border"
          />
          {t("graph.vehicle")}
        </li>
        <li className="flex items-center gap-2">
          <span
            aria-hidden="true"
            className="size-3.5 rounded-[4px] border-[3px] border-success-border"
          />
          {t("graph.case")}
        </li>
        <li className="flex items-center gap-2">
          <span aria-hidden="true" className="w-6 border-t-2 border-dashed border-input" />
          {t("graph.possibleLine")}
        </li>
      </ul>
    </section>
  );
}

function TextView({
  nodes,
  edges,
  hidden,
  selected,
  onSelect,
  onExpand,
}: {
  nodes: GraphNode[];
  edges: GraphEdge[];
  hidden: Set<string>;
  selected: string;
  onSelect: (id: string) => void;
  onExpand: (id: string) => void;
}) {
  const { t } = useTranslation();
  const visible = edges.filter(
    (edge) => !hidden.has(edge.id) && !hidden.has(edge.source) && !hidden.has(edge.target),
  );
  return (
    <section aria-labelledby="text-title">
      <h2 id="text-title" className="section-title">
        {t("graph.textTitle")}
      </h2>
      {visible.length === 0 ? <p>{t("graph.empty")}</p> : null}
      <ul className="mt-2 flex list-none flex-col gap-2 p-0">
        {visible.map((edge) => (
          <li key={edge.id}>
            <button
              type="button"
              className={`surface-inset surface-link min-h-11 w-full px-4 py-3 text-start ${selected === edge.id ? "outline outline-2 outline-offset-2" : ""}`}
              onClick={() => onSelect(edge.id)}
            >
              <span className="font-semibold">
                {nodeLabel(nodes, edge.source)} — {nodeLabel(nodes, edge.target)}
              </span>
              <span className="block">{identifier(nodes, edge)}</span>
              <span className="block">{t(`graph.reasons.${edge.reason}`)}</span>
              <span className="block">
                {edge.sources.map((source) => source.filename).join(", ") || t("graph.noSources")}
              </span>
            </button>
            {collapsedEnd(nodes, edge).map((node) => (
              <Button
                key={node.id}
                type="button"
                className="mt-2 h-11 min-h-11 px-4"
                onClick={() => onExpand(node.id)}
              >
                {t("graph.expand")}
              </Button>
            ))}
          </li>
        ))}
      </ul>
    </section>
  );
}

function displayNodes(nodes: GraphNode[]): GraphNode[] {
  return nodes.map((node) => ({
    ...node,
    label:
      node.kind === "phone"
        ? formatPhone(node.label)
        : node.kind === "vehicle"
          ? formatVehicle(node.label)
          : node.label,
  }));
}

function nodeLabel(nodes: GraphNode[], id: string): string {
  return nodes.find((node) => node.id === id)?.label ?? id;
}

function collapsedEnd(nodes: GraphNode[], edge: GraphEdge): GraphNode[] {
  return nodes.filter(
    (node) => node.collapsed && (node.id === edge.source || node.id === edge.target),
  );
}

function identifier(nodes: GraphNode[], edge: GraphEdge): string {
  const source = nodes.find((node) => node.id === edge.source);
  const target = nodes.find((node) => node.id === edge.target);
  if (target?.kind === "phone" || target?.kind === "vehicle") {
    return target.label;
  }
  if (source?.kind === "phone" || source?.kind === "vehicle") {
    return source.label;
  }
  return "";
}

function zoom(amount: number) {
  window.dispatchEvent(new CustomEvent("ufir-graph-zoom", { detail: amount }));
}

function fit() {
  window.dispatchEvent(new CustomEvent("ufir-graph-fit"));
}
