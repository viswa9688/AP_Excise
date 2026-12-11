import type { CrimeMapData, CrimeMapFilters } from "@/lib/crime-map";
import type { CaseTopic } from "@/lib/case-brief";
import type { DossierTopic } from "@/lib/dossier";
import type {
  CaseFilters,
  CaseOverview,
  CaseStatus,
  FirForm,
  CaseSummaryView,
  SectionSetView,
  StatuteCorpusView,
} from "@/lib/cases";
import type { CaseSummary, DocumentDetail, DocumentSummary, ProviderStatus } from "@/lib/documents";
import type { DraftList } from "@/lib/drafts";
import type { ChatTurn, LibraryAnswer, LibraryIndex } from "@/lib/library";
import type { PersonHistory, PersonNetwork } from "@/lib/graph";
import type {
  PeopleList,
  PeopleOverview,
  PersonConnections,
  PersonDetail,
  QueueList,
} from "@/lib/people";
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

export type DashboardActivity = {
  kind: "upload" | "review";
  document_id: string;
  filename: string;
  at: string;
};

export type DashboardView = {
  waiting_review: number;
  cases_by_status: Record<string, number>;
  queue_waiting: number;
  recent: DashboardActivity[];
};

export function getDashboard(token: string): Promise<DashboardView> {
  return request<DashboardView>("/dashboard", { headers: authHeaders(token) });
}

export async function listCases(token: string, districtId: string): Promise<CaseSummary[]> {
  return (await searchCases(token, { districtId, limit: 200 })).rows;
}

export type CaseSearch = {
  districtId?: string;
  stationId?: string;
  status?: string;
  nature?: string;
  q?: string;
  limit?: number;
  offset?: number;
};

export async function searchCases(
  token: string,
  filters: CaseSearch = {},
): Promise<{ rows: CaseSummary[]; total: number }> {
  const query = new URLSearchParams();
  const params: [string, string | number | undefined][] = [
    ["district_id", filters.districtId],
    ["station_id", filters.stationId],
    ["status", filters.status],
    ["nature", filters.nature],
    ["q", filters.q],
    ["limit", filters.limit],
    ["offset", filters.offset || undefined],
  ];
  for (const [key, value] of params) {
    if (value !== undefined && value !== "") {
      query.set(key, String(value));
    }
  }
  const suffix = query.size ? `?${query}` : "";
  const response = await fetch(`${apiUrl()}/cases${suffix}`, { headers: authHeaders(token) });
  const body = (await response.json().catch(() => null)) as unknown;
  if (!response.ok) {
    const code = (body as { error?: { code?: string } } | null)?.error?.code;
    throw new ApiError(code ?? "request_failed", response.status);
  }
  const rows = Array.isArray(body) ? (body as CaseSummary[]) : [];
  const total = Number(response.headers.get("X-Total-Count") ?? rows.length);
  return { rows, total: Number.isFinite(total) ? total : rows.length };
}

export function getCaseFilters(token: string): Promise<CaseFilters> {
  return request<CaseFilters>("/cases/filters", { headers: authHeaders(token) });
}

export function getFir(token: string, caseId: string): Promise<FirForm> {
  return request<FirForm>(`/cases/${caseId}/fir`, { headers: authHeaders(token) });
}

export async function exportFir(
  token: string,
  caseId: string,
  fileFormat: "docx" | "pdf",
): Promise<Blob> {
  const response = await fetch(`${apiUrl()}/cases/${caseId}/fir/export?file_format=${fileFormat}`, {
    headers: authHeaders(token),
  });
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { error?: { code?: string } } | null;
    throw new ApiError(body?.error?.code ?? "request_failed", response.status);
  }
  return response.blob();
}

export function getLibrary(token: string): Promise<LibraryIndex> {
  return request<LibraryIndex>("/library", { headers: authHeaders(token) });
}

export function askLibrary(
  token: string,
  body: {
    question: string;
    history: ChatTurn[];
    language: "en" | "te";
    person_id?: string;
    case_id?: string;
    focus?: DossierTopic | CaseTopic;
  },
): Promise<LibraryAnswer> {
  return request<LibraryAnswer>("/library/ask", {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify(body),
  });
}

export async function getLibraryFile(token: string, slug: string): Promise<Blob> {
  const response = await fetch(`${apiUrl()}/library/${encodeURIComponent(slug)}/file`, {
    headers: authHeaders(token),
  });
  if (!response.ok) {
    throw new ApiError("request_failed", response.status);
  }
  return response.blob();
}

