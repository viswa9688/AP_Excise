"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, useSyncExternalStore, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "@/components/auth-context";
import { LandingPage } from "@/components/landing-page";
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

  const signIn = hasToken ? (
    <p className="sr-only">{t("common.loading")}</p>
  ) : (
    <form className="surface flex flex-col gap-5 p-6 shadow-lg" onSubmit={onSubmit}>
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
  );

  return (
    <>
      <SkipLink />
      <LandingPage signIn={signIn} />
    </>
  );
}
