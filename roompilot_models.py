"""Serializable contracts shared by RoomPilot agents and recovery handling."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ROLES = ("concierge", "analyst", "stylist", "scout", "budget", "reviewer", "visualizer", "cart", "recovery")
CATEGORIES = ("oven", "microwave", "sink")
STYLES = ("Warm minimal", "Matte black", "Stainless modern", "Coastal")


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def money_to_cents(value: object) -> int:
    """Never use binary floats for a quote or a cart total."""
    try:
        price = Decimal(str(value).replace("$", "").replace(",", "").strip())
        if not price.is_finite() or price <= 0 or price > 100000:
            raise ValueError("Price must be between $0.01 and $100,000.")
        return int((price * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, TypeError):
        raise ValueError("Enter a valid price.") from None


class Brief(BaseModel):
    style: str = Field(default="Warm minimal", min_length=1, max_length=120)
    budget_cents: int = Field(default=300000, ge=10000, le=10000000)
    categories: list[Literal["oven", "microwave", "sink"]] = Field(default_factory=lambda: list(CATEGORIES))
    notes: str = Field(default="Keep the room layout and cabinets.", max_length=1200)
    country: Literal["US"] = "US"

    @field_validator("categories")
    @classmethod
    def unique_categories(cls, value):
        if not value or len(value) != len(set(value)):
            raise ValueError("Select each appliance category once.")
        return value


class Product(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    category: Literal["oven", "microwave", "sink"]
    title: str = Field(min_length=3, max_length=240)
    retailer: str = Field(default="Retailer", max_length=100)
    source_url: str = Field(max_length=2000)
    image_url: str | None = Field(default=None, max_length=2000)
    price_cents: int | None = Field(default=None, gt=0, le=10000000)
    currency: Literal["USD"] = "USD"
    finish: str = Field(default="", max_length=100)
    reason: str = Field(default="", max_length=500)
    dimensions: str = Field(default="Not confirmed", max_length=300)
    verification: Literal["page_verified", "search_quote", "price_unavailable"] = "price_unavailable"
    checked_at: str = Field(default_factory=utcnow)


class Job(BaseModel):
    id: str
    owner: str
    brief: Brief = Field(default_factory=Brief)
    image_ref: dict = Field(default_factory=dict)
    status: str = "intake"
    room: dict = Field(default_factory=dict)
    design_brief: dict = Field(default_factory=dict)
    products: list[Product] = Field(default_factory=list)
    selected_ids: list[str] = Field(default_factory=list)
    selection_locked: bool = False
    review: dict = Field(default_factory=dict)
    preview: dict = Field(default_factory=dict)
    cart: dict = Field(default_factory=dict)
    payment_demo: dict = Field(default_factory=dict)
    errors: list[dict] = Field(default_factory=list)
    events: list[dict] = Field(default_factory=list)
    usage: dict[str, int] = Field(default_factory=dict)
    processed: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=utcnow)

    def chosen(self) -> list[Product]:
        ids = set(self.selected_ids)
        return [p for p in self.products if p.id in ids]

    def fingerprint(self) -> str:
        value = {"brief": self.brief.model_dump(), "products": [p.model_dump() for p in sorted(self.chosen(), key=lambda p: p.id)]}
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:24]

    def record(self, role: str, message: str, level: str = "info"):
        self.events.append({"at": utcnow(), "role": role, "message": message, "level": level})
        self.events = self.events[-70:]

    def invalidate_selection(self):
        self.preview = {}
        self.cart = {}
        self.payment_demo = {}
        self.review = {}
        self.selection_locked = False


class RoomPilotError(Exception):
    def __init__(self, code: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.code, self.message, self.retryable = code, message, retryable
