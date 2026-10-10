import type { CaseSummary, DocumentDetail, DocumentSummary, ProviderStatus } from "@/lib/documents";
import type { PeopleList, PersonDetail, QueueList } from "@/lib/people";
import type { Preferences } from "@/lib/preferences";
import type { ReviewView } from "@/lib/review";
import type { District, User } from "@/lib/types";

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
  const headers = new Headers(options.headers);
  const isForm = typeof FormData !== "undefined" && options.body instanceof FormData;
  if (!isForm && options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${apiUrl()}${path}`, {
    ...options,
    headers,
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

function authHeaders(token: string): HeadersInit {
  return { Authorization: `Bearer ${token}` };
}

export function listDistricts(token: string): Promise<District[]> {
  return request<District[]>("/districts", { headers: authHeaders(token) });
}

export function listCases(token: string, districtId: string): Promise<CaseSummary[]> {
  const query = new URLSearchParams({ district_id: districtId });
  return request<CaseSummary[]>(`/cases?${query}`, { headers: authHeaders(token) });
}

export function listDocuments(token: string): Promise<DocumentSummary[]> {
  return request<DocumentSummary[]>("/documents", { headers: authHeaders(token) });
}

export function providerStatus(token: string): Promise<ProviderStatus> {
  return request<ProviderStatus>("/providers", { headers: authHeaders(token) });
}

export function getDocument(token: string, id: string): Promise<DocumentDetail> {
  return request<DocumentDetail>(`/documents/${id}`, { headers: authHeaders(token) });
}

export function uploadDocument(token: string, body: FormData): Promise<DocumentDetail> {
  return request<DocumentDetail>("/documents", {
    method: "POST",
    headers: authHeaders(token),
    body,
  });
}

export function getDocumentFile(token: string, id: string): Promise<Blob> {
  return fileRequest(`/documents/${id}/file`, token);
}

export function getReview(token: string, id: string): Promise<ReviewView> {
  return request<ReviewView>(`/documents/${id}/review`, { headers: authHeaders(token) });
}

export function postReview(
  token: string,
  id: string,
  action: string,
  body: Record<string, unknown>,
): Promise<ReviewView> {
  return request<ReviewView>(`/documents/${id}/review/${action}`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify(body),
  });
}

async function fileRequest(path: string, token: string): Promise<Blob> {
  const response = await fetch(`${apiUrl()}${path}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as {
      error?: { code?: string };
    } | null;
    throw new ApiError(body?.error?.code ?? "request_failed", response.status);
  }
  return response.blob();
}

export function retryDocument(token: string, id: string): Promise<DocumentDetail> {
  return request<DocumentDetail>(`/documents/${id}/retry`, {
    method: "POST",
    headers: authHeaders(token),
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

export function listPeople(token: string, query: string): Promise<PeopleList> {
  const params = new URLSearchParams();
  if (query) {
    params.set("q", query);
  }
  const suffix = params.toString() ? `?${params}` : "";
  return request<PeopleList>(`/people${suffix}`, { headers: authHeaders(token) });
}

export function getPerson(token: string, id: string): Promise<PersonDetail> {
  return request<PersonDetail>(`/people/${id}`, { headers: authHeaders(token) });
}

export function listPeopleQueue(token: string): Promise<QueueList> {
  return request<QueueList>("/people/queue", { headers: authHeaders(token) });
}

export function postPeopleAction(
  token: string,
  path: string,
  body?: Record<string, unknown>,
): Promise<{ ok?: boolean; person_id?: string }> {
  return request(path, {
    method: "POST",
    headers: authHeaders(token),
    body: body ? JSON.stringify(body) : "{}",
  });
}
