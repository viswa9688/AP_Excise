import type { CrimeKind } from "@/lib/crime-map";

export const CASE_TOPICS = [
  "summary",
  "accused",
  "links",
  "location",
  "seizure",
  "similar",
  "cross_border",
  "todo",
  "inquiry",
] as const;

export type CaseTopic = (typeof CASE_TOPICS)[number];

export type BriefCase = {
  case_id: string;
  fir_number: string;
  offence_on: string | null;
  nature_of_crime: string | null;
  kind: CrimeKind;
  station: string | null;
  district: string;
  distance_km?: number | null;
  litres?: number | null;
  reasons?: Array<"accused" | "phone" | "vehicle">;
  via?: string[];
};

export type BriefAccused = {
  person_id: string;
  label: string;
  name: string;
  father: string | null;
  age: number | null;
  occupation: string | null;
  address: string | null;
  home_states: string[];
  phones: string[];
  arrest: "arrested" | "to be arrested" | null;
  case_count: number;
  hidden_cases: number;
  other_cases: BriefCase[];
  kinds: Array<{ kind: CrimeKind; count: number }>;
  first_on: string | null;
  days_since_last: number | null;
  wanted_elsewhere: number;
};

export type BriefTodo =
  | { code: "arrest_pending"; names: string[] }
  | { code: "review_documents"; count: number }
  | { code: "no_documents" }
  | {
      code: "missing";
      fields: Array<"offence_date" | "nature" | "location" | "seizure_quantity" | "sections">;
    }
  | { code: "chargesheet_due"; due: string; days_left: number }
  | { code: "sample_analysis" }
  | { code: "suggest_sections" }
  | { code: "draft_chargesheet" };

export type BriefInquiry =
  | { code: "trace"; name: string; partners: string[] }
  | { code: "habitual"; name: string; count: number }
  | { code: "repeat"; name: string }
  | { code: "bail"; name: string; days: number }
  | { code: "phone"; name: string; phone: string; cases: string[]; people: string[] }
  | { code: "vehicle"; plate: string; cases: string[] }
  | { code: "vehicle_owner"; plate: string }
  | { code: "source"; makers: string[] }
  | { code: "hotspot"; count: number }
  | { code: "similar"; cases: string[] }
  | { code: "interstate"; states: string[] }
  | { code: "districts"; districts: string[] };

export type BriefSignal =
  | { type: "home_state"; state: string; who: string }
  | { type: "non_duty_paid"; fir_number: string }
  | { type: "vehicle_state"; state: string; plate: string }
  | { type: "linked_districts"; districts: string[] };

export type CaseBrief = {
  case_id: string;
  fir_number: string;
  title: string | null;
  offence_on: string | null;
  nature_of_crime: string | null;
  kind: CrimeKind;
  station: string | null;
  district: string;
  place: string | null;
  detected_by: string | null;
  status: string;
  placed: boolean;
  days_since: number | null;
  sections: Array<{ act?: string; section?: string }>;
  priority: {
    level: "high" | "medium" | "low";
    reasons: Array<
      | "habitual_accused"
      | "repeat_accused"
      | "accused_at_large"
      | "hidden_links"
      | "growing_hotspot"
      | "large_seizure"
      | "interstate"
    >;
  };
  accused: BriefAccused[];
  links: {
    cases: BriefCase[];
    case_total: number;
    phones: Array<{
      phone: string;
      accused: string;
      people: Array<{ id: string; name: string }>;
      cases: BriefCase[];
    }>;
    vehicles: Array<{ plate: string; cases: BriefCase[] }>;
    wider: Array<{
      id: string;
      name: string;
      via: string[];
      shared_cases: number;
      case_count: number;
      stations: string[];
    }>;
    wider_total: number;
  };
  location:
    | { placed: false; station_last_year: number }
    | {
        placed: true;
        radius_km: number;
        near_total: number;
        near_recent: number;
        near_previous: number;
        trend: "growing" | "falling" | "steady";
        kinds: Array<{ kind: CrimeKind; count: number }>;
        near: BriefCase[];
        repeat_people: Array<{ id: string; name: string; count: number }>;
        maker_cases: string[];
        station_last_year: number;
      };
  seizure: {
    items: Array<{ item?: string; quantity?: number | string; unit?: string }>;
    litres: number;
    kg: number;
    station_median: number | null;
    station_largest: number | null;
    station_cases: number;
    larger_than_pct: number | null;
    non_duty_paid: boolean;
    vehicles: Array<{ plate: string; state: string | null }>;
  };
  similar: BriefCase[];
  cross_border: { states: string[]; interstate: boolean; signals: BriefSignal[] };
  todo: BriefTodo[];
  inquiry: BriefInquiry[];
  map_people: string[];
};

export type CaseMatches = {
  number: string;
  cases: Array<{
    case_id: string;
    fir_number: string;
    offence_on: string | null;
    nature_of_crime: string | null;
    station: string | null;
    district: string;
    status: string;
  }>;
};
