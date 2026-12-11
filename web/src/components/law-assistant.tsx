"use client";

import {
  BookOpenText,
  ExternalLink,
  FileText,
  Gavel,
  Loader2,
  RotateCcw,
  Send,
  Sparkles,
} from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";

import { CaseBriefAnswer, CaseMatchesAnswer } from "@/components/assistant-case";
import { DossierAnswer, type AskFollowUp } from "@/components/assistant-dossier";
import { PeopleAnswer } from "@/components/assistant-people";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { PageHeader } from "@/components/ui/page-header";
import { ApiError, askLibrary, getLibrary, getLibraryFile } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import { CASE_TOPICS, type CaseTopic } from "@/lib/case-brief";
import { DOSSIER_TOPICS, type DossierTopic } from "@/lib/dossier";
import {
  splitCitations,
  type ChatTurn,
  type LibraryAnswer,
  type LibraryIndex,
  type LibrarySource,
} from "@/lib/library";

type Message =
  | { id: number; role: "user"; content: string }
  | { id: number; role: "assistant"; reply: LibraryAnswer }
  | { id: number; role: "error"; content: string };

const SUGGESTIONS = ["s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8"] as const;
const CASE_TOPIC_SET = new Set<string>(CASE_TOPICS);
const DOSSIER_TOPIC_SET = new Set<string>(DOSSIER_TOPICS);

