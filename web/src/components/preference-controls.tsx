"use client";

import { useState } from "react";
import { useTranslation } from "react-i18next";

import i18n from "@/i18n/i18n";

import { Button } from "@/components/ui/button";
import { usePreferences } from "@/components/preferences-context";
import type { AppLocale, FontScale, Preferences } from "@/lib/preferences";

const controlClass = "min-h-11 min-w-11 px-3";

type PreferenceControlsProps = {
  onPersist?: (next: Preferences) => Promise<void>;
};

export function PreferenceControls({ onPersist }: PreferenceControlsProps) {
  const { t } = useTranslation();
  const { preferences, setPreferences } = usePreferences();
  const [status, setStatus] = useState("");

  async function update(next: Preferences) {
    const previous = preferences;
    setPreferences(next);
    await i18n.changeLanguage(next.locale);
    if (!onPersist) {
      setStatus("");
      return;
    }
    try {
      await onPersist(next);
      setStatus(i18n.t("preferences.saved"));
    } catch {
      setPreferences(previous);
      await i18n.changeLanguage(previous.locale);
      setStatus(i18n.t("preferences.saveFailed"));
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <div role="group" aria-label={t("a11y.fontSize")} className="flex flex-wrap gap-1">
        <FontButton
          scale="sm"
          label={t("a11y.fontSmall")}
          name={t("a11y.fontDecrease")}
          pressed={preferences.fontScale === "sm"}
          onSelect={(fontScale) => update({ ...preferences, fontScale })}
        />
        <FontButton
          scale="md"
          label={t("a11y.fontMedium")}
          name={t("a11y.fontReset")}
          pressed={preferences.fontScale === "md"}
          onSelect={(fontScale) => update({ ...preferences, fontScale })}
        />
        <FontButton
          scale="lg"
          label={t("a11y.fontLarge")}
          name={t("a11y.fontIncrease")}
          pressed={preferences.fontScale === "lg"}
          onSelect={(fontScale) => update({ ...preferences, fontScale })}
        />
      </div>
      <Button
        type="button"
        variant={preferences.contrast === "high" ? "default" : "outline"}
        className={controlClass}
        aria-pressed={preferences.contrast === "high"}
        onClick={() =>
          update({
            ...preferences,
            contrast: preferences.contrast === "high" ? "default" : "high",
          })
        }
      >
        {t("a11y.highContrast")}
      </Button>
      <div role="group" aria-label={t("a11y.language")} className="flex flex-wrap gap-1">
        <LanguageButton
          locale="en"
          label={t("a11y.english")}
          pressed={preferences.locale === "en"}
          onSelect={(locale) => update({ ...preferences, locale })}
        />
        <LanguageButton
          locale="te"
          label={t("a11y.telugu")}
          pressed={preferences.locale === "te"}
          onSelect={(locale) => update({ ...preferences, locale })}
        />
      </div>
      <p role="status" className="sr-only">
        {status}
      </p>
    </div>
  );
}

function FontButton({
  scale,
  label,
  name,
  pressed,
  onSelect,
}: {
  scale: FontScale;
  label: string;
  name: string;
  pressed: boolean;
  onSelect: (scale: FontScale) => void;
}) {
  return (
    <Button
      type="button"
      variant={pressed ? "default" : "outline"}
      className={controlClass}
      aria-label={name}
      aria-pressed={pressed}
      onClick={() => onSelect(scale)}
    >
      {label}
    </Button>
  );
}

function LanguageButton({
  locale,
  label,
  pressed,
  onSelect,
}: {
  locale: AppLocale;
  label: string;
  pressed: boolean;
  onSelect: (locale: AppLocale) => void;
}) {
  return (
    <Button
      type="button"
      variant={pressed ? "default" : "outline"}
      className={controlClass}
      aria-pressed={pressed}
      lang={locale}
      onClick={() => onSelect(locale)}
    >
      {label}
    </Button>
  );
}
