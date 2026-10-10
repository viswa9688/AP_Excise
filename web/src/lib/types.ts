import type { AppLocale, FontScale, Preferences } from "@/lib/preferences";

export type District = {
  id: string;
  code: string;
  name_en: string;
  name_te: string;
};

export type Role = "officer" | "supervisor" | "admin";

export type User = {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  district: District | null;
  districts: District[];
  locale: AppLocale;
  font_scale: FontScale;
  high_contrast: boolean;
};

export function preferencesFromUser(user: User): Preferences {
  return {
    locale: user.locale,
    fontScale: user.font_scale,
    contrast: user.high_contrast ? "high" : "default",
  };
}
