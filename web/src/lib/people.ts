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
  age?: number | null;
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
