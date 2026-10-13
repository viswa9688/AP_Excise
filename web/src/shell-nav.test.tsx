import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { I18nextProvider } from "react-i18next";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/components/auth-context";
import { PreferencesProvider } from "@/components/preferences-context";
import { Badge } from "@/components/ui/badge";
import { TabList, TabPanel } from "@/components/ui/tabs";
import i18n from "@/i18n/i18n";
import type { User } from "@/lib/types";

vi.mock("next/link", () => ({
  default: ({
    children,
    href,
    ...props
  }: {
    children: React.ReactNode;
    href: string;
  } & React.AnchorHTMLAttributes<HTMLAnchorElement>) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

vi.mock("next/navigation", () => {
  const router = { replace: vi.fn() };
  return {
    usePathname: () => "/cases",
    useRouter: () => router,
  };
});

vi.mock("@/lib/auth-storage", () => ({
  readToken: () => "token",
  clearToken: vi.fn(),
}));

const officer: User = {
  id: "user-1",
  email: "officer@example.com",
  full_name: "Rama Rao",
  role: "officer",
  is_active: true,
  district: { id: "district-1", code: "VSP", name_en: "Visakhapatnam", name_te: "విశాఖపట్నం" },
  districts: [],
  locale: "en",
  font_scale: "md",
  high_contrast: false,
};

vi.mock("@/lib/api", () => ({
  ApiError: class ApiError extends Error {},
  currentUser: vi.fn(async () => officer),
  updatePreferences: vi.fn(async () => officer),
}));

function wrap(node: React.ReactNode) {
  return (
    <I18nextProvider i18n={i18n}>
      <PreferencesProvider>
        <AuthProvider>{node}</AuthProvider>
      </PreferencesProvider>
    </I18nextProvider>
  );
}

afterEach(() => {
  cleanup();
});

describe("app shell", () => {
  it("marks the current page and exposes landmarks", async () => {
    const { Shell } = await import("@/components/shell");
    render(wrap(<Shell>Case list</Shell>));
    expect(await screen.findByText(/Rama Rao/)).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Primary" })).toBeInTheDocument();
    expect(screen.getByRole("main")).toHaveAttribute("id", "main-content");
    expect(screen.getByRole("link", { name: "Skip to main content" })).toHaveAttribute(
      "href",
      "#main-content",
    );
    expect(screen.getByRole("link", { name: "Cases" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Dashboard" })).not.toHaveAttribute("aria-current");
    expect(screen.queryByRole("link", { name: "Statute texts" })).toBeNull();
  });

  it("keeps the display controls inside a menu", async () => {
    const { DisplayMenu } = await import("@/components/display-menu");
    render(wrap(<DisplayMenu />));
    const opener = screen.getByRole("button", { name: "Display and language" });
    expect(screen.queryByRole("button", { name: "Decrease text size" })).toBeNull();
    fireEvent.click(opener);
    expect(screen.getByText("Text size: A")).toBeInTheDocument();
    expect(screen.getByText("Contrast: Standard")).toBeInTheDocument();
    expect(screen.getByText("Language: English")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Decrease text size" })).toBeInTheDocument();
    fireEvent.keyDown(screen.getByRole("button", { name: "Decrease text size" }), { key: "Escape" });
    expect(screen.queryByRole("button", { name: "Decrease text size" })).toBeNull();
    expect(opener).toHaveFocus();
  });
});

describe("status badge", () => {
  it("shows words and a hidden icon", () => {
    const { container } = render(<Badge tone="warning">Needs attention</Badge>);
    expect(screen.getByText("Needs attention")).toBeInTheDocument();
    expect(container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
  });
});

function DraftTabs() {
  const [tab, setTab] = useState("drafts");
  const tabs = [
    { id: "drafts", label: "Drafts" },
    { id: "overview", label: "Overview" },
  ];
  return (
    <>
      <TabList label="Case sections" tabs={tabs} value={tab} onChange={setTab} />
      <TabPanel id="drafts" selected={tab}>
        <textarea aria-label="Draft text" defaultValue="" />
      </TabPanel>
      <TabPanel id="overview" selected={tab}>
        <p>Overview facts</p>
      </TabPanel>
    </>
  );
}

describe("case tabs", () => {
  it("moves with the arrow keys and keeps a hidden draft", () => {
    render(<DraftTabs />);
    const box = screen.getByRole("textbox", { name: "Draft text" });
    fireEvent.change(box, { target: { value: "unsaved line" } });
    fireEvent.keyDown(screen.getByRole("tablist"), { key: "ArrowRight" });
    expect(screen.getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true");
    expect(document.getElementById("panel-drafts")).toHaveAttribute("hidden");
    expect(screen.getByRole("textbox", { name: "Draft text", hidden: true })).toHaveValue(
      "unsaved line",
    );
    fireEvent.keyDown(screen.getByRole("tablist"), { key: "ArrowLeft" });
    expect(screen.getByRole("textbox", { name: "Draft text" })).toHaveValue("unsaved line");
  });
});
