"use client";

import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import {
  ApiError,
  addDiaryEntry,
  approveDraft,
  createDraft,
  editDraftBlock,
  exportDraft,
  listDrafts,
  reopenDraft,
} from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import type { DraftBlock, DraftCheck, DraftList, DraftVersion } from "@/lib/drafts";

export function CaseDrafts({
  caseId,
  onShowFact,
}: {
  caseId: string;
  onShowFact: (factId: string, value: string) => void;
}) {
  const { t } = useTranslation();
  const [kind, setKind] = useState<"chargesheet" | "diary">("chargesheet");
  const [view, setView] = useState<DraftList | null>(null);
  const [selected, setSelected] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    listDrafts(token, caseId, kind)
      .then((next) => {
        if (!cancelled) {
          setView(next);
          setSelected(next.versions[0]?.id ?? "");
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setError(draftError(caught, t));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [caseId, kind, t]);

  const version = view?.versions.find((item) => item.id === selected) ?? view?.versions[0];

  async function run(action: (token: string) => Promise<DraftList>, saved = "") {
    const token = readToken();
    if (!token) {
      return;
    }
    setBusy(true);
    setError("");
    setNotice(t("cases.drafts.writing"));
    try {
      const next = await action(token);
      setView(next);
      setSelected(next.versions[0]?.id ?? "");
      setNotice(saved);
    } catch (caught: unknown) {
      setError(draftError(caught, t));
      setNotice("");
    } finally {
      setBusy(false);
    }
  }

  async function onExport(fileFormat: "docx" | "pdf") {
    const token = readToken();
    if (!token || !version) {
      return;
    }
    setError("");
    try {
      const blob = await exportDraft(token, caseId, version.id, fileFormat);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${kind}-v${version.version}.${fileFormat === "pdf" ? "pdf" : "docx"}`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (caught: unknown) {
      setError(draftError(caught, t));
    }
  }

  return (
    <section className="surface flex flex-col gap-4 p-6">
      <h2 className="section-title">{t("cases.drafts.title")}</h2>
      <Notice>{t("cases.drafts.notice")}</Notice>
      <div className="flex w-fit gap-1 rounded-xl border border-border bg-muted p-1">
        <Button
          type="button"
          aria-pressed={kind === "chargesheet"}
          variant={kind === "chargesheet" ? "default" : "ghost"}
          onClick={() => setKind("chargesheet")}
        >
          {t("cases.drafts.chargesheet")}
        </Button>
        <Button
          type="button"
          aria-pressed={kind === "diary"}
          variant={kind === "diary" ? "default" : "ghost"}
          onClick={() => setKind("diary")}
        >
          {t("cases.drafts.diary")}
        </Button>
      </div>
      <p role="status" className="empty:hidden">
        {notice}
      </p>
      {error ? <p role="alert">{error}</p> : null}
      {view && view.versions.length === 0 ? (
        <p>
          {t("cases.drafts.empty")}{" "}
          <Button
            type="button"
            disabled={busy}
            onClick={() => run((token) => createDraft(token, caseId, kind))}
          >
            {kind === "chargesheet"
              ? t("cases.drafts.createChargesheet")
              : t("cases.drafts.createDiary")}
          </Button>
        </p>
      ) : null}
      {version ? (
        <DraftVersionView
          caseId={caseId}
          kind={kind}
          view={view as DraftList}
          version={version}
          busy={busy}
          onSelect={setSelected}
          onRun={run}
          onExport={onExport}
          onShowFact={onShowFact}
        />
      ) : null}
    </section>
  );
}

function DraftVersionView({
  caseId,
  kind,
  view,
  version,
  busy,
  onSelect,
  onRun,
  onExport,
  onShowFact,
}: {
  caseId: string;
  kind: "chargesheet" | "diary";
  view: DraftList;
  version: DraftVersion;
  busy: boolean;
  onSelect: (id: string) => void;
  onRun: (action: (token: string) => Promise<DraftList>, saved?: string) => Promise<void>;
  onExport: (fileFormat: "docx" | "pdf") => Promise<void>;
  onShowFact: (factId: string, value: string) => void;
}) {
  const { t } = useTranslation();
  const edited = version.blocks.filter((block) => block.origin === "officer-edited");
  return (
    <div className="flex flex-col gap-4">
      <p>
        {t(`cases.drafts.status.${version.display_status}`)}{" "}
        {t("cases.drafts.template", {
          name: version.template_id,
          version: version.template_version,
        })}
      </p>
      {version.stale ? <p>{t("cases.drafts.outOfDateWhy")}</p> : null}
      <div className="flex flex-wrap gap-2">
        {view.versions.map((item) => (
          <Button
            key={item.id}
            type="button"
            variant={item.id === version.id ? "default" : "outline"}
            aria-pressed={item.id === version.id}
            onClick={() => onSelect(item.id)}
          >
            {t("cases.drafts.version", { version: item.version })}
          </Button>
        ))}
        <Button
          type="button"
          disabled={busy}
          onClick={() => onRun((token) => createDraft(token, caseId, kind))}
        >
          {t("cases.drafts.regenerate")}
        </Button>
      </div>
      <section className="surface-inset flex flex-col gap-2 p-4">
        <h3 className="text-lg font-semibold">{t("cases.drafts.checklistTitle")}</h3>
        <p>{t("cases.drafts.checklistNote")}</p>
        <ul>
          {version.checklist.map((item, index) => (
            <li key={`${item.code}-${index}`}>{checkLabel(item, t)}</li>
          ))}
        </ul>
      </section>
      {version.blocks.map((block) => (
        <BlockView
          key={block.id}
          caseId={caseId}
          versionId={version.id}
          block={block}
          busy={busy}
          onRun={onRun}
          onShowFact={onShowFact}
        />
      ))}
      {kind === "diary" && version.status !== "approved" ? (
        <DiaryEntryForm caseId={caseId} versionId={version.id} busy={busy} onRun={onRun} />
      ) : null}
      <article className="relative flex flex-col gap-3 rounded-lg border border-border bg-card p-8 shadow-[var(--shadow-lg)] ring-8 ring-muted">
        <h3 className="text-lg font-semibold">{t("cases.drafts.preview")}</h3>
        {version.status !== "approved" ? <p>DRAFT</p> : null}
        {version.stale ? <p>OUT OF DATE</p> : null}
        <p>Format to be confirmed</p>
        {version.blocks.map((block) => (
          <section key={`preview-${block.id}`}>
            <h4 className="font-semibold">{blockTitle(block.id, t)}</h4>
            <p className="whitespace-pre-wrap">{block.text || t("cases.drafts.officerComplete")}</p>
            {block.origin === "officer-edited" ? <p>{t("cases.drafts.unchecked")}</p> : null}
          </section>
        ))}
      </article>
      <div className="flex flex-wrap gap-2">
        <Button type="button" onClick={() => onExport("docx")}>
          {t("cases.drafts.exportWord")}
        </Button>
        <Button type="button" onClick={() => onExport("pdf")}>
          {t("cases.drafts.exportPdf")}
        </Button>
      </div>
      {view.can_approve && version.status === "draft" ? (
        <section className="surface-inset flex flex-col gap-2 p-4">
          <h3 className="text-lg font-semibold">{t("cases.drafts.diffTitle")}</h3>
          {edited.length === 0 ? <p>{t("cases.drafts.diffNone")}</p> : null}
          {edited.map((block) => (
            <div key={`diff-${block.id}`} className="grid gap-2 md:grid-cols-2">
              <p>
                <span className="font-semibold">{t("cases.drafts.generated")}. </span>
                {block.generated_text}
              </p>
              <p>
                <span className="font-semibold">{t("cases.drafts.officerText")}. </span>
                {block.text}
              </p>
            </div>
          ))}
          <Button
            type="button"
            disabled={busy || version.stale}
            onClick={() => onRun((token) => approveDraft(token, caseId, version.id))}
          >
            {t("cases.drafts.approve")}
          </Button>
        </section>
      ) : null}
      {version.status === "approved" ? (
        <Button
          type="button"
          disabled={busy}
          onClick={() => onRun((token) => reopenDraft(token, caseId, version.id))}
        >
          {t("cases.drafts.reopen")}
        </Button>
      ) : null}
    </div>
  );
}

function BlockView({
  caseId,
  versionId,
  block,
  busy,
  onRun,
  onShowFact,
}: {
  caseId: string;
  versionId: string;
  block: DraftBlock;
  busy: boolean;
  onRun: (action: (token: string) => Promise<DraftList>, saved?: string) => Promise<void>;
  onShowFact: (factId: string, value: string) => void;
}) {
  const { t } = useTranslation();
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(block.text);
  return (
    <section className="flex flex-col gap-2 border-t border-border pt-4">
      <h3 className="text-lg font-semibold">{blockTitle(block.id, t)}</h3>
      <p>{t(`cases.drafts.origin.${block.origin}`, { defaultValue: block.origin })}</p>
      {block.origin === "officer-edited" ? <p>{t("cases.drafts.unchecked")}</p> : null}
      {block.origin === "officer" ? <p>{t("cases.drafts.officerWritten")}</p> : null}
      {block.recheck ? <p>{t("cases.drafts.recheck")}</p> : null}
      {block.fresh_text ? (
        <p>{t("cases.drafts.currentFacts", { text: block.fresh_text })}</p>
      ) : null}
      <p className="whitespace-pre-wrap">
        {block.blank ? t("cases.drafts.officerComplete") : block.text}
      </p>
      {block.values.length > 0 ? (
        <div>
          <h4 className="font-semibold">{t("cases.drafts.cited")}</h4>
          <ul>
            {block.values.map((item) => (
              <li key={`${item.fact_id}-${item.value}`}>
                <button
                  type="button"
                  className="underline"
                  onClick={() => onShowFact(item.fact_id, item.value)}
                >
                  {item.label}
                </button>{" "}
                <span>{item.value}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {editing ? (
        <form
          className="flex flex-col gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            void onRun(
              (token) => editDraftBlock(token, caseId, versionId, block.id, text),
              t("cases.drafts.saved"),
            );
            setEditing(false);
          }}
        >
          <label className="flex flex-col gap-1.5 text-sm font-semibold">
            {t("cases.drafts.edit")}
            <textarea
              className="field min-h-24"
              value={text}
              onChange={(event) => setText(event.target.value)}
            />
          </label>
          <Button type="submit" disabled={busy}>
            {t("cases.drafts.save")}
          </Button>
        </form>
      ) : (
        <Button
          type="button"
          variant="outline"
          onClick={() => {
            setText(block.text);
            setEditing(true);
          }}
        >
          {t("cases.drafts.edit")}
        </Button>
      )}
    </section>
  );
}

function DiaryEntryForm({
  caseId,
  versionId,
  busy,
  onRun,
}: {
  caseId: string;
  versionId: string;
  busy: boolean;
  onRun: (action: (token: string) => Promise<DraftList>, saved?: string) => Promise<void>;
}) {
  const { t } = useTranslation();
  const [entryDate, setEntryDate] = useState("");
  const [text, setText] = useState("");
  return (
    <form
      className="flex flex-col gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        void onRun(
          (token) => addDiaryEntry(token, caseId, versionId, entryDate, text),
          t("cases.drafts.saved"),
        );
        setEntryDate("");
        setText("");
      }}
    >
      <label className="flex flex-col gap-1.5 text-sm font-semibold">
        {t("cases.drafts.entryDate")}
        <input
          className="field"
          value={entryDate}
          onChange={(event) => setEntryDate(event.target.value)}
          required
        />
      </label>
      <label className="flex flex-col gap-1.5 text-sm font-semibold">
        {t("cases.drafts.entryText")}
        <textarea
          className="field min-h-24"
          value={text}
          onChange={(event) => setText(event.target.value)}
          required
        />
      </label>
      <Button type="submit" disabled={busy}>
        {t("cases.drafts.addEntry")}
      </Button>
    </form>
  );
}

function blockTitle(id: string, t: (key: string) => string): string {
  if (id.startsWith("timeline-")) {
    return t("cases.drafts.blocks.entry");
  }
  if (id.startsWith("officer-")) {
    return t("cases.drafts.blocks.officer");
  }
  return t(`cases.drafts.blocks.${id}`);
}

function checkLabel(
  item: DraftCheck,
  t: (key: string, options?: Record<string, unknown>) => string,
): string {
  if (item.code === "missing_date") {
    return t("cases.drafts.checks.missing_date", { key: item.key ?? "" });
  }
  if (item.code === "excluded_documents") {
    return t("cases.drafts.checks.excluded_documents", { count: item.count ?? 0 });
  }
  if (item.block_id) {
    return t(`cases.drafts.checks.${item.code}`, {
      block: t(`cases.drafts.blocks.${item.block_id}`),
    });
  }
  return t(`cases.drafts.checks.${item.code}`);
}

function draftError(caught: unknown, t: (key: string) => string): string {
  if (caught instanceof ApiError && caught.code === "draft_failed") {
    return t("cases.drafts.failed");
  }
  if (caught instanceof ApiError && caught.code === "forbidden") {
    return t("cases.drafts.failed");
  }
  return t("cases.drafts.failed");
}
