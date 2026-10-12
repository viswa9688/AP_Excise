import { render, screen } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { describe, expect, it, vi } from "vitest";

import { CaseDrafts } from "@/components/case-drafts";
import i18n from "@/i18n/i18n";

vi.mock("@/lib/auth-storage", () => ({
  readToken: () => "token",
}));

vi.mock("@/lib/api", () => ({
  ApiError: class ApiError extends Error {},
  listDrafts: vi.fn(async () => ({
    kind: "chargesheet",
    current_hash: "abc",
    can_approve: true,
    versions: [
      {
        id: "v1",
        kind: "chargesheet",
        version: 1,
        template_id: "generic",
        template_version: "v1",
        status: "draft",
        display_status: "draft",
        stale: false,
        blocks: [
          {
            id: "facts",
            origin: "officer-edited",
            blank: false,
            unresolved: false,
            text: "The officer rewrote this.",
            generated_text: "The FIR records a date.",
            values: [{ fact_id: "field:offence_at:0", label: "offence date", value: "2024-06-01" }],
            fact_ids: ["field:offence_at:0"],
            recheck: false,
            instruction: null,
          },
        ],
        checklist: [{ code: "no_witnesses" }],
        dropped: [],
        created_by: "Ravi",
        created_at: "2024-06-01T00:00:00Z",
        approved_by: null,
        approved_at: null,
      },
    ],
  })),
  createDraft: vi.fn(),
  editDraftBlock: vi.fn(),
  addDiaryEntry: vi.fn(),
  approveDraft: vi.fn(),
  reopenDraft: vi.fn(),
  exportDraft: vi.fn(),
}));

describe("case drafts", () => {
  it("shows the officer-edit line and the generated text before approve", async () => {
    render(
      <I18nextProvider i18n={i18n}>
        <CaseDrafts caseId="case-1" onShowFact={() => undefined} />
      </I18nextProvider>,
    );
    expect(await screen.findAllByText("edited by the officer, not machine-checked")).toHaveLength(2);
    expect(screen.getByText("The FIR records a date.")).toBeTruthy();
    expect(screen.getByText("No witness information is recorded")).toBeTruthy();
    expect(screen.getByText(/generic template/)).toBeTruthy();
  });
});
