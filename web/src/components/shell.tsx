"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "@/components/auth-context";
import { PreferenceControls } from "@/components/preference-controls";
import { usePreferences } from "@/components/preferences-context";
import { SkipLink } from "@/components/skip-link";
import { Button } from "@/components/ui/button";
import { ApiError, currentUser, updatePreferences } from "@/lib/api";
import { clearToken, readToken } from "@/lib/auth-storage";
import { preferencesFromUser, type User } from "@/lib/types";

const links = [
  { href: "/", key: "nav.dashboard" },
  { href: "/cases", key: "nav.cases" },
  { href: "/upload", key: "nav.upload" },
  { href: "/people", key: "nav.people" },
  { href: "/graph", key: "nav.graph" },
  { href: "/settings", key: "nav.settings" },
] as const;

export function Shell({ children }: { children: React.ReactNode }) {
  const { t, i18n } = useTranslation();
  const pathname = usePathname();
  const router = useRouter();
  const { user, setUser, logout } = useAuth();
  const { setPreferences } = usePreferences();

  useEffect(() => {
    const token = readToken();
    if (!token) {
      router.replace("/login");
      return;
    }
    let cancelled = false;
    currentUser(token)
      .then((nextUser) => {
        if (cancelled) {
          return;
        }
        setPreferences(preferencesFromUser(nextUser));
        setUser(nextUser);
      })
      .catch(() => {
        if (cancelled) {
          return;
        }
        clearToken();
        router.replace("/login");
      });
    return () => {
      cancelled = true;
    };
  }, [router, setPreferences, setUser]);

  return (
    <>
      <SkipLink />
      <header className="border-b border-border bg-card">
        <div className="flex flex-wrap items-center gap-3 px-4 py-3">
          <p className="text-lg font-semibold">{t("app.name")}</p>
          <div className="ms-auto flex flex-wrap items-center gap-3">
            <PreferenceControls
              onPersist={user ? (next) => persistPreferences(next, setUser) : undefined}
            />
            {user ? (
              <>
                <p>
                  {t("common.role")}: {t(`roles.${user.role}`)}
                </p>
                <p>
                  {t("common.district")}: {districtLabel(user, i18n.language, t("district.all"))}
                </p>
                <Button
                  type="button"
                  variant="outline"
                  className="min-h-11 px-3"
                  onClick={() => {
                    logout();
                    router.replace("/login");
                  }}
                >
                  {t("common.logout")}
                </Button>
              </>
            ) : (
              <p className="sr-only">{t("common.loading")}</p>
            )}
          </div>
        </div>
        <nav aria-label={t("nav.primary")}>
          <ul className="flex list-none flex-wrap gap-1 px-2 pb-2">
            {links.map((link) => {
              const current = link.href === "/" ? pathname === "/" : pathname.startsWith(link.href);
              return (
                <li key={link.href}>
                  <Link href={link.href} aria-current={current ? "page" : undefined}>
                    {t(link.key)}
                  </Link>
                </li>
              );
            })}
            {user?.role === "admin" ? (
              <li>
                <Link
                  href="/statutes"
                  aria-current={pathname.startsWith("/statutes") ? "page" : undefined}
                >
                  {t("nav.statutes")}
                </Link>
              </li>
            ) : null}
          </ul>
        </nav>
      </header>
      <main id="main-content" tabIndex={-1} className="mx-auto w-full max-w-5xl flex-1 px-4 py-6">
        {children}
      </main>
    </>
  );
}

async function persistPreferences(
  next: Parameters<typeof updatePreferences>[1],
  setUser: (user: User) => void,
) {
  const token = readToken();
  if (!token) {
    throw new ApiError("unauthorized", 401);
  }
  const user = await updatePreferences(token, next);
  setUser(user);
}

function districtLabel(user: User, language: string, allDistricts: string): string {
  const name = (district: { name_en: string; name_te: string }) =>
    language.startsWith("te") ? district.name_te : district.name_en;
  if (user.role === "admin") {
    return allDistricts;
  }
  if (user.role === "officer" && user.district) {
    return name(user.district);
  }
  return user.districts.map(name).join(", ");
}
