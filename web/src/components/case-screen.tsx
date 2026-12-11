"use client";

import {
  ArrowLeft,
  BadgeCheck,
  Briefcase,
  Building2,
  CalendarDays,
  Car,
  FileText,
  FlaskConical,
  Gavel,
  Link2,
  MapPin,
  Package,
  Save,
  ScanSearch,
  User,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { CaseDrafts } from "@/components/case-drafts";
import { CaseFir } from "@/components/case-fir";
import {
  CasePlaceFields,
  EMPTY_PLACE,
  placeChanges,
  placeDraft,
  type PlaceDraft,
} from "@/components/case-place-fields";
import { CaseSections } from "@/components/case-sections";
import { CaseSummary } from "@/components/case-summary";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Disclosure } from "@/components/ui/disclosure";
import { TabList, TabPanel } from "@/components/ui/tabs";
import {
  ApiError,
  attachCaseDocument,
  detachCaseDocument,
  getCase,
  getCaseFilters,
  listDocuments,
  updateCase,
  type CasePlace,
} from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import { caseFieldKey, type CaseOverview, type CaseStatus, type FactSource } from "@/lib/cases";
import { formatRecorded, formatWhen } from "@/lib/dates";
import { districtLabel, documentError, type DocumentSummary } from "@/lib/documents";

const STATUSES: CaseStatus[] = ["open", "under_investigation", "chargesheet_filed", "closed"];

const STATUS_TONE = {
  open: "info",
  under_investigation: "warning",
  chargesheet_filed: "success",
  closed: "neutral",
} as const;

