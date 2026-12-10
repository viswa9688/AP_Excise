"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { ApiError, attachDocumentToCase, detachDocumentCase, listCases } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import { documentError, type CaseSummary, type DocumentDetail } from "@/lib/documents";

export function DocumentCase({
  document,
  onChanged,
}: {
  document: DocumentDetail;
  onChanged: () => void;
}) {
  const { t } = useTranslation();
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [caseId, setCaseId] = useState(document.case_id ?? "");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [confirming, setConfirming] = useState(false);
  const current = cases.find((item) => item.id === document.case_id);

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    listCases(token, document.district.id)
      .then((rows) => {
        if (!cancelled) {
          setCases(rows);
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
  }, [document.district.id, t]);

  async function onAttach(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const token = readToken();
    if (!token || !caseId) {
      return;
    }
    if (document.review_status === "in_review" && !confirming) {
      setConfirming(true);
      setError("");
      return;
    }
    setError("");
    try {
      await attachDocumentToCase(token, document.id, caseId, confirming);
      setNotice(t("documents.caseMoved"));
      setConfirming(false);
      onChanged();
    } catch (caught: unknown) {
      const code = caught instanceof ApiError ? caught.code : "request_failed";
      if (code === "review_in_progress") {
        setConfirming(true);
      }
      setError(documentError(code, t));
    }
  }

  async function onDetach() {
    const token = readToken();
    if (!token) {
      return;
    }
    const confirm = document.review_status === "in_review";
    setError("");
    try {
      await detachDocumentCase(token, document.id, confirm);
      setNotice(t("documents.caseMoved"));
      onChanged();
    } catch (caught: unknown) {
      setError(documentError(caught instanceof ApiError ? caught.code : "request_failed", t));
    }
  }

  return (
    <section className="surface flex max-w-xl flex-col gap-3 p-5">
      <h2 className="section-title">{t("documents.caseHeading")}</h2>
      {document.case_id ? (
        <p className="mt-3">
          <Link href={`/cases/${document.case_id}`} className="underline">
            {current?.fir_number ?? t("cases.open")}
          </Link>
        </p>
      ) : (
        <p className="mt-3">{t("documents.noCase")}</p>
      )}
      <p role="status">{notice}</p>
      {error ? <p role="alert">{error}</p> : null}
      {confirming ? <p role="alert">{t("documents.reviewMoveWarning")}</p> : null}
      <form className="grid gap-3" onSubmit={onAttach}>
        <label className="flex flex-col gap-1.5 text-sm font-semibold">
          {t("documents.chooseCase")}
          <select
            className="field"
            value={caseId}
            onChange={(event) => {
              setCaseId(event.target.value);
              setConfirming(false);
            }}
          >
            <option value="">{t("documents.chooseCase")}</option>
            {cases.map((item) => (
              <option key={item.id} value={item.id}>
                {item.fir_number}
              </option>
            ))}
          </select>
        </label>
        <Button type="submit" className="h-11 min-h-11 w-fit px-4" disabled={!caseId}>
          {confirming ? t("cases.confirmMove") : t("documents.attachCase")}
        </Button>
      </form>
      {document.case_id ? (
        <Button
          type="button"
          variant="outline"
          className="h-11 min-h-11 w-fit px-4"
          onClick={() => void onDetach()}
        >
          {document.review_status === "in_review"
            ? t("cases.confirmMove")
            : t("documents.detachCase")}
        </Button>
      ) : null}
    </section>
  );
}