export type CasePlace = {
  offence_on?: string | null;
  nature_of_crime?: string | null;
  latitude?: number | null;
  longitude?: number | null;
};

export function createCase(
  token: string,
  body: { district_id: string; fir_number: string; title?: string } & CasePlace,
): Promise<CaseOverview> {
  return request<CaseOverview>("/cases", {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify(body),
  });
}

export function getCase(token: string, id: string): Promise<CaseOverview> {
  return request<CaseOverview>(`/cases/${id}`, { headers: authHeaders(token) });
}

export function updateCase(
  token: string,
  id: string,
  body: { fir_number?: string; title?: string | null; status?: CaseStatus } & CasePlace,
): Promise<CaseOverview> {
  return request<CaseOverview>(`/cases/${id}`, {
    method: "PATCH",
    headers: authHeaders(token),
    body: JSON.stringify(body),
  });
}

export function attachCaseDocument(
  token: string,
  caseId: string,
  documentId: string,
  confirm: boolean,
): Promise<CaseOverview> {
  return request<CaseOverview>(`/cases/${caseId}/documents`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({ document_id: documentId, confirm }),
  });
}

export function detachCaseDocument(
  token: string,
  caseId: string,
  documentId: string,
  confirm: boolean,
): Promise<CaseOverview> {
  const query = confirm ? "?confirm=true" : "";
  return request<CaseOverview>(`/cases/${caseId}/documents/${documentId}${query}`, {
    method: "DELETE",
    headers: authHeaders(token),
  });
}

export function attachDocumentToCase(
  token: string,
  documentId: string,
  caseId: string,
  confirm: boolean,
): Promise<CaseOverview> {
  return request<CaseOverview>(`/documents/${documentId}/case`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({ case_id: caseId, confirm }),
  });
}

export function getCaseSummary(token: string, id: string): Promise<CaseSummaryView> {
  return request<CaseSummaryView>(`/cases/${id}/summary`, { headers: authHeaders(token) });
}

export function generateCaseSummary(token: string, id: string): Promise<CaseSummaryView> {
  return request<CaseSummaryView>(`/cases/${id}/summary`, {
    method: "POST",
    headers: authHeaders(token),
  });
}

export function decideCaseSummary(
  token: string,
  caseId: string,
  summaryId: string,
  decision: "approve" | "reject",
): Promise<CaseSummaryView> {
  return request<CaseSummaryView>(`/cases/${caseId}/summary/${summaryId}/${decision}`, {
    method: "POST",
    headers: authHeaders(token),
    body: "{}",
  });
}

export function flagCaseSummary(
  token: string,
  caseId: string,
  summaryId: string,
  claimId: string,
  comment: string,
): Promise<CaseSummaryView> {
  return request<CaseSummaryView>(`/cases/${caseId}/summary/${summaryId}/flags`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({ claim_id: claimId, comment: comment || null }),
  });
}

export function getCaseSections(token: string, id: string): Promise<SectionSetView> {
  return request<SectionSetView>(`/cases/${id}/sections`, { headers: authHeaders(token) });
}

export function generateCaseSections(token: string, id: string): Promise<SectionSetView> {
  return request<SectionSetView>(`/cases/${id}/sections`, {
    method: "POST",
    headers: authHeaders(token),
  });
}

export function decideCaseSection(
  token: string,
  caseId: string,
  setId: string,
  suggestionId: string,
  decision: "accept" | "reject" | "needs_legal_advice",
  reason: string,
): Promise<SectionSetView> {
  return request<SectionSetView>(`/cases/${caseId}/sections/${setId}/suggestions/${suggestionId}`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({ decision, reason: reason || null }),
  });
}

export function listStatutes(token: string): Promise<{ corpora: StatuteCorpusView[] }> {
  return request<{ corpora: StatuteCorpusView[] }>("/statutes", { headers: authHeaders(token) });
}

