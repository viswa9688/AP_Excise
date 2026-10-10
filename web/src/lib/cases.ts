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
