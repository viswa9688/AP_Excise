"use client";

import {
  ArrowDown,
  ArrowRight,
  BarChart3,
  BookOpenText,
  Check,
  ClipboardCheck,
  ClipboardList,
  Flame,
  FileText,
  FileUp,
  Fingerprint,
  Gauge,
  History,
  Languages,
  LayoutDashboard,
  Link2,
  ListChecks,
  Lock,
  MapPin,
  MessageSquareText,
  Network,
  Phone,
  ScanText,
  Scale,
  ShieldCheck,
  Siren,
  Sparkles,
  Undo2,
  UserCheck,
  UserCog,
  Users,
  type LucideIcon,
} from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { DisplayMenu } from "@/components/display-menu";

const STEPS: Array<{ key: string; icon: LucideIcon }> = [
  { key: "s1", icon: FileUp },
  { key: "s2", icon: ScanText },
  { key: "s3", icon: Fingerprint },
  { key: "s4", icon: Siren },
  { key: "s5", icon: Network },
  { key: "s6", icon: BarChart3 },
  { key: "s7", icon: Scale },
  { key: "s8", icon: ClipboardCheck },
];

const FEATURES: Array<{ key: string; icon: LucideIcon; soon?: boolean }> = [
  { key: "reading", icon: Languages },
  { key: "ufir", icon: FileText },
  { key: "matching", icon: Fingerprint },
  { key: "profiles", icon: UserCheck },
  { key: "network", icon: Network },
  { key: "dashboard", icon: LayoutDashboard },
  { key: "assistant", icon: MessageSquareText },
  { key: "map", icon: MapPin },
];

const ASSISTANT: Array<{ key: string; icon: LucideIcon }> = [
  { key: "brief", icon: ClipboardList },
  { key: "dossier", icon: UserCheck },
  { key: "followup", icon: MessageSquareText },
  { key: "data", icon: Gauge },
  { key: "law", icon: Scale },
  { key: "telugu", icon: Languages },
];

const TRUST: Array<{ key: string; icon: LucideIcon }> = [
  { key: "confirm", icon: UserCheck },
  { key: "district", icon: Lock },
  { key: "undo", icon: Undo2 },
  { key: "privacy", icon: ShieldCheck },
];

const ROLES: Array<{ key: string; icon: LucideIcon }> = [
  { key: "officer", icon: BookOpenText },
  { key: "supervisor", icon: Users },
  { key: "admin", icon: UserCog },
];

// Rounded figures from the demo register, so a reload does not make them wrong.
const NUMBERS: Array<{ key: string; value: string }> = [
  { key: "cases", value: "5,000+" },
  { key: "people", value: "5,000+" },
  { key: "repeat", value: "460+" },
  { key: "networks", value: "150+" },
];

export function LandingPage({ signIn }: { signIn: ReactNode }) {
  const { t } = useTranslation();

  return (
    <div className="flex min-h-dvh flex-col bg-background">
      <header className="sticky top-0 z-30 border-b border-sidebar-border bg-sidebar/95 text-sidebar-foreground backdrop-blur">
        <nav
          aria-label={t("landing.nav.label")}
          className="mx-auto flex w-full max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-6 py-3"
        >
          <a href="#top" className="flex min-h-11 items-center gap-3">
            <span className="flex size-9 items-center justify-center rounded-lg bg-sidebar-primary text-sidebar-primary-foreground">
              <ShieldCheck aria-hidden="true" className="size-5" />
            </span>
            <span className="leading-tight">
              <span className="block font-bold text-sidebar-accent-foreground">
                {t("app.short")}
              </span>
              <span className="block text-xs text-sidebar-muted">{t("app.department")}</span>
            </span>
          </a>
          <ul className="hidden list-none items-center gap-1 p-0 md:flex">
            {(["story", "assistant", "features", "trust"] as const).map((key) => (
              <li key={key}>
                <a
                  href={`#${key}`}
                  className="flex min-h-11 items-center rounded-lg px-3 text-sm font-medium text-sidebar-muted hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
                >
                  {t(`landing.nav.${key}`)}
                </a>
              </li>
            ))}
          </ul>
          <div className="ms-auto flex items-center gap-2">
            <DisplayMenu />
            <a
              href="#sign-in"
              className="flex min-h-11 items-center gap-2 rounded-lg bg-sidebar-primary px-4 text-sm font-semibold text-sidebar-primary-foreground hover:opacity-90"
            >
              {t("landing.nav.signIn")}
            </a>
          </div>
        </nav>
      </header>

      <main id="main-content" tabIndex={-1} className="flex-1 focus:outline-none">
        <Hero />
        <Problem />
        <Story />
        <Assistant />
        <Features />
        <Numbers />
        <Trust />
        <Roles />
        <section
          id="sign-in"
          aria-labelledby="sign-in-title"
          className="scroll-mt-20 border-t border-border bg-muted/40"
        >
          <div className="mx-auto grid w-full max-w-6xl items-center gap-10 px-6 py-20 lg:grid-cols-2">
            <div className="flex flex-col gap-3">
              <p className="eyebrow">{t("auth.welcome")}</p>
              <h2 id="sign-in-title" className="text-3xl leading-tight font-bold tracking-tight">
                {t("landing.signIn.title")}
              </h2>
              <p className="text-lg text-muted-foreground">{t("landing.signIn.body")}</p>
            </div>
            <div className="w-full max-w-md lg:justify-self-end">{signIn}</div>
          </div>
        </section>
      </main>

      <footer className="bg-sidebar text-sidebar-muted">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center gap-3 px-6 py-8 text-sm">
          <ShieldCheck aria-hidden="true" className="size-4 text-sidebar-primary" />
          <p>{t("landing.footer")}</p>
        </div>
      </footer>
    </div>
  );
}

