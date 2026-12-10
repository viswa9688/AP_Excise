"use client";

import { ArrowLeft, ClipboardCheck, ExternalLink, FileText, MapPin, RotateCcw } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { DocumentCase } from "@/components/document-case";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ApiError, getDocument, getDocumentFile, retryDocument } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import {
  confidenceWord,
  districtLabel,
  documentError,
  documentMessage,
  droppedCount,
  extractedFields,
  fieldLabel,
  formatWhen,
  ocrHasBoxes,
  ocrPages,
  validationNote,
  type DocumentDetail,
  type DocumentStep,
} from "@/lib/documents";

export function DocumentDetailView({ id }: { id: string }) {
  const { t, i18n } = useTranslation();
  const [document, setDocument] = useState<DocumentDetail | null>(null);
  const [error, setError] = useState("");
  const [retrying, setRetrying] = useState(false);
  const [opening, setOpening] = useState(false);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    let timer = 0;

    async function load() {
      try {
        const next = await getDocument(token as string, id);
        if (cancelled) {
          return;
        }
        setDocument(next);
        setError("");
        if (next.processing_status === "queued" || next.processing_status === "running") {
          timer = window.setTimeout(() => {
            void load();
          }, 1000);
        }
      } catch (caught: unknown) {
        if (!cancelled) {
          setError(documentError(caught instanceof ApiError ? caught.code : "request_failed", t));
        }
      }
    }

    void load();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [id, reload, t]);

  async function openFile() {
    const token = readToken();
    if (!token || !document) {
      return;
    }
    // Open the tab inside the click so the browser does not block it as a pop-up.
    const tab = window.open("", "_blank");
    setOpening(true);
    setError("");
    try {
      const blob = await getDocumentFile(token, document.id);
      const url = URL.createObjectURL(blob);
      if (tab) {
        tab.location.href = url;
      } else {
        window.location.assign(url);
      }
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (caught: unknown) {
      tab?.close();
      setError(documentError(caught instanceof ApiError ? caught.code : "request_failed", t));
    } finally {
      setOpening(false);
    }
  }

  async function onRetry() {
    const token = readToken();
    if (!token) {
      return;
    }
    setRetrying(true);
    setError("");
    try {
      await retryDocument(token, id);
      setReload((value) => value + 1);
    } catch (caught: unknown) {
      setError(documentError(caught instanceof ApiError ? caught.code : "request_failed", t));
    } finally {
      setRetrying(false);
    }
  }

  const busy =
    document?.processing_status === "queued" || document?.processing_status === "running";
  const reason = documentMessage(document?.error_message ?? null, t);

  return (
    <div className="flex flex-col gap-6">
      <Link
        href="/upload"
        className="inline-flex min-h-9 w-fit items-center gap-1.5 text-sm font-medium text-primary hover:underline"
      >
        <ArrowLeft aria-hidden="true" className="size-4" />
        {t("documents.back")}
      </Link>
      <header className="surface relative flex flex-col gap-4 overflow-hidden p-6 sm:flex-row sm:items-center">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-1.5 bg-[linear-gradient(90deg,var(--primary),var(--brand))]"
        />
        <span className="icon-tile size-14 rounded-2xl bg-info text-info-border">
          <FileText aria-hidden="true" className="size-7" />
        </span>
        <div className="flex min-w-0 flex-1 flex-col gap-1.5">
          <h1 className="text-[1.75rem] leading-tight break-all">
            {document?.filename ?? t("documents.loading")}
          </h1>
          {document ? (
            <p className="flex items-center gap-1.5 text-muted-foreground">
              <MapPin aria-hidden="true" className="size-4 shrink-0" />
              {t("documents.district")}: {districtLabel(document.district, i18n.language)}
            </p>
          ) : null}
        </div>
        {document ? (
          <div className="flex flex-wrap items-center gap-2 self-start sm:self-center">
            <Button variant="secondary" onClick={() => void openFile()} disabled={opening}>
              <ExternalLink aria-hidden="true" className="size-4" />
              {t("documents.openFile")}
            </Button>
            {document.processing_status === "done" ? (
              <Link
                href={`/upload/${document.id}/review`}
                className="inline-flex min-h-11 items-center gap-2 self-start rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground shadow-[0_1px_2px_rgb(15_23_42/0.12)] transition-colors hover:bg-[color-mix(in_srgb,var(--primary),black_14%)] sm:self-center"
              >
                <ClipboardCheck aria-hidden="true" className="size-4" />
                {t("documents.review")}
              </Link>
            ) : null}
          </div>
        ) : null}
      </header>
      {!document && !error ? (
        <p className="text-muted-foreground">{t("documents.loading")}</p>
      ) : null}
      {error ? (
        <p
          role="alert"
          className="max-w-prose rounded-lg border border-danger-edge bg-danger px-3.5 py-2.5 text-sm font-medium text-danger-foreground"
        >
          {error}
        </p>
      ) : null}
      {document ? (
        <>
          <div className="grid items-start gap-6 lg:grid-cols-2">
            <section className="surface flex flex-col gap-4 p-5">
              <p
                role="status"
                aria-live="polite"
                aria-busy={busy}
                className="flex flex-wrap items-center gap-2 font-semibold"
              >
                {t("documents.statusLabel")}:{" "}
                <Badge tone={STATUS_TONE[document.processing_status] ?? "neutral"}>
                  {t(`documents.status.${document.processing_status}`)}
                </Badge>
              </p>
              <dl className="grid grid-cols-3 gap-3">
                <div className="surface-inset flex flex-col gap-0.5 px-3 py-2.5">
                  <dt className="text-xs font-semibold text-muted-foreground">
                    {t("documents.attempt")}
                  </dt>
                  <dd className="font-semibold">{document.attempt_count}</dd>
                </div>
                <div className="surface-inset flex flex-col gap-0.5 px-3 py-2.5">
                  <dt className="text-xs font-semibold text-muted-foreground">
                    {t("documents.started")}
                  </dt>
                  <dd className="text-sm font-medium">
                    {formatWhen(document.started_at, i18n.language) || t("documents.notYet")}
                  </dd>
                </div>
                <div className="surface-inset flex flex-col gap-0.5 px-3 py-2.5">
                  <dt className="text-xs font-semibold text-muted-foreground">
                    {t("documents.finished")}
                  </dt>
                  <dd className="text-sm font-medium">
                    {formatWhen(document.finished_at, i18n.language) || t("documents.notYet")}
                  </dd>
                </div>
              </dl>
              {reason ? (
                <p
                  role="alert"
                  className="max-w-prose rounded-lg border border-danger-edge bg-danger px-3.5 py-2.5 text-sm font-medium text-danger-foreground"
                >
                  {t("documents.error")}: {reason}
                </p>
              ) : null}
              {document.processing_status === "failed" && document.review_status === "open" ? (
                <Button
                  type="button"
                  className="h-11 min-h-11 w-fit gap-2 px-4"
                  onClick={() => void onRetry()}
                  disabled={retrying}
                >
                  <RotateCcw aria-hidden="true" />
                  {retrying ? t("documents.retrying") : t("documents.retry")}
                </Button>
              ) : null}
              {document.processing_status === "failed" && document.review_status !== "open" ? (
                <p className="max-w-prose text-muted-foreground">{t("documents.reviewStarted")}</p>
              ) : null}
            </section>
            <DocumentCase document={document} onChanged={() => setReload((value) => value + 1)} />
          </div>
          <h2 className="section-title">{t("documents.steps")}</h2>
          {document.steps.length === 0 ? (
            <p className="text-muted-foreground">{t("documents.notYet")}</p>
          ) : null}
          <ol className="grid gap-5">
            {document.steps.map((step) => (
              <li key={step.id} className="surface p-5">
                <h3 className="font-semibold">
                  {step.step === "ocr" ? t("documents.stepOcr") : t("documents.stepExtract")}
                </h3>
                <p className="mt-2">
                  {t("documents.statusLabel")}: {t(`documents.status.${step.status}`)}
                </p>
                <p>
                  {t("documents.provider")}: {step.provider}
                </p>
                <p>
                  {t("documents.model")}: {step.model_name}
                </p>
                <p>
                  {t("documents.duration")}: {step.duration_ms ?? 0} {t("documents.milliseconds")}
                </p>
                {step.error_message ? (
                  <p>
                    {t("documents.error")}: {documentMessage(step.error_message, t)}
                  </p>
                ) : null}
                {step.step === "ocr" ? (
                  <OcrText step={step} />
                ) : step.plain_text ? (
                  <>
                    <h4 className="mt-3 font-semibold">{t("documents.plainText")}</h4>
                    <pre className="mt-2 max-w-full overflow-x-auto rounded-lg border border-border bg-surface-raised p-4 font-mono text-sm leading-relaxed whitespace-pre-wrap">
                      {step.plain_text}
                    </pre>
                  </>
                ) : null}
                {step.step === "extract" ? <ExtractedTable step={step} /> : null}
              </li>
            ))}
          </ol>
        </>
      ) : null}
    </div>
  );
}

