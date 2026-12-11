import type { CaseBrief, CaseMatches, CaseTopic } from "@/lib/case-brief";
import type { Dossier, DossierTopic } from "@/lib/dossier";

export type LibraryDocument = {
  slug: string;
  kind: "act" | "go";
  title: string;
  short_name: string;
  reference: string;
  dated: string | null;
  pages: number;
  passages: number;
};

export type LibraryIndex = {
  mode: "model" | "passages";
  documents: LibraryDocument[];
};

export type LibrarySource = {
  number: number;
  passage_id: string;
  document: { slug: string; title: string; short_name: string; reference: string; kind: string };
  label: string;
  heading: string;
  page: number;
  excerpt: string;
};

export type PersonCase = {
  case_id: string | null;
  document_id: string;
  fir_number: string | null;
  offence_on: string | null;
  nature_of_crime: string | null;
  status: string | null;
  station: string | null;
  district: string;
};

export type PersonMatch = {
  id: string;
  names: string[];
  addresses: string[];
  fathers: string[];
  age: number | null;
  case_count: number;
  hidden_case_count: number;
  cases: PersonCase[];
  co_accused: Array<{ id: string; name: string }>;
};

export type PeopleResult = {
  people: PersonMatch[];
  total: number;
  name: string;
  place: string;
};

export type LibraryAnswer = {
  kind: "law" | "people" | "dossier" | "case" | "cases" | "analysis";
  /** For an analysis: the case or person it is about, or none for figures across all cases. */
  subject?: { kind: "case" | "person"; id: string; label: string } | null;
  people: PeopleResult | null;
  dossier?: Dossier | null;
  brief?: CaseBrief | null;
  cases?: CaseMatches | null;
  focus?: DossierTopic | CaseTopic | null;
  answer: string;
  found: boolean;
  mode: "model" | "passages" | "database";
  notices: string[];
  cited: number[];
  sources: LibrarySource[];
  duration_ms: number;
};

export type ChatTurn = { role: "user" | "assistant"; content: string };

/** Splits an answer into text and [n] citation marks, in order. */
export function splitCitations(text: string): Array<string | number> {
  const parts: Array<string | number> = [];
  let last = 0;
  for (const match of text.matchAll(/\[(\d{1,2})\]/g)) {
    const index = match.index ?? 0;
    if (index > last) {
      parts.push(text.slice(last, index));
    }
    parts.push(Number(match[1]));
    last = index + match[0].length;
  }
  if (last < text.length) {
    parts.push(text.slice(last));
  }
  return parts;
}
