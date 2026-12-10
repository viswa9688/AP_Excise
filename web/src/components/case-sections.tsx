"use client";

import { CircleAlert, CircleCheck, CircleHelp } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { ApiError, decideCaseSection, generateCaseSections, getCaseSections } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import type {
  SectionElement,
  SectionSetView,
  SectionSuggestionItem,
  SummaryFact,
} from "@/lib/cases";
import { formatDatesInText, formatRecorded, formatWhen } from "@/lib/dates";
import { documentError } from "@/lib/documents";

export function CaseSections({
  caseId,
  onShowFact,
}: {
  caseId: string;
  onShowFact: (factId: string, value: string) => void;
}) {
  const { t, i18n } = useTranslation();
  const [view, setView] = useState<SectionSetView | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [language, setLanguage] = useState(i18n.language.startsWith("te") ? "te" : "en");
  const [reasons, setReasons] = useState<Record<string, string>>({});

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    getCaseSections(token, caseId)
      .then((result) => {
        if (!cancelled) {
          setView(result);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setError(sectionError(caught, t));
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
    setNotice(t("cases.suggested.writing"));
    try {
      setView(await generateCaseSections(token, caseId));
      setNotice("");
    } catch (caught) {
      setError(sectionError(caught, t));
      setNotice("");
    } finally {
      setBusy(false);
    }
  }

  async function onDecide(
    suggestionId: string,
    decision: "accept" | "reject" | "needs_legal_advice",
  ) {
    const token = readToken();
    const setId = view?.set?.id;
    if (!token || !setId) {
      return;
    }
    setBusy(true);
    setError("");
    try {
      setView(
        await decideCaseSection(
          token,
          caseId,
          setId,
          suggestionId,
          decision,
          reasons[suggestionId] ?? "",
        ),
      );
    } catch (caught) {
      setError(sectionError(caught, t));
    } finally {
      setBusy(false);
    }
  }

  const current = view?.set ?? null;
  const facts = new Map((current?.facts ?? []).map((fact) => [fact.id, fact]));
  const hiddenNames = (view?.similar.hidden.districts ?? [])
    .map((district) => (i18n.language.startsWith("te") ? district.name_te : district.name_en))
    .join(", ");

  return (
    <section className="surface flex flex-col gap-4 p-6" aria-busy={busy}>
      <h2 className="section-title">{t("cases.suggested.title")}</h2>
      <Notice>{t("cases.suggested.machine")}</Notice>
      {view?.llm === "sarvam" ? (
        <Notice tone="warning">{t("cases.suggested.external")}</Notice>
      ) : null}
      {view?.llm_notice === "missing" ? (
        <Notice tone="warning">{t("cases.suggested.missingProvider")}</Notice>
      ) : null}
      {view?.llm_notice === "unrecognised" ? (
        <Notice tone="warning">{t("cases.suggested.unrecognisedProvider")}</Notice>
      ) : null}
      {notice ? <p role="status">{notice}</p> : null}
      {error ? <p role="alert">{error}</p> : null}
      {view?.notice === "no_statutes" ? <p>{t("cases.suggested.noStatutes")}</p> : null}
      {!current && view?.notice !== "no_statutes" ? <p>{t("cases.suggested.none")}</p> : null}
      {current ? (
        <>
          {current.display_status === "out_of_date" ? (
            <>
              <p>{t("cases.suggested.outOfDate")}</p>
              <p>{t("cases.suggested.outOfDateWhy")}</p>
            </>
          ) : (
            <p>
              {t("cases.suggested.generatedAt", {
                when: formatWhen(current.generated_at, i18n.language),
              })}
            </p>
          )}
          {current.corpus_loaded_at ? (
            <p>
              {t("cases.suggested.corpusLoaded", {
                when: formatWhen(current.corpus_loaded_at, i18n.language),
              })}
            </p>
          ) : null}
          <p>{t("cases.suggested.dropped", { count: current.dropped_count })}</p>
          {current.notices.includes("nothing_relevant") ? (
            <p>{t("cases.suggested.nothingRelevant")}</p>
          ) : null}
          {current.notices.includes("act_undetermined") ? (
            <p>{t("cases.suggested.actUndetermined")}</p>
          ) : null}
          {current.notices.includes("act_choice") ? <p>{t("cases.suggested.actChoice")}</p> : null}
          {current.provider === "mock" ? (
            <Notice>{t("cases.suggested.practiceTranslation")}</Notice>
          ) : null}
          {current.translation_failed ? (
            <p role="alert">{t("cases.suggested.translationFailed")}</p>
          ) : null}
          {current.provider !== "mock" && current.provider !== "none" ? (
            <p>
              <button
                type="button"
                className="underline"
                onClick={() => setLanguage(language === "te" ? "en" : "te")}
              >
                {language === "te"
                  ? t("cases.suggested.showEnglish")
                  : t("cases.suggested.showTelugu")}
              </button>
              {language === "te" ? ` ${t("cases.suggested.machineTranslated")}` : null}
            </p>
          ) : null}
          {current.suggestions.length === 0 && !current.notices.includes("nothing_relevant") ? (
            <p>{t("cases.suggested.nothingRelevant")}</p>
          ) : null}
          <SuggestionList
            items={current.suggestions.filter((item) => !weakerSuggestion(item))}
            facts={facts}
            language={language}
            stale={current.stale}
            reasons={reasons}
            onReason={(id, value) =>
              setReasons((currentReasons) => ({ ...currentReasons, [id]: value }))
            }
            onDecide={(id, decision) => void onDecide(id, decision)}
            onShowFact={onShowFact}
          />
          {current.suggestions.some((item) => weakerSuggestion(item)) ? (
            <details>
              <summary className="w-fit cursor-pointer rounded-sm py-1 underline focus-visible:outline-2 focus-visible:outline-offset-2">
                {t("cases.suggested.weaker")}
              </summary>
              <SuggestionList
                items={current.suggestions.filter((item) => weakerSuggestion(item))}
                facts={facts}
                language={language}
                stale={current.stale}
                reasons={reasons}
                onReason={(id, value) =>
                  setReasons((currentReasons) => ({ ...currentReasons, [id]: value }))
                }
                onDecide={(id, decision) => void onDecide(id, decision)}
                onShowFact={onShowFact}
              />
            </details>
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
          ? t("cases.suggested.retry")
          : current
            ? t("cases.suggested.regenerate")
            : t("cases.suggested.generate")}
      </Button>
      <h3 className="mt-2 border-t border-border pt-5 text-lg font-semibold">
        {t("cases.suggested.decidedTitle")}
      </h3>
      {view && view.decided.length === 0 ? <p>{t("cases.suggested.none")}</p> : null}
      <ul className="flex list-disc flex-col gap-3 pl-5">
        {(view?.decided ?? []).map((row) => (
          <li key={row.id}>
            <p>
              {row.act} {row.section}
              {row.heading ? ` — ${row.heading}` : ""}
            </p>
            <blockquote className="rounded-e-lg border-s-4 border-brand bg-surface-raised py-2 ps-4 pe-3">
              {row.statute_text}
            </blockquote>
            <p>
              {t("cases.suggested.wording", {
                source: row.source,
                when: formatRecorded(row.as_of, i18n.language),
              })}
            </p>
            <p>
              {t("cases.suggested.decidedBy", {
                name: row.decided_by,
                when: formatWhen(row.decided_at, i18n.language),
              })}
            </p>
            {row.recheck ? <p>{t("cases.suggested.recheck")}</p> : null}
          </li>
        ))}
      </ul>
      <h3 className="mt-2 border-t border-border pt-5 text-lg font-semibold">
        {t("cases.suggested.similarTitle")}
      </h3>
      <Notice>{t("cases.suggested.similarRough")}</Notice>
      {view && view.similar.cases.length === 0 ? <p>{t("cases.suggested.similarNone")}</p> : null}
      <ul className="flex list-disc flex-col gap-2 pl-5">
        {(view?.similar.cases ?? []).map((row) => (
          <li key={`${row.case_id}-${row.section}`}>
            <Link href={`/cases/${row.case_id}`} className="underline">
              {row.fir_number}
            </Link>
            {` ${row.act} ${row.section}`}
          </li>
        ))}
      </ul>
      {view && view.similar.hidden.count > 0 ? (
        <p>
          {t("cases.suggested.hidden", {
            count: view.similar.hidden.count,
            districts: hiddenNames,
          })}
        </p>
      ) : null}
    </section>
  );
}

function SuggestionList({
  items,
  facts,
  language,
  stale,
  reasons,
  onReason,
  onDecide,
  onShowFact,
}: {
  items: SectionSuggestionItem[];
  facts: Map<string, SummaryFact>;
  language: string;
  stale: boolean;
  reasons: Record<string, string>;
  onReason: (id: string, value: string) => void;
  onDecide: (id: string, decision: "accept" | "reject" | "needs_legal_advice") => void;
  onShowFact: (factId: string, value: string) => void;
}) {
  if (items.length === 0) {
    return null;
  }
  return (
    <ol className="flex list-none flex-col gap-4 p-0">
      {items.map((item) => (
        <Suggestion
          key={item.id}
          item={item}
          facts={facts}
          language={language}
          stale={stale}
          reason={reasons[item.id] ?? ""}
          onReason={(value) => onReason(item.id, value)}
          onDecide={(decision) => onDecide(item.id, decision)}
          onShowFact={onShowFact}
        />
      ))}
    </ol>
  );
}

function Suggestion({
  item,
  facts,
  language,
  stale,
  reason,
  onReason,
  onDecide,
  onShowFact,
}: {
  item: SectionSuggestionItem;
  facts: Map<string, SummaryFact>;
  language: string;
  stale: boolean;
  reason: string;
  onReason: (value: string) => void;
  onDecide: (decision: "accept" | "reject" | "needs_legal_advice") => void;
  onShowFact: (factId: string, value: string) => void;
}) {
  const { t, i18n } = useTranslation();
  const translated = item.translation;
  const showTelugu = language === "te" && translated && !translated.hidden;
  const reasonText = showTelugu && translated ? translated.reason : item.reason;
  return (
    <li className="surface-inset flex flex-col gap-3 p-5">
      <p className="text-lg font-semibold">
        {item.act} {item.section}
        {item.heading ? ` — ${item.heading}` : ""}
      </p>
      <blockquote className="rounded-e-lg border-s-4 border-brand bg-surface-raised py-2 ps-4 pe-3">
        {item.statute_text}
      </blockquote>
      <p>
        {t("cases.suggested.wording", {
          source: item.source,
          when: formatRecorded(item.as_of, i18n.language),
        })}
      </p>
      <p>{formatDatesInText(reasonText, showTelugu ? "te" : "en")}</p>
      {language === "te" && translated?.hidden ? <p>{t("cases.suggested.digitChanged")}</p> : null}
      <details className="mt-2">
        <summary className="w-fit cursor-pointer rounded-sm py-1 underline focus-visible:outline-2 focus-visible:outline-offset-2">
          {t("cases.summary.sources")}
        </summary>
        <div>
          {item.fact_ids.map((factId) => {
            const fact = facts.get(factId);
            const label = fact ? formatRecorded(fact.value, i18n.language) : factId;
            return (
              <Button
                key={factId}
                type="button"
                size="sm"
                className="mr-2 mt-2"
                onClick={() => onShowFact(factId, label)}
              >
                {label}
              </Button>
            );
          })}
        </div>
      </details>
      <h4 className="mt-2 font-semibold">{t("cases.suggested.elements")}</h4>
      <ul className="flex list-none flex-col gap-1 pl-0">
        {item.elements.map((element, index) => (
          <li key={`${element.label}-${index}`} className="flex items-start gap-2">
            <ElementIcon state={element.state} />
            <span>
              {elementLabel(element, translated?.elements[index], Boolean(showTelugu))}
              {": "}
              {t(`cases.suggested.${element.state === "not_shown" ? "notShown" : element.state}`)}
            </span>
          </li>
        ))}
      </ul>
      {item.considerations.length > 0 ? (
        <>
          <h4 className="mt-2 font-semibold">{t("cases.suggested.considerations")}</h4>
          <ul className="list-disc pl-5">
            {item.considerations.map((line, index) => (
              <li key={line}>
                {showTelugu && translated?.considerations[index]
                  ? translated.considerations[index]
                  : line}
              </li>
            ))}
          </ul>
        </>
      ) : null}
      <p className="w-fit rounded-full bg-secondary px-3 py-1 text-sm font-semibold text-secondary-foreground">
        {t("cases.suggested.confidence")}: {t(`cases.suggested.${item.confidence}`)}
      </p>
      {item.match_terms === 1 ? <p>{t("cases.suggested.oneTerm")}</p> : null}
      {stale ? null : (
        <form
          className="mt-1 flex flex-col gap-3 border-t border-border pt-4"
          onSubmit={(event) => {
            event.preventDefault();
          }}
        >
          <label className="flex max-w-xl flex-col gap-1.5 text-sm font-semibold">
            {t("cases.suggested.reason")}
            <input
              className="field"
              value={reason}
              onChange={(event) => onReason(event.target.value)}
            />
          </label>
          <p className="flex flex-wrap gap-3">
            <Button type="button" className="h-11 min-h-11 px-4" onClick={() => onDecide("accept")}>
              {t("cases.suggested.accept")}
            </Button>
            <Button
              type="button"
              variant="outline"
              className="h-11 min-h-11 px-4"
              onClick={() => onDecide("reject")}
            >
              {t("cases.suggested.reject")}
            </Button>
            <Button
              type="button"
              variant="outline"
              className="h-11 min-h-11 px-4"
              onClick={() => onDecide("needs_legal_advice")}
            >
              {t("cases.suggested.needsAdvice")}
            </Button>
          </p>
        </form>
      )}
    </li>
  );
}

function weakerSuggestion(item: SectionSuggestionItem): boolean {
  return item.confidence === "weak" || item.match_terms === 1;
}

function ElementIcon({ state }: { state: SectionElement["state"] }) {
  if (state === "shown") {
    return <CircleCheck aria-hidden="true" className="mt-1 size-4 shrink-0" />;
  }
  if (state === "not_shown") {
    return <CircleAlert aria-hidden="true" className="mt-1 size-4 shrink-0" />;
  }
  return <CircleHelp aria-hidden="true" className="mt-1 size-4 shrink-0" />;
}

function elementLabel(
  element: SectionElement,
  translated: string | undefined,
  showTelugu: boolean,
) {
  if (showTelugu && translated) {
    return translated;
  }
  return element.label;
}

function sectionError(caught: unknown, t: (key: string) => string): string {
  const code = caught instanceof ApiError ? caught.code : "request_failed";
  return documentError(code, t);
}
