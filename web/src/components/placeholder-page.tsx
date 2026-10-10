"use client";

import { useTranslation } from "react-i18next";

export function PlaceholderPage({ titleKey, bodyKey }: { titleKey: string; bodyKey: string }) {
  const { t } = useTranslation();
  return (
    <>
      <h1 className="text-2xl font-semibold">{t(titleKey)}</h1>
      <p className="mt-3 max-w-prose">{t(bodyKey)}</p>
    </>
  );
}
