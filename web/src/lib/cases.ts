import type { Station } from "@/lib/documents";
import type { District } from "@/lib/types";

export type CaseStatus = "open" | "under_investigation" | "chargesheet_filed" | "closed";

export type FactSource = {
  value: string;
  document_id: string | null;
  filename: string | null;
  source: "document" | "case";
};

export type FactField = {
  key: string;
  needs_attention: boolean;
  values: FactSource[];
};

export type CasePerson = {
  name: string | null;
  names: string[];
  father_name: string | null;
  age: string | null;
  address: string | null;
  phone: string | null;
  gender?: string | null;
  caste?: string | null;
  occupation?: string | null;
  arrest_status?: string | null;
  aliases: string[];
  person_id: string | null;
  queue_waiting: boolean;
  sources: FactSource[];
  needs_attention: boolean;
};

export type SourcedRow = {
  sources: FactSource[];
  possible_duplicate: string[];
  registration_number?: string | null;
  type?: string | null;
  item?: string | null;
  quantity?: string | null;
  unit?: string | null;
  act?: string | null;
  section?: string | null;
};

export type CaseDocument = {
  id: string;
  filename: string;
  review_status: "open" | "in_review" | "reviewed";
  included: boolean;
};

export type TimelineEvent = {
  at: string | null;
  kind: string;
  document_id: string | null;
  audit_id: number | null;
};

export type LinkedCase = {
  case_id: string;
  fir_number: string;
  district: District | null;
  person_id: string;
};

export type CaseOverview = {
  case: {
    id: string;
    fir_number: string;
    title: string | null;
    status: CaseStatus;
    district: District | null;
    station?: Station | null;
    offence_on?: string | null;
    nature_of_crime?: string | null;
    detected_by?: string | null;
    latitude?: number | null;
    longitude?: number | null;
    source?: "manual" | "register";
    created_at: string;
    updated_at: string;
    can_close: boolean;
  };
  included_count: number;
  excluded_count: number;
  fields: FactField[];
  people: CasePerson[];
  vehicles: SourcedRow[];
  seizures: SourcedRow[];
  sections: SourcedRow[];
  documents: CaseDocument[];
  timeline: TimelineEvent[];
  missing_dates: string[];
  linked_cases: {
    cases: LinkedCase[];
    hidden: { count: number; districts: District[] };
  };
};

const FIELD_KEYS: Record<string, string> = {
  "complainant.name": "complainant_name",
  "complainant.designation": "complainant_designation",
};

export type CaseFilters = {
  stations: Station[];
  natures: { value: string; count: number }[];
};

export type FirLine = {
  label: string;
  value: string | null;
  hint: string | null;
  needs_attention: boolean;
};

export type FirForm = {
  format: string;
  title: string;
  subtitle: string;
  fir_number: string | null;
  items: { number: string; heading: string; lines: FirLine[] }[];
  filled: number;
  total: number;
  attention: string[];
  closing: string[];
  signatures: string[];
};

export function caseFieldKey(path: string): string {
  return FIELD_KEYS[path] ?? path;
}

export type SummaryClaim = {
  id: string;
  text: string;
  fact_ids: string[];
  origin: string;
  translation: string | null;
  translation_hidden: boolean;
};

export type SummaryFact = {
  id: string;
  label: string;
  value: string;
  document_id: string | null;
};

export type SectionElement = {
  label: string;
  state: "shown" | "not_shown" | "unclear";
  fact_ids: string[];
};

export type SectionTranslation = {
  suggestion_id: string;
  reason: string;
  elements: string[];
  considerations: string[];
  hidden: boolean;
};

export type SectionSuggestionItem = {
  id: string;
  act: string;
  act_name: string;
  section: string;
  heading: string;
  statute_text: string;
  source: string;
  as_of: string;
  reason: string;
  fact_ids: string[];
  elements: SectionElement[];
  considerations: string[];
  confidence: "strong" | "partial" | "weak";
  match_terms?: number;
  translation: SectionTranslation | null;
};

export type SectionDecisionRow = {
  id: string;
  suggestion_id: string;
  set_id: string;
  act: string;
  section: string;
  heading: string;
  statute_text: string;
  source: string;
  as_of: string;
  decided_at: string;
  decided_by: string;
  recheck: boolean;
};

export type SectionSetView = {
  set: {
    id: string;
    stale: boolean;
    display_status: "current" | "out_of_date";
    generated_at: string;
    notices: string[];
    dropped_count: number;
    provider: string;
    corpus_id: string | null;
    corpus_loaded_at: string | null;
    translation_failed: boolean;
    suggestions: SectionSuggestionItem[];
    facts: SummaryFact[];
  } | null;
  decided: SectionDecisionRow[];
  similar: {
    cases: { case_id: string; fir_number: string; act: string; section: string }[];
    hidden: { count: number; districts: { name_en: string; name_te: string }[] };
  };
  notice: "no_statutes" | null;
  llm: string;
  llm_notice: "missing" | "unrecognised" | null;
};

export type StatuteCorpusView = {
  id: string;
  loaded_at: string;
  source_dir: string;
  warnings: string[];
  acts: {
    short_name: string;
    name: string;
    as_of: string;
    commencement: string;
    repeal: string | null;
    source: string;
    provision_count: number;
    synonym_count: number;
  }[];
};

export type CaseSummaryView = {
  summary: {
    id: string;
    status: string;
    display_status: "draft" | "approved" | "rejected" | "out_of_date";
    stale: boolean;
    generated_at: string;
    dropped_count: number;
    excluded_count: number;
    provider: string;
    translation_failed: boolean;
    claims: SummaryClaim[];
    facts: SummaryFact[];
    flags: { id: string; claim_id: string; comment: string | null }[];
  } | null;
  can_decide: boolean;
  llm: string;
  llm_notice: "missing" | "unrecognised" | null;
};
