import { render, screen } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { PersonScreen } from "@/components/person-screen";
import { getPerson } from "@/lib/api";
import i18n from "@/i18n/i18n";
import { formatPhone, formatVehicle } from "@/lib/identifiers";
import type { PersonDetail } from "@/lib/people";

const status = {
  include_unreviewed: false,
  autolink: false,
  transliteration: "offline",
  transliteration_notice: "Sarvam transliteration is not in use.",
};

function person(overrides: Partial<PersonDetail> = {}): PersonDetail {
  return {
    id: "person-a",
    appearances: [
      {
        id: "appearance-1",
        document_id: "doc-1",
        case_id: "case-1",
        fir_number: "NET-01",
        accused_path: "accused.0",
        district: "Visakhapatnam",
        facts: {
          names: ["K. Naidu"],
          phones: ["+91 98765 43210", "07012345678"],
          vehicles: ["AP 31 CD 4401"],
          age: 41,
        },
      },
    ],
    link_reasons: [],
    hidden_case_count: 1,
    hidden_districts: ["Guntur"],
    can_merge: false,
    decisions: [
      {
        id: "decision-1",
        kind: "reject",
        score: null,
        reason_codes: [],
        can_undo: false,
        left: { hidden: false, name: "K. Naidu" },
        right: { hidden: true },
        created_at: "2026-03-12T09:30:00+05:30",
        actor_name: "Demo Admin",
      },
    ],
    status,
    ...overrides,
  };
}

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("@/lib/auth-storage", () => ({
  readToken: () => "token",
}));

vi.mock("@/lib/api", () => ({
  ApiError: class ApiError extends Error {},
  getPerson: vi.fn(async () => person()),
  listPeople: vi.fn(async () => ({ people: [], status })),
  getPersonHistory: vi.fn(async () => ({ cases: [], hidden: { count: 0, districts: [] } })),
  getPersonConnections: vi.fn(async () => ({ cases: {}, connections: [], network_size: 1 })),
  postPeopleAction: vi.fn(),
}));

describe("person screen", () => {
  beforeEach(async () => {
    await i18n.changeLanguage("en");
  });

  it("uses one phone and vehicle format and a readable decision", async () => {
    render(
      <I18nextProvider i18n={i18n}>
        <PersonScreen id="person-a" />
      </I18nextProvider>,
    );

    expect(await screen.findByText("1 case linked to this person")).toBeInTheDocument();
    expect(screen.getByText("98765 43210")).toBeInTheDocument();
    expect(screen.getByText("70123 45678")).toBeInTheDocument();
    expect(screen.getByText("AP31CD4401")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Crime NET-01" })).toHaveAttribute("href", "/cases/case-1");
    expect(screen.queryByRole("heading", { name: "Why these cases are linked" })).not.toBeInTheDocument();
    expect(screen.queryByText(/turned into Latin letters/)).not.toBeInTheDocument();
    expect(screen.getByText("Decision history").tagName).toBe("SUMMARY");
    expect(screen.getByText(/Not the same person between K\. Naidu and a record in another district/)).toBeInTheDocument();
    expect(screen.getByText(/Demo Admin/)).toBeInTheDocument();
    expect(screen.queryByText(/Score/)).not.toBeInTheDocument();
    expect(screen.queryByText("reject")).not.toBeInTheDocument();
  });

  it("shows the transliteration notice when a Telugu name is present", async () => {
    const current = person();
    vi.mocked(getPerson).mockResolvedValueOnce({
      ...current,
      appearances: [
        {
          ...current.appearances[0],
          facts: { names: ["వెంకట రమణ"], phones: [], vehicles: [] },
        },
      ],
      decisions: [],
    });
    render(
      <I18nextProvider i18n={i18n}>
        <PersonScreen id="person-a" />
      </I18nextProvider>,
    );
    expect(await screen.findByText(/turned into Latin letters/)).toBeInTheDocument();
    expect(screen.getByText("Sarvam transliteration is not in use.")).toBeInTheDocument();
  });

  it("pluralises the case count in English and Telugu", async () => {
    expect(i18n.t("people.cases", { count: 1 })).toBe("1 case you can open");
    expect(i18n.t("people.cases", { count: 2 })).toBe("2 cases you can open");
    await i18n.changeLanguage("te");
    expect(i18n.t("people.cases", { count: 1 })).toBe("మీరు తెరవగల 1 కేసు");
    expect(i18n.t("people.cases", { count: 4 })).toBe("మీరు తెరవగల 4 కేసులు");
  });
});

describe("identifier display", () => {
  it("formats the same phone and vehicle whatever spacing was stored", () => {
    expect(formatPhone("+91 98480 12301")).toBe("98480 12301");
    expect(formatPhone("09848012301")).toBe("98480 12301");
    expect(formatPhone("9848012301")).toBe("98480 12301");
    expect(formatVehicle("ap 31 cd 4401")).toBe("AP31CD4401");
    expect(formatVehicle("AP31CD4401")).toBe("AP31CD4401");
  });
});
