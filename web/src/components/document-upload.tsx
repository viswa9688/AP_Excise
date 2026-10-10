"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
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

const fieldClass =
  "border-border bg-background text-foreground min-h-11 w-full rounded-lg border px-3 py-2";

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
    <>
      <h1 className="text-2xl font-semibold">{t("documents.title")}</h1>
      {providers ? <ProviderCopy status={providers} /> : null}
      <form className="mt-6 grid max-w-xl gap-4" onSubmit={onSubmit}>
        <div className="grid gap-2">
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
        <div className="grid gap-2">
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
        <div className="grid gap-2">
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
        <div className="grid gap-2">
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
          <p role="alert" className="max-w-prose">
            {error}
          </p>
        ) : null}
        <Button type="submit" className="h-11 min-h-11 w-fit px-4" disabled={submitting}>
          {submitting ? t("documents.uploading") : t("documents.submit")}
        </Button>
      </form>
      <table className="mt-10 w-full border-collapse text-left">
        <caption className="sr-only">{t("documents.listCaption")}</caption>
        <thead>
          <tr>
            <th scope="col" className="border-border border-b py-3 pr-4 font-semibold">
              {t("documents.file")}
            </th>
            <th scope="col" className="border-border border-b py-3 pr-4 font-semibold">
              {t("documents.statusLabel")}
            </th>
            <th scope="col" className="border-border border-b py-3 font-semibold">
              {t("documents.uploadedAt")}
            </th>
          </tr>
        </thead>
        <tbody>
          {documents.map((document) => (
            <tr key={document.id}>
              <td className="border-border border-b py-3 pr-4">
                <Link href={`/upload/${document.id}`} className="underline">
                  {document.filename}
                </Link>
              </td>
              <td className="border-border border-b py-3 pr-4">
                {t(`documents.status.${document.processing_status}`)}
              </td>
              <td className="border-border border-b py-3">
                {formatWhen(document.created_at, i18n.language)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {!loading && documents.length === 0 ? <p className="mt-4">{t("documents.empty")}</p> : null}
      {loading ? <p className="mt-4">{t("documents.loading")}</p> : null}
    </>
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
      <p className="mt-3 max-w-prose">
        {external ? t("documents.externalNotice") : t("documents.intro")}
      </p>
      {ocrKey ? <p className="mt-3 max-w-prose">{t(ocrKey)}</p> : null}
      {llmKey ? <p className="mt-3 max-w-prose">{t(llmKey)}</p> : null}
    </>
  );
}
