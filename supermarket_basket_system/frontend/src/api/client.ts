import type {
  AlsoBought,
  AuditEntry,
  AuthConfig,
  Deal,
  DealKind,
  DealStatus,
  DealSuggestion,
  MemberDeal,
  MemberProfile,
  MemberOption,
  MergeResult,
  RejectedRow,
  RejectedSummary,
  Role,
  SessionOut,
  SignMode,
  SimilarItems,
  User,
  ImportReport,
  Benchmark,
  BasketLine,
  BasketSizeCount,
  Cluster,
  HubItem,
  ItemFrequency,
  ItemPair,
  LayoutReport,
  MemberActivity,
  Itemset,
  PairCheck,
  PairRanking,
  Period,
  PeriodCount,
  RecordPage,
  Recommendation,
  RelatedItem,
  RepeatRate,
  Summary,
} from "./types";

/** An HTTP error from the API. The backend always answers errors with
 *  `{"error": {status, message, fields, request_id}}` (see api/errors.py);
 *  `requestId` matches the server log line, so a failure can be traced. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly requestId?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type Params = Record<string, string | number | string[] | undefined>;

function buildUrl(path: string, params: Params = {}): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined) continue;
    // FastAPI reads list params as repeated keys: ?items=a&items=b
    for (const v of Array.isArray(value) ? value : [value]) search.append(key, String(v));
  }
  const qs = search.toString();
  return `/api${path}${qs ? `?${qs}` : ""}`;
}

/** The session token from sign-in, kept in localStorage so a reload stays signed in.
 *  Trade-off: any script running on the page can read localStorage, so a cross-site
 *  scripting bug would expose the token. An HttpOnly cookie would hide it from scripts
 *  but needs CSRF protection; this is simpler, and sessions expire after 7 days. */
const TOKEN_KEY = "basket.session";
export const session = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token: string) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};
/** Fired when the API says the session is no longer valid (401), so the app can show the sign-in page. */
export const SIGNED_OUT_EVENT = "basket:signed-out";

async function get<T>(path: string, params?: Params): Promise<T> {
  return request<T>("GET", path, params);
}

