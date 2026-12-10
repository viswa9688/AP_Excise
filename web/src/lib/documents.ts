import { formatWhen as formatInstant } from "@/lib/dates";
import type { District } from "@/lib/types";

export type DocumentStatus = "queued" | "running" | "failed" | "done";
export type StepName = "ocr" | "extract";
export type StepStatus = "running" | "done" | "failed";

export type DocumentStep = {
  id: string;
  attempt_number: number;
  step: StepName;
  status: StepStatus;
  provider: string;
  model_name: string;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  error_message: string | null;
  plain_text: string | null;
  raw_output: Record<string, unknown> | null;
  spans: unknown[];
};

export type DocumentSummary = {
  id: string;
  filename: string;
  content_type: string;
  byte_size: number;
  district: District;
  case_id: string | null;
  processing_status: DocumentStatus;
  error_message: string | null;
  attempt_count: number;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
  review_status: "open" | "in_review" | "reviewed";
  review_revision: number;
};

export type DocumentDetail = DocumentSummary & {
  steps: DocumentStep[];
};

export type Station = {
  id: string;
  code: string;
  name_en: string;
  name_te: string;
};

export type CaseSummary = {
  id: string;
  district_id: string;
  fir_number: string;
  title: string | null;
  status?: string;
  district?: District | null;
  station?: Station | null;
  offence_on?: string | null;
  nature_of_crime?: string | null;
  document_count?: number;
  reviewed_count?: number;
  last_activity?: string | null;
};

const ERROR_KEYS: Record<string, string> = {
  file_missing: "documents.errors.file_missing",
  unsupported_file_type: "documents.errors.unsupported",
  file_too_large: "documents.errors.tooLarge",
  empty_file: "documents.errors.empty",
  forbidden: "documents.errors.forbidden",
  not_found: "documents.errors.notFound",
  not_failed: "documents.errors.notFailed",
  case_district_mismatch: "documents.errors.caseDistrict",
  invalid_failure_mode: "documents.errors.failureMode",
  invalid_district: "documents.errors.invalidDistrict",
  invalid_case: "documents.errors.invalidCase",
  review_conflict: "documents.errors.reviewConflict",
  review_closed: "documents.errors.reviewClosed",
  review_started: "documents.errors.reviewStarted",
  not_ready: "documents.errors.notReady",
  unknown_field: "documents.errors.unknownField",
  nothing_to_revert: "documents.errors.nothingToRevert",
  invalid_row: "documents.errors.invalidRow",
  invalid_source: "documents.errors.invalidSource",
  not_reviewed: "documents.errors.notReviewed",
  duplicate_fir: "documents.errors.duplicateFir",
  district_mismatch: "documents.errors.districtMismatch",
  review_in_progress: "documents.errors.reviewInProgress",
  invalid_status: "documents.errors.invalidStatus",
  summary_failed: "documents.errors.summaryFailed",
  unknown_claim: "documents.errors.unknownClaim",
  sections_failed: "documents.errors.sectionsFailed",
  unknown_suggestion: "documents.errors.unknownSuggestion",
  out_of_date: "documents.errors.outOfDate",
  invalid_decision: "documents.errors.invalidDecision",
  invalid_location: "documents.errors.invalidLocation",
  invalid_offence_date: "documents.errors.invalidOffenceDate",
};

const VALIDATION_KEYS: Record<string, string> = {
  "vehicle registration was not recognised": "documents.validation.vehicle",
  "phone number was not recognised": "documents.validation.phone",
  "date was not recognised": "documents.validation.date",
  "unit was not recognised": "documents.validation.unit",
  "quantity was not recognised": "documents.validation.quantity",
  "age was not recognised": "documents.validation.age",
  "section has no number": "documents.validation.section",
};

const MESSAGE_KEYS: Record<string, string> = {
  "This scan could not be read. Try a clearer image.": "documents.messages.scanUnreadable",
  "The text could not be turned into fields.": "documents.messages.extractFailed",
  "Job interrupted by process restart. Safe to retry.": "documents.messages.interrupted",
  "Processing never started because the server restarted. Safe to retry.":
    "documents.messages.neverStarted",
  "The stored file could not be opened.": "documents.messages.fileMissing",
  "The reading service is busy. Try again.": "documents.messages.serviceBusy",
  "The reading service is not configured.": "documents.messages.notConfigured",
  "The reading service rejected the key.": "documents.messages.keyRejected",
  "The OCR key is not configured.": "documents.messages.ocrKeyMissing",
  "The OCR service is busy. Try again shortly.": "documents.messages.ocrBusy",
  "The OCR service rejected the key.": "documents.messages.ocrKeyRejected",
  "The OCR service has no credits left.": "documents.messages.ocrNoCredits",
  "The OCR service did not finish in time. Try again.": "documents.messages.ocrTimeout",
  "This file type is not accepted by the reading service.": "documents.messages.ocrUnsupported",
  "This document has too many pages for one reading request.": "documents.messages.ocrTooManyPages",
  "This file is too large for the reading service.": "documents.messages.ocrTooLarge",
};

