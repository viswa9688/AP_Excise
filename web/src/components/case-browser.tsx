"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { ApiError, createCase, listDistricts, searchCases } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import { districtLabel, documentError, formatWhen, type CaseSummary } from "@/lib/documents";
import type { District } from "@/lib/types";

const STATUSES = ["open", "under_investigation", "chargesheet_filed", "closed"] as const;

export function CaseBrowser() {
  const { t, i18n } = useTranslation();
  const [districts, setDistricts] = useState<District[]>([]);
  const [cases, setCases] = useState<CaseSummary[] | null>(null);
  const [districtId, setDistrictId] = useState("");
  const [status, setStatus] = useState("");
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
    Promise.all([listDistricts(token), searchCases(token)])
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
      await load({ districtId, status, query });
    } catch (caught: unknown) {
      setError(documentError(caught instanceof ApiError ? caught.code : "request_failed", t));
    }
  }

  const rows = cases ?? [];
  return (
    <section className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold">{t("cases.title")}</h1>
      <form className="grid max-w-xl gap-3" onSubmit={onCreate}>
        <h2 className="text-xl font-semibold">{t("cases.create")}</h2>
        <label className="flex flex-col gap-1">
          {t("cases.district")}
          <select
            className="h-11 min-h-11 rounded-md border border-border bg-background px-3"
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
        <label className="flex flex-col gap-1">
          {t("cases.firNumber")}
          <input
            className="h-11 min-h-11 rounded-md border border-border bg-background px-3"
            value={firNumber}
            onChange={(event) => setFirNumber(event.target.value)}
            required
          />
        </label>
        <label className="flex flex-col gap-1">
          {t("cases.caseTitle")} ({t("cases.optional")})
          <input
            className="h-11 min-h-11 rounded-md border border-border bg-background px-3"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
          />
        </label>
        <Button type="submit" className="h-11 min-h-11 w-fit px-4">
          {t("cases.create")}
        </Button>
      </form>
      <p role="status">{notice}</p>
      {error ? <p role="alert">{error}</p> : null}
      <form className="grid gap-3 md:grid-cols-4 md:items-end" onSubmit={onSearch}>
        <label className="flex flex-col gap-1">
          {t("cases.district")}
          <select
            className="h-11 min-h-11 rounded-md border border-border bg-background px-3"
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
        <label className="flex flex-col gap-1">
          {t("cases.status")}
          <select
            className="h-11 min-h-11 rounded-md border border-border bg-background px-3"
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
        <label className="flex flex-col gap-1">
          {t("cases.searchLabel")}
          <input
            className="h-11 min-h-11 rounded-md border border-border bg-background px-3"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <Button type="submit" className="h-11 min-h-11 px-4">
          {t("cases.search")}
        </Button>
      </form>
      <p aria-live="polite">
        {cases ? t("cases.resultCount", { count: rows.length }) : t("cases.loading")}
      </p>
      {cases && rows.length === 0 ? (
        <p>{query.trim() || status || districtId ? t("cases.empty") : t("cases.none")}</p>
      ) : null}
      <ul className="flex list-none flex-col gap-3 p-0">
        {rows.map((item) => (
          <li key={item.id} className="rounded-md border border-border p-3">
            <h2 className="text-lg font-semibold">
              <Link href={`/cases/${item.id}`}>{item.fir_number}</Link>
            </h2>
            {item.title ? <p>{item.title}</p> : null}
            <p>
              {t("cases.district")}:{" "}
              {item.district ? districtLabel(item.district, i18n.language) : ""}
            </p>
            <p>
              {t("cases.status")}: {t(`cases.statuses.${item.status ?? "open"}`)}
            </p>
            <p>
              {t("cases.documents")}: {item.document_count ?? 0}. {t("cases.reviewedCount")}:{" "}
              {item.reviewed_count ?? 0}
            </p>
            <p>
              {t("cases.lastActivity")}:{" "}
              {formatWhen(item.last_activity ?? null, i18n.language) || t("documents.notYet")}
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}
