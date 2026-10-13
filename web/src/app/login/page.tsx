"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, useSyncExternalStore, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "@/components/auth-context";
import { DisplayMenu } from "@/components/display-menu";
import { usePreferences } from "@/components/preferences-context";
import { SkipLink } from "@/components/skip-link";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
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

  return (
    <>
      <SkipLink />
      <header className="border-b border-border bg-card">
        <div className="flex flex-wrap items-center gap-3 px-4 py-3">
          <p className="text-lg font-semibold">{t("app.name")}</p>
          <div className="ms-auto">
            <DisplayMenu />
          </div>
        </div>
      </header>
      <main id="main-content" tabIndex={-1} className="mx-auto w-full max-w-md flex-1 px-4 py-8">
        {!hasToken ? (
          <Card>
            <CardHeader>
              <h1 className="text-2xl font-semibold">{t("app.name")}</h1>
              <p>{t("auth.description")}</p>
            </CardHeader>
            <form className="flex flex-col gap-4 px-4 pb-4" onSubmit={onSubmit}>
              <div className="flex flex-col gap-2">
                <Label htmlFor="email">{t("auth.email")}</Label>
                <Input
                  id="email"
                  name="email"
                  type="email"
                  autoComplete="username"
                  required
                  className="h-11"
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
                  className="h-11"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                />
              </div>
              {error ? (
                <p role="alert" className="text-base">
                  {error}
                </p>
              ) : null}
              <Button type="submit" className="min-h-11" disabled={submitting}>
                {t("auth.submit")}
              </Button>
            </form>
          </Card>
        ) : (
          <p className="sr-only">{t("common.loading")}</p>
        )}
      </main>
    </>
  );
}