export function CaseScreen({ id }: { id: string }) {
  const { t, i18n } = useTranslation();
  const [overview, setOverview] = useState<CaseOverview | null>(null);
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [firNumber, setFirNumber] = useState("");
  const [title, setTitle] = useState("");
  const [status, setStatus] = useState<CaseStatus>("open");
  const [place, setPlace] = useState<PlaceDraft>(EMPTY_PLACE);
  const [natures, setNatures] = useState<string[]>([]);
  const [documentId, setDocumentId] = useState("");
  const [confirmAttach, setConfirmAttach] = useState(false);
  const [highlighted, setHighlighted] = useState("");
  const [showing, setShowing] = useState("");
  const [tab, setTab] = useState("overview");

  useEffect(() => {
    if (!highlighted) {
      return;
    }
    document.getElementById(highlighted)?.scrollIntoView({ block: "center" });
  }, [highlighted, tab]);

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    getCaseFilters(token)
      .then((filters) => {
        if (!cancelled) {
          setNatures(filters.natures.map((item) => item.value));
        }
      })
      .catch(() => {});
    Promise.all([getCase(token, id), listDocuments(token)])
      .then(([next, docs]) => {
        if (cancelled) {
          return;
        }
        setOverview(next);
        setDocuments(docs);
        setFirNumber(next.case.fir_number);
        setTitle(next.case.title ?? "");
        setStatus(next.case.status);
        setPlace(placeDraft(next.case));
        setError("");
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

  function apply(next: CaseOverview) {
    setOverview(next);
    setFirNumber(next.case.fir_number);
    setTitle(next.case.title ?? "");
    setStatus(next.case.status);
    setPlace(placeDraft(next.case));
    setNotice(t("cases.saved"));
    setConfirmAttach(false);
    setDocumentId("");
  }

  async function onSave(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const token = readToken();
    if (!token || !overview) {
      return;
    }
    const body: { fir_number?: string; title?: string | null; status?: CaseStatus } & CasePlace = {
      ...placeChanges(place, placeDraft(overview.case)),
    };
    if (firNumber.trim() !== overview.case.fir_number) {
      body.fir_number = firNumber.trim();
    }
    if ((title.trim() || null) !== overview.case.title) {
      body.title = title.trim() || null;
    }
    if (status !== overview.case.status) {
      body.status = status;
    }
    if (Object.keys(body).length === 0) {
      return;
    }
    setError("");
    try {
      apply(await updateCase(token, id, body));
    } catch (caught: unknown) {
      setError(documentError(caught instanceof ApiError ? caught.code : "request_failed", t));
    }
  }

  async function onAttach(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const token = readToken();
    const chosen = documents.find((item) => item.id === documentId);
    if (!token || !chosen) {
      return;
    }
    if (chosen.review_status === "in_review" && !confirmAttach) {
      setConfirmAttach(true);
      setError("");
      return;
    }
    setError("");
    try {
      apply(await attachCaseDocument(token, id, chosen.id, confirmAttach));
      setNotice(t("cases.moved"));
    } catch (caught: unknown) {
      const code = caught instanceof ApiError ? caught.code : "request_failed";
      if (code === "review_in_progress") {
        setConfirmAttach(true);
      }
      setError(documentError(code, t));
    }
  }

  async function onDetach(document: string, reviewStatus: string) {
    const token = readToken();
    if (!token) {
      return;
    }
    const confirm = reviewStatus === "in_review";
    setError("");
    try {
      apply(await detachCaseDocument(token, id, document, confirm));
      setNotice(t("cases.moved"));
    } catch (caught: unknown) {
      setError(documentError(caught instanceof ApiError ? caught.code : "request_failed", t));
    }
  }

  if (!overview && !error) {
    return <p>{t("cases.loading")}</p>;
  }
  if (!overview) {
    return <p role="alert">{error}</p>;
  }

  const current = overview.case;
  const spare = documents.filter(
    (item) =>
      item.district.id === current.district?.id &&
      !overview.documents.some((attached) => attached.id === item.id),
  );
  const excluded = overview.documents.filter((item) => !item.included);
  const hiddenNames = overview.linked_cases.hidden.districts
    .map((district) => districtLabel(district, i18n.language))
    .join(", ");

  const caseStatus = current.status ?? "open";
  const tabs = [
    { id: "overview", label: t("cases.tabs.overview") },
    { id: "summary", label: t("cases.tabs.summary") },
    { id: "sections", label: t("cases.tabs.sections") },
    { id: "fir", label: t("cases.tabs.fir") },
    { id: "drafts", label: t("cases.tabs.drafts") },
    { id: "documents", label: t("cases.tabs.documents") },
    { id: "timeline", label: t("cases.tabs.timeline") },
  ];

  function showFact(factId: string, value: string) {
    setTab(tabFor(factId));
    setHighlighted(factId);
    setShowing(value);
  }

  return (
    <article className="flex flex-col gap-6">
      <Link
        href="/cases"
        className="inline-flex min-h-9 w-fit items-center gap-1.5 text-sm font-medium text-primary hover:underline"
      >
        <ArrowLeft aria-hidden="true" className="size-4" />
        {t("cases.back")}
      </Link>
      <header className="surface relative flex flex-col gap-4 overflow-hidden p-6 sm:flex-row sm:items-start">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-1.5 bg-[linear-gradient(90deg,var(--primary),var(--brand))]"
        />
        <span className="icon-tile size-14 rounded-2xl bg-secondary text-secondary-foreground">
          <Briefcase aria-hidden="true" className="size-7" />
        </span>
        <div className="flex min-w-0 flex-1 flex-col gap-1.5">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-[1.875rem] leading-tight">{current.fir_number}</h1>
            <Badge tone={STATUS_TONE[caseStatus] ?? "neutral"}>
              {t(`cases.statuses.${caseStatus}`)}
            </Badge>
          </div>
          {current.title ? <p className="text-lg">{current.title}</p> : null}
          <ul className="flex list-none flex-wrap gap-x-5 gap-y-1.5 p-0 text-muted-foreground">
            <li className="flex items-center gap-1.5">
              <MapPin aria-hidden="true" className="size-4 shrink-0" />
              {t("cases.district")}:{" "}
              {current.district ? districtLabel(current.district, i18n.language) : ""}
            </li>
            {current.station ? (
              <li className="flex items-center gap-1.5">
                <Building2 aria-hidden="true" className="size-4 shrink-0" />
                {t("cases.station")}:{" "}
                {i18n.language === "te" ? current.station.name_te : current.station.name_en}
              </li>
            ) : null}
            {current.offence_on ? (
              <li className="flex items-center gap-1.5">
                <CalendarDays aria-hidden="true" className="size-4 shrink-0" />
                {t("cases.offenceOn")}: {formatWhen(current.offence_on, i18n.language)}
              </li>
            ) : null}
            {current.nature_of_crime ? (
              <li className="flex items-center gap-1.5">
                <FlaskConical aria-hidden="true" className="size-4 shrink-0" />
                {current.nature_of_crime}
              </li>
            ) : null}
            {current.detected_by ? (
              <li className="flex items-center gap-1.5">
                <BadgeCheck aria-hidden="true" className="size-4 shrink-0" />
                {t("cases.fields.detected_by")}: {current.detected_by}
              </li>
            ) : null}
            {current.latitude != null && current.longitude != null ? (
              <li>
                <a
                  className="underline"
                  href={`https://www.openstreetmap.org/?mlat=${current.latitude}&mlon=${current.longitude}#map=15/${current.latitude}/${current.longitude}`}
                  target="_blank"
                  rel="noreferrer noopener"
                >
                  {t("cases.openMap")}
                </a>
              </li>
            ) : null}
          </ul>
          {current.source === "register" ? (
            <p className="text-sm text-muted-foreground">{t("cases.fromRegister")}</p>
          ) : null}
          <Button asChild className="mt-1 w-fit gap-2">
            <Link href={`/assistant?case=${current.id}`}>
              <ScanSearch aria-hidden="true" className="size-4" />
              {t("cases.analyse")}
            </Link>
          </Button>
        </div>
        <dl className="grid shrink-0 grid-cols-2 gap-3 text-center">
          <div className="surface-inset px-4 py-2.5">
            <dt className="text-xs font-semibold text-muted-foreground">{t("cases.documents")}</dt>
            <dd className="text-xl font-bold">{overview.documents.length}</dd>
          </div>
          <div className="surface-inset px-4 py-2.5">
            <dt className="text-xs font-semibold text-muted-foreground">
              {t("cases.reviewedCount")}
            </dt>
            <dd className="text-xl font-bold">{overview.included_count}</dd>
          </div>
        </dl>
      </header>
      <Disclosure title={t("cases.edit")}>
        <form className="grid max-w-xl gap-4" onSubmit={onSave}>
          <h2 className="section-title">{t("cases.edit")}</h2>
          <label className="flex flex-col gap-1.5 text-sm font-semibold">
            {t("cases.firNumber")}
            <input
              className="field"
              value={firNumber}
              onChange={(event) => setFirNumber(event.target.value)}
              required
            />
          </label>
          <label className="flex flex-col gap-1.5 text-sm font-semibold">
            {t("cases.caseTitle")} ({t("cases.optional")})
            <input
              className="field"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
            />
          </label>
          <CasePlaceFields value={place} onChange={setPlace} natures={natures} />
          <label className="flex flex-col gap-1.5 text-sm font-semibold">
            {t("cases.status")}
            <select
              className="field"
              value={status}
              onChange={(event) => setStatus(event.target.value as CaseStatus)}
            >
              {STATUSES.filter(
                (item) => item !== "closed" || current.can_close || current.status === "closed",
              ).map((item) => (
                <option key={item} value={item} disabled={item === "closed" && !current.can_close}>
                  {t(`cases.statuses.${item}`)}
                </option>
              ))}
            </select>
          </label>
          <Button type="submit" className="h-11 min-h-11 w-fit gap-2 px-4">
            <Save aria-hidden="true" />
            {t("cases.save")}
          </Button>
        </form>
      </Disclosure>
      <p role="status" className="empty:hidden">
        {showing ? `${t("cases.summary.showing", { value: showing })} ` : ""}
        {notice}
      </p>
      {error ? <p role="alert">{error}</p> : null}
      <TabList label={t("cases.tabsLabel")} tabs={tabs} value={tab} onChange={setTab} />
      <TabPanel id="overview" selected={tab}>
        <p id="meta:excluded" className={factClass(highlighted, "meta:excluded")}>
          {t("cases.counts", {
            included: overview.included_count,
            excluded: overview.excluded_count,
          })}
        </p>
        <section className="surface flex flex-col gap-4 p-5">
          <h2 className="section-title">{t("cases.facts")}</h2>
          <dl className="grid gap-x-8 gap-y-1 sm:grid-cols-2">
            {overview.fields.map((field) => (
              <div key={field.key} className="flex flex-col gap-1 border-b border-border py-3">
                <dt className="text-sm font-semibold text-muted-foreground">
                  {t(`cases.fields.${caseFieldKey(field.key)}`)}
                </dt>
                <dd className="flex flex-col gap-1">
                  {field.values.length === 0 ? (
                    <span className="text-muted-foreground">{t("cases.noneYet")}</span>
                  ) : null}
                  {field.needs_attention ? (
                    <Badge tone="warning">{t("cases.needsAttention")}</Badge>
                  ) : null}
                  <ul className="flex list-none flex-col gap-0.5 p-0">
                    {field.values.map((value, index) => {
                      const factId = `field:${field.key}:${index}`;
                      return (
                        <li
                          key={`${value.source}-${value.document_id}-${value.value}`}
                          id={factId}
                          className={factClass(highlighted, factId)}
                        >
                          {formatRecorded(value.value, i18n.language)}.{" "}
                          <SourceText source={value} />
                        </li>
                      );
                    })}
                  </ul>
                </dd>
              </div>
            ))}
          </dl>
        </section>
        <section className="surface flex flex-col gap-4 p-5">
          <h2 className="section-title">{t("cases.missingDates")}</h2>
          {overview.missing_dates.length === 0 ? <p>{t("cases.noMissing")}</p> : null}
          <ul>
            {overview.missing_dates.map((key) => (
              <li
                key={key}
                id={`meta:missing:${key}`}
                className={factClass(highlighted, `meta:missing:${key}`)}
              >
                {t(`cases.fields.${caseFieldKey(key)}`)}
              </li>
            ))}
          </ul>
        </section>
        <section className="surface flex flex-col gap-4 p-5">
          <h2 className="section-title">{t("cases.people")}</h2>
          {overview.people.length === 0 ? <p>{t("cases.noneYet")}</p> : null}
          <ul className="grid list-none gap-3 p-0 md:grid-cols-2">
            {overview.people.map((person, index) => (
              <li
                key={person.person_id ?? person.names.join("|")}
                id={`person:${index}`}
                className={`surface-inset flex flex-col gap-1 p-4 ${factClass(highlighted, `person:${index}`)}`}
              >
                <p className="flex items-center gap-2 font-semibold">
                  <User aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
                  {person.names.join(", ") || t("cases.noneYet")}
                </p>
                {person.needs_attention ? (
                  <p>
                    <Badge tone="warning">{t("cases.needsAttention")}</Badge>
                  </p>
                ) : null}
                {person.queue_waiting ? <p>{t("cases.queueWaiting")}</p> : null}
                {person.father_name ? (
                  <p>
                    {t("cases.fields.father_name")}: {person.father_name}
                  </p>
                ) : null}
                {person.age ? (
                  <p>
                    {t("cases.fields.age")}: {person.age}
                  </p>
                ) : null}
                {person.address ? (
                  <p>
                    {t("cases.fields.address")}: {person.address}
                  </p>
                ) : null}
                {person.phone ? (
                  <p>
                    {t("cases.fields.phone")}: {person.phone}
                  </p>
                ) : null}
                {(["gender", "caste", "occupation", "arrest_status"] as const).map((leaf) =>
                  person[leaf] ? (
                    <p key={leaf}>
                      {t(`cases.fields.${leaf}`)}: {person[leaf]}
                    </p>
                  ) : null,
                )}
                {person.aliases.length > 0 ? (
                  <p>
                    {t("cases.fields.aliases")}: {person.aliases.join(", ")}
                  </p>
                ) : null}
                {person.person_id ? (
                  <p>
                    <Link href={`/people/${person.person_id}`} className="underline">
                      {t("cases.openPerson")}
                    </Link>
                  </p>
                ) : null}
              </li>
            ))}
          </ul>
        </section>
        <RecordList
          title={t("cases.vehicles")}
          icon={Car}
          idPrefix="vehicle"
          highlighted={highlighted}
          rows={overview.vehicles}
          cells={(row) => [row.registration_number, row.type]}
        />
        <RecordList
          title={t("cases.seizures")}
          icon={Package}
          idPrefix="seizure"
          highlighted={highlighted}
          rows={overview.seizures}
          cells={(row) => [row.item, row.quantity, row.unit]}
        />
        <RecordList
          title={t("cases.sections")}
          icon={Gavel}
          idPrefix="section"
          highlighted={highlighted}
          rows={overview.sections}
          cells={(row) => [row.act, row.section]}
        />
        <section className="surface flex flex-col gap-4 p-5">
          <h2 className="section-title">{t("cases.otherCases")}</h2>
          {overview.linked_cases.cases.length === 0 && overview.linked_cases.hidden.count === 0 ? (
            <p>{t("cases.noOther")}</p>
          ) : null}
          <ul className="flex list-none flex-wrap gap-2 p-0">
            {overview.linked_cases.cases.map((item) => (
              <li key={item.case_id} className="surface-inset flex items-center gap-2 px-3 py-2">
                <Link2 aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
                <Link href={`/cases/${item.case_id}`} className="underline">
                  {item.fir_number}
                </Link>
                {item.district ? ` (${districtLabel(item.district, i18n.language)})` : ""}
              </li>
            ))}
          </ul>
          {overview.linked_cases.hidden.count > 0 ? (
            <p>
              {t("cases.hidden", {
                count: overview.linked_cases.hidden.count,
                districts: hiddenNames,
              })}
            </p>
          ) : null}
        </section>
      </TabPanel>
      <TabPanel id="summary" selected={tab}>
        <CaseSummary caseId={id} onShowFact={showFact} />
      </TabPanel>
      <TabPanel id="sections" selected={tab}>
        <CaseSections caseId={id} onShowFact={showFact} />
      </TabPanel>
      <TabPanel id="fir" selected={tab}>
        <CaseFir caseId={id} />
      </TabPanel>
      <TabPanel id="drafts" selected={tab}>
        <CaseDrafts caseId={id} onShowFact={showFact} />
      </TabPanel>
      <TabPanel id="documents" selected={tab}>
        <section className="surface flex flex-col gap-4 p-5">
          <h2 className="section-title">{t("cases.documentsTitle")}</h2>
          <ul className="flex list-none flex-col gap-2 p-0">
            {overview.documents.map((document) => (
              <li
                key={document.id}
                id={`document:${document.id}`}
                className="surface-inset flex flex-wrap items-center gap-x-1 gap-y-2 px-4 py-3"
              >
                <FileText
                  aria-hidden="true"
                  className="me-1.5 size-4 shrink-0 text-muted-foreground"
                />
                <Link href={`/upload/${document.id}`} className="underline">
                  {document.filename}
                </Link>
                . {t(`review.status.${document.review_status}`)}.
                {document.included ? null : ` ${t("cases.unreviewedTitle")}.`}
                <span>
                  {" "}
                  <Link href={`/upload/${document.id}/review`} className="underline">
                    {t("cases.review")}
                  </Link>
                </span>
                <Button
                  type="button"
                  variant="outline"
                  className="ms-auto h-11 min-h-11 px-4"
                  onClick={() => void onDetach(document.id, document.review_status)}
                >
                  {document.review_status === "in_review"
                    ? t("cases.confirmMove")
                    : t("cases.detach")}
                </Button>
              </li>
            ))}
          </ul>
          {excluded.length > 0 ? (
            <>
              <h3 className="mt-2 text-lg font-semibold">{t("cases.unreviewedTitle")}</h3>
              <p>{t("cases.unreviewedBody")}</p>
              <ul>
                {excluded.map((document) => (
                  <li key={document.id}>
                    <Link href={`/upload/${document.id}/review`} className="underline">
                      {document.filename}
                    </Link>
                  </li>
                ))}
              </ul>
            </>
          ) : null}
          <form
            className="mt-2 grid max-w-xl gap-3 border-t border-border pt-5"
            onSubmit={onAttach}
          >
            <h3 className="text-lg font-semibold">{t("cases.attach")}</h3>
            {spare.length === 0 ? <p>{t("cases.noSpareDocuments")}</p> : null}
            <label className="flex flex-col gap-1.5 text-sm font-semibold">
              {t("cases.chooseDocument")}
              <select
                className="field"
                value={documentId}
                onChange={(event) => {
                  setDocumentId(event.target.value);
                  setConfirmAttach(false);
                }}
              >
                <option value="">{t("cases.chooseDocument")}</option>
                {spare.map((document) => (
                  <option key={document.id} value={document.id}>
                    {document.filename}
                  </option>
                ))}
              </select>
            </label>
            {confirmAttach ? <p role="alert">{t("cases.reviewWarning")}</p> : null}
            <Button type="submit" className="h-11 min-h-11 w-fit px-4" disabled={!documentId}>
              {confirmAttach ? t("cases.confirmMove") : t("cases.attach")}
            </Button>
          </form>
        </section>
      </TabPanel>
      <TabPanel id="timeline" selected={tab}>
        <section className="surface flex flex-col gap-4 p-5">
          <h2 className="section-title">{t("cases.timeline")}</h2>
          <ol className="flex list-none flex-col border-s-2 border-border p-0 ps-6">
            {overview.timeline.map((event, index) => (
              <li
                key={`${event.kind}-${event.audit_id ?? event.document_id ?? "case"}-${index}`}
                id={`timeline:${index}`}
                className={`relative pb-5 last:pb-0 ${factClass(highlighted, `timeline:${index}`)}`}
              >
                <span
                  aria-hidden="true"
                  className="absolute -start-[1.9375rem] top-1 flex size-4 items-center justify-center rounded-full border-2 border-card bg-primary"
                />
                {shownWhen(event.kind, event.at, i18n.language) || t("documents.notYet")}.{" "}
                {t(`cases.events.${event.kind}`)}
                {event.document_id ? (
                  <>
                    .{" "}
                    <Link href={`/upload/${event.document_id}`} className="underline">
                      {t("cases.documents")}
                    </Link>
                  </>
                ) : null}
              </li>
            ))}
          </ol>
        </section>
      </TabPanel>
    </article>
  );
}

const RECORDED_KINDS = new Set(["offence_at", "registered_at", "seizure_at"]);

function shownWhen(kind: string, value: string | null, language: string): string {
  if (RECORDED_KINDS.has(kind)) {
    return formatRecorded(value, language);
  }
  return formatWhen(value, language);
}

function SourceText({ source }: { source: FactSource }) {
  const { t } = useTranslation();
  if (source.source === "case") {
    return <span>{t("cases.fromCase")}</span>;
  }
  return (
    <Link href={`/upload/${source.document_id}`} className="underline">
      {t("cases.fromDocument", { filename: source.filename ?? "" })}
    </Link>
  );
}

function tabFor(factId: string): string {
  if (factId.startsWith("document:")) {
    return "documents";
  }
  if (factId.startsWith("timeline:")) {
    return "timeline";
  }
  return "overview";
}

function factClass(highlighted: string, factId: string): string {
  return highlighted === factId
    ? "rounded-md bg-warning outline outline-2 outline-offset-2 outline-warning-border"
    : "";
}

function RecordList({
  title,
  icon: Icon,
  idPrefix,
  highlighted,
  rows,
  cells,
}: {
  title: string;
  icon?: LucideIcon;
  idPrefix: string;
  highlighted: string;
  rows: CaseOverview["vehicles"];
  cells: (row: CaseOverview["vehicles"][number]) => Array<string | null | undefined>;
}) {
  const { t } = useTranslation();
  return (
    <section className="surface flex flex-col gap-3 p-5">
      <h2 className="flex items-center gap-2.5 section-title">
        {Icon ? (
          <span className="icon-tile size-8 bg-secondary text-secondary-foreground">
            <Icon aria-hidden="true" className="size-4" />
          </span>
        ) : null}
        {title}
      </h2>
      {rows.length === 0 ? <p className="text-muted-foreground">{t("cases.noneYet")}</p> : null}
      <ul className="flex list-none flex-col gap-2 p-0">
        {rows.map((row, index) => {
          const factId = `${idPrefix}:${index}`;
          return (
            <li
              key={factId}
              id={factId}
              className={`surface-inset flex flex-col gap-1 px-4 py-3 ${factClass(highlighted, factId)}`}
            >
              <p className="font-medium">{cells(row).filter(Boolean).join(" · ")}</p>
              {row.possible_duplicate.length > 0 ? (
                <p className="text-sm text-warning-foreground">{t("cases.possibleDuplicate")}</p>
              ) : null}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
