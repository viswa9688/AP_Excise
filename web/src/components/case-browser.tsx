"use client";

import {
  Briefcase,
  CalendarClock,
  ChevronRight,
  FileText,
  MapPin,
  Plus,
  Search,
} from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { ApiError, createCase, listDistricts, searchCases } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import { districtLabel, documentError, formatWhen, type CaseSummary } from "@/lib/documents";
import type { District } from "@/lib/types";

const STATUSES = ["open", "under_investigation", "chargesheet_filed", "closed"] as const;

const STATUS_TONE = {
  open: "info",
  under_investigation: "warning",
  chargesheet_filed: "success",
  closed: "neutral",
} as const;

export function CaseBrowser() {
  const { t, i18n } = useTranslation();
  const presetStatus = useSearchParams().get("status") ?? "";
  const dialogRef = useRef<HTMLDialogElement>(null);
  const openerRef = useRef<HTMLButtonElement>(null);
  const [districts, setDistricts] = useState<District[]>([]);
  const [cases, setCases] = useState<CaseSummary[] | null>(null);
  const [districtId, setDistrictId] = useState("");
  const [status, setStatus] = useState(presetStatus);
  const [query, setQuery] = useState("");
  const [firNumber, setFirNumber] = useState("");
  const [title, setTitle] = useState("");
  const [createDistrict, setCreateDistrict] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    Promise.all([
      listDistricts(token),
      searchCases(token, presetStatus ? { status: presetStatus } : undefined),
    ])
      .then(([districtRows, caseRows]) => {
        if (cancelled) {
          return;
        }
        setDistricts(districtRows);
        setCases(caseRows);
        if (districtRows[0]) {
          setCreateDistrict(districtRows[0].id);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setError(t("cases.failed"));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [t]);

  async function load(next: { districtId: string; status: string; query: string }) {
    const token = readToken();
    if (!token) {
      return;
    }
    setError("");
    setCases(
      await searchCases(token, {
        districtId: next.districtId || undefined,
        status: next.status || undefined,
        q: next.query.trim() || undefined,
      }),
    );
  }

  async function onSearch(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      await load({ districtId, status, query });
    } catch (caught: unknown) {
      setError(documentError(caught instanceof ApiError ? caught.code : "request_failed", t));
    }
  }

  async function onCreate(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const token = readToken();
    if (!token || !createDistrict || !firNumber.trim()) {
      return;
    }
    setError("");
    setNotice("");
    try {
      await createCase(token, {
        district_id: createDistrict,
        fir_number: firNumber.trim(),
        title: title.trim() || undefined,
      });
      setFirNumber("");
      setTitle("");
      setNotice(t("cases.saved"));
      dialogRef.current?.close();
      openerRef.current?.focus();
      await load({ districtId, status, query });
    } catch (caught: unknown) {
      setError(documentError(caught instanceof ApiError ? caught.code : "request_failed", t));
    }
  }

  const rows = cases ?? [];
  return (
    <section className="flex flex-col gap-6">
      <PageHeader
        title={t("cases.title")}
        icon={Briefcase}
        actions={
          <Button
            ref={openerRef}
            type="button"
            className="h-11 min-h-11 gap-2 px-4"
            onClick={() => dialogRef.current?.showModal()}
          >
            <Plus aria-hidden="true" />
            {t("cases.create")}
          </Button>
        }
      />
      <dialog
        ref={dialogRef}
        aria-labelledby="create-case-title"
        className="surface m-auto w-[min(32rem,calc(100vw-2rem))] p-6 shadow-[var(--shadow-lg)]"
        onCancel={() => openerRef.current?.focus()}
      >
        <form className="grid gap-4" onSubmit={onCreate}>
          <h2 id="create-case-title" className="section-title">
            {t("cases.create")}
          </h2>
          <label className="flex flex-col gap-1.5 text-sm font-semibold">
            {t("cases.district")}
            <select
              className="field"
              value={createDistrict}
              onChange={(event) => setCreateDistrict(event.target.value)}
            >
              {districts.map((district) => (
                <option key={district.id} value={district.id}>
                  {districtLabel(district, i18n.language)}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1.5 text-sm font-semibold">
            {t("cases.firNumber")}
            <input
              className="field"
              value={firNumber}
              onChange={(event) => setFirNumber(event.target.value)}
              required
            />
          </label>
          <label className="flex flex-col gap-1.5 text-sm font-semibold">
            {t("cases.caseTitle")} ({t("cases.optional")})
            <input
              className="field"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
            />
          </label>
          <div className="flex flex-wrap gap-2 pt-2">
            <Button type="submit" className="h-11 min-h-11 w-fit px-4">
              {t("cases.create")}
            </Button>
            <Button
              type="button"
              variant="outline"
              className="h-11 min-h-11 px-4"
              onClick={() => {
                dialogRef.current?.close();
                openerRef.current?.focus();
              }}
            >
              {t("common.cancel")}
            </Button>
          </div>
        </form>
      </dialog>
      <p
        role="status"
        className={
          notice
            ? "rounded-lg border border-success-edge bg-success px-3.5 py-2.5 text-sm font-medium text-success-foreground"
            : "sr-only"
        }
      >
        {notice}
      </p>
      {error ? (
        <p
          role="alert"
          className="rounded-lg border border-danger-edge bg-danger px-3.5 py-2.5 text-sm font-medium text-danger-foreground"
        >
          {error}
        </p>
      ) : null}
      <form
        className="surface grid gap-4 p-5 md:grid-cols-[1fr_1fr_1.4fr_auto] md:items-end"
        onSubmit={onSearch}
      >
        <label className="flex flex-col gap-1.5 text-sm font-semibold">
          {t("cases.district")}
          <select
            className="field"
            value={districtId}
            onChange={(event) => setDistrictId(event.target.value)}
          >
            <option value="">{t("cases.allDistricts")}</option>
            {districts.map((district) => (
              <option key={district.id} value={district.id}>
                {districtLabel(district, i18n.language)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1.5 text-sm font-semibold">
          {t("cases.status")}
          <select
            className="field"
            value={status}
            onChange={(event) => setStatus(event.target.value)}
          >
            <option value="">{t("cases.anyStatus")}</option>
            {STATUSES.map((item) => (
              <option key={item} value={item}>
                {t(`cases.statuses.${item}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1.5 text-sm font-semibold">
          {t("cases.searchLabel")}
          <input
            className="field"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <Button type="submit" className="h-11 min-h-11 gap-2 px-5">
          <Search aria-hidden="true" />
          {t("cases.search")}
        </Button>
      </form>
      <p aria-live="polite" className="text-sm font-medium text-muted-foreground">
        {cases ? t("cases.resultCount", { count: rows.length }) : t("cases.loading")}
      </p>
      {cases && rows.length === 0 ? (
        <EmptyState>
          {query.trim() || status || districtId ? t("cases.empty") : t("cases.none")}
        </EmptyState>
      ) : null}
      <ul className="grid list-none gap-4 p-0 md:grid-cols-2">
        {rows.map((item) => {
          const caseStatus = item.status ?? "open";
          return (
            <li key={item.id}>
              <Link
                href={`/cases/${item.id}`}
                className="surface surface-link group flex h-full flex-col gap-4 p-5"
              >
                <span className="flex items-start justify-between gap-3">
                  <span className="flex min-w-0 flex-col gap-0.5">
                    <span className="text-lg font-bold tracking-tight group-hover:text-primary">
                      {item.fir_number}
                    </span>
                    {item.title ? (
                      <span className="text-sm text-muted-foreground">{item.title}</span>
                    ) : null}
                  </span>
                  <Badge tone={STATUS_TONE[caseStatus as keyof typeof STATUS_TONE] ?? "neutral"}>
                    {t(`cases.statuses.${caseStatus}`)}
                  </Badge>
                </span>
                <span className="flex flex-col gap-1.5 text-sm text-muted-foreground">
                  <span className="flex items-center gap-2">
                    <MapPin aria-hidden="true" className="size-4 shrink-0" />
                    {t("cases.district")}:{" "}
                    {item.district ? districtLabel(item.district, i18n.language) : ""}
                  </span>
                  <span className="flex items-center gap-2">
                    <FileText aria-hidden="true" className="size-4 shrink-0" />
                    {t("cases.documents")}: {item.document_count ?? 0}. {t("cases.reviewedCount")}:{" "}
                    {item.reviewed_count ?? 0}
                  </span>
                </span>
                <span className="mt-auto flex items-center justify-between gap-2 border-t border-border pt-3 text-sm text-muted-foreground">
                  <span className="flex items-center gap-2">
                    <CalendarClock aria-hidden="true" className="size-4 shrink-0" />
                    {t("cases.lastActivity")}:{" "}
                    {formatWhen(item.last_activity ?? null, i18n.language) || t("documents.notYet")}
                  </span>
                  <ChevronRight
                    aria-hidden="true"
                    className="size-4 shrink-0 transition-transform group-hover:translate-x-0.5"
                  />
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
