"""Response models. FastAPI validates outgoing data against these and lists
them in the OpenAPI docs, which gives the frontend a fixed contract."""

from pydantic import BaseModel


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
