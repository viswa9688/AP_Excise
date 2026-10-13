"use client";

import { useEffect, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { PreferenceControls } from "@/components/preference-controls";
import { usePreferences } from "@/components/preferences-context";
import { Button } from "@/components/ui/button";
import type { Preferences } from "@/lib/preferences";

export function DisplayMenu({ onPersist }: { onPersist?: (next: Preferences) => Promise<void> }) {
  const { t } = useTranslation();
  const { preferences } = usePreferences();
  const [open, setOpen] = useState(false);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const panelId = useId();
  const size =
    preferences.fontScale === "sm"
      ? t("a11y.fontSmall")
      : preferences.fontScale === "lg"
        ? t("a11y.fontLarge")
        : t("a11y.fontMedium");
  const contrast = preferences.contrast === "high" ? t("a11y.contrastHigh") : t("a11y.contrastStandard");
  const language = preferences.locale === "te" ? t("a11y.telugu") : t("a11y.english");

  useEffect(() => {
    if (!open) {
      return;
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpen(false);
        buttonRef.current?.focus();
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <div className="relative">
      <Button
        ref={buttonRef}
        type="button"
        variant="outline"
        className="min-h-11 whitespace-normal px-3"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((current) => !current)}
      >
        {t("a11y.displayMenu")}
      </Button>
      {open ? (
        <div
          ref={panelRef}
          id={panelId}
          className="absolute end-0 z-20 mt-2 flex w-[min(22rem,calc(100vw-2rem))] flex-col gap-3 rounded-md border border-border bg-card p-3 text-card-foreground shadow-[var(--shadow)]"
        >
          <p>{t("a11y.currentSize", { size })}</p>
          <p>{t("a11y.currentContrast", { contrast })}</p>
          <p>{t("a11y.currentLanguage", { language })}</p>
          <PreferenceControls onPersist={onPersist} />
        </div>
      ) : null}
    </div>
  );
}
