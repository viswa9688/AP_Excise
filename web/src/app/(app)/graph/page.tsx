"use client";

import Link from "next/link";
import { useTranslation } from "react-i18next";

export default function GraphPage() {
  const { t } = useTranslation();
  return (
    <section className="flex flex-col gap-4">
      <h1 className="text-2xl font-semibold">{t("pages.graph.title")}</h1>
      <p>{t("pages.graph.body")}</p>
      <p>
        <Link href="/people" className="underline">
          {t("nav.people")}
        </Link>
      </p>
    </section>
  );
}
