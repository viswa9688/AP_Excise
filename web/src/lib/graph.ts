export type GraphSource = {
  document_id: string;
  filename: string;
};

export type GraphDistrict = {
  name_en: string;
  name_te: string;
};

export type GraphHidden = {
  count: number;
  districts: GraphDistrict[];
};

export type GraphNode = {
  id: string;
  kind: "person" | "phone" | "vehicle" | "case";
  label: string;
  distance: number;
  connections: number;
  most_connected: boolean;
  widely_shared: boolean;
  collapsed: boolean;
  reason: string;
  hidden: GraphHidden;
  status?: string;
  district_name_en?: string;
  district_name_te?: string;
};

export type GraphEdge = {
  id: string;
  source: string;
  target: string;
  kind: string;
  possible: boolean;
  reason: string;
  sources: GraphSource[];
};

export type HistoryCase = {
  id: string;
  fir_number: string;
  status: string;
  offence_on: string | null;
  district_name_en: string;
  district_name_te: string;
};

export type PersonHistory = {
  cases: HistoryCase[];
  hidden: GraphHidden;
};

export type PersonNetwork = {
  focus_id: string;
  depth: number;
  omitted: number;
  nodes: GraphNode[];
  edges: GraphEdge[];
  history: PersonHistory;
};