function Hero() {
  const { t } = useTranslation();
  return (
    <section
      id="top"
      aria-labelledby="hero-title"
      className="relative overflow-hidden bg-sidebar text-sidebar-foreground"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -start-32 -top-32 size-[30rem] rounded-full bg-[radial-gradient(circle,rgb(245_158_11/0.2),transparent_70%)] in-data-[contrast=high]:hidden"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -end-40 -bottom-48 size-[38rem] rounded-full bg-[radial-gradient(circle,rgb(59_130_246/0.22),transparent_70%)] in-data-[contrast=high]:hidden"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-[linear-gradient(rgb(255_255_255/0.035)_1px,transparent_1px),linear-gradient(90deg,rgb(255_255_255/0.035)_1px,transparent_1px)] bg-[size:3rem_3rem] in-data-[contrast=high]:hidden"
      />
      <div className="relative mx-auto grid w-full max-w-6xl items-center gap-12 px-6 py-16 lg:grid-cols-[1.05fr_1fr] lg:py-24">
        <div className="flex flex-col gap-6">
          <p className="text-sm font-semibold tracking-wide text-sidebar-primary uppercase">
            {t("landing.hero.eyebrow")}
          </p>
          <h1
            id="hero-title"
            className="text-4xl leading-[1.08] font-bold tracking-tight text-sidebar-accent-foreground sm:text-5xl"
          >
            {t("landing.hero.title")}
          </h1>
          <p className="max-w-xl text-lg leading-relaxed text-sidebar-muted">
            {t("landing.hero.body")}
          </p>
          <div className="flex flex-wrap gap-3">
            <a
              href="#sign-in"
              className="flex min-h-11 items-center gap-2 rounded-lg bg-sidebar-primary px-5 font-semibold text-sidebar-primary-foreground hover:opacity-90"
            >
              {t("landing.hero.primary")}
              <ArrowRight aria-hidden="true" className="size-4 rtl:rotate-180" />
            </a>
            <a
              href="#story"
              className="flex min-h-11 items-center gap-2 rounded-lg border border-sidebar-border px-5 font-semibold text-sidebar-accent-foreground hover:bg-sidebar-accent"
            >
              {t("landing.hero.secondary")}
              <ArrowDown aria-hidden="true" className="size-4" />
            </a>
          </div>
        </div>
        <HeroMock />
      </div>
    </section>
  );
}

