"use client";

import {
  BookOpenText,
  Briefcase,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  ShieldCheck,
  X,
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
  { href: "/map", key: "nav.map", icon: MapPin },
  { href: "/graph", key: "nav.graph", icon: Share2 },
  { href: "/assistant", key: "nav.assistant", icon: BookOpenText },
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

  const district = user ? districtLabel(user, i18n.language, t("district.all")) : "";

  return (
    <>
      <SkipLink />
      <div className="flex min-h-full flex-1">
        <aside className="sticky top-0 hidden h-dvh w-68 shrink-0 flex-col border-e border-sidebar-border bg-sidebar text-sidebar-foreground min-[64rem]:flex">
          <Brand name={t("app.short")} department={t("app.department")} />
          <div className="flex-1 overflow-y-auto">
            <PrimaryNav label={t("nav.primary")} pathname={pathname} items={items} t={t} />
          </div>
          {user ? (
            <div className="m-3 flex items-center gap-3 rounded-xl border border-sidebar-border bg-sidebar-accent p-3 text-sm">
              <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-sidebar text-sidebar-primary">
                <MapPin aria-hidden="true" className="size-4" />
              </span>
              <div className="min-w-0">
                <p className="truncate font-semibold text-sidebar-accent-foreground">{district}</p>
                <p className="truncate text-sidebar-muted">{t(`roles.${user.role}`)}</p>
              </div>
            </div>
          ) : null}
        </aside>
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-30 flex flex-wrap items-center gap-3 border-b border-border bg-card/85 px-4 py-2.5 backdrop-blur-md md:px-8">
            <Button
              ref={menuButtonRef}
              type="button"
              variant="outline"
              className="min-h-11 gap-2 px-3 min-[64rem]:hidden"
              aria-expanded={menuOpen}
              aria-controls="app-menu"
              onClick={() => setMenuOpen((current) => !current)}
            >
              {menuOpen ? <X aria-hidden="true" /> : <Menu aria-hidden="true" />}
              {menuOpen ? t("nav.closeMenu") : t("nav.openMenu")}
            </Button>
            <p className="font-bold tracking-tight min-[64rem]:sr-only">{t("app.name")}</p>
            <div className="ms-auto flex flex-wrap items-center gap-2">
              {user ? (
                <div className="me-1 flex min-w-0 items-center gap-2.5">
                  <Avatar name={user.full_name} />
                  <p className="sr-only min-w-0 text-sm leading-tight sm:not-sr-only">
                    <span className="block font-semibold">{user.full_name}</span>
                    <span className="block text-muted-foreground">
                      <span className="sr-only">. </span>
                      {t(`roles.${user.role}`)} · {district}
                    </span>
                  </p>
                </div>
              ) : (
                <p className="sr-only">{t("common.loading")}</p>
              )}
              <DisplayMenu
                onPersist={user ? (next) => persistPreferences(next, setUser) : undefined}
              />
              {user ? (
                <Button
                  type="button"
                  variant="outline"
                  className="min-h-11 gap-2 px-3"
                  onClick={() => {
                    logout();
                    router.replace("/login");
                  }}
                >
                  <LogOut aria-hidden="true" />
                  {t("common.logout")}
                </Button>
              ) : null}
            </div>
          </header>
          {menuOpen ? (
            <div
              id="app-menu"
              className="border-b border-sidebar-border bg-sidebar px-2 py-2 text-sidebar-foreground min-[64rem]:hidden"
            >
              <PrimaryNav label={t("nav.primary")} pathname={pathname} items={items} t={t} />
            </div>
          ) : null}
          <main
            id="main-content"
            tabIndex={-1}
            className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 focus:outline-none md:px-8"
          >
            {children}
          </main>
        </div>
      </div>
    </>
  );
}

function Brand({ name, department }: { name: string; department: string }) {
  return (
    <div className="flex items-center gap-3 px-5 pt-6 pb-5">
      <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-sidebar-primary text-sidebar-primary-foreground shadow-[0_4px_14px_rgb(245_158_11/0.35)]">
        <ShieldCheck aria-hidden="true" className="size-5" />
      </span>
      <div className="min-w-0 leading-tight">
        <p className="text-lg font-bold tracking-tight text-sidebar-accent-foreground">{name}</p>
        <p className="truncate text-xs text-sidebar-muted">{department}</p>
      </div>
    </div>
  );
}

function Avatar({ name }: { name: string }) {
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
  return (
    <span
      aria-hidden="true"
      className="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary text-sm font-bold text-primary-foreground"
    >
      {initials}
    </span>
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
      <ul className="flex list-none flex-col gap-0.5 px-3 py-2">
        {items.map((link) => {
          const current = link.href === "/" ? pathname === "/" : pathname.startsWith(link.href);
          const Icon = link.icon;
          return (
            <li key={link.href}>
              <Link
                href={link.href}
                aria-current={current ? "page" : undefined}
                className={`group relative flex min-h-11 min-w-0 items-center gap-3 rounded-lg px-3 py-2 text-[0.9375rem] transition-colors duration-150 ${
                  current
                    ? "bg-sidebar-accent font-semibold text-sidebar-accent-foreground"
                    : "text-sidebar-muted hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
                }`}
              >
                {current ? (
                  <span
                    aria-hidden="true"
                    className="absolute inset-y-2 start-0 w-1 rounded-full bg-sidebar-primary"
                  />
                ) : null}
                <Icon
                  aria-hidden="true"
                  className={`size-[1.125rem] shrink-0 ${current ? "text-sidebar-primary" : ""}`}
                />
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
