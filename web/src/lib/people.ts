export type PeopleStatus = {
  include_unreviewed: boolean;
  autolink: boolean;
  transliteration: string;
  transliteration_notice: string | null;
};

export type PersonSummary = {
  id: string;
  names: string[];
  case_count: number;
  hidden_case_count: number;
  hidden_districts: string[];
};

export type PeopleList = {
  people: PersonSummary[];
  status: PeopleStatus;
};

export type AppearanceFacts = {
  names?: string[];
  aliases?: string[];
  father?: string | null;
  relation?: string | null;
  age?: number | null;
  gender?: string | null;
  occupation?: string | null;
  address?: string | null;
  phones?: string[];
  vehicles?: string[];
  offence_year?: number | null;
};

export type PersonAppearance = {
  id: string;
  document_id: string;
  case_id: string | null;
  fir_number: string | null;
  accused_path: string;
  district: string;
  facts: AppearanceFacts;
};

export type LinkReason = {
  left_id: string;
  right_id: string;
  score: number;
  reasons_for: string[];
  reasons_against: string[];
};

export type DecisionSide = {
  hidden: boolean;
  name?: string;
};

export type PersonDecision = {
  id: string;
  kind: string;
  score: number | null;
  reason_codes: string[];
  can_undo: boolean;
  left: DecisionSide | null;
  right: DecisionSide | null;
  created_at: string | null;
  actor_name: string;
};

export type PersonDetail = {
  id: string;
  appearances: PersonAppearance[];
  link_reasons: LinkReason[];
  hidden_case_count: number;
  hidden_districts: string[];
  can_merge: boolean;
  decisions: PersonDecision[];
  status: PeopleStatus;
};

export type QueueSide = {
  hidden: boolean;
  district: string;
  id?: string;
  document_id?: string;
  accused_path?: string;
  facts?: AppearanceFacts;
};

export type QueueItem = {
  id: string;
  score: number | null;
  reasons_for: string[];
  reasons_against: string[];
  left: QueueSide;
  right: QueueSide;
  can_decide: boolean;
};

export type QueueList = {
  items: QueueItem[];
  status: PeopleStatus;
};

export type PersonOverviewItem = {
  id: string;
  name: string;
  names: string[];
  aliases: string[];
  father: string | null;
  relation: string | null;
  age: number | null;
  gender: string | null;
  occupation: string | null;
  address: string | null;
  case_count: number;
  first_offence: string | null;
  last_offence: string | null;
  years: number[];
  stations: string[];
  natures: string[];
  linked_count: number;
  shared_phone: boolean;
  shared_vehicle: boolean;
};

export type PeopleSummary = {
  people: number;
  repeat_offenders: number;
  networks: number;
  in_networks: number;
  shared_phones: number;
  shared_vehicles: number;
};

export type PeopleOverview = {
  people: PersonOverviewItem[];
  total: number;
  summary: PeopleSummary;
  status: PeopleStatus;
};

export type ConnectionCase = {
  case_id: string | null;
  document_id: string;
  fir_number: string | null;
  offence_on: string | null;
  nature_of_crime: string | null;
  status: string | null;
  station: string | null;
  title: string | null;
  co_accused: Array<{ id: string; name: string }>;
};

export type PersonConnection = {
  id: string;
  name: string;
  address: string | null;
  case_count: number;
  shared_cases: number;
  shared_phones: string[];
  shared_vehicles: string[];
};

export type PersonSpelling = {
  name: string;
  cases: number;
  main: boolean;
  link: {
    kind: string;
    actor_name: string;
    created_at: string | null;
    reasons: string[];
  } | null;
};

export type PossibleMatch = {
  decision_id: string;
  person_id: string;
  name: string;
  fir_number: string | null;
  case_id: string | null;
  station: string | null;
  score: number | null;
  reasons: string[];
  against: string[];
};

export type PersonConnections = {
  cases: Record<string, ConnectionCase>;
  connections: PersonConnection[];
  network_size: number;
  spellings?: PersonSpelling[];
  possible_matches?: PossibleMatch[];
};
