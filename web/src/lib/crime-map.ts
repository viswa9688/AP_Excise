export type CrimeKind = "id_liquor" | "duty_paid" | "jaggery" | "public" | "toddy" | "other";

/** [person id, name, number of cases on that person] */
export type MapAccused = [string, string, number];

export type MapPoint = {
  id: string;
  fir_number: string;
  lat: number;
  lng: number;
  kind: CrimeKind;
  nature: string | null;
  offence_on: string | null;
  status: string;
  station: string | null;
  district: string | null;
  repeat: boolean;
  accused: MapAccused[];
};

export type MapHotspot = {
  station: string;
  district: string | null;
  cases: number;
  repeat_cases: number;
  lat: number;
  lng: number;
  top_kind: CrimeKind;
  last_offence: string | null;
};

export type CrimeMapData = {
  points: MapPoint[];
  hotspots: MapHotspot[];
  kinds: Partial<Record<CrimeKind, number>>;
  years: number[];
  unplaced: number;
  person: {
    id: string;
    name: string;
    stations: string[];
    first_offence: string | null;
    last_offence: string | null;
  } | null;
  group?: {
    names: string[];
    lead: string | null;
    stations: string[];
    districts: string[];
  } | null;
};

export type CrimeMapFilters = {
  kind?: CrimeKind;
  year?: number;
  repeatOnly?: boolean;
  personId?: string;
  /** A person and their associates, comma-separated, the person first. */
  people?: string;
};

export const KIND_ORDER: CrimeKind[] = [
  "id_liquor",
  "jaggery",
  "duty_paid",
  "public",
  "toddy",
  "other",
];

/** Marker colours. Chosen to stay distinct on the light, street and terrain maps. */
export const KIND_COLOURS: Record<CrimeKind, string> = {
  id_liquor: "#dc2626",
  jaggery: "#d97706",
  duty_paid: "#2563eb",
  public: "#7c3aed",
  toddy: "#059669",
  other: "#475569",
};