export function detachDocumentCase(
  token: string,
  documentId: string,
  confirm: boolean,
): Promise<CaseOverview> {
  const query = confirm ? "?confirm=true" : "";
  return request<CaseOverview>(`/documents/${documentId}/case${query}`, {
    method: "DELETE",
    headers: authHeaders(token),
  });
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

export function getPeopleOverview(
  token: string,
  options: { q?: string; minCases?: number; sort?: "cases" | "recent" | "name"; offset?: number },
): Promise<PeopleOverview> {
  const params = new URLSearchParams();
  if (options.q) {
    params.set("q", options.q);
  }
  params.set("min_cases", String(options.minCases ?? 1));
  params.set("sort", options.sort ?? "cases");
  params.set("offset", String(options.offset ?? 0));
  params.set("limit", "30");
  return request<PeopleOverview>(`/people/overview?${params}`, { headers: authHeaders(token) });
}

export function getPersonConnections(token: string, id: string): Promise<PersonConnections> {
  return request<PersonConnections>(`/people/${id}/connections`, { headers: authHeaders(token) });
}

export function getCrimeMap(token: string, filters: CrimeMapFilters): Promise<CrimeMapData> {
  const params = new URLSearchParams();
  if (filters.kind) params.set("kind", filters.kind);
  if (filters.year) params.set("year", String(filters.year));
  if (filters.repeatOnly) params.set("repeat_only", "true");
  if (filters.personId) params.set("person_id", filters.personId);
  if (filters.people) params.set("people", filters.people);
  const query = params.toString();
  return request<CrimeMapData>(`/map/cases${query ? `?${query}` : ""}`, {
    headers: authHeaders(token),
  });
}

export function getPerson(token: string, id: string): Promise<PersonDetail> {
  return request<PersonDetail>(`/people/${id}`, { headers: authHeaders(token) });
}

export function getPersonHistory(token: string, id: string): Promise<PersonHistory> {
  return request<PersonHistory>(`/people/${id}/history`, { headers: authHeaders(token) });
}

export function getPersonNetwork(
  token: string,
  id: string,
  options: { limit?: number; expand?: string[] } = {},
): Promise<PersonNetwork> {
  const params = new URLSearchParams();
  if (options.limit) {
    params.set("limit", String(options.limit));
  }
  if (options.expand && options.expand.length > 0) {
    params.set("expand", options.expand.join(","));
  }
  const suffix = params.toString() ? `?${params}` : "";
  return request<PersonNetwork>(`/people/${id}/network${suffix}`, { headers: authHeaders(token) });
}

export function listPeopleQueue(token: string): Promise<QueueList> {
  return request<QueueList>("/people/queue", { headers: authHeaders(token) });
}

export function listDrafts(
  token: string,
  caseId: string,
  kind: "chargesheet" | "diary",
): Promise<DraftList> {
  return request<DraftList>(`/cases/${caseId}/drafts?kind=${kind}`, {
    headers: authHeaders(token),
  });
}

export function createDraft(
  token: string,
  caseId: string,
  kind: "chargesheet" | "diary",
): Promise<DraftList> {
  return request<DraftList>(`/cases/${caseId}/drafts`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({ kind }),
  });
}

export function editDraftBlock(
  token: string,
  caseId: string,
  draftId: string,
  blockId: string,
  text: string,
): Promise<DraftList> {
  return request<DraftList>(`/cases/${caseId}/drafts/${draftId}`, {
    method: "PATCH",
    headers: authHeaders(token),
    body: JSON.stringify({ block_id: blockId, text }),
  });
}

export function addDiaryEntry(
  token: string,
  caseId: string,
  draftId: string,
  entryDate: string,
  text: string,
): Promise<DraftList> {
  return request<DraftList>(`/cases/${caseId}/drafts/${draftId}/entries`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({ entry_date: entryDate, text }),
  });
}

export function approveDraft(token: string, caseId: string, draftId: string): Promise<DraftList> {
  return request<DraftList>(`/cases/${caseId}/drafts/${draftId}/approve`, {
    method: "POST",
    headers: authHeaders(token),
  });
}

export function reopenDraft(token: string, caseId: string, draftId: string): Promise<DraftList> {
  return request<DraftList>(`/cases/${caseId}/drafts/${draftId}/reopen`, {
    method: "POST",
    headers: authHeaders(token),
  });
}

export async function exportDraft(
  token: string,
  caseId: string,
  draftId: string,
  fileFormat: "docx" | "pdf",
): Promise<Blob> {
  const response = await fetch(
    `${apiUrl()}/cases/${caseId}/drafts/${draftId}/export?file_format=${fileFormat}`,
    { headers: authHeaders(token) },
  );
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { error?: { code?: string } } | null;
    throw new ApiError(body?.error?.code ?? "request_failed", response.status);
  }
  return response.blob();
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
