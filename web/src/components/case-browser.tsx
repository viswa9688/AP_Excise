"use client";

import {
  Briefcase,
  Building2,
  CalendarClock,
  ChevronRight,
  FileText,
  FlaskConical,
  MapPin,
  Plus,
  Search,
} from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { Badge } from "@/components/ui/badge";
import {
  CasePlaceFields,
  EMPTY_PLACE,
  placeBody,
  type PlaceDraft,
} from "@/components/case-place-fields";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import {
  ApiError,
  createCase,
  getCaseFilters,
  listDistricts,
  searchCases,
  type CaseSearch,
} from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import type { CaseFilters } from "@/lib/cases";
import { districtLabel, documentError, formatWhen, type CaseSummary } from "@/lib/documents";
import type { District } from "@/lib/types";

const STATUSES = ["open", "under_investigation", "chargesheet_filed", "closed"] as const;

const PAGE = 60;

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
  const [filters, setFilters] = useState<CaseFilters>({ stations: [], natures: [] });
  const [cases, setCases] = useState<CaseSummary[] | null>(null);
  const [total, setTotal] = useState(0);
  const [loadingMore, setLoadingMore] = useState(false);
  const [districtId, setDistrictId] = useState("");
  const [stationId, setStationId] = useState("");
  const [nature, setNature] = useState("");
  const [status, setStatus] = useState(presetStatus);
  const [query, setQuery] = useState("");
  const [firNumber, setFirNumber] = useState("");
  const [title, setTitle] = useState("");
  const [createDistrict, setCreateDistrict] = useState("");
  const [place, setPlace] = useState<PlaceDraft>(EMPTY_PLACE);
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
      searchCases(token, { status: presetStatus || undefined, limit: PAGE }),
      getCaseFilters(token),
    ])
      .then(([districtRows, page, filterRows]) => {
        if (cancelled) {
          return;
        }
        setDistricts(districtRows);
        setCases(page.rows);
        setTotal(page.total);
        setFilters(filterRows);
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
    // presetStatus seeds the first load only; later searches use the form.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [t]);

  function currentSearch(): CaseSearch {
    return {
      districtId: districtId || undefined,
      stationId: stationId || undefined,
      nature: nature || undefined,
      status: status || undefined,
      q: query.trim() || undefined,
      limit: PAGE,
    };
  }

  async function load() {
    const token = readToken();
    if (!token) {
      return;
    }
    setError("");
    const page = await searchCases(token, currentSearch());
    setCases(page.rows);
    setTotal(page.total);
  }

  async function onSearch(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      await load();
    } catch (caught: unknown) {
      setError(documentError(caught instanceof ApiError ? caught.code : "request_failed", t));
    }
  }

  async function onMore() {
    const token = readToken();
    if (!token || !cases) {
      return;
    }
    setLoadingMore(true);
    try {
      const page = await searchCases(token, { ...currentSearch(), offset: cases.length });
      setCases([...cases, ...page.rows]);
      setTotal(page.total);
    } catch (caught: unknown) {
      setError(documentError(caught instanceof ApiError ? caught.code : "request_failed", t));
    } finally {
      setLoadingMore(false);
    }
  }

  const stations = districtId
    ? filters.stations.filter((station) => station.code.startsWith(`${districtCode(districtId)}-`))
    : filters.stations;

  function districtCode(id: string): string {
    return districts.find((district) => district.id === id)?.code ?? "";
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
        ...placeBody(place),
      });
      setFirNumber("");
      setTitle("");
      setPlace(EMPTY_PLACE);
      setNotice(t("cases.saved"));
      dialogRef.current?.close();
      openerRef.current?.focus();
      await load();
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
        className="surface m-auto max-h-[calc(100dvh-2rem)] w-[min(32rem,calc(100vw-2rem))] overflow-y-auto p-6 shadow-[var(--shadow-lg)]"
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
          <CasePlaceFields
            value={place}
            onChange={setPlace}
            natures={filters.natures.map((item) => item.value)}
          />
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
        className="surface grid gap-4 p-5 sm:grid-cols-2 lg:grid-cols-3 lg:items-end"
        onSubmit={onSearch}
      >
        <label className="flex flex-col gap-1.5 text-sm font-semibold">
          {t("cases.district")}
          <select
            className="field"
            value={districtId}
            onChange={(event) => {
              setDistrictId(event.target.value);
              setStationId("");
            }}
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
          {t("cases.station")}
          <select
            className="field"
            value={stationId}
            onChange={(event) => setStationId(event.target.value)}
          >
            <option value="">{t("cases.allStations")}</option>
            {stations.map((station) => (
              <option key={station.id} value={station.id}>
                {i18n.language === "te" ? station.name_te : station.name_en}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1.5 text-sm font-semibold">
          {t("cases.nature")}
          <select
            className="field"
            value={nature}
            onChange={(event) => setNature(event.target.value)}
          >
            <option value="">{t("cases.anyNature")}</option>
            {filters.natures.map((item) => (
              <option key={item.value} value={item.value}>
                {item.value} ({item.count})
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
        {cases
          ? rows.length < total
            ? t("cases.showingOf", { shown: rows.length, count: total })
            : t("cases.resultCount", { count: total })
          : t("cases.loading")}
      </p>
      {cases && rows.length === 0 ? (
        <EmptyState>
          {query.trim() || status || districtId || stationId || nature
            ? t("cases.empty")
            : t("cases.none")}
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
                  {item.nature_of_crime ? (
                    <span className="flex items-center gap-2">
                      <FlaskConical aria-hidden="true" className="size-4 shrink-0" />
                      <span className="font-medium text-foreground">{item.nature_of_crime}</span>
                    </span>
                  ) : null}
                  <span className="flex items-center gap-2">
                    <MapPin aria-hidden="true" className="size-4 shrink-0" />
                    {t("cases.district")}:{" "}
                    {item.district ? districtLabel(item.district, i18n.language) : ""}
                  </span>
                  {item.station ? (
                    <span className="flex items-center gap-2">
                      <Building2 aria-hidden="true" className="size-4 shrink-0" />
                      {t("cases.station")}:{" "}
                      {i18n.language === "te" ? item.station.name_te : item.station.name_en}
                    </span>
                  ) : null}
                  <span className="flex items-center gap-2">
                    <FileText aria-hidden="true" className="size-4 shrink-0" />
                    {t("cases.documents")}: {item.document_count ?? 0}. {t("cases.reviewedCount")}:{" "}
                    {item.reviewed_count ?? 0}
                  </span>
                </span>
                <span className="mt-auto flex items-center justify-between gap-2 border-t border-border pt-3 text-sm text-muted-foreground">
                  <span className="flex items-center gap-2">
                    <CalendarClock aria-hidden="true" className="size-4 shrink-0" />
                    {item.offence_on
                      ? `${t("cases.offenceOn")}: ${formatWhen(item.offence_on, i18n.language)}`
                      : `${t("cases.lastActivity")}: ${
                          formatWhen(item.last_activity ?? null, i18n.language) ||
                          t("documents.notYet")
                        }`}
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
      {cases && rows.length < total ? (
        <Button
          type="button"
          variant="outline"
          className="h-11 min-h-11 self-center px-6"
          disabled={loadingMore}
          onClick={onMore}
        >
          {loadingMore ? t("cases.loading") : t("cases.showMore", { count: total - rows.length })}
        </Button>
      ) : null}
    </section>
  );
}
