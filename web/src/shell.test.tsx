import { render, screen } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { describe, expect, it } from "vitest";

import { PreferenceControls } from "@/components/preference-controls";
import { PreferencesProvider } from "@/components/preferences-context";
import { SkipLink } from "@/components/skip-link";
import i18n from "@/i18n/i18n";
import en from "@/locales/en.json";
import te from "@/locales/te.json";

function keys(value: unknown, prefix = ""): string[] {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    return [prefix];
  }
  return Object.entries(value).flatMap(([key, child]) =>
    keys(child, prefix ? `${prefix}.${key}` : key),
  );
}

describe("shell foundations", () => {
  it("uses the same translation keys in English and Telugu", () => {
    expect(keys(en).sort()).toEqual(keys(te).sort());
  });

  it("exposes a skip link and real text-size buttons", () => {
    render(
      <I18nextProvider i18n={i18n}>
        <PreferencesProvider>
          <SkipLink />
          <PreferenceControls />
        </PreferencesProvider>
      </I18nextProvider>,
    );

    expect(screen.getByRole("link", { name: "Skip to main content" }).tagName).toBe("A");
    expect(screen.getByRole("button", { name: "Decrease text size" }).tagName).toBe("BUTTON");
    expect(screen.getByRole("button", { name: "Default text size" }).tagName).toBe("BUTTON");
    expect(screen.getByRole("button", { name: "Increase text size" }).tagName).toBe("BUTTON");
  });
});
