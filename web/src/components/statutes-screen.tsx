"use client";

import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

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
    <section className="flex flex-col gap-4">
      <h1 className="text-2xl font-semibold">{t("pages.statutes.title")}</h1>
      <p>{t("pages.statutes.body")}</p>
      {error ? <p role="alert">{error}</p> : null}
      {corpora && corpora.length === 0 ? <p>{t("pages.statutes.empty")}</p> : null}
      <ol className="flex list-decimal flex-col gap-6 pl-5">
        {(corpora ?? []).map((corpus) => (
          <li key={corpus.id}>
            <p>
              {t("pages.statutes.loaded", { when: formatWhen(corpus.loaded_at, i18n.language) })}
            </p>
            <p>{t("pages.statutes.warnings", { count: corpus.warnings.length })}</p>
            {corpus.warnings.length > 0 ? (
              <ul className="list-disc pl-5">
                {corpus.warnings.map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
              </ul>
            ) : null}
            <ul className="mt-2 flex list-disc flex-col gap-2 pl-5">
              {corpus.acts.map((act) => (
                <li key={`${corpus.id}-${act.short_name}`}>
                  <p>
                    {act.name} ({act.short_name})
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
                  <p>{act.source}</p>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
    </section>
  );
}