type Translate = (key: string) => string;

export function documentError(code: string, t: Translate): string {
  return t(ERROR_KEYS[code] ?? "documents.errors.requestFailed");
}

export function validationNote(note: string | null | undefined, t: Translate): string {
  if (!note) {
    return "";
  }
  const key = VALIDATION_KEYS[note];
  return key ? t(key) : note;
}

export function documentMessage(message: string | null, t: Translate): string {
  if (!message) {
    return "";
  }
  const key = MESSAGE_KEYS[message];
  return key ? t(key) : message;
}

export function districtLabel(district: District, language: string): string {
  return language.startsWith("te") ? district.name_te : district.name_en;
}

export type ExtractedField = {
  path: string;
  value: string;
  confidence: number;
  source: string;
  normalised?: string | null;
  validation?: string;
  validation_note?: string | null;
  transliteration?: string | null;
};

export type ProviderStatus = {
  ocr: "mock" | "sarvam";
  llm: "mock" | "sarvam";
  ocr_notice: "missing" | "unrecognised" | null;
  llm_notice: "missing" | "unrecognised" | null;
};

const FIELD_GROUPS: Record<string, string> = {
  accused: "documents.fieldNames.accused",
  vehicles: "documents.fieldNames.vehicle",
  seizures: "documents.fieldNames.seizure",
  sections: "documents.fieldNames.sectionGroup",
};

export function extractedFields(step: DocumentStep): ExtractedField[] {
  const fields = step.raw_output?.fields;
  if (!Array.isArray(fields)) {
    return [];
  }
  return fields.filter((item): item is ExtractedField => {
    if (!item || typeof item !== "object") {
      return false;
    }
    const row = item as ExtractedField;
    return (
      typeof row.path === "string" &&
      typeof row.value === "string" &&
      typeof row.source === "string"
    );
  });
}

export function droppedCount(step: DocumentStep): number {
  const dropped = step.raw_output?.dropped;
  return Array.isArray(dropped) ? dropped.length : 0;
}

export type OcrPage = {
  page: number;
  text: string;
};

export function ocrPages(step: DocumentStep): OcrPage[] {
  const pages = step.raw_output?.pages;
  if (!Array.isArray(pages)) {
    return [];
  }
  return pages.filter((item): item is OcrPage => {
    if (!item || typeof item !== "object") {
      return false;
    }
    const page = item as OcrPage;
    return typeof page.page === "number" && typeof page.text === "string";
  });
}

export function ocrHasBoxes(step: DocumentStep): boolean {
  return step.raw_output?.positions === "boxes";
}

export function confidenceWord(value: number): "high" | "medium" | "low" {
  if (value >= 0.8) {
    return "high";
  }
  if (value >= 0.5) {
    return "medium";
  }
  return "low";
}

export function fieldLabel(path: string, t: Translate): string {
  const parts = path.split(".");
  const leaf = [...parts].reverse().find((part) => !/^\d+$/.test(part)) ?? path;
  const leafLabel = t(`documents.fieldNames.${leaf}`);
  const group = FIELD_GROUPS[parts[0] ?? ""];
  const index = parts[1];
  if (group && index !== undefined && /^\d+$/.test(index)) {
    const prefix = `${t(group)} ${Number(index) + 1}, ${leafLabel}`;
    const aliasIndex = parts[3];
    if (leaf === "aliases" && aliasIndex && /^\d+$/.test(aliasIndex)) {
      return `${prefix} ${Number(aliasIndex) + 1}`;
    }
    return prefix;
  }
  if (parts[0] === "complainant") {
    return `${t("documents.fieldNames.complainant")}, ${leafLabel}`;
  }
  return leafLabel;
}

export function formatWhen(value: string | null, language: string): string {
  return formatInstant(value, language);
}
