"use client";

import { useEffect } from "react";
import { I18nextProvider, useTranslation } from "react-i18next";

import i18n from "@/i18n/i18n";

export function I18nProvider({ children }: { children: React.ReactNode }) {
  return (
    <I18nextProvider i18n={i18n}>
      <DocumentTitle />
      {children}
    </I18nextProvider>
  );
}

function DocumentTitle() {
  const { t, i18n: instance } = useTranslation();
  useEffect(() => {
    document.title = t("app.name");
  }, [t, instance.language]);
  return null;
}
