"use client";

import { FileSearch, Network, ScrollText, ShieldCheck, type LucideIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState, useSyncExternalStore, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "@/components/auth-context";
import { DisplayMenu } from "@/components/display-menu";
import { usePreferences } from "@/components/preferences-context";
import { SkipLink } from "@/components/skip-link";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, login } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import { preferencesFromUser } from "@/lib/types";

export default function LoginPage() {
  const { t } = useTranslation();
  const router = useRouter();
  const { setSession } = useAuth();
  const { setPreferences } = usePreferences();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const hasToken = useSyncExternalStore(
    () => () => {},
    () => readToken() !== null,
    () => false,
  );

  useEffect(() => {
    if (hasToken) {
      router.replace("/");
    }
  }, [hasToken, router]);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      const result = await login(email, password);
      setSession(result.access_token, result.user);
      setPreferences(preferencesFromUser(result.user));
      router.replace("/");
    } catch (caught) {
      const code = caught instanceof ApiError ? caught.code : "request_failed";
      if (code === "invalid_credentials") {
        setError(t("auth.invalid"));
      } else if (code === "rate_limited") {
        setError(t("auth.rateLimited"));
      } else {
        setError(t("auth.failed"));
      }
      setSubmitting(false);
    }
  }

  const features: Array<{ icon: LucideIcon; text: string }> = [
    { icon: FileSearch, text: t("auth.feature1") },
    { icon: Network, text: t("auth.feature2") },
    { icon: ScrollText, text: t("auth.feature3") },
  ];

  return (
    <>
      <SkipLink />
      <div className="grid min-h-dvh flex-1 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
        <aside className="relative hidden overflow-hidden bg-sidebar text-sidebar-foreground lg:flex lg:flex-col lg:justify-between lg:p-12">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -start-24 -top-24 size-[28rem] rounded-full bg-[radial-gradient(circle,rgb(245_158_11/0.22),transparent_70%)] in-data-[contrast=high]:hidden"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -end-32 -bottom-40 size-[34rem] rounded-full bg-[radial-gradient(circle,rgb(59_130_246/0.25),transparent_70%)] in-data-[contrast=high]:hidden"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 bg-[linear-gradient(rgb(255_255_255/0.035)_1px,transparent_1px),linear-gradient(90deg,rgb(255_255_255/0.035)_1px,transparent_1px)] bg-[size:3rem_3rem] in-data-[contrast=high]:hidden"
          />
          <div className="relative flex items-center gap-3">
            <span className="flex size-11 items-center justify-center rounded-xl bg-sidebar-primary text-sidebar-primary-foreground shadow-[0_4px_14px_rgb(245_158_11/0.35)]">
              <ShieldCheck aria-hidden="true" className="size-6" />
            </span>
            <div className="leading-tight">
              <p className="text-xl font-bold tracking-tight text-sidebar-accent-foreground">
                {t("app.short")}
              </p>
              <p className="text-sm text-sidebar-muted">{t("app.department")}</p>
            </div>
          </div>
          <div className="relative flex max-w-lg flex-col gap-6">
            <p className="text-[2.5rem] leading-[1.1] font-bold tracking-tight text-sidebar-accent-foreground">
              {t("auth.heroTitle")}
            </p>
            <p className="text-lg text-sidebar-muted">{t("auth.heroBody")}</p>
            <ul className="flex list-none flex-col gap-3 p-0">
              {features.map(({ icon: Icon, text }) => (
                <li key={text} className="flex items-center gap-3">
                  <span className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-sidebar-border bg-sidebar-accent text-sidebar-primary">
                    <Icon aria-hidden="true" className="size-4" />
                  </span>
                  <span className="text-sidebar-accent-foreground">{text}</span>
                </li>
              ))}
            </ul>
          </div>
          <p className="relative text-sm text-sidebar-muted">{t("auth.prototype")}</p>
        </aside>
        <div className="flex min-w-0 flex-col">
          <header className="flex flex-wrap items-center gap-3 px-6 py-4">
            <p className="flex items-center gap-2 text-lg font-bold tracking-tight lg:sr-only">
              <span className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
                <ShieldCheck aria-hidden="true" className="size-4" />
              </span>
              {t("app.name")}
            </p>
            <div className="ms-auto">
              <DisplayMenu />
            </div>
          </header>
          <main
            id="main-content"
            tabIndex={-1}
            className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center px-6 pb-16 focus:outline-none"
          >
            {!hasToken ? (
              <div className="flex flex-col gap-8">
                <div className="flex flex-col gap-2">
                  <p className="eyebrow">{t("auth.welcome")}</p>
                  <h1 className="text-[2rem] leading-tight">{t("app.name")}</h1>
                  <p className="text-muted-foreground">{t("auth.description")}</p>
                </div>
                <form className="surface flex flex-col gap-5 p-6" onSubmit={onSubmit}>
                  <div className="flex flex-col gap-2">
                    <Label htmlFor="email">{t("auth.email")}</Label>
                    <Input
                      id="email"
                      name="email"
                      type="email"
                      autoComplete="username"
                      required
                      value={email}
                      onChange={(event) => setEmail(event.target.value)}
                    />
                  </div>
                  <div className="flex flex-col gap-2">
                    <Label htmlFor="password">{t("auth.password")}</Label>
                    <Input
                      id="password"
                      name="password"
                      type="password"
                      autoComplete="current-password"
                      required
                      value={password}
                      onChange={(event) => setPassword(event.target.value)}
                    />
                  </div>
                  {error ? (
                    <p
                      role="alert"
                      className="rounded-lg border border-danger-edge bg-danger px-3 py-2 text-sm font-medium text-danger-foreground"
                    >
                      {error}
                    </p>
                  ) : null}
                  <Button type="submit" className="min-h-11 text-base" disabled={submitting}>
                    {t("auth.submit")}
                  </Button>
                </form>
                <p className="text-center text-sm text-muted-foreground lg:hidden">
                  {t("auth.prototype")}
                </p>
              </div>
            ) : (
              <p className="sr-only">{t("common.loading")}</p>
            )}
          </main>
        </div>
      </div>
    </>
  );
}
