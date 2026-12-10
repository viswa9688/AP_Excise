import { render, screen } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { beforeEach, describe, expect, it } from "vitest";

import { NamesOnRecord } from "@/components/person-dossier";
import i18n from "@/i18n/i18n";
import type { PersonConnections } from "@/lib/people";

const connections: PersonConnections = {
  cases: {},
  connections: [],
  network_size: 1,
  spellings: [
    { name: "Koppisetti Nookaraju", cases: 3, main: true, link: null },
    {
      name: "K. Nookaraju",
      cases: 1,
      main: false,
      link: {
        kind: "confirm",
        actor_name: "Demo Supervisor",
        created_at: "2026-03-12T09:30:00+05:30",
        reasons: ["name_match", "father_match"],
      },
    },
  ],
  possible_matches: [
    {
      decision_id: "d-1",
      person_id: "p-2",
      name: "Nookaraju Koppisetti",
      fir_number: "812/2026",
      case_id: "c-2",
      station: "Jangareddygudem",
      score: 95,
      reasons: ["name_match", "address_overlap"],
      against: ["initial_conflict"],
    },
  ],
};

describe("names on record", () => {
  beforeEach(async () => {
    await i18n.changeLanguage("en");
  });

  it("lists every spelling, who linked it, and matches still waiting", () => {
    render(
      <I18nextProvider i18n={i18n}>
        <NamesOnRecord connections={connections} />
      </I18nextProvider>,
    );
    expect(screen.getByRole("heading", { name: "Names on record" })).toBeInTheDocument();
    expect(screen.getByText("Main spelling")).toBeInTheDocument();
    expect(screen.getByText(/Linked by Demo Supervisor/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Nookaraju Koppisetti" })).toHaveAttribute(
      "href",
      "/people/p-2",
    );
    expect(screen.getByText("Crime 812/2026 · Jangareddygudem")).toBeInTheDocument();
    expect(screen.getByText("An initial does not fit the other name")).toBeInTheDocument();
  });

  it("shows nothing for a person with one spelling and nothing waiting", () => {
    const { container } = render(
      <I18nextProvider i18n={i18n}>
        <NamesOnRecord connections={{ ...connections, spellings: [], possible_matches: [] }} />
      </I18nextProvider>,
    );
    expect(container).toBeEmptyDOMElement();
  });
});