const STATUS_TONE: Record<string, BadgeTone> = {
  queued: "neutral",
  running: "info",
  failed: "danger",
  done: "success",
};

function OcrText({ step }: { step: DocumentStep }) {
  const { t } = useTranslation();
  const pages = ocrPages(step);
  if (pages.length > 0) {
    return (
      <div className="mt-4 grid gap-4">
        {pages.map((page) => (
          <section key={page.page}>
            <h4 className="font-semibold">{t("documents.page", { number: page.page })}</h4>
            <pre className="mt-2 max-w-full overflow-x-auto rounded-lg border border-border bg-surface-raised p-4 font-mono text-sm leading-relaxed whitespace-pre-wrap">
              {page.text}
            </pre>
          </section>
        ))}
        {ocrHasBoxes(step) ? null : <p>{t("documents.noBoxes")}</p>}
      </div>
    );
  }
  return (
    <>
      {step.plain_text ? (
        <>
          <h4 className="mt-3 font-semibold">{t("documents.plainText")}</h4>
          <pre className="mt-2 max-w-full overflow-x-auto rounded-lg border border-border bg-surface-raised p-4 font-mono text-sm leading-relaxed whitespace-pre-wrap">
            {step.plain_text}
          </pre>
        </>
      ) : null}
      {step.spans.length === 0 ? <p className="mt-2">{t("documents.noPositions")}</p> : null}
    </>
  );
}

