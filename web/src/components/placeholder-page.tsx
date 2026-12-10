"use client";

import { Construction } from "lucide-react";
import { useTranslation } from "react-i18next";

import { PageHeader } from "@/components/ui/page-header";

export function PlaceholderPage({ titleKey, bodyKey }: { titleKey: string; bodyKey: string }) {
  const { t } = useTranslation();
  return (
    <section className="flex flex-col gap-6">
      <PageHeader title={t(titleKey)} />
      <div className="surface flex flex-col items-center gap-4 px-6 py-14 text-center">
        <span className="icon-tile size-14 rounded-2xl bg-warning text-warning-border">
          <Construction aria-hidden="true" className="size-7" />
        </span>
        <p className="max-w-prose text-muted-foreground">{t(bodyKey)}</p>
      </div>
    </section>
  );
}
