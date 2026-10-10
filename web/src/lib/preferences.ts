export type FontScale = "sm" | "md" | "lg";
export type AppLocale = "en" | "te";
export type Contrast = "default" | "high";

export type Preferences = {
  fontScale: FontScale;
  contrast: Contrast;
  locale: AppLocale;
};

const FONT_KEY = "ufir.fontScale";
const CONTRAST_KEY = "ufir.contrast";
const LOCALE_KEY = "ufir.locale";
const PREFERENCE_EVENT = "ufir-preferences";

let clientSnapshot: Preferences = {
  fontScale: "md",
  contrast: "default",
  locale: "en",
};

export const DEFAULT_PREFERENCES: Preferences = {
  fontScale: "md",
  contrast: "default",
  locale: "en",
};

export const PREFERENCE_BOOT_SCRIPT = `(function(){try{var r=document.documentElement;var f=localStorage.getItem("${FONT_KEY}")||"md";var c=localStorage.getItem("${CONTRAST_KEY}")||"default";var l=localStorage.getItem("${LOCALE_KEY}")||"en";if(f!=="sm"&&f!=="md"&&f!=="lg")f="md";if(c!=="high")c="default";if(l!=="te")l="en";r.dataset.fontScale=f;r.dataset.contrast=c;r.lang=l;}catch(e){}})();`;

function isFontScale(value: string | null): value is FontScale {
  return value === "sm" || value === "md" || value === "lg";
}

function isLocale(value: string | null): value is AppLocale {
  return value === "en" || value === "te";
}

function canUseLocalStorage(): boolean {
  return typeof window !== "undefined" && typeof localStorage?.getItem === "function";
}

function samePreferences(left: Preferences, right: Preferences): boolean {
  return (
    left.fontScale === right.fontScale &&
    left.contrast === right.contrast &&
    left.locale === right.locale
  );
}

export function readPreferences(): Preferences {
  if (!canUseLocalStorage()) {
    return DEFAULT_PREFERENCES;
  }
  const fontScale = localStorage.getItem(FONT_KEY);
  const contrast = localStorage.getItem(CONTRAST_KEY);
  const locale = localStorage.getItem(LOCALE_KEY);
  const next: Preferences = {
    fontScale: isFontScale(fontScale) ? fontScale : "md",
    contrast: contrast === "high" ? "high" : "default",
    locale: isLocale(locale) ? locale : "en",
  };
  if (samePreferences(clientSnapshot, next)) {
    return clientSnapshot;
  }
  clientSnapshot = next;
  return clientSnapshot;
}

export function subscribePreferences(onStoreChange: () => void): () => void {
  window.addEventListener(PREFERENCE_EVENT, onStoreChange);
  return () => window.removeEventListener(PREFERENCE_EVENT, onStoreChange);
}

export function applyPreferences(preferences: Preferences): void {
  if (typeof document === "undefined") {
    return;
  }
  const root = document.documentElement;
  root.dataset.fontScale = preferences.fontScale;
  root.dataset.contrast = preferences.contrast;
  root.lang = preferences.locale;
}

export function writePreferences(preferences: Preferences): void {
  if (!canUseLocalStorage()) {
    applyPreferences(preferences);
    return;
  }
  localStorage.setItem(FONT_KEY, preferences.fontScale);
  localStorage.setItem(CONTRAST_KEY, preferences.contrast);
  localStorage.setItem(LOCALE_KEY, preferences.locale);
  clientSnapshot = preferences;
  applyPreferences(preferences);
  window.dispatchEvent(new Event(PREFERENCE_EVENT));
}
