import type { Preferences } from "@/lib/preferences";
import type { User } from "@/lib/types";

export class ApiError extends Error {
  constructor(
    public code: string,
    public status: number,
  ) {
    super(code);
  }
}

type TokenResponse = {
  access_token: string;
  token_type: string;
  user: User;
};

function apiUrl(): string {
  const url = process.env.NEXT_PUBLIC_API_URL;
  if (!url) {
    throw new ApiError("config", 0);
  }
  return url.replace(/\/$/, "");
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(`${apiUrl()}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers ?? {}),
    },
  });
  const body = (await response.json().catch(() => null)) as {
    error?: { code?: string };
  } | null;
  if (!response.ok) {
    throw new ApiError(body?.error?.code ?? "request_failed", response.status);
  }
  return body as T;
}

export function login(email: string, password: string): Promise<TokenResponse> {
  return request<TokenResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function currentUser(token: string): Promise<User> {
  return request<User>("/auth/me", {
    headers: { Authorization: `Bearer ${token}` },
  });
}

export function updatePreferences(token: string, preferences: Preferences): Promise<User> {
  return request<User>("/auth/me/preferences", {
    method: "PATCH",
    headers: { Authorization: `Bearer ${token}` },
    body: JSON.stringify({
      locale: preferences.locale,
      font_scale: preferences.fontScale,
      high_contrast: preferences.contrast === "high",
    }),
  });
}
