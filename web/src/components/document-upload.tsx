"use client";

import { FileText, FileUp, Upload } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { PageHeader } from "@/components/ui/page-header";
import { Label } from "@/components/ui/label";
import {
  ApiError,
  listCases,
  listDistricts,
  listDocuments,
  providerStatus,
  uploadDocument,
} from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import {
  districtLabel,
  documentError,
  formatWhen,
  type CaseSummary,
  type DocumentSummary,
  type ProviderStatus,
} from "@/lib/documents";
import type { District } from "@/lib/types";

const fieldClass = "field";

const STATUS_TONE: Record<string, BadgeTone> = {
  queued: "neutral",
  running: "info",
  failed: "danger",
  done: "success",
};

export function DocumentUpload() {
  const { t, i18n } = useTranslation();
  const router = useRouter();
  const [districts, setDistricts] = useState<District[]>([]);
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [districtId, setDistrictId] = useState("");
  const [providers, setProviders] = useState<ProviderStatus | null>(null);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    Promise.all([listDistricts(token), listDocuments(token), providerStatus(token)])
      .then(([nextDistricts, nextDocuments, nextProviders]) => {
        if (cancelled) {
          return;
        }
        setDistricts(nextDistricts);
        setDocuments(nextDocuments);
        setProviders(nextProviders);
        if (nextDistricts.length === 1) {
          const only = nextDistricts[0].id;
          setDistrictId(only);
          listCases(token, only)
            .then((rows) => {
              if (!cancelled) {
                setCases(rows);
              }
            })
            .catch((caught: unknown) => {
              if (!cancelled) {
                setError(
                  documentError(caught instanceof ApiError ? caught.code : "request_failed", t),
                );
              }
            });
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setError(documentError(caught instanceof ApiError ? caught.code : "request_failed", t));
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [t]);

  function onDistrictChange(next: string) {
    setDistrictId(next);
    setCases([]);
    const token = readToken();
    if (!token || !next) {
      return;
    }
    listCases(token, next)
      .then((rows) => setCases(rows))
      .catch((caught: unknown) => {
        setError(documentError(caught instanceof ApiError ? caught.code : "request_failed", t));
      });
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const token = readToken();
    if (!token) {
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      const created = await uploadDocument(token, new FormData(event.currentTarget));
      router.push(`/upload/${created.id}`);
    } catch (caught: unknown) {
      setError(documentError(caught instanceof ApiError ? caught.code : "request_failed", t));
      setSubmitting(false);
    }
  }

  return (
    <section className="flex flex-col gap-8">
      <PageHeader title={t("documents.title")} icon={Upload}>
        {providers ? <ProviderCopy status={providers} /> : null}
      </PageHeader>
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)]">
        <form className="surface grid gap-5 p-6 lg:sticky lg:top-24" onSubmit={onSubmit}>
          <div className="flex items-center gap-3">
            <span className="icon-tile bg-info text-info-border">
              <FileUp aria-hidden="true" className="size-5" />
            </span>
            <h2 className="section-title">{t("documents.submit")}</h2>
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="file">{t("documents.file")}</Label>
            <input
              id="file"
              name="file"
              type="file"
              required
              accept=".pdf,.png,.jpg,.jpeg,.webp,application/pdf,image/png,image/jpeg,image/webp"
              className={fieldClass}
            />
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="district_id">{t("documents.district")}</Label>
            <select
              id="district_id"
              name="district_id"
              required
              className={fieldClass}
              value={districtId}
              onChange={(event) => onDistrictChange(event.target.value)}
            >
              <option value="">{t("documents.chooseDistrict")}</option>
              {districts.map((district) => (
                <option key={district.id} value={district.id}>
                  {districtLabel(district, i18n.language)}
                </option>
              ))}
            </select>
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="case_id">{t("documents.case")}</Label>
            <select
              key={districtId}
              id="case_id"
              name="case_id"
              className={fieldClass}
              defaultValue=""
            >
              <option value="">{t("documents.noCase")}</option>
              {cases.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.fir_number}
                </option>
              ))}
            </select>
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="simulate_failure">{t("documents.failure")}</Label>
            <select
              id="simulate_failure"
              name="simulate_failure"
              className={fieldClass}
              defaultValue=""
            >
              <option value="">{t("documents.failureNone")}</option>
              <option value="ocr">{t("documents.failureOcr")}</option>
              <option value="extract">{t("documents.failureExtract")}</option>
            </select>
          </div>
          {error ? (
            <p
              role="alert"
              className="rounded-lg border border-danger-edge bg-danger px-3 py-2 text-sm font-medium text-danger-foreground"
            >
              {error}
            </p>
          ) : null}
          <Button type="submit" className="h-11 min-h-11 w-full gap-2 px-4" disabled={submitting}>
            <Upload aria-hidden="true" />
            {submitting ? t("documents.uploading") : t("documents.submit")}
          </Button>
        </form>
        <div className="surface overflow-x-auto">
          <table className="text-start">
            <caption className="sr-only">{t("documents.listCaption")}</caption>
            <thead>
              <tr>
                <th scope="col" className="border-b border-border py-3 text-start">
                  {t("documents.file")}
                </th>
                <th scope="col" className="border-b border-border py-3 text-start">
                  {t("documents.statusLabel")}
                </th>
                <th scope="col" className="border-b border-border py-3 text-start">
                  {t("documents.uploadedAt")}
                </th>
              </tr>
            </thead>
            <tbody>
              {documents.map((document) => (
                <tr key={document.id}>
                  <td className="border-b border-border py-3">
                    <span className="flex items-center gap-2.5">
                      <FileText
                        aria-hidden="true"
                        className="size-4 shrink-0 text-muted-foreground"
                      />
                      <Link href={`/upload/${document.id}`} className="underline">
                        {document.filename}
                      </Link>
                    </span>
                  </td>
                  <td className="border-b border-border py-3">
                    <Badge tone={STATUS_TONE[document.processing_status] ?? "neutral"}>
                      {t(`documents.status.${document.processing_status}`)}
                    </Badge>
                  </td>
                  <td className="border-b border-border py-3 text-sm whitespace-nowrap text-muted-foreground">
                    {formatWhen(document.created_at, i18n.language)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!loading && documents.length === 0 ? (
            <p className="px-4 py-6 text-center text-muted-foreground">{t("documents.empty")}</p>
          ) : null}
          {loading ? (
            <p className="px-4 py-6 text-muted-foreground">{t("documents.loading")}</p>
          ) : null}
        </div>
      </div>
    </section>
  );
}

function ProviderCopy({ status }: { status: ProviderStatus }) {
  const { t } = useTranslation();
  const external = status.ocr === "sarvam" || status.llm === "sarvam";
  const ocrKey =
    status.ocr_notice === "missing"
      ? "documents.fallbackOcrMissing"
      : status.ocr_notice === "unrecognised"
        ? "documents.fallbackOcrUnknown"
        : "";
  const llmKey =
    status.llm_notice === "missing"
      ? "documents.fallbackLlmMissing"
      : status.llm_notice === "unrecognised"
        ? "documents.fallbackLlmUnknown"
        : "";
  return (
    <>
      <p className="max-w-prose text-muted-foreground">
        {external ? t("documents.externalNotice") : t("documents.intro")}
      </p>
      {ocrKey ? <Notice tone="warning">{t(ocrKey)}</Notice> : null}
      {llmKey ? <Notice tone="warning">{t(llmKey)}</Notice> : null}
    </>
  );
}
