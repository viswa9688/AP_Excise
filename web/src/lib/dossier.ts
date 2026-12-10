import type { CrimeKind } from "@/lib/crime-map";

export const DOSSIER_TOPICS = [
  "summary",
  "network",
  "geography",
  "cross_border",
  "role",
  "timeline",
  "wanted",
  "actions",
] as const;

export type DossierTopic = (typeof DOSSIER_TOPICS)[number];

export type Counted = { name: string; count: number };

export type DossierCase = {
  case_id: string | null;
  document_id: string;
  fir_number: string | null;
  offence_on: string | null;
  nature_of_crime: string | null;
  kind: CrimeKind;
  station: string | null;
  district: string;
  detected_by: string | null;
  status: string | null;
  arrest: "arrested" | "to be arrested" | null;
  litres: number | null;
  kg: number | null;
  vehicles: string[];
  placed: boolean;
};

export type Associate = {
  id: string;
  name: string;
  address: string | null;
  home_states: string[];
  case_count: number;
  shared_cases: number;
  own_cases: number;
  shared_phones: string[];
  shared_vehicles: string[];
  links: Array<"case" | "phone" | "vehicle">;
  stations: Counted[];
  districts: string[];
  kinds: Array<{ kind: CrimeKind; count: number }>;
  litres: number;
  last_on: string | null;
  wanted: number;
};

export type Role =
  | { role: "maker" | "seller" | "consumer"; cases: number }
  | { role: "transporter"; cases: number; occupation: boolean }
  | { role: "supplier"; groups: number }
  | { role: "gang_core"; associates: number };

export type BorderSignal =
  | { type: "home_state"; state: string; who: string }
  | { type: "associate_state"; state: string; who: string; id: string }
  | { type: "non_duty_paid"; fir_number: string | null; case_id: string | null }
  | { type: "vehicle_state"; state: string; plate: string }
  | { type: "cross_district" | "away_from_home" | "gang_districts"; districts: string[] };

export type DossierAction =
  | { code: "trace_arrest"; count: number; stations: string[] }
  | { code: "habitual"; count: number }
  | { code: "bail_review"; days: number }
  | { code: "vehicle"; plates: string[] }
  | { code: "phone_records"; phones: string[] }
  | { code: "share_districts"; districts: string[] }
  | { code: "alert_state"; states: string[] }
  | { code: "associates_wanted"; names: string[] }
  | { code: "supply_source" }
  | { code: "review_matches"; count: number };

export type Dossier = {
  person_id: string;
  name: string;
  identity: {
    name: string;
    names: string[];
    fathers: string[];
    addresses: string[];
    home_states: string[];
    home_districts: string[];
    phones: string[];
    occupations: string[];
    age: number | null;
    possible_matches: number;
  };
  risk: {
    level: "high" | "medium" | "low";
    reasons: Array<
      "habitual" | "repeat" | "wanted" | "quick_return" | "network" | "interstate" | "rising_volume"
    >;
  };
  cases: DossierCase[];
  hidden_case_count: number;
  timeline: {
    case_count: number;
    first_on: string | null;
    last_on: string | null;
    span_days: number;
    average_gap_days: number | null;
    quickest_return: { days: number; from: string | null; to: string | null } | null;
    quick_returns: number;
    by_year: Array<{ year: number; count: number }>;
    total_litres: number;
    largest_litres: number | null;
    volume_trend: "rising" | "falling" | "steady" | null;
  };
  wanted: {
    cases: DossierCase[];
    arrested: number;
    associates: Array<{ id: string; name: string; cases: number }>;
  };
  roles: Role[];
  network: {
    associates: Associate[];
    total: number;
    network_size: number;
    crews: number;
    shared_phones: string[];
    shared_vehicles: string[];
  };
  geography: {
    stations: Counted[];
    districts: string[];
    home_districts: string[];
    away_districts: string[];
    placed: number;
    spread_km: number | null;
    centre: [number, number] | null;
    gang_stations: Counted[];
    gang_districts: string[];
  };
  cross_border: { states: string[]; interstate: boolean; signals: BorderSignal[] };
  actions: DossierAction[];
  map_people: string[];
};
