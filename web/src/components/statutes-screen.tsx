"use client";

import { BookOpen, Scale } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { EmptyState } from "@/components/ui/empty-state";
import { Notice } from "@/components/ui/notice";
import { PageHeader } from "@/components/ui/page-header";
import { ApiError, listStatutes } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import type { StatuteCorpusView } from "@/lib/cases";
import { formatRecorded, formatWhen } from "@/lib/dates";
import { documentError } from "@/lib/documents";

export function StatutesScreen() {
  const { t, i18n } = useTranslation();
  const [corpora, setCorpora] = useState<StatuteCorpusView[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    listStatutes(token)
      .then((result) => {
        if (!cancelled) {
          setCorpora(result.corpora);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          const code = caught instanceof ApiError ? caught.code : "request_failed";
          setError(documentError(code, t));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [t]);

  return (
    <section className="flex flex-col gap-6">
      <PageHeader
        title={t("pages.statutes.title")}
        icon={Scale}
        description={t("pages.statutes.body")}
      />
      {error ? <p role="alert">{error}</p> : null}
      {corpora && corpora.length === 0 ? (
        <EmptyState icon={Scale}>{t("pages.statutes.empty")}</EmptyState>
      ) : null}
      <ol className="flex list-none flex-col gap-5 p-0">
        {(corpora ?? []).map((corpus) => (
          <li key={corpus.id} className="surface flex flex-col gap-4 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="font-semibold">
                {t("pages.statutes.loaded", { when: formatWhen(corpus.loaded_at, i18n.language) })}
              </p>
              <p className="rounded-full bg-muted px-3 py-1 text-sm font-medium">
                {t("pages.statutes.warnings", { count: corpus.warnings.length })}
              </p>
            </div>
            {corpus.warnings.length > 0 ? (
              <ul className="flex list-none flex-col gap-2 p-0">
                {corpus.warnings.map((warning) => (
                  <li key={warning}>
                    <Notice tone="warning">{warning}</Notice>
                  </li>
                ))}
              </ul>
            ) : null}
            <ul className="grid list-none gap-3 p-0 md:grid-cols-2">
              {corpus.acts.map((act) => (
                <li
                  key={`${corpus.id}-${act.short_name}`}
                  className="surface-inset flex flex-col gap-1.5 p-4 text-sm"
                >
                  <p className="flex items-start gap-2 text-base font-semibold">
                    <BookOpen
                      aria-hidden="true"
                      className="mt-0.5 size-4 shrink-0 text-muted-foreground"
                    />
                    <span>
                      {act.name} ({act.short_name})
                    </span>
                  </p>
                  <p>
                    {t("pages.statutes.provisions", { count: act.provision_count })}
                    {". "}
                    {t("pages.statutes.synonyms", { count: act.synonym_count })}
                  </p>
                  <p>
                    {t("pages.statutes.asOf", {
                      when: formatRecorded(act.as_of, i18n.language),
                    })}
                    {". "}
                    {t("pages.statutes.commencement", {
                      when: formatRecorded(act.commencement, i18n.language),
                    })}
                    {act.repeal
                      ? `. ${t("pages.statutes.repeal", {
                          when: formatRecorded(act.repeal, i18n.language),
                        })}`
                      : ""}
                  </p>
                  <p className="break-all text-muted-foreground">{act.source}</p>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
    </section>
  );
}
