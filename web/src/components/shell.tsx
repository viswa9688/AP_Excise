"use client";

import {
  Briefcase,
  LayoutDashboard,
  Scale,
  Settings,
  Share2,
  Upload,
  Users,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "@/components/auth-context";
import { DisplayMenu } from "@/components/display-menu";
import { usePreferences } from "@/components/preferences-context";
import { SkipLink } from "@/components/skip-link";
import { Button } from "@/components/ui/button";
import { ApiError, currentUser, updatePreferences } from "@/lib/api";
import { clearToken, readToken } from "@/lib/auth-storage";
import { preferencesFromUser, type User } from "@/lib/types";

const links: Array<{ href: string; key: string; icon: LucideIcon }> = [
  { href: "/", key: "nav.dashboard", icon: LayoutDashboard },
  { href: "/cases", key: "nav.cases", icon: Briefcase },
  { href: "/upload", key: "nav.upload", icon: Upload },
  { href: "/people", key: "nav.people", icon: Users },
  { href: "/graph", key: "nav.graph", icon: Share2 },
  { href: "/settings", key: "nav.settings", icon: Settings },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const { t, i18n } = useTranslation();
  const pathname = usePathname();
  const router = useRouter();
  const { user, setUser, logout } = useAuth();
  const { setPreferences } = usePreferences();
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButtonRef = useRef<HTMLButtonElement>(null);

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

  useEffect(() => {
    if (!menuOpen) {
      return;
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setMenuOpen(false);
        menuButtonRef.current?.focus();
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [menuOpen]);

  const items = [
    ...links,
    ...(user?.role === "admin" ? [{ href: "/statutes", key: "nav.statutes", icon: Scale }] : []),
  ];

  return (
    <>
      <SkipLink />
      <div className="flex min-h-full flex-1">
        <aside className="hidden w-64 shrink-0 border-e border-sidebar-border bg-sidebar min-[64rem]:block">
          <p className="px-4 py-4 text-lg font-semibold">{t("app.name")}</p>
          <PrimaryNav label={t("nav.primary")} pathname={pathname} items={items} t={t} />
        </aside>
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex flex-wrap items-center gap-3 border-b border-border bg-card px-4 py-3">
            <Button
              ref={menuButtonRef}
              type="button"
              variant="outline"
              className="min-h-11 min-[64rem]:hidden"
              aria-expanded={menuOpen}
              aria-controls="app-menu"
              onClick={() => setMenuOpen((current) => !current)}
            >
              {menuOpen ? t("nav.closeMenu") : t("nav.openMenu")}
            </Button>
            <p className="font-semibold min-[64rem]:sr-only">{t("app.name")}</p>
            <div className="ms-auto flex flex-wrap items-center gap-3">
              {user ? (
                <p className="min-w-0">
                  {user.full_name}. {t(`roles.${user.role}`)}.{" "}
                  {districtLabel(user, i18n.language, t("district.all"))}
                </p>
              ) : (
                <p className="sr-only">{t("common.loading")}</p>
              )}
              <DisplayMenu onPersist={user ? (next) => persistPreferences(next, setUser) : undefined} />
              {user ? (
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
              ) : null}
            </div>
          </header>
          {menuOpen ? (
            <div id="app-menu" className="border-b border-border bg-card px-2 py-2 min-[64rem]:hidden">
              <PrimaryNav label={t("nav.primary")} pathname={pathname} items={items} t={t} />
            </div>
          ) : null}
          <main id="main-content" tabIndex={-1} className="mx-auto w-full max-w-5xl flex-1 px-4 py-6">
            {children}
          </main>
        </div>
      </div>
    </>
  );
}

function PrimaryNav({
  label,
  pathname,
  items,
  t,
}: {
  label: string;
  pathname: string;
  items: Array<{ href: string; key: string; icon: LucideIcon }>;
  t: (key: string) => string;
}) {
  return (
    <nav aria-label={label}>
      <ul className="flex list-none flex-col gap-1 p-2">
        {items.map((link) => {
          const current = link.href === "/" ? pathname === "/" : pathname.startsWith(link.href);
          const Icon = link.icon;
          return (
            <li key={link.href}>
              <Link
                href={link.href}
                aria-current={current ? "page" : undefined}
                className={`flex min-h-11 min-w-0 items-center gap-2 rounded-md px-3 py-2 ${
                  current ? "bg-sidebar-accent font-semibold text-sidebar-accent-foreground" : ""
                }`}
              >
                <Icon aria-hidden="true" className="size-4 shrink-0" />
                <span className="min-w-0">{t(link.key)}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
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