/** A picture of the product's answer to one upload. Decorative text, read once by screen readers. */
function HeroMock() {
  const { t } = useTranslation();
  return (
    <div className="relative flex flex-col gap-3">
      <div className="flex items-center gap-3 rounded-xl border border-sidebar-border bg-sidebar-accent/80 p-4">
        <span className="flex size-10 items-center justify-center rounded-lg bg-sidebar-primary/15 text-sidebar-primary">
          <FileUp aria-hidden="true" className="size-5" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-sidebar-accent-foreground">
            {t("landing.hero.mockUpload")}
          </p>
          <p className="truncate text-sm text-sidebar-muted">{t("landing.hero.mockFile")}</p>
        </div>
        <Check aria-hidden="true" className="size-5 text-sidebar-primary" />
      </div>
      <ol className="flex list-none flex-wrap gap-2 p-0 text-xs font-medium text-sidebar-muted">
        <li className="flex items-center gap-1.5 rounded-full border border-sidebar-border px-3 py-1">
          <ScanText aria-hidden="true" className="size-3.5" />
          {t("landing.hero.mockReading")}
        </li>
        <li className="flex items-center gap-1.5 rounded-full border border-sidebar-border px-3 py-1">
          <Fingerprint aria-hidden="true" className="size-3.5" />
          {t("landing.hero.mockFound")}
        </li>
      </ol>
      <div className="overflow-hidden rounded-2xl border border-border bg-card text-card-foreground shadow-2xl">
        <div className="h-1.5 bg-[linear-gradient(90deg,var(--color-warning-edge),var(--color-primary))]" />
        <div className="flex flex-col gap-4 p-5">
          <div className="flex items-start gap-3">
            <span className="flex size-12 shrink-0 items-center justify-center rounded-full bg-secondary text-base font-bold text-secondary-foreground">
              KP
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <p className="text-lg font-bold">{t("landing.hero.mockName")}</p>
                <span className="rounded-full border border-warning-border bg-warning px-2 py-0.5 text-xs font-semibold text-warning-foreground">
                  {t("landing.hero.mockRepeat")}
                </span>
              </div>
              <p className="text-sm text-muted-foreground">{t("landing.hero.mockIdentity")}</p>
            </div>
          </div>
          <ul className="grid list-none gap-2 p-0 text-sm sm:grid-cols-2">
            <MockFact icon={History} text={t("landing.hero.mockCases")} />
            <MockFact icon={Users} text={t("landing.hero.mockLinked")} />
            <MockFact icon={Phone} text={t("landing.hero.mockPhone")} />
            <MockFact icon={BarChart3} text={t("landing.hero.mockPattern")} />
          </ul>
          <p className="flex items-center gap-2 rounded-lg border border-info-border bg-info px-3 py-2 text-sm font-medium text-info-foreground">
            <Scale aria-hidden="true" className="size-4 shrink-0" />
            {t("landing.hero.mockSections")}
          </p>
        </div>
      </div>
    </div>
  );
}

function MockFact({ icon: Icon, text }: { icon: LucideIcon; text: string }) {
  return (
    <li className="flex items-center gap-2 rounded-lg bg-muted px-3 py-2">
      <Icon aria-hidden="true" className="size-4 shrink-0 text-primary" />
      <span>{text}</span>
    </li>
  );
}

