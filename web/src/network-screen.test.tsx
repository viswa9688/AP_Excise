import { fireEvent, render, screen } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { NetworkScreen } from "@/components/network-screen";
import i18n from "@/i18n/i18n";

vi.mock("next/dynamic", () => ({
  default: () => () => null,
}));

vi.mock("@/lib/auth-storage", () => ({
  readToken: () => "token",
}));

const network = {
  focus_id: "person:a",
  depth: 2,
  omitted: 3,
  nodes: [
    {
      id: "person:a",
      kind: "person",
      label: "K. Naidu",
      distance: 0,
      connections: 1,
      most_connected: true,
      widely_shared: false,
      collapsed: false,
      reason: "person",
      hidden: { count: 1, districts: [{ name_en: "Guntur", name_te: "గుంటూరు" }] },
    },
    {
      id: "phone:9876543210",
      kind: "phone",
      label: "9876543210",
      distance: 1,
      connections: 0,
      most_connected: false,
      widely_shared: true,
      collapsed: true,
      reason: "same_phone",
      hidden: { count: 0, districts: [] },
    },
  ],
  edges: [
    {
      id: "edge-phone",
      source: "person:a",
      target: "phone:9876543210",
      kind: "uses_phone",
      possible: false,
      reason: "uses_phone",
      sources: [{ document_id: "d1", filename: "network-n-naidu.pdf" }],
    },
  ],
  history: {
    cases: [
      {
        id: "c1",
        fir_number: "NET-01",
        status: "open",
        offence_on: "2019-03-12",
        district_name_en: "Visakhapatnam",
        district_name_te: "విశాఖపట్నం",
      },
    ],
    hidden: { count: 0, districts: [] },
  },
};

vi.mock("@/lib/api", () => ({
  ApiError: class ApiError extends Error {},
  getPersonNetwork: vi.fn(async () => network),
}));

describe("network screen", () => {
  beforeEach(async () => {
    await i18n.changeLanguage("en");
  });

  it("lists the same connection as text and keeps the notice neutral", async () => {
    render(
      <I18nextProvider i18n={i18n}>
        <NetworkScreen id="person-a" />
      </I18nextProvider>,
    );

    expect(
      await screen.findByText(/not proof of a relationship or of wrongdoing/i),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "NET-01" })).toHaveAttribute("href", "/cases/c1");
    expect(screen.getByText("3 more connections not shown")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /K\. Naidu/ }));

    expect(screen.getAllByText("This phone number is recorded for this person.").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "network-n-naidu.pdf" })).toHaveAttribute(
      "href",
      "/upload/d1",
    );
  });
});
