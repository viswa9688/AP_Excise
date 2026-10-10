import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Noto_Sans, Noto_Sans_Telugu } from "next/font/google";
import Script from "next/script";

import { AuthProvider } from "@/components/auth-context";
import { PreferencesProvider } from "@/components/preferences-context";
import { I18nProvider } from "@/i18n/provider";
import { PREFERENCE_BOOT_SCRIPT } from "@/lib/preferences";

import "./globals.css";

const notoSans = Noto_Sans({
  subsets: ["latin"],
  variable: "--font-noto",
  display: "swap",
});

const notoTelugu = Noto_Sans_Telugu({
  subsets: ["telugu"],
  variable: "--font-telugu",
  display: "swap",
});

export const metadata: Metadata = {
  title: "AP Excise u-FIR",
  description: "AP Excise unified FIR workspace",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${notoSans.variable} ${notoTelugu.variable}`}
    >
      <body className="flex min-h-full flex-col">
        <Script id="ufir-preferences" strategy="beforeInteractive">
          {PREFERENCE_BOOT_SCRIPT}
        </Script>
        <I18nProvider>
          <PreferencesProvider>
            <AuthProvider>{children}</AuthProvider>
          </PreferencesProvider>
        </I18nProvider>
      </body>
    </html>
  );
}
