"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useSyncExternalStore,
} from "react";

import i18n from "@/i18n/i18n";
import {
  DEFAULT_PREFERENCES,
  readPreferences,
  subscribePreferences,
  writePreferences,
  type Preferences,
} from "@/lib/preferences";

type PreferencesContextValue = {
  preferences: Preferences;
  setPreferences: (next: Preferences) => void;
};

const PreferencesContext = createContext<PreferencesContextValue | null>(null);

export function PreferencesProvider({ children }: { children: React.ReactNode }) {
  const preferences = useSyncExternalStore(
    subscribePreferences,
    readPreferences,
    () => DEFAULT_PREFERENCES,
  );

  const setPreferences = useCallback((next: Preferences) => {
    writePreferences(next);
    void i18n.changeLanguage(next.locale);
  }, []);

  useEffect(() => {
    void i18n.changeLanguage(preferences.locale);
  }, [preferences.locale]);

  const value = useMemo(() => ({ preferences, setPreferences }), [preferences, setPreferences]);
  return <PreferencesContext.Provider value={value}>{children}</PreferencesContext.Provider>;
}

export function usePreferences(): PreferencesContextValue {
  const value = useContext(PreferencesContext);
  if (value === null) {
    throw new Error("usePreferences must be used within PreferencesProvider");
  }
  return value;
}