export function LawAssistant() {
  const { t, i18n } = useTranslation();
  const [library, setLibrary] = useState<LibraryIndex | null>(null);
  const [loadError, setLoadError] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const nextId = useRef(1);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    getLibrary(token)
      .then((body) => {
        if (!cancelled) {
          setLibrary(body);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setLoadError(t("assistant.loadFailed"));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [t]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  const ask: AskFollowUp = async (text, context) => {
    const token = readToken();
    const cleaned = text.trim();
    if (!token || !cleaned || busy) {
      return;
    }
    // A typed follow-up ("where do his associates sell?", "what is still pending?") is about
    // the last person or case analysed.
    const subject = [...messages]
      .reverse()
      .find(
        (message): message is Extract<Message, { role: "assistant" }> =>
          message.role === "assistant" &&
          (message.reply.kind === "dossier" ||
            message.reply.kind === "case" ||
            (message.reply.kind === "analysis" && Boolean(message.reply.subject))),
      )?.reply;
    const subjectPerson = context
      ? undefined
      : (subject?.dossier?.person_id ??
        (subject?.subject?.kind === "person" ? subject.subject.id : undefined));
    const subjectCase = context
      ? undefined
      : (subject?.brief?.case_id ??
        (subject?.subject?.kind === "case" ? subject.subject.id : undefined));
    const history: ChatTurn[] = messages.flatMap((message): ChatTurn[] =>
      message.role === "user"
        ? [{ role: "user", content: message.content }]
        : message.role === "assistant" &&
            (message.reply.kind === "law" || message.reply.kind === "analysis") &&
            message.reply.found
          ? [{ role: "assistant", content: message.reply.answer }]
          : [],
    );
    setMessages((current) => [
      ...current,
      { id: nextId.current++, role: "user", content: cleaned },
    ]);
    setQuestion("");
    setBusy(true);
    try {
      const reply = await askLibrary(token, {
        question: cleaned,
        history: history.slice(-6),
        language: i18n.language === "te" ? "te" : "en",
        person_id: context?.personId ?? subjectPerson,
        case_id: context?.caseId ?? subjectCase,
        focus: context?.focus,
      });
      setMessages((current) => [...current, { id: nextId.current++, role: "assistant", reply }]);
    } catch (caught: unknown) {
      const code = caught instanceof ApiError ? caught.code : "request_failed";
      const key = ["validation", "library_empty"].includes(code) ? code : "request_failed";
      setMessages((current) => [
        ...current,
        { id: nextId.current++, role: "error", content: t(`assistant.errors.${key}`) },
      ]);
    } finally {
      setBusy(false);
      inputRef.current?.focus();
    }
  };

  // Opened from a case or person page (/assistant?case=… or ?person=…): analyse it at once.
  const params = useSearchParams();
  const opened = useRef(false);
  const askRef = useRef(ask);
  useEffect(() => {
    askRef.current = ask;
  });
  useEffect(() => {
    const caseId = params.get("case");
    const personId = params.get("person");
    if (opened.current || (!caseId && !personId)) {
      return;
    }
    opened.current = true;
    if (caseId) {
      void askRef.current(t("brief.analyseThisCase"), { caseId, focus: "summary" });
    } else if (personId) {
      void askRef.current(t("brief.analyseThisPerson"), { personId, focus: "summary" });
    }
  }, [params, t]);

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    void ask(question);
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void ask(question);
    }
  }

  const documents = library?.documents ?? [];
  const passages = documents.reduce((sum, item) => sum + item.passages, 0);

  return (
    <section className="flex flex-col gap-6">
      <PageHeader
        title={t("assistant.title")}
        icon={BookOpenText}
        description={t("assistant.description")}
        actions={
          messages.length > 0 ? (
            <Button variant="secondary" onClick={() => setMessages([])} disabled={busy}>
              <RotateCcw aria-hidden="true" className="size-4" />
              {t("assistant.newChat")}
            </Button>
          ) : null
        }
      />

      {loadError ? <Notice tone="error">{loadError}</Notice> : null}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_18rem]">
        <div className="surface flex min-h-[32rem] flex-col overflow-hidden">
          <div
            className="flex flex-1 flex-col gap-5 overflow-y-auto p-4 sm:p-6"
            aria-live="polite"
            aria-busy={busy}
          >
            {messages.length === 0 ? (
              <div className="flex flex-col items-center gap-5 py-6 text-center">
                <span className="icon-tile size-14 rounded-2xl bg-secondary text-secondary-foreground">
                  <Gavel aria-hidden="true" className="size-7" />
                </span>
                <div className="flex max-w-prose flex-col gap-1">
                  <h2 className="text-lg font-semibold">{t("assistant.emptyTitle")}</h2>
                  <p className="text-sm text-muted-foreground">
                    {library
                      ? t("assistant.emptyBody", { documents: documents.length, passages })
                      : t("assistant.loading")}
                  </p>
                </div>
                <ul className="grid w-full max-w-2xl gap-2 sm:grid-cols-2">
                  {SUGGESTIONS.map((key) => (
                    <li key={key}>
                      <button
                        type="button"
                        onClick={() => void ask(t(`assistant.suggestions.${key}`))}
                        className="min-h-11 w-full rounded-lg border border-border bg-background px-3 py-2 text-left text-sm transition-colors hover:border-primary hover:bg-secondary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
                      >
                        {t(`assistant.suggestions.${key}`)}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              messages.map((message) =>
                message.role === "user" ? (
                  <div key={message.id} className="flex justify-end">
                    <p className="max-w-[85%] rounded-2xl rounded-br-sm bg-primary px-4 py-2.5 text-sm whitespace-pre-wrap text-primary-foreground">
                      {message.content}
                    </p>
                  </div>
                ) : message.role === "error" ? (
                  <Notice key={message.id} tone="error">
                    {message.content}
                  </Notice>
                ) : message.reply.kind === "case" && message.reply.brief ? (
                  <CaseBriefAnswer
                    key={message.id}
                    brief={message.reply.brief}
                    focus={
                      CASE_TOPIC_SET.has(message.reply.focus ?? "")
                        ? (message.reply.focus as CaseTopic)
                        : "summary"
                    }
                    onAsk={(text, context) => void ask(text, context)}
                  />
                ) : message.reply.kind === "cases" && message.reply.cases ? (
                  <CaseMatchesAnswer
                    key={message.id}
                    result={message.reply.cases}
                    onAsk={(text, context) => void ask(text, context)}
                  />
                ) : message.reply.kind === "dossier" && message.reply.dossier ? (
                  <DossierAnswer
                    key={message.id}
                    dossier={message.reply.dossier}
                    focus={
                      DOSSIER_TOPIC_SET.has(message.reply.focus ?? "")
                        ? (message.reply.focus as DossierTopic)
                        : "summary"
                    }
                    onAsk={(text, context) => void ask(text, context)}
                  />
                ) : message.reply.kind === "people" && message.reply.people ? (
                  <PeopleAnswer
                    key={message.id}
                    result={message.reply.people}
                    onAsk={(text, context) => void ask(text, context)}
                  />
                ) : (
                  <AnswerCard key={message.id} reply={message.reply} />
                ),
              )
            )}
            {busy ? (
              <p className="flex items-center gap-2 text-sm text-muted-foreground">
                <Loader2 aria-hidden="true" className="size-4 animate-spin" />
                {t("assistant.searching")}
              </p>
            ) : null}
            <div ref={endRef} />
          </div>

          <form
            onSubmit={onSubmit}
            className="flex items-end gap-2 border-t border-border p-3 sm:p-4"
          >
            <label htmlFor="law-question" className="sr-only">
              {t("assistant.inputLabel")}
            </label>
            <textarea
              id="law-question"
              ref={inputRef}
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              onKeyDown={onKeyDown}
              rows={2}
              maxLength={500}
              placeholder={t("assistant.placeholder")}
              className="min-h-11 flex-1 resize-none rounded-lg border border-input bg-background px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            />
            <Button type="submit" disabled={busy || question.trim().length < 3}>
              <Send aria-hidden="true" className="size-4" />
              {t("assistant.send")}
            </Button>
          </form>
        </div>

        <aside className="flex flex-col gap-3" aria-labelledby="library-heading">
          <h2 id="library-heading" className="text-sm font-semibold">
            {t("assistant.libraryTitle")}
          </h2>
          {library ? (
            <Notice tone={library.mode === "model" ? "info" : "warning"}>
              {t(library.mode === "model" ? "assistant.modeModel" : "assistant.modePassages")}
            </Notice>
          ) : null}
          <ul className="flex flex-col gap-2">
            {documents.map((item) => (
              <li key={item.slug}>
                <OpenDocument
                  slug={item.slug}
                  page={1}
                  className="surface flex min-h-11 w-full items-start gap-3 p-3 text-left transition-colors hover:border-primary"
                >
                  <FileText aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-primary" />
                  <span className="flex min-w-0 flex-col gap-0.5">
                    <span className="text-sm font-medium">{item.short_name}</span>
                    <span className="text-xs text-muted-foreground">
                      {item.reference} · {t("assistant.pages", { count: item.pages })}
                    </span>
                  </span>
                </OpenDocument>
              </li>
            ))}
          </ul>
        </aside>
      </div>
    </section>
  );
}

function AnswerCard({ reply }: { reply: LibraryAnswer }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const cited = reply.sources.filter((source) => reply.cited.includes(source.number));
  const shown = cited.length ? cited : reply.sources.slice(0, 3);
  const lines = answerLines(reply.answer);
  const panelId = `sources-${reply.duration_ms}-${shown.length}`;
  return (
    <article className="flex max-w-[95%] flex-col gap-3 rounded-2xl rounded-bl-sm border border-border bg-card p-4">
      {reply.kind === "analysis" ? (
        <p className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-primary uppercase">
          <Sparkles aria-hidden="true" className="size-3.5" />
          {reply.subject
            ? t(`analysis.kicker_${reply.subject.kind}`, { label: reply.subject.label })
            : t("analysis.kicker_data")}
        </p>
      ) : null}
      {reply.found ? (
        <div className="flex flex-col gap-2 text-[0.95rem] leading-relaxed">
          {lines.map((line, index) =>
            line.bullet ? (
              <p key={index} className="flex gap-2">
                <span
                  aria-hidden="true"
                  className="mt-2.5 size-1.5 shrink-0 rounded-full bg-primary"
                />
                <span>{line.text}</span>
              </p>
            ) : (
              <p
                key={index}
                className={index === 0 && reply.kind !== "analysis" ? "font-semibold" : undefined}
              >
                {line.text}
              </p>
            ),
          )}
        </div>
      ) : (
        <p className="text-sm">{t("assistant.notFound")}</p>
      )}
      {reply.kind === "analysis" ? (
        <p className="text-xs text-muted-foreground">
          {t(reply.subject ? "analysis.note" : "analysis.noteData")}
        </p>
      ) : null}
      {reply.found && reply.mode === "passages" ? (
        <p className="text-xs text-muted-foreground">{t("assistant.quotedNote")}</p>
      ) : null}
      {reply.notices.map((notice) => (
        <p key={notice} className="text-xs text-muted-foreground">
          {t(`assistant.notices.${notice}`, { defaultValue: "" })}
        </p>
      ))}
      {reply.found && shown.length ? (
        <div className="flex flex-col gap-2 border-t border-border pt-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Button
              variant="secondary"
              aria-expanded={open}
              aria-controls={panelId}
              onClick={() => setOpen((value) => !value)}
            >
              <BookOpenText aria-hidden="true" className="size-4" />
              {t(open ? "assistant.hideSources" : "assistant.showSources", { count: shown.length })}
            </Button>
            <span className="text-xs text-muted-foreground">
              {t("assistant.basedOn", {
                list: shown
                  .map((source) => `${source.document.short_name} ${source.label}`)
                  .join(", "),
              })}
            </span>
          </div>
          {open ? (
            <ol id={panelId} className="flex flex-col gap-2">
              {shown.map((source) => (
                <SourceCard key={source.number} source={source} anchor={reply.duration_ms} />
              ))}
            </ol>
          ) : null}
        </div>
      ) : null}
    </article>
  );
}

/** The answer as lines without citation marks or markdown, bullets flagged. */
function answerLines(answer: string): Array<{ text: string; bullet: boolean }> {
  return answer
    .split("\n")
    .map((raw) => {
      const plain = splitCitations(raw)
        .filter((part): part is string => typeof part === "string")
        .join("")
        .replace(/\*\*/g, "")
        .replace(/\s+([.,;:])/g, "$1")
        .trim();
      const bullet = /^([-*•]|\d+[.)])\s+/.test(plain);
      return { text: plain.replace(/^([-*•]|\d+[.)])\s+/, ""), bullet };
    })
    .filter((line) => line.text.length > 0);
}

function SourceCard({ source, anchor }: { source: LibrarySource; anchor: number }) {
  const { t } = useTranslation();
  const heading = source.heading && source.heading !== source.label ? source.heading : "";
  return (
    <li
      id={`source-${anchor}-${source.number}`}
      className="flex flex-col gap-1.5 rounded-lg border border-border bg-background p-3"
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="inline-flex size-5 items-center justify-center rounded bg-secondary text-[0.7rem] font-semibold text-secondary-foreground">
          {source.number}
        </span>
        <span className="text-sm font-medium">
          {source.document.short_name} · {source.label}
        </span>
        <span className="text-xs text-muted-foreground">
          {t("assistant.page", { page: source.page })}
        </span>
      </div>
      {heading ? <p className="text-xs font-medium">{heading}</p> : null}
      <details className="text-xs text-muted-foreground">
        <summary className="min-h-8 cursor-pointer py-1">{t("assistant.showText")}</summary>
        <p className="mt-1 whitespace-pre-wrap">{source.excerpt}</p>
      </details>
      <OpenDocument
        slug={source.document.slug}
        page={source.page}
        className="inline-flex min-h-11 items-center gap-1.5 self-start text-xs font-medium text-primary hover:underline"
      >
        <ExternalLink aria-hidden="true" className="size-3.5" />
        {t("assistant.openPage", { page: source.page })}
      </OpenDocument>
    </li>
  );
}

function OpenDocument({
  slug,
  page,
  className,
  children,
}: {
  slug: string;
  page: number;
  className: string;
  children: React.ReactNode;
}) {
  async function open() {
    const token = readToken();
    if (!token) {
      return;
    }
    const opened = window.open("", "_blank");
    try {
      const blob = await getLibraryFile(token, slug);
      const url = URL.createObjectURL(blob);
      if (opened) {
        opened.location.href = `${url}#page=${page}`;
      }
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch {
      opened?.close();
    }
  }
  return (
    <button type="button" onClick={() => void open()} className={className}>
      {children}
    </button>
  );
}