function Problem() {
  const { t } = useTranslation();
  const items = ["one", "two", "three"] as const;
  return (
    <section aria-labelledby="problem-title" className="border-b border-border">
      <div className="mx-auto grid w-full max-w-6xl gap-8 px-6 py-14 lg:grid-cols-[1fr_2fr] lg:items-center">
        <h2 id="problem-title" className="text-2xl leading-tight font-bold tracking-tight">
          {t("landing.problem.title")}
        </h2>
        <ol className="grid list-none gap-4 p-0 sm:grid-cols-3">
          {items.map((key, index) => (
            <li key={key} className="flex gap-3">
              <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-danger text-sm font-bold text-danger-foreground">
                {index + 1}
              </span>
              <p className="text-muted-foreground">{t(`landing.problem.${key}`)}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

function SectionHeading({
  id,
  eyebrow,
  title,
  body,
}: {
  id: string;
  eyebrow?: string;
  title: string;
  body?: string;
}) {
  return (
    <div className="flex max-w-2xl flex-col gap-3">
      {eyebrow ? <p className="eyebrow">{eyebrow}</p> : null}
      <h2 id={id} className="text-3xl leading-tight font-bold tracking-tight">
        {title}
      </h2>
      {body ? <p className="text-lg text-muted-foreground">{body}</p> : null}
    </div>
  );
}

function Story() {
  const { t } = useTranslation();
  return (
    <section id="story" aria-labelledby="story-title" className="scroll-mt-20">
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-12 px-6 py-20">
        <SectionHeading
          id="story-title"
          eyebrow={t("landing.story.eyebrow")}
          title={t("landing.story.title")}
          body={t("landing.story.body")}
        />
        <ol className="relative grid list-none gap-5 p-0 md:grid-cols-2">
          {STEPS.map(({ key, icon: Icon }, index) => (
            <li key={key} className="surface flex gap-4 p-5">
              <div className="flex flex-col items-center gap-2">
                <span className="flex size-11 items-center justify-center rounded-xl bg-primary text-primary-foreground">
                  <Icon aria-hidden="true" className="size-5" />
                </span>
                <span className="text-xs font-bold text-muted-foreground">
                  {String(index + 1).padStart(2, "0")}
                </span>
              </div>
              <div className="flex min-w-0 flex-col gap-2">
                <h3 className="text-lg font-bold">{t(`landing.story.${key}.title`)}</h3>
                <p className="text-muted-foreground">{t(`landing.story.${key}.body`)}</p>
                <p className="w-fit rounded-md border border-border bg-muted px-2.5 py-1 font-mono text-xs text-foreground">
                  {t(`landing.story.${key}.example`)}
                </p>
              </div>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

function Assistant() {
  const { t } = useTranslation();
  return (
    <section
      id="assistant"
      aria-labelledby="assistant-title"
      className="relative scroll-mt-20 overflow-hidden bg-sidebar text-sidebar-foreground"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -end-40 -top-40 size-[34rem] rounded-full bg-[radial-gradient(circle,rgb(245_158_11/0.16),transparent_70%)] in-data-[contrast=high]:hidden"
      />
      <div className="relative mx-auto grid w-full max-w-6xl items-start gap-12 px-6 py-20 lg:grid-cols-[1.1fr_1fr]">
        <div className="flex flex-col gap-8">
          <div className="flex max-w-2xl flex-col gap-3">
            <p className="text-sm font-semibold tracking-wide text-sidebar-primary uppercase">
              {t("landing.assistant.eyebrow")}
            </p>
            <h2
              id="assistant-title"
              className="text-3xl leading-tight font-bold tracking-tight text-sidebar-accent-foreground"
            >
              {t("landing.assistant.title")}
            </h2>
            <p className="text-lg text-sidebar-muted">{t("landing.assistant.body")}</p>
          </div>
          <ul className="grid list-none gap-5 p-0 sm:grid-cols-2">
            {ASSISTANT.map(({ key, icon: Icon }) => (
              <li key={key} className="flex gap-3">
                <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-sidebar-primary/15 text-sidebar-primary">
                  <Icon aria-hidden="true" className="size-5" />
                </span>
                <div className="flex flex-col gap-1">
                  <h3 className="font-bold text-sidebar-accent-foreground">
                    {t(`landing.assistant.${key}.title`)}
                  </h3>
                  <p className="text-sm text-sidebar-muted">{t(`landing.assistant.${key}.body`)}</p>
                </div>
              </li>
            ))}
          </ul>
          <p className="flex items-start gap-3 rounded-xl border border-sidebar-border bg-sidebar-accent/60 p-4 text-sm text-sidebar-muted">
            <Lock aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-sidebar-primary" />
            {t("landing.assistant.privacy")}
          </p>
        </div>
        <AssistantMock />
      </div>
    </section>
  );
}

/** A short example conversation. Decorative: the same facts are in the list beside it. */
function AssistantMock() {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col gap-3 rounded-2xl border border-sidebar-border bg-background p-4 text-foreground shadow-2xl sm:p-5">
      <ChatBubble text={t("landing.assistant.mock.q1")} />
      <div className="flex flex-col gap-3 rounded-xl border border-border bg-card p-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <p className="text-xs font-semibold tracking-wide text-primary uppercase">
              {t("landing.assistant.mock.kicker")}
            </p>
            <p className="text-lg font-bold">{t("landing.assistant.mock.case")}</p>
          </div>
          <span className="rounded-full border border-danger-border bg-danger px-2.5 py-0.5 text-xs font-semibold text-danger-foreground">
            {t("landing.assistant.mock.priority")}
          </span>
        </div>
        <ul className="grid list-none gap-2 p-0 text-sm">
          <MockFact icon={History} text={t("landing.assistant.mock.f1")} />
          <MockFact icon={Siren} text={t("landing.assistant.mock.f2")} />
          <MockFact icon={Link2} text={t("landing.assistant.mock.f3")} />
          <MockFact icon={Flame} text={t("landing.assistant.mock.f4")} />
        </ul>
      </div>
      <ChatBubble text={t("landing.assistant.mock.q2")} />
      <div className="flex flex-col gap-2 rounded-xl border border-border bg-card p-4 text-sm">
        <p className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-primary uppercase">
          <ListChecks aria-hidden="true" className="size-3.5" />
          {t("landing.assistant.mock.inquiry")}
        </p>
        <ol className="flex list-decimal flex-col gap-1 ps-5">
          <li>{t("landing.assistant.mock.i1")}</li>
          <li>{t("landing.assistant.mock.i2")}</li>
        </ol>
      </div>
      <ChatBubble text={t("landing.assistant.mock.q3")} />
      <div className="flex flex-col gap-2 rounded-xl border border-border bg-card p-4 text-sm">
        <p className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-primary uppercase">
          <Sparkles aria-hidden="true" className="size-3.5" />
          {t("landing.assistant.mock.analysis")}
        </p>
        <p>{t("landing.assistant.mock.a3")}</p>
      </div>
    </div>
  );
}

function ChatBubble({ text }: { text: string }) {
  return (
    <p className="max-w-[85%] self-end rounded-2xl rounded-br-sm bg-primary px-4 py-2 text-sm font-medium text-primary-foreground">
      {text}
    </p>
  );
}

function Features() {
  const { t } = useTranslation();
  return (
    <section
      id="features"
      aria-labelledby="features-title"
      className="scroll-mt-20 border-y border-border bg-muted/40"
    >
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-12 px-6 py-20">
        <SectionHeading
          id="features-title"
          eyebrow={t("landing.features.eyebrow")}
          title={t("landing.features.title")}
        />
        <ul className="grid list-none gap-4 p-0 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map(({ key, icon: Icon, soon }) => (
            <li key={key} className="surface flex flex-col gap-3 p-5">
              <div className="flex items-center justify-between gap-2">
                <span className="flex size-10 items-center justify-center rounded-lg bg-secondary text-secondary-foreground">
                  <Icon aria-hidden="true" className="size-5" />
                </span>
                {soon ? (
                  <span className="rounded-full border border-border px-2 py-0.5 text-xs font-semibold text-muted-foreground">
                    {t("landing.features.soon")}
                  </span>
                ) : null}
              </div>
              <h3 className="font-bold">{t(`landing.features.${key}.title`)}</h3>
              <p className="text-sm text-muted-foreground">{t(`landing.features.${key}.body`)}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function Numbers() {
  const { t } = useTranslation();
  return (
    <section aria-labelledby="numbers-title" className="bg-sidebar text-sidebar-foreground">
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-8 px-6 py-16">
        <div className="flex flex-col gap-2">
          <h2
            id="numbers-title"
            className="text-2xl font-bold tracking-tight text-sidebar-accent-foreground"
          >
            {t("landing.numbers.title")}
          </h2>
          <p className="text-sidebar-muted">{t("landing.numbers.note")}</p>
        </div>
        <dl className="grid grid-cols-2 gap-6 lg:grid-cols-4">
          {NUMBERS.map(({ key, value }) => (
            <div
              key={key}
              className="flex flex-col-reverse gap-1 border-s-2 border-sidebar-primary ps-4"
            >
              <dt className="text-sidebar-muted">{t(`landing.numbers.${key}`)}</dt>
              <dd className="text-4xl font-bold text-sidebar-accent-foreground">{value}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}

function Trust() {
  const { t } = useTranslation();
  return (
    <section id="trust" aria-labelledby="trust-title" className="scroll-mt-20">
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-12 px-6 py-20">
        <SectionHeading
          id="trust-title"
          eyebrow={t("landing.trust.eyebrow")}
          title={t("landing.trust.title")}
        />
        <ul className="grid list-none gap-6 p-0 sm:grid-cols-2 lg:grid-cols-4">
          {TRUST.map(({ key, icon: Icon }) => (
            <li key={key} className="flex flex-col gap-3">
              <span className="flex size-10 items-center justify-center rounded-lg border border-success-border bg-success text-success-foreground">
                <Icon aria-hidden="true" className="size-5" />
              </span>
              <h3 className="font-bold">{t(`landing.trust.${key}.title`)}</h3>
              <p className="text-sm text-muted-foreground">{t(`landing.trust.${key}.body`)}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function Roles() {
  const { t } = useTranslation();
  return (
    <section aria-labelledby="roles-title" className="border-t border-border">
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-10 px-6 py-20">
        <SectionHeading id="roles-title" title={t("landing.roles.title")} />
        <ul className="grid list-none gap-4 p-0 md:grid-cols-3">
          {ROLES.map(({ key, icon: Icon }) => (
            <li key={key} className="surface flex gap-4 p-5">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
                <Icon aria-hidden="true" className="size-5" />
              </span>
              <div className="flex flex-col gap-1">
                <h3 className="font-bold">{t(`landing.roles.${key}.title`)}</h3>
                <p className="text-sm text-muted-foreground">{t(`landing.roles.${key}.body`)}</p>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
