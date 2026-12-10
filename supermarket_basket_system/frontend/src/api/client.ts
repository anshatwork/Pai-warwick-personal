import type {
  AlsoBought,
  ImportReport,
  Benchmark,
  BasketLine,
  BasketSizeCount,
  Cluster,
  HubItem,
  ItemFrequency,
  ItemPair,
  MemberActivity,
  Itemset,
  PairCheck,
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

async function get<T>(path: string, params?: Params): Promise<T> {
  return request<T>("GET", path, params);
}

async function request<T>(method: string, path: string, params?: Params): Promise<T> {
  const res = await fetch(buildUrl(path, params), { method });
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
  return res.json() as Promise<T>;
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
  topPairs: (k = 10, minBaskets = 1) => get<ItemPair[]>("/pairs/top", { k, min_baskets: minBaskets }),
  /** `minBaskets` is the fewest shared baskets that can count as "often"; the API defaults to 3. */
  pairCheck: (a: string, b: string, minBaskets = 3) => get<PairCheck>("/pairs/check", { a, b, min_baskets: minBaskets }),
  itemsets: (minSupport = 3, maxSize = 3, top = 10) =>
    get<Itemset[]>("/itemsets", { min_support: minSupport, max_size: maxSize, top }),
  hubs: (k = 10) => get<HubItem[]>("/graph/hubs", { k }),
  clusters: (minWeight = 10) => get<Cluster[]>("/graph/clusters", { min_weight: minWeight }),
  benchmarks: (repeats = 3) => get<Benchmark>("/benchmarks", { repeats }),

  /** Reloads every table from the CSV in config.ini. Discards all edits. */
  importCsv: () => request<ImportReport>("POST", "/import", { confirm: "true" }),

  exportCsvUrl: (dataset: ExportDataset, limit = 1000) => buildUrl("/export/csv", { dataset, limit }),
  exportXlsxUrl: () => buildUrl("/export/report.xlsx"),
};
