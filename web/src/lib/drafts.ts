export type DraftValue = {
  fact_id: string;
  label: string;
  value: string;
};

export type DraftBlock = {
  id: string;
  origin: "template" | "model" | "officer" | "officer-edited";
  blank: boolean;
  unresolved: boolean;
  text: string;
  generated_text?: string;
  fresh_text?: string | null;
  values: DraftValue[];
  fact_ids: string[];
  recheck: boolean;
  instruction: string | null;
  edited_by?: string | null;
  edited_at?: string | null;
  previous_values?: DraftValue[];
};

export type DraftCheck = {
  code: string;
  key?: string;
  block_id?: string;
  count?: number;
};

export type DraftVersion = {
  id: string;
  kind: "chargesheet" | "diary";
  version: number;
  template_id: string;
  template_version: string;
  status: "draft" | "approved";
  display_status: "draft" | "approved" | "out_of_date";
  stale: boolean;
  blocks: DraftBlock[];
  checklist: DraftCheck[];
  dropped: Array<{ reason?: string }>;
  created_by: string;
  created_at: string;
  approved_by: string | null;
  approved_at: string | null;
};

export type DraftList = {
  kind: "chargesheet" | "diary";
  current_hash: string;
  can_approve: boolean;
  versions: DraftVersion[];
};
