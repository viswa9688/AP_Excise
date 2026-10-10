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
};

export type DocumentDetail = DocumentSummary & {
  steps: DocumentStep[];
};

export type CaseSummary = {
  id: string;
  district_id: string;
  fir_number: string;
  title: string | null;
};

const ERROR_KEYS: Record<string, string> = {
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
};

const MESSAGE_KEYS: Record<string, string> = {
  "This scan could not be read. Try a clearer image.": "documents.messages.scanUnreadable",
  "The text could not be turned into fields.": "documents.messages.extractFailed",
  "Job interrupted by process restart. Safe to retry.": "documents.messages.interrupted",
  "Processing never started because the server restarted. Safe to retry.":
    "documents.messages.neverStarted",
  "The stored file could not be opened.": "documents.messages.fileMissing",
};

type Translate = (key: string) => string;

export function documentError(code: string, t: Translate): string {
  return t(ERROR_KEYS[code] ?? "documents.errors.requestFailed");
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

export function formatWhen(value: string | null, language: string): string {
  if (!value) {
    return "";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return date.toLocaleString(language.startsWith("te") ? "te-IN" : "en-IN");
}
