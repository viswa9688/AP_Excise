"use client";

import { ArrowRight, Share2, Users } from "lucide-react";
import Link from "next/link";
import { useTranslation } from "react-i18next";

import { PageHeader } from "@/components/ui/page-header";

export default function GraphPage() {
  const { t } = useTranslation();
  return (
    <section className="flex flex-col gap-6">
      <PageHeader title={t("pages.graph.title")} icon={Share2} />
      <div className="surface relative flex flex-col items-center gap-5 overflow-hidden px-6 py-14 text-center">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(var(--border)_1px,transparent_1px)] bg-[size:1.25rem_1.25rem] in-data-[contrast=high]:hidden"
        />
        <span className="icon-tile relative size-14 rounded-2xl bg-secondary text-secondary-foreground">
          <Share2 aria-hidden="true" className="size-7" />
        </span>
        <p className="relative max-w-prose text-muted-foreground">{t("pages.graph.body")}</p>
        <Link
          href="/people"
          className="relative inline-flex min-h-11 items-center gap-2 rounded-lg bg-primary px-5 text-sm font-semibold text-primary-foreground shadow-[0_1px_2px_rgb(15_23_42/0.12)] transition-colors hover:bg-[color-mix(in_srgb,var(--primary),black_14%)]"
        >
          <Users aria-hidden="true" className="size-4" />
          {t("nav.people")}
          <ArrowRight aria-hidden="true" className="size-4" />
        </Link>
      </div>
    </section>
  );
}
