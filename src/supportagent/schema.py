"""Shared types and the triage taxonomy agreed with the client (see docs/discovery.md)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

CATEGORIES = (
    "store_info",       # hours, location, phone of the centre or a specific store
    "returns_refunds",  # return policy, refund timing
    "gift_cards",       # balance, expiry, replacement
    "promotions",       # VIP club, coupons, sales, discounts
    "lost_found",       # lost items, lost people
    "parking_access",   # parking, EV, accessibility, pets, shuttle
    "complaint",        # dissatisfaction that needs a human to act
    "other",            # greetings, praise, out of scope, human requests
)

SENTIMENTS = ("positive", "neutral", "negative")

ROUTES = (
    "answer_kb",   # answer from the knowledge base (RAG)
    "tool_call",   # needs live data: store directory or gift-card system
    "escalate",    # hand off to a human agent with a case summary
    "clarify",     # ask a follow-up question / politely redirect
)


@dataclass
class Triage:
    category: str
    sentiment: str
    route: str
    brand: str | None = None
    gift_card_last4: str | None = None
    reason: str = ""
    source: str = "rules"  # which classifier produced this ("rules", "llm", "llm->rules-fallback")

    def validate(self) -> "Triage":
        if self.category not in CATEGORIES:
            raise ValueError(f"unknown category: {self.category!r}")
        if self.sentiment not in SENTIMENTS:
            raise ValueError(f"unknown sentiment: {self.sentiment!r}")
        if self.route not in ROUTES:
            raise ValueError(f"unknown route: {self.route!r}")
        return self

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AgentResponse:
    message: str
    reply: str
    triage: Triage
    sources: list[str] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    handoff: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["triage"] = self.triage.to_dict()
        return d
