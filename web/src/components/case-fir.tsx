"use client";

import { Download, FileText } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { ApiError, exportFir, getFir } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import type { FirForm } from "@/lib/cases";
import { documentError } from "@/lib/documents";

export function CaseFir({ caseId }: { caseId: string }) {
  const { t } = useTranslation();
  const [form, setForm] = useState<FirForm | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<"" | "pdf" | "docx">("");

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    getFir(token, caseId)
      .then((body) => {
        if (!cancelled) {
          setForm(body);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setError(documentError(caught instanceof ApiError ? caught.code : "request_failed", t));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [caseId, t]);

  async function onDownload(fileFormat: "pdf" | "docx") {
    const token = readToken();
    if (!token || !form) {
      return;
    }
    setBusy(fileFormat);
    setError("");
    try {
      const blob = await exportFir(token, caseId, fileFormat);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `FIR-${(form.fir_number ?? "case").replace(/[^\w-]+/g, "-")}.${fileFormat}`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (caught: unknown) {
      setError(documentError(caught instanceof ApiError ? caught.code : "request_failed", t));
    } finally {
      setBusy("");
    }
  }

  if (error && !form) {
    return <p role="alert">{error}</p>;
  }
  if (!form) {
    return <p role="status">{t("cases.loading")}</p>;
  }

  const blank = form.total - form.filled;
  return (
    <section className="surface flex flex-col gap-5 p-6" aria-labelledby="fir-heading">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h2 id="fir-heading" className="section-title flex items-center gap-2">
            <FileText aria-hidden="true" className="size-5 text-primary" />
            {t("cases.fir.title")}
          </h2>
          <p className="text-sm text-muted-foreground">{t("cases.fir.description")}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            className="h-11 min-h-11 gap-2 px-4"
            disabled={busy !== ""}
            onClick={() => onDownload("pdf")}
          >
            <Download aria-hidden="true" />
            {busy === "pdf" ? t("cases.loading") : t("cases.fir.downloadPdf")}
          </Button>
          <Button
            type="button"
            variant="outline"
            className="h-11 min-h-11 gap-2 px-4"
            disabled={busy !== ""}
            onClick={() => onDownload("docx")}
          >
            <Download aria-hidden="true" />
            {busy === "docx" ? t("cases.loading") : t("cases.fir.downloadWord")}
          </Button>
        </div>
      </div>
      <div className="flex flex-col gap-2">
        <div className="flex items-center justify-between text-sm font-medium">
          <span>{t("cases.fir.progress", { filled: form.filled, total: form.total })}</span>
          {blank > 0 ? (
            <Badge tone="warning">{t("cases.fir.blank", { count: blank })}</Badge>
          ) : (
            <Badge tone="success">{t("cases.fir.complete")}</Badge>
          )}
        </div>
        <progress
          className="h-2 w-full overflow-hidden rounded-full [&::-moz-progress-bar]:bg-primary [&::-webkit-progress-bar]:bg-muted [&::-webkit-progress-value]:bg-primary"
          value={form.filled}
          max={form.total}
          aria-label={t("cases.fir.progress", { filled: form.filled, total: form.total })}
        />
      </div>
      <Notice>{t("cases.fir.notice")}</Notice>
      {error ? <p role="alert">{error}</p> : null}
      <div className="rounded-lg bg-card p-6 shadow-[var(--shadow-lg)] ring-8 ring-muted sm:p-8">
        <header className="mb-6 text-center">
          <p className="text-xl font-bold tracking-wide">{form.title}</p>
          <p className="text-sm text-muted-foreground">{form.subtitle}</p>
        </header>
        <ol className="flex list-none flex-col gap-5 p-0">
          {form.items.map((item) => (
            <li key={item.number} className="flex flex-col gap-2">
              <h3 className="font-semibold">
                {item.number}. {item.heading}
              </h3>
              <dl className="overflow-hidden rounded-md border border-input">
                {item.lines.map((line, index) => (
                  <div
                    key={`${line.label}-${index}`}
                    className="grid border-t border-border first:border-t-0 sm:grid-cols-[minmax(10rem,16rem)_1fr]"
                  >
                    <dt className="bg-muted px-3 py-2 text-sm font-medium">{line.label}</dt>
                    <dd className="px-3 py-2 text-sm">
                      {line.value ? (
                        <span className="flex flex-wrap items-center gap-2">
                          {line.value}
                          {line.needs_attention ? (
                            <Badge tone="warning">{t("cases.needsAttention")}</Badge>
                          ) : null}
                        </span>
                      ) : (
                        <span className="flex flex-col gap-0.5">
                          <span className="font-medium text-warning-foreground">
                            {t("cases.fir.notRecorded")}
                          </span>
                          {line.hint ? (
                            <span className="text-muted-foreground">{line.hint}</span>
                          ) : null}
                        </span>
                      )}
                    </dd>
                  </div>
                ))}
              </dl>
            </li>
          ))}
        </ol>
        <div className="mt-6 flex flex-col gap-3 text-sm">
          {form.closing.map((text) => (
            <p key={text}>{text}</p>
          ))}
          <ul className="mt-4 grid list-none gap-6 p-0 sm:grid-cols-3">
            {form.signatures.map((text) => (
              <li key={text} className="border-t border-input pt-2 text-muted-foreground">
                {text}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}
