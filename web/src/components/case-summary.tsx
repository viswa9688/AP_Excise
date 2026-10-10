"use client";

import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import {
  ApiError,
  decideCaseSummary,
  flagCaseSummary,
  generateCaseSummary,
  getCaseSummary,
} from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import type { CaseSummaryView, SummaryFact } from "@/lib/cases";
import { documentError, formatWhen } from "@/lib/documents";

export function CaseSummary({
  caseId,
  onShowFact,
}: {
  caseId: string;
  onShowFact: (factId: string, value: string) => void;
}) {
  const { t, i18n } = useTranslation();
  const [view, setView] = useState<CaseSummaryView | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [language, setLanguage] = useState(i18n.language.startsWith("te") ? "te" : "en");
  const [comments, setComments] = useState<Record<string, string>>({});

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    getCaseSummary(token, caseId)
      .then((next) => {
        if (!cancelled) {
          setView(next);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setError(summaryError(caught, t));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [caseId, t]);

  async function onGenerate() {
    const token = readToken();
    if (!token) {
      return;
    }
    setBusy(true);
    setError("");
    setNotice(t("cases.summary.writing"));
    try {
      setView(await generateCaseSummary(token, caseId));
      setNotice("");
    } catch (caught: unknown) {
      setError(summaryError(caught, t));
      setNotice("");
    } finally {
      setBusy(false);
    }
  }

  async function onDecide(decision: "approve" | "reject") {
    const token = readToken();
    if (!token || !view?.summary) {
      return;
    }
    setError("");
    try {
      setView(await decideCaseSummary(token, caseId, view.summary.id, decision));
      setNotice(t("cases.saved"));
    } catch (caught: unknown) {
      setError(summaryError(caught, t));
    }
  }

  async function onFlag(claimId: string) {
    const token = readToken();
    if (!token || !view?.summary) {
      return;
    }
    setError("");
    try {
      setView(
        await flagCaseSummary(token, caseId, view.summary.id, claimId, comments[claimId] ?? ""),
      );
      setNotice(t("cases.summary.flagged"));
    } catch (caught: unknown) {
      setError(summaryError(caught, t));
    }
  }

  const summary = view?.summary ?? null;
  const facts = new Map((summary?.facts ?? []).map((fact) => [fact.id, fact]));
  return (
    <section className="flex flex-col gap-3" aria-busy={busy}>
      <h2 className="text-xl font-semibold">{t("cases.summary.title")}</h2>
      <p>{t("cases.summary.machine")}</p>
      <p>{t("cases.summary.linkedOmitted")}</p>
      {view?.llm === "sarvam" ? <p>{t("cases.summary.external")}</p> : null}
      {view?.llm_notice === "missing" ? <p>{t("documents.fallbackLlmMissing")}</p> : null}
      {view?.llm_notice === "unrecognised" ? <p>{t("documents.fallbackLlmUnknown")}</p> : null}
      <p role="status">{notice}</p>
      {error ? <p role="alert">{error}</p> : null}
      {!summary ? <p>{t("cases.summary.none")}</p> : null}
      {summary ? (
        <>
          <p>
            {t(
              `cases.summary.${summary.display_status === "out_of_date" ? "outOfDate" : summary.display_status}`,
            )}
            .{" "}
            {t("cases.summary.generatedAt", {
              when: formatWhen(summary.generated_at, i18n.language),
            })}
          </p>
          {summary.stale ? <p>{t("cases.summary.outOfDateWhy")}</p> : null}
          <p>{t("cases.summary.dropped", { count: summary.dropped_count })}</p>
          <p>{t("cases.summary.excluded", { count: summary.excluded_count })}</p>
          {summary.provider === "mock" ? <p>{t("cases.summary.practiceTranslation")}</p> : null}
          {summary.translation_failed ? (
            <p role="alert">{t("cases.summary.translationFailed")}</p>
          ) : null}
          {summary.provider !== "mock" ? (
            <p>
              <button
                type="button"
                className="underline"
                onClick={() => setLanguage(language === "te" ? "en" : "te")}
              >
                {language === "te" ? t("cases.summary.showEnglish") : t("cases.summary.showTelugu")}
              </button>
              {language === "te" ? ` ${t("cases.summary.machineTranslated")}` : null}
            </p>
          ) : null}
          <ol className="flex list-decimal flex-col gap-4 pl-5">
            {summary.claims.map((claim) => {
              const cited = claim.fact_ids
                .map((id) => facts.get(id))
                .filter((fact): fact is SummaryFact => Boolean(fact));
              const showTelugu =
                language === "te" && claim.translation && !claim.translation_hidden;
              return (
                <li key={claim.id}>
                  <p>{showTelugu ? claim.translation : claim.text}</p>
                  {language === "te" && claim.translation_hidden ? (
                    <p>{t("cases.summary.digitChanged")}</p>
                  ) : null}
                  <p>
                    {claim.fact_ids.map((factId) => {
                      const fact = facts.get(factId);
                      return (
                        <Button
                          key={factId}
                          type="button"
                          className="mr-2 mt-2 h-11 min-h-11 px-3"
                          onClick={() => onShowFact(factId, fact?.value ?? factId)}
                        >
                          {fact?.value ?? factId}
                        </Button>
                      );
                    })}
                  </p>
                  <p>
                    {t("cases.summary.cited")}: {cited.map((fact) => fact.value).join("; ")}
                  </p>
                  <form
                    className="mt-2 flex flex-col gap-2 sm:flex-row sm:items-end"
                    onSubmit={(event) => {
                      event.preventDefault();
                      void onFlag(claim.id);
                    }}
                  >
                    <label className="flex flex-1 flex-col gap-1">
                      {t("cases.summary.flagComment")}
                      <input
                        className="h-11 min-h-11 rounded-md border border-border bg-background px-3"
                        value={comments[claim.id] ?? ""}
                        onChange={(event) =>
                          setComments((current) => ({ ...current, [claim.id]: event.target.value }))
                        }
                      />
                    </label>
                    <Button type="submit" className="h-11 min-h-11 px-4">
                      {t("cases.summary.flag")}
                    </Button>
                  </form>
                </li>
              );
            })}
          </ol>
          {view?.can_decide && summary.display_status === "draft" ? (
            <p className="flex flex-wrap gap-3">
              <Button
                type="button"
                className="h-11 min-h-11 px-4"
                onClick={() => void onDecide("approve")}
              >
                {t("cases.summary.approve")}
              </Button>
              <Button
                type="button"
                className="h-11 min-h-11 px-4"
                onClick={() => void onDecide("reject")}
              >
                {t("cases.summary.reject")}
              </Button>
            </p>
          ) : null}
        </>
      ) : null}
      <Button
        type="button"
        className="h-11 min-h-11 w-fit px-4"
        onClick={() => void onGenerate()}
        disabled={busy}
      >
        {error
          ? t("cases.summary.retry")
          : summary
            ? t("cases.summary.regenerate")
            : t("cases.summary.generate")}
      </Button>
    </section>
  );
}

function summaryError(caught: unknown, t: (key: string) => string): string {
  const code = caught instanceof ApiError ? caught.code : "request_failed";
  return documentError(code, t);
}
