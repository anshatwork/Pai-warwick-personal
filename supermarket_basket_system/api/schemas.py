"""Response models. FastAPI validates outgoing data against these and lists
them in the OpenAPI docs, which gives the frontend a fixed contract."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class Summary(BaseModel):
    total_records: int
    basket_lines: int
    unique_members: int
    unique_items: int
    baskets: int
    avg_items_per_basket: float
    median_items_per_basket: float
    largest_basket: int


class ItemFrequency(BaseModel):
    item_name: str
    baskets_containing: int
    units: int


class MemberActivity(BaseModel):
    member_id: int
    baskets: int
    items_purchased: int


class PeriodCount(BaseModel):
    period: str
    baskets: int


class BasketSizeCount(BaseModel):
    basket_size: int
    baskets: int


class BasketLine(BaseModel):
    transaction_id: int
    member_id: int
    purchase_date: str
    item_name: str
    quantity: int
    basket_size: int


class RecordPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[BasketLine]


class AlsoBought(BaseModel):
    item: str
    co_baskets: int
    confidence: float
    lift: float
    excess: float  # shared baskets above chance; negative = below chance


class Recommendation(BaseModel):
    item: str
    score: float  # mean over the basket's items of the chosen ranking
    co_baskets: int
    lift: float
    excess: float
    method: Literal["exact", "pairwise"] = "pairwise"  # exact: baskets holding every item; pairwise: graph average


class ItemPair(BaseModel):
    item_a: str
    item_b: str
    baskets: int
    support: float
    lift: float
    excess: float


class PairCheck(BaseModel):
    item_a: str
    item_b: str
    co_baskets: int
    expected_co_baskets: float
    excess: float
    support: float
    confidence_a_to_b: float
    confidence_b_to_a: float
    lift: float
    often_bought_together: bool


class RelatedItem(BaseModel):
    item: str
    hops_from_start: int


class Itemset(BaseModel):
    size: int
    itemset: str
    baskets: int
    support: float


# ---- request bodies for edits ----------------------------------------------
class NewBasketItem(BaseModel):
    member_id: int = Field(ge=1)
    purchase_date: date
    item: str = Field(min_length=1, max_length=100)
    quantity: int = Field(1, ge=1, le=1000)


class QuantityUpdate(BaseModel):
    quantity: int = Field(ge=1, le=1000)


class DateUpdate(BaseModel):
    purchase_date: date


class ItemRename(BaseModel):
    new_name: str = Field(min_length=1, max_length=100)


class ImportReport(BaseModel):
    """What the cleaning pipeline did, so the frontend can show it after a reload."""
    rows_in: int
    missing_dropped: int
    invalid_member_dropped: int
    invalid_date_dropped: int
    exact_duplicate_rows: int
    rows_out: int
    policy: str
    baskets: int


class RepeatRate(BaseModel):
    item_name: str
    buyers: int
    repeat_buyers: int
    repeat_rate: float


class HubItem(BaseModel):
    item: str
    weighted_degree: int


class Cluster(BaseModel):
    cluster: int
    size: int
    items: list[str]


class OperationTiming(BaseModel):
    operation: str
    complexity: str
    best_seconds: float


class Benchmark(BaseModel):
    baskets: int
    items: int
    pairs: int
    repeats: int
    operations: list[OperationTiming]
    graph_matches_sql: bool
    pairs_compared: int


# ---- accounts and sign-in ----------------------------------------------------
Role = Literal["customer", "staff", "manager"]


class EmailIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)


SignMode = Literal["signin", "signup"]


class CodeIn(EmailIn):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    mode: SignMode = "signin"


class GoogleIn(BaseModel):
    id_token: str = Field(min_length=10, max_length=4096)
    mode: SignMode = "signin"


class MockIn(BaseModel):
    role: Role
    member_id: int | None = Field(None, ge=1)


class User(BaseModel):
    user_id: int
    email: str
    role: Role
    member_id: int | None
    display_name: str | None
    active: bool
    created_at: str


class SessionOut(BaseModel):
    token: str
    expires_at: str
    user: User


class AuthConfig(BaseModel):
    email_code: bool
    google_client_id: str | None
    mock_login: bool


class MemberChoice(BaseModel):
    member_id: int | None = Field(None, ge=1, description="existing member number; leave out for a new one")
    replace: bool = Field(False, description="switch from the account's current member number")


class MemberOption(BaseModel):
    member_id: int
    baskets: int
    taken: bool


class NewUser(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    role: Role = "staff"
    display_name: str | None = Field(None, max_length=100)
    member_id: int | None = Field(None, ge=1)


class UserUpdate(BaseModel):
    email: str | None = Field(None, min_length=3, max_length=254)
    role: Role | None = None
    display_name: str | None = Field(None, max_length=100)
    member_id: int | None = Field(None, ge=1)
    active: bool | None = None


class AuditEntry(BaseModel):
    audit_id: int
    at: str
    user_id: int | None
    email: str | None
    action: str
    detail: str


# ---- data fixes (manager) ------------------------------------------------------
class RejectedRow(BaseModel):
    row_id: int
    line_no: int
    member_raw: str
    date_raw: str
    item_raw: str
    reason: str
    status: Literal["open", "fixed", "discarded"]
    transaction_id: int | None
    resolved_by: int | None
    resolved_at: str | None


class RejectedSummary(BaseModel):
    counts: dict[str, int]
    rows: list[RejectedRow]


class RejectedFix(NewBasketItem):
    """Corrected values for a rejected row (same rules as adding a line)."""


class SimilarItems(BaseModel):
    item_a: str
    item_b: str
    similarity: float
    baskets_a: int
    baskets_b: int
    suggested_target: str


class ItemMerge(BaseModel):
    source: str = Field(min_length=1, max_length=100)
    target: str = Field(min_length=1, max_length=100)


class MergeResult(BaseModel):
    source: str
    target: str
    lines_moved: int


# ---- deals ---------------------------------------------------------------------
DealKind = Literal["bundle", "slow_mover", "winback"]
DealStatus = Literal["active", "paused", "ended"]


class DealSuggestion(BaseModel):
    kind: DealKind
    trigger_item: str | None
    target_item: str
    discount_pct: int
    title: str
    co_baskets: int
    confidence: float
    lift: float
    est_reach: int
    est_extra_sales: float
    why: str


class NewDeal(BaseModel):
    kind: DealKind
    trigger_item: str | None = Field(None, max_length=100)
    target_item: str = Field(min_length=1, max_length=100)
    discount_pct: int = Field(ge=1, le=90)
    title: str | None = Field(None, max_length=120)
    est_reach: int = Field(0, ge=0)
    est_extra_sales: float = Field(0, ge=0)


class DealUpdate(BaseModel):
    status: DealStatus | None = None
    discount_pct: int | None = Field(None, ge=1, le=90)


class Deal(BaseModel):
    deal_id: int
    kind: DealKind
    trigger_item: str | None
    target_item: str
    discount_pct: int
    title: str
    status: DealStatus
    est_reach: int
    est_extra_sales: float
    created_by: int | None
    created_at: str


class MemberDeal(Deal):
    relevance: float
    reason: str


class MemberProfile(BaseModel):
    member_id: int
    baskets: int
    favourites: list[ItemFrequency]


# ---- store layout (manager) ---------------------------------------------------
class LayoutLink(BaseModel):
    item_a: str
    item_b: str
    co_baskets: int
    lift: float
    confidence_a_to_b: float
    confidence_b_to_a: float


class LayoutZone(BaseModel):
    zone: int
    items: list[str]
    links: list[LayoutLink]
    mean_lift: float
    reach_at_least: int


class Anchor(BaseModel):
    item: str
    baskets: int
    share: float


class LayoutReport(BaseModel):
    baskets: int
    items: int
    candidate_links: int
    items_in_zones: int
    pairs: list[LayoutLink]
    zones: list[LayoutZone]
    anchors: list[Anchor]
