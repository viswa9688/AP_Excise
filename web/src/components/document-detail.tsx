"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { DocumentCase } from "@/components/document-case";
import { Button } from "@/components/ui/button";
import { ApiError, getDocument, retryDocument } from "@/lib/api";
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
    <>
      <p>
        <Link href="/upload" className="underline">
          {t("documents.back")}
        </Link>
      </p>
      <h1 className="mt-4 text-2xl font-semibold">
        {document?.filename ?? t("documents.loading")}
      </h1>
      {!document && !error ? <p className="mt-3">{t("documents.loading")}</p> : null}
      {error ? (
        <p role="alert" className="mt-4 max-w-prose">
          {error}
        </p>
      ) : null}
      {document ? (
        <>
          <p className="mt-3">
            {t("documents.district")}: {districtLabel(document.district, i18n.language)}
          </p>
          <DocumentCase document={document} onChanged={() => setReload((value) => value + 1)} />
          <p role="status" aria-live="polite" aria-busy={busy} className="mt-3">
            {t("documents.statusLabel")}: {t(`documents.status.${document.processing_status}`)}
          </p>
          <dl className="mt-4 grid max-w-xl gap-2">
            <div>
              <dt className="font-semibold">{t("documents.attempt")}</dt>
              <dd>{document.attempt_count}</dd>
            </div>
            <div>
              <dt className="font-semibold">{t("documents.started")}</dt>
              <dd>{formatWhen(document.started_at, i18n.language) || t("documents.notYet")}</dd>
            </div>
            <div>
              <dt className="font-semibold">{t("documents.finished")}</dt>
              <dd>{formatWhen(document.finished_at, i18n.language) || t("documents.notYet")}</dd>
            </div>
          </dl>
          {reason ? (
            <p role="alert" className="mt-4 max-w-prose">
              {t("documents.error")}: {reason}
            </p>
          ) : null}
          {document.processing_status === "failed" && document.review_status === "open" ? (
            <Button
              type="button"
              className="mt-4 h-11 min-h-11 px-4"
              onClick={() => void onRetry()}
              disabled={retrying}
            >
              {retrying ? t("documents.retrying") : t("documents.retry")}
            </Button>
          ) : null}
          {document.processing_status === "failed" && document.review_status !== "open" ? (
            <p className="mt-4 max-w-prose">{t("documents.reviewStarted")}</p>
          ) : null}
          {document.processing_status === "done" ? (
            <p className="mt-4">
              <Link href={`/upload/${document.id}/review`} className="underline">
                {t("documents.review")}
              </Link>
            </p>
          ) : null}
          <h2 className="mt-8 text-xl font-semibold">{t("documents.steps")}</h2>
          {document.steps.length === 0 ? <p className="mt-3">{t("documents.notYet")}</p> : null}
          <ol className="mt-4 grid gap-6">
            {document.steps.map((step) => (
              <li key={step.id} className="border-border max-w-3xl border-b pb-4">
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
                    <pre className="mt-2 max-w-full whitespace-pre-wrap">{step.plain_text}</pre>
                  </>
                ) : null}
                {step.step === "extract" ? <ExtractedTable step={step} /> : null}
              </li>
            ))}
          </ol>
        </>
      ) : null}
    </>
  );
}

function OcrText({ step }: { step: DocumentStep }) {
  const { t } = useTranslation();
  const pages = ocrPages(step);
  if (pages.length > 0) {
    return (
      <div className="mt-4 grid gap-4">
        {pages.map((page) => (
          <section key={page.page}>
            <h4 className="font-semibold">{t("documents.page", { number: page.page })}</h4>
            <pre className="mt-2 max-w-full whitespace-pre-wrap">{page.text}</pre>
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
          <pre className="mt-2 max-w-full whitespace-pre-wrap">{step.plain_text}</pre>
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
        <table className="w-full border-collapse text-left">
          <caption className="sr-only">{t("documents.fieldsCaption")}</caption>
          <thead>
            <tr>
              <th scope="col" className="border-border border-b py-2 pr-3 font-semibold">
                {t("documents.field")}
              </th>
              <th scope="col" className="border-border border-b py-2 pr-3 font-semibold">
                {t("documents.value")}
              </th>
              <th scope="col" className="border-border border-b py-2 pr-3 font-semibold">
                {t("documents.confidence")}
              </th>
              <th scope="col" className="border-border border-b py-2 font-semibold">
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
                  <th scope="row" className="border-border border-b py-2 pr-3 font-semibold">
                    {fieldLabel(field.path, t)}
                  </th>
                  <td className="border-border border-b py-2 pr-3">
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
                  <td className="border-border border-b py-2 pr-3">
                    {t(wordKey)} ({field.confidence.toFixed(2)})
                  </td>
                  <td className="border-border border-b py-2">{field.source}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      ) : null}
      {dropped > 0 ? <p className="mt-3">{t("documents.dropped", { count: dropped })}</p> : null}
    </div>
  );
}
