"use client";

import { ArrowLeft, CheckCheck, ClipboardCheck, LockOpen, SkipForward } from "lucide-react";
import Link from "next/link";
import { CircleAlert, Flag } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { ReviewDocument } from "@/components/review-document";
import { Button } from "@/components/ui/button";
import { ApiError, getReview, postReview } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import { formatRecorded } from "@/lib/dates";
import { documentError, fieldLabel, validationNote } from "@/lib/documents";
import {
  fieldDomId,
  selectionIn,
  sourceDomId,
  type ReviewField,
  type ReviewView,
} from "@/lib/review";

const GROUP_ORDER = ["case", "accused", "vehicles", "seizures", "sections", "officer"];
const ADDABLE = new Set(["accused", "vehicles", "seizures"]);
const ROW_LEAVES: Record<string, string[]> = {
  accused: ["name", "father_name", "age", "address", "phone"],
  vehicles: ["registration_number", "type"],
  seizures: ["item", "quantity", "unit"],
};

export function ReviewScreen({ id }: { id: string }) {
  const { t } = useTranslation();
  const textRootRef = useRef<HTMLDivElement>(null);
  const [token, setToken] = useState<string | null>(null);
  const [review, setReview] = useState<ReviewView | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [attention, setAttention] = useState(0);
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [reason, setReason] = useState("");
  const [showAi, setShowAi] = useState<string | null>(null);
  const [addGroup, setAddGroup] = useState("accused");
  const [addValues, setAddValues] = useState<Record<string, string>>({});
  const [addSources, setAddSources] = useState<Record<string, { start: number; end: number }>>({});

  useEffect(() => {
    const stored = readToken();
    if (!stored) {
      return;
    }
    let cancelled = false;
    void getReview(stored, id)
      .then((next) => {
        if (!cancelled) {
          setToken(stored);
          setReview(next);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setError(documentError(caught instanceof ApiError ? caught.code : "request_failed", t));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [id, t]);

  function announce(path: string | null) {
    if (!review || !path) {
      return;
    }
    const field = review.fields.find((item) => item.path === path);
    const label = fieldLabel(path, t);
    setNotice(
      field?.source_quote
        ? t("review.selected", { field: label, source: field.source_quote })
        : t("review.selectedMissing", { field: label }),
    );
  }

  function choose(path: string, scrollTo: "source" | "field") {
    setSelected(path);
    announce(path);
    const targetId = scrollTo === "source" ? sourceDomId(path) : fieldDomId(path);
    document.getElementById(targetId)?.scrollIntoView({ block: "nearest" });
  }

  async function send(action: string, body: Record<string, unknown>) {
    if (!token || !review) {
      return;
    }
    setError("");
    try {
      const next = await postReview(token, id, action, {
        ...body,
        expected_revision: review.review_revision,
      });
      setReview(next);
      setNotice(t("review.saved"));
      setEditing(null);
    } catch (caught: unknown) {
      setError(documentError(caught instanceof ApiError ? caught.code : "request_failed", t));
    }
  }

  function nextAttention() {
    if (!review) {
      return;
    }
    const waiting = review.fields.filter((field) => field.needs_attention);
    if (waiting.length === 0) {
      setNotice(t("review.noAttention"));
      return;
    }
    const field = waiting[attention % waiting.length];
    setAttention((value) => value + 1);
    choose(field.path, "field");
    document.getElementById(fieldDomId(field.path))?.focus();
  }

  function captureSource(leaf: string) {
    const root = textRootRef.current;
    if (!root || !review) {
      return;
    }
    const range = selectionIn(root);
    const words = range
      ? review.ocr_text.slice(range.start, range.end).replace(/\s+/g, " ").trim()
      : "";
    if (!range || !words) {
      setError(t("review.selectionMissing"));
      return;
    }
    setAddSources((current) => ({ ...current, [leaf]: range }));
    setAddValues((current) => ({ ...current, [leaf]: words }));
    setError("");
  }

  const locked = review?.review_status === "reviewed";

  return (
    <div className="flex flex-col gap-5">
      <Link
        href={`/upload/${id}`}
        className="inline-flex min-h-9 w-fit items-center gap-1.5 text-sm font-medium text-primary hover:underline"
      >
        <ArrowLeft aria-hidden="true" className="size-4" />
        {t("review.back")}
      </Link>
      <div className="flex items-center gap-3">
        <span className="icon-tile bg-secondary text-secondary-foreground">
          <ClipboardCheck aria-hidden="true" className="size-5" />
        </span>
        <h1 className="text-[1.75rem] leading-tight">{t("review.title")}</h1>
      </div>
      <p role="status" aria-live="polite" className="empty:hidden">
        {notice}
      </p>
      {error ? (
        <p
          role="alert"
          className="max-w-prose rounded-lg border border-danger-edge bg-danger px-3.5 py-2.5 text-sm font-medium text-danger-foreground"
        >
          {error}{" "}
          {error === t("documents.errors.reviewConflict") ? (
            <button type="button" className="underline" onClick={() => window.location.reload()}>
              {t("review.reload")}
            </button>
          ) : null}
        </p>
      ) : null}
      {!review ? <p className="text-muted-foreground">{t("documents.loading")}</p> : null}
      {review && token ? (
        <>
          <div className="surface sticky top-[4.25rem] z-20 flex flex-wrap items-center gap-3 px-4 py-3 shadow-[var(--shadow-lg)]">
            <p className="me-auto font-semibold">
              {t("documents.statusLabel")}: {t(`review.status.${review.review_status}`)}
            </p>
            <Button type="button" className="h-11 min-h-11 gap-2 px-4" onClick={nextAttention}>
              <SkipForward aria-hidden="true" />
              {t("review.next")}
            </Button>
            {locked ? (
              <Button
                type="button"
                variant="outline"
                className="h-11 min-h-11 gap-2 px-4"
                onClick={() => void send("reopen", {})}
              >
                <LockOpen aria-hidden="true" />
                {t("review.reopen")}
              </Button>
            ) : (
              <Button
                type="button"
                variant="outline"
                className="h-11 min-h-11 gap-2 px-4"
                onClick={() => void send("complete", {})}
              >
                <CheckCheck aria-hidden="true" />
                {t("review.complete")}
              </Button>
            )}
          </div>
          <div className="grid items-start gap-6 lg:grid-cols-2">
            <ReviewDocument
              id={id}
              token={token}
              review={review}
              selected={selected}
              textRootRef={textRootRef}
              onSelect={(path) => choose(path, "field")}
            />
            <section aria-labelledby="review-fields" className="surface p-5">
              <h2 id="review-fields" className="section-title">
                {t("review.fields")}
              </h2>
              {GROUP_ORDER.map((group) => {
                const fields = review.fields.filter((field) => field.group === group);
                if (fields.length === 0 && !ADDABLE.has(group)) {
                  return null;
                }
                return (
                  <section
                    key={group}
                    className="mt-6 border-t border-border pt-5"
                    aria-labelledby={`group-${group}`}
                  >
                    <h3 id={`group-${group}`} className="eyebrow">
                      {t(`review.groups.${group}`)}
                    </h3>
                    {rows(fields).map((row) => (
                      <article key={row.key} className="surface-inset mt-3 grid gap-3 p-4">
                        {row.fields.map((field) => (
                          <FieldCard
                            key={field.path}
                            field={field}
                            selected={selected === field.path}
                            locked={locked}
                            editing={editing === field.path}
                            draft={draft}
                            reason={reason}
                            showAi={showAi === field.path}
                            onSelect={() => choose(field.path, "source")}
                            onEdit={() => {
                              setEditing(field.path);
                              setDraft(field.current_value ?? "");
                              setReason("");
                            }}
                            onDraft={setDraft}
                            onReason={setReason}
                            onCancel={() => setEditing(null)}
                            onToggleAi={() =>
                              setShowAi((current) => (current === field.path ? null : field.path))
                            }
                            onSave={() =>
                              void send("corrections", {
                                path: field.path,
                                value: draft,
                                reason,
                              })
                            }
                            onConfirm={() => void send("confirmations", { path: field.path })}
                            onRevert={() => void send("reverts", { path: field.path })}
                          />
                        ))}
                        {ADDABLE.has(group) &&
                        row.fields.every((field) => field.review_state === "removed") ? (
                          <Button
                            type="button"
                            variant="outline"
                            className="h-11 min-h-11 px-4"
                            disabled={locked}
                            onClick={() => void send("reverts", { path: row.key })}
                          >
                            {t("review.revert")}
                          </Button>
                        ) : null}
                        {ADDABLE.has(group) &&
                        row.fields.some((field) => field.review_state !== "removed") ? (
                          <Button
                            type="button"
                            variant="outline"
                            className="h-11 min-h-11 px-4"
                            disabled={locked}
                            onClick={() => void send("rows/remove", { path: row.key })}
                          >
                            {t("review.removeRow")}
                          </Button>
                        ) : null}
                      </article>
                    ))}
                  </section>
                );
              })}
              <h3 className="eyebrow mt-6 border-t border-border pt-5">
                {t("review.droppedTitle")}
              </h3>
              {review.dropped.length === 0 ? <p className="mt-2">{t("documents.empty")}</p> : null}
              <ul className="mt-2 grid gap-2">
                {review.dropped.map((item) => (
                  <li key={item.path ?? item.source}>
                    {item.path ? fieldLabel(item.path, t) : t("review.noSource")}
                    {item.source ? `: ${item.source}` : ""}. {t("review.noSource")}
                  </li>
                ))}
              </ul>
              {!locked ? (
                <form
                  className="surface-inset mt-6 grid max-w-xl gap-3 p-4"
                  onSubmit={(event) => {
                    event.preventDefault();
                    void send("rows", {
                      group: addGroup,
                      values: addValues,
                      sources: addSources,
                    });
                  }}
                >
                  <h3 className="font-semibold">{t("review.addRow")}</h3>
                  <label className="grid gap-1" htmlFor="add-group">
                    {t("review.addRow")}
                    <select
                      id="add-group"
                      className="field"
                      value={addGroup}
                      onChange={(event) => {
                        setAddGroup(event.target.value);
                        setAddValues({});
                        setAddSources({});
                      }}
                    >
                      {["accused", "vehicles", "seizures"].map((group) => (
                        <option key={group} value={group}>
                          {t(`review.groups.${group}`)}
                        </option>
                      ))}
                    </select>
                  </label>
                  {(ROW_LEAVES[addGroup] ?? []).map((leaf) => (
                    <label key={leaf} className="grid gap-1" htmlFor={`add-${leaf}`}>
                      {fieldLabel(leaf, t)}
                      <input
                        id={`add-${leaf}`}
                        className="field"
                        value={addValues[leaf] ?? ""}
                        onChange={(event) =>
                          setAddValues((current) => ({ ...current, [leaf]: event.target.value }))
                        }
                      />
                      <button
                        type="button"
                        className="w-fit underline"
                        onMouseDown={(event) => event.preventDefault()}
                        onClick={() => captureSource(leaf)}
                      >
                        {t("review.useSelection")}
                      </button>
                    </label>
                  ))}
                  <Button type="submit" className="h-11 min-h-11 px-4">
                    {t("review.saveRow")}
                  </Button>
                </form>
              ) : null}
            </section>
          </div>
        </>
      ) : null}
    </div>
  );
}

function rows(fields: ReviewField[]): { key: string; fields: ReviewField[] }[] {
  const order: string[] = [];
  const grouped = new Map<string, ReviewField[]>();
  for (const field of fields) {
    const key = field.row_path ?? field.path;
    if (!grouped.has(key)) {
      order.push(key);
      grouped.set(key, []);
    }
    grouped.get(key)?.push(field);
  }
  return order.map((key) => ({ key, fields: grouped.get(key) ?? [] }));
}

function FieldCard({
  field,
  selected,
  locked,
  editing,
  draft,
  reason,
  showAi,
  onSelect,
  onEdit,
  onDraft,
  onReason,
  onCancel,
  onToggleAi,
  onSave,
  onConfirm,
  onRevert,
}: {
  field: ReviewField;
  selected: boolean;
  locked: boolean;
  editing: boolean;
  draft: string;
  reason: string;
  showAi: boolean;
  onSelect: () => void;
  onEdit: () => void;
  onDraft: (value: string) => void;
  onReason: (value: string) => void;
  onCancel: () => void;
  onToggleAi: () => void;
  onSave: () => void;
  onConfirm: () => void;
  onRevert: () => void;
}) {
  const { t, i18n } = useTranslation();
  const label = fieldLabel(field.path, t);
  const removed = field.review_state === "removed";
  return (
    <div className="grid gap-2">
      <button
        id={fieldDomId(field.path)}
        type="button"
        className={selected ? "ring-ring w-fit rounded-sm text-start ring-2" : "w-fit text-start"}
        aria-current={selected ? "true" : undefined}
        onClick={onSelect}
      >
        <span className="font-semibold">{label}</span>
      </button>
      <p>
        {field.current_value
          ? formatRecorded(field.current_value, i18n.language)
          : t("review.state.removed")}
      </p>
      <p>
        {t(`review.state.${field.review_state}`)}
        {field.origin === "manual" ? ` (${t("review.state.added")})` : ""}
      </p>
      {typeof field.confidence === "number" ? (
        <p>
          {t("documents.confidence")}: {t(`documents.confidence${word(field.confidence)}`)} (
          {field.confidence.toFixed(2)})
        </p>
      ) : null}
      {field.low_confidence ? (
        <p>
          <Flag aria-hidden="true" className="mr-1 inline size-4" />
          {t("review.low")}
        </p>
      ) : null}
      {field.flagged ? (
        <p>
          <CircleAlert aria-hidden="true" className="mr-1 inline size-4" />
          {t("review.flagged")}: {validationNote(field.validation_note, t)}
        </p>
      ) : null}
      {field.source_quote ? null : <p>{t("review.noSource")}</p>}
      {field.ai_value && field.ai_value !== field.current_value ? (
        <>
          <button
            type="button"
            className="w-fit underline"
            aria-expanded={showAi}
            onClick={onToggleAi}
          >
            {showAi ? t("review.hideAi") : t("review.showAi")}
          </button>
          {showAi ? (
            <p>
              {t("review.aiValue")}: {formatRecorded(field.ai_value, i18n.language)}
            </p>
          ) : null}
        </>
      ) : null}
      {!locked && !removed ? (
        <div className="flex flex-wrap gap-2">
          <Button type="button" variant="outline" className="h-11 min-h-11 px-4" onClick={onEdit}>
            {t("review.correct")}
          </Button>
          <Button
            type="button"
            variant="outline"
            className="h-11 min-h-11 px-4"
            onClick={onConfirm}
          >
            {t("review.confirm")}
          </Button>
          {field.review_state === "corrected" ||
          field.review_state === "confirmed" ||
          field.review_state === "added" ? (
            <Button
              type="button"
              variant="outline"
              className="h-11 min-h-11 px-4"
              onClick={onRevert}
            >
              {t("review.revert")}
            </Button>
          ) : null}
        </div>
      ) : null}
      {editing ? (
        <form
          className="grid gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            onSave();
          }}
        >
          <label className="grid gap-1" htmlFor={`edit-${field.path}`}>
            {t("review.value")}
            <input
              id={`edit-${field.path}`}
              className="field"
              value={draft}
              onChange={(event) => onDraft(event.target.value)}
            />
          </label>
          <label className="grid gap-1" htmlFor={`reason-${field.path}`}>
            {t("review.reason")}
            <input
              id={`reason-${field.path}`}
              className="field"
              value={reason}
              onChange={(event) => onReason(event.target.value)}
            />
          </label>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" className="h-11 min-h-11 px-4">
              {t("review.save")}
            </Button>
            <Button
              type="button"
              variant="outline"
              className="h-11 min-h-11 px-4"
              onClick={onCancel}
            >
              {t("review.cancel")}
            </Button>
          </div>
        </form>
      ) : null}
    </div>
  );
}

function word(confidence: number): "High" | "Medium" | "Low" {
  if (confidence >= 0.8) {
    return "High";
  }
  if (confidence >= 0.5) {
    return "Medium";
  }
  return "Low";
}
