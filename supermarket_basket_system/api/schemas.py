"""Response models. FastAPI validates outgoing data against these and lists
them in the OpenAPI docs, which gives the frontend a fixed contract."""

from datetime import date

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