async function request<T>(method: string, path: string, params?: Params, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  const token = session.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const res = await fetch(buildUrl(path, params), {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (res.status === 401 && token) {
    session.clear();
    window.dispatchEvent(new Event(SIGNED_OUT_EVENT));
  }
  if (!res.ok) {
    let message = res.statusText;
    let requestId: string | undefined;
    try {
      const body = await res.json();
      if (typeof body?.error?.message === "string") message = body.error.message;
      if (typeof body?.error?.request_id === "string") requestId = body.error.request_id;
    } catch {
      // body was not JSON (e.g. the dev proxy could not reach the API); keep the status text
    }
    throw new ApiError(res.status, message, requestId);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

/** Downloads need the token too, so they are fetched and handed to the browser as a blob. */
export async function download(url: string, filename: string): Promise<void> {
  const token = session.get();
  const res = await fetch(url, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!res.ok) throw new ApiError(res.status, res.statusText);
  const link = document.createElement("a");
  link.href = URL.createObjectURL(await res.blob());
  link.download = filename;
  link.click();
  URL.revokeObjectURL(link.href);
}

const enc = encodeURIComponent;

export const EXPORT_DATASETS = [
  "items", "least_items", "members", "activity", "basket_sizes", "top_pairs", "itemsets", "hubs", "repeat_rate",
] as const;
export type ExportDataset = (typeof EXPORT_DATASETS)[number];

export const api = {
  summary: () => get<Summary>("/summary"),
  items: (limit = 10) => get<ItemFrequency[]>("/items", { limit }),
  searchItems: (q: string, limit = 10) => get<string[]>("/items/search", { q, limit }),
  repeatRate: (limit = 10, minBuyers = 5) =>
    get<RepeatRate[]>("/items/repeat-rate", { limit, min_buyers: minBuyers }),
  topMembers: (limit = 10) => get<MemberActivity[]>("/members/top", { limit }),
  activity: (period: Period = "month") => get<PeriodCount[]>("/activity", { period }),
  basketSizes: () => get<BasketSizeCount[]>("/basket-sizes"),

  records: (params: Params = {}) => get<RecordPage>("/records", params),
  basket: (transactionId: number) => get<BasketLine[]>(`/baskets/${transactionId}`),

  alsoBought: (item: string, k = 10) => get<AlsoBought[]>(`/items/${enc(item)}/also-bought`, { k }),
  /** BFS over pairs bought together more often than chance (lift > 1) unless `aboveChance` is false. */
  related: (item: string, depth = 2, minWeight = 10, aboveChance = true) =>
    get<RelatedItem[]>(`/items/${enc(item)}/related`, { depth, min_weight: minWeight, above_chance: String(aboveChance) }),
  recommendations: (items: string[], k = 10) => get<Recommendation[]>("/recommendations", { items, k }),
  topPairs: (k = 10, minBaskets = 1, by: PairRanking = "count") =>
    get<ItemPair[]>("/pairs/top", { k, min_baskets: minBaskets, by }),
  /** `minBaskets` is the fewest shared baskets that can count as "often"; the API defaults to 3. */
  pairCheck: (a: string, b: string, minBaskets = 3) => get<PairCheck>("/pairs/check", { a, b, min_baskets: minBaskets }),
  itemsets: (minSupport = 3, maxSize = 3, top = 10) =>
    get<Itemset[]>("/itemsets", { min_support: minSupport, max_size: maxSize, top }),
  hubs: (k = 10) => get<HubItem[]>("/graph/hubs", { k }),
  clusters: (minWeight = 10) => get<Cluster[]>("/graph/clusters", { min_weight: minWeight }),
  benchmarks: (repeats = 3) => get<Benchmark>("/benchmarks", { repeats }),

  // ---- sign-in
  authConfig: () => get<AuthConfig>("/auth/config"),
  requestCode: (email: string) => request<{ message: string }>("POST", "/auth/otp/request", {}, { email }),
  verifyCode: (email: string, code: string, mode: SignMode) =>
    request<SessionOut>("POST", "/auth/otp/verify", {}, { email, code, mode }),
  google: (idToken: string, mode: SignMode) => request<SessionOut>("POST", "/auth/google", {}, { id_token: idToken, mode }),
  /** Demo only (404 unless BASKET_MOCK_LOGIN=1): member numbers in the data that start with `q`. */
  members: (q = "", limit = 30, free = false) =>
    get<MemberOption[]>("/auth/members", { q: q || undefined, limit, free: free ? "true" : undefined }),
  /** Demo only: the server refuses it unless BASKET_MOCK_LOGIN=1. */
  mockLogin: (role: Role, memberId?: number) =>
    request<SessionOut>("POST", "/auth/mock", {}, { role, member_id: memberId ?? null }),
  me: () => get<User>("/auth/me"),
  logout: () => request<void>("POST", "/auth/logout"),
  /** No number means "add me to the member directory". */
  /** `replace` switches an account that already has a number (every sign-up offers this). */
  chooseMember: (memberId?: number, replace = false) =>
    request<User>("POST", "/auth/member", {}, { member_id: memberId ?? null, replace }),

  // ---- manager: people and audit
  users: (role?: Role) => get<User[]>("/users", { role }),
  addUser: (body: { email: string; role: Role; display_name?: string; member_id?: number }) =>
    request<User>("POST", "/users", {}, body),
  updateUser: (id: number, body: Partial<Pick<User, "email" | "role" | "display_name" | "member_id" | "active">>) =>
    request<User>("PATCH", `/users/${id}`, {}, body),
  audit: (limit = 100) => get<AuditEntry[]>("/audit", { limit }),

  // ---- manager: data fixes
  dataIssues: (status: RejectedRow["status"] = "open") => get<RejectedSummary>("/data-issues", { status }),
  fixRow: (rowId: number, body: { member_id: number; purchase_date: string; item: string; quantity?: number }) =>
    request<BasketLine[]>("POST", `/data-issues/${rowId}/fix`, {}, body),
  discardRow: (rowId: number) => request<void>("POST", `/data-issues/${rowId}/discard`),
  similarItems: (minSimilarity = 0.85) => get<SimilarItems[]>("/data-issues/items", { min_similarity: minSimilarity }),
  mergeItems: (source: string, target: string) => request<MergeResult>("POST", "/items/merge", {}, { source, target }),

  // ---- deals
  dealSuggestions: (kind: DealKind, k = 10) => get<DealSuggestion[]>("/deals/suggestions", { kind, k }),
  deals: (status: DealStatus = "active") => get<Deal[]>("/deals", { status }),
  publishDeal: (deal: DealSuggestion) => request<Deal>("POST", "/deals", {}, deal),
  updateDeal: (id: number, body: { status?: DealStatus; discount_pct?: number }) =>
    request<Deal>("PATCH", `/deals/${id}`, {}, body),

  // ---- manager: store layout
  layout: (p: { min_co_baskets: number; min_lift: number; max_zone_size: number; k?: number }) =>
    get<LayoutReport>("/insights/layout", p),

  // ---- a customer's own data
  myDeals: (k = 5) => get<MemberDeal[]>("/me/deals", { k }),
  myProfile: () => get<MemberProfile>("/me/profile"),
  myBaskets: (limit = 100) => get<BasketLine[]>("/me/baskets", { limit }),

  /** Reloads every table from the CSV in config.ini. Discards all edits. */
  importCsv: () => request<ImportReport>("POST", "/import", { confirm: "true" }),

  exportCsvUrl: (dataset: ExportDataset, limit = 1000) => buildUrl("/export/csv", { dataset, limit }),
  exportXlsxUrl: () => buildUrl("/export/report.xlsx"),
};