function ExtractedTable({ step }: { step: DocumentStep }) {
  const { t } = useTranslation();
  const fields = extractedFields(step);
  const dropped = droppedCount(step);
  if (fields.length === 0 && dropped === 0) {
    return null;
  }
  return (
    <div className="mt-4">
      {fields.length > 0 ? (
        <div className="overflow-x-auto rounded-lg border border-border">
          <table className="text-start">
            <caption className="sr-only">{t("documents.fieldsCaption")}</caption>
            <thead>
              <tr>
                <th scope="col" className="border-b border-border py-2.5 text-start font-semibold">
                  {t("documents.field")}
                </th>
                <th scope="col" className="border-b border-border py-2.5 text-start font-semibold">
                  {t("documents.value")}
                </th>
                <th scope="col" className="border-b border-border py-2.5 text-start font-semibold">
                  {t("documents.confidence")}
                </th>
                <th scope="col" className="border-b border-border py-2.5 text-start">
                  {t("documents.source")}
                </th>
              </tr>
            </thead>
            <tbody>
              {fields.map((field) => {
                const word = confidenceWord(field.confidence);
                const wordKey =
                  word === "high"
                    ? "documents.confidenceHigh"
                    : word === "medium"
                      ? "documents.confidenceMedium"
                      : "documents.confidenceLow";
                return (
                  <tr key={field.path}>
                    <th
                      scope="row"
                      className="border-b border-border py-2.5 text-start font-semibold"
                    >
                      {fieldLabel(field.path, t)}
                    </th>
                    <td className="border-b border-border py-2.5">
                      <p>{field.value}</p>
                      {field.normalised && field.normalised !== field.value ? (
                        <p>
                          {t("documents.normalised")}: {field.normalised}
                        </p>
                      ) : null}
                      {field.transliteration ? (
                        <p>
                          {t("documents.machineGenerated")}: {field.transliteration}
                        </p>
                      ) : null}
                      {field.validation === "flagged" && field.validation_note ? (
                        <p>{validationNote(field.validation_note, t)}</p>
                      ) : null}
                    </td>
                    <td className="border-b border-border py-2.5">
                      {t(wordKey)} ({field.confidence.toFixed(2)})
                    </td>
                    <td className="border-b border-border py-2.5">{field.source}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : null}
      {dropped > 0 ? <p className="mt-3">{t("documents.dropped", { count: dropped })}</p> : null}
    </div>
  );
}
