// Mirrors api/schemas.py. Keep the two in step when the backend changes.

export type Summary = {
  total_records: number;
  basket_lines: number;
  unique_members: number;
  unique_items: number;
  baskets: number;
  avg_items_per_basket: number;
  median_items_per_basket: number;
  largest_basket: number;
};

export type ItemFrequency = { item_name: string; baskets_containing: number; units: number };
export type MemberActivity = { member_id: number; baskets: number; items_purchased: number };
export type PeriodCount = { period: string; baskets: number };
export type BasketSizeCount = { basket_size: number; baskets: number };
export type RepeatRate = { item_name: string; buyers: number; repeat_buyers: number; repeat_rate: number };

export type BasketLine = {
  transaction_id: number;
  member_id: number;
  purchase_date: string;
  item_name: string;
  quantity: number;
  basket_size: number;
};

export type RecordPage = { total: number; limit: number; offset: number; items: BasketLine[] };

/** `excess` = shared baskets above what chance predicts; negative means below chance. */
export type AlsoBought = { item: string; co_baskets: number; confidence: number; lift: number; excess: number };
export type Recommendation = {
  item: string;
  score: number;
  co_baskets: number;
  lift: number;
  excess: number;
  /** exact: from baskets holding every item; pairwise: the graph's average over each item. */
  method: "exact" | "pairwise";
};
export type RelatedItem = { item: string; hops_from_start: number };
export type ItemPair = { item_a: string; item_b: string; baskets: number; support: number; lift: number; excess: number };
/** How pairs are ranked: most shared baskets, highest lift, or most baskets above chance. */
export type PairRanking = "count" | "lift" | "excess";

export type PairCheck = {
  item_a: string;
  item_b: string;
  co_baskets: number;
  expected_co_baskets: number;
  excess: number;
  support: number;
  confidence_a_to_b: number;
  confidence_b_to_a: number;
  lift: number;
  often_bought_together: boolean;
};

export type Itemset = { size: number; itemset: string; baskets: number; support: number };
export type HubItem = { item: string; weighted_degree: number };
export type Cluster = { cluster: number; size: number; items: string[] };

export type Period = "day" | "month" | "year";

export type OperationTiming = { operation: string; complexity: string; best_seconds: number };
export type Benchmark = {
  baskets: number;
  items: number;
  pairs: number;
  repeats: number;
  operations: OperationTiming[];
  graph_matches_sql: boolean;
  pairs_compared: number;
};

export type ImportReport = {
  rows_in: number;
  missing_dropped: number;
  invalid_member_dropped: number;
  invalid_date_dropped: number;
  exact_duplicate_rows: number;
  rows_out: number;
  policy: string;
  baskets: number;
};

// ---- accounts and sign-in (api/schemas.py) ----
export type Role = "customer" | "staff" | "manager";
export type User = {
  user_id: number;
  email: string;
  role: Role;
  member_id: number | null;
  display_name: string | null;
  active: boolean;
  created_at: string;
};
export type SessionOut = { token: string; expires_at: string; user: User };
export type AuthConfig = { email_code: boolean; google_client_id: string | null; mock_login: boolean };
export type SignMode = "signin" | "signup";
export type MemberOption = { member_id: number; baskets: number; taken: boolean };
export type AuditEntry = { audit_id: number; at: string; user_id: number | null; email: string | null; action: string; detail: string };

// ---- data fixes ----
export type RejectedRow = {
  row_id: number;
  line_no: number;
  member_raw: string;
  date_raw: string;
  item_raw: string;
  reason: string;
  status: "open" | "fixed" | "discarded";
  transaction_id: number | null;
  resolved_by: number | null;
  resolved_at: string | null;
};
export type RejectedSummary = { counts: Record<RejectedRow["status"], number>; rows: RejectedRow[] };
export type SimilarItems = {
  item_a: string;
  item_b: string;
  similarity: number;
  baskets_a: number;
  baskets_b: number;
  suggested_target: string;
};
export type MergeResult = { source: string; target: string; lines_moved: number };

// ---- deals ----
export type DealKind = "bundle" | "slow_mover" | "winback";
export type DealStatus = "active" | "paused" | "ended";
export type DealSuggestion = {
  kind: DealKind;
  trigger_item: string | null;
  target_item: string;
  discount_pct: number;
  title: string;
  co_baskets: number;
  confidence: number;
  lift: number;
  est_reach: number;
  est_extra_sales: number;
  why: string;
};
export type Deal = {
  deal_id: number;
  kind: DealKind;
  trigger_item: string | null;
  target_item: string;
  discount_pct: number;
  title: string;
  status: DealStatus;
  est_reach: number;
  est_extra_sales: number;
  created_by: number | null;
  created_at: string;
};
export type MemberDeal = Deal & { relevance: number; reason: string };
export type MemberProfile = { member_id: number; baskets: number; favourites: ItemFrequency[] };

// ---- store layout (api/schemas.py LayoutReport) ----
export type LayoutLink = {
  item_a: string;
  item_b: string;
  co_baskets: number;
  lift: number;
  confidence_a_to_b: number;
  confidence_b_to_a: number;
};
export type LayoutZone = { zone: number; items: string[]; links: LayoutLink[]; mean_lift: number; reach_at_least: number };
export type Anchor = { item: string; baskets: number; share: number };
export type LayoutReport = {
  baskets: number;
  items: number;
  candidate_links: number;
  items_in_zones: number;
  pairs: LayoutLink[];
  zones: LayoutZone[];
  anchors: Anchor[];
};
