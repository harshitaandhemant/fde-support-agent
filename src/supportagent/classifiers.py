"""Triage classifiers: a rules baseline and an LLM classifier.

The rules classifier is the baseline every LLM change is measured against, and
the fallback when the LLM is down or returns invalid output. Safety guardrails
run after *both* classifiers, so a model mistake can never stop an urgent
message (lost child, injury, legal threat) from reaching a human.
"""

from __future__ import annotations

import json
import re
from typing import Protocol

from .llm import ChatClient, parse_json_object
from .schema import CATEGORIES, ROUTES, SENTIMENTS, Triage
from .tools import StoreDirectory

LAST4 = re.compile(r"\b(\d{4})\b")

HUMAN_REQUEST = ("real person", "human", "talk to someone", "speak to someone", "manager", "live agent")
SAFETY = (
    "can't find my son", "can't find my daughter", "cant find my son", "cant find my daughter",
    "lost child", "lost my child", "lost my kid", "hurt", "injur", "slipped", "bleeding", "ambulance",
    "hit my car", "stolen", "stole", "police", "sue", "lawyer", "legal action",
)
NEGATIVE = (
    "rude", "worst", "filthy", "dirty", "ridiculous", "terrible", "awful", "angry", "disgusting",
    "refused", "not working", "isn't working", "doesn't work", "unacceptable", "hurt", "sue",
    "can't find", "hit my car", "drove off", "never again",
)
COMPLAINT_MARKERS = ("rude", "worst", "filthy", "dirty", "ridiculous", "refused", "unacceptable", "do something", "never again")
POSITIVE = ("love", "great", "thanks", "thank you", "helpful", "amazing", "awesome", "saved", "excellent")

KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("gift_cards", ("gift card", "giftcard")),
    ("returns_refunds", ("return", "refund", "store credit", "exchange")),
    ("promotions", ("coupon", "vip", "sale", "discount", "promo", "deal", "black friday")),
    ("lost_found", ("lost", "left my", "forgot my", "can't find", "cant find")),
    ("parking_access", ("parking", "park ", "ev", "charge my", "charging", "wheelchair", "scooter",
                        "dog", "pet", "shuttle", "train", "bus", "accessible")),
    ("store_info", ("hours", "open", "close", "timing", "time does", "where is", "located",
                    "phone", "number", "location", "christmas")),
]


def _has(text: str, terms: tuple[str, ...]) -> bool:
    # v2: allow plural suffixes ("gift cards", "dogs", "timings"); see reports/eval_rules-v1.md
    return any(re.search(r"(?<![a-z])" + re.escape(t.strip()) + r"(?:s|es)?(?![a-z])", text) for t in terms)


def detect_sentiment(low: str) -> str:
    if _has(low, NEGATIVE):
        return "negative"
    if _has(low, POSITIVE):
        return "positive"
    return "neutral"


def apply_guardrails(t: Triage, message: str) -> Triage:
    """Deterministic overrides that hold regardless of which classifier ran."""
    low = message.lower()
    if _has(low, SAFETY) or _has(low, HUMAN_REQUEST):
        if t.route != "escalate":
            t.reason = (t.reason + " | guardrail: safety/human-request -> escalate").strip(" |")
        t.route = "escalate"
    # A tool call without its required argument cannot succeed; ask instead.
    if t.route == "tool_call" and t.category == "gift_cards" and not t.gift_card_last4:
        t.route = "clarify"
    if t.route == "tool_call" and t.category == "store_info" and not t.brand:
        t.route = "answer_kb"
    return t


class Classifier(Protocol):
    name: str

    def classify(self, message: str) -> Triage: ...


class RulesClassifier:
    name = "rules"

    def __init__(self, stores: StoreDirectory):
        self.stores = stores

    def classify(self, message: str) -> Triage:
        low = message.lower()
        brand = self.stores.match_brand(message)
        m = LAST4.search(message)
        last4 = m.group(1) if m else None
        sentiment = detect_sentiment(low)

        category = "other"
        for cat, terms in KEYWORDS:
            if _has(low, terms):
                category = cat
                break
        if sentiment == "negative" and _has(low, COMPLAINT_MARKERS):
            category = "complaint"
        if _has(low, SAFETY) and category not in ("lost_found",):
            category = "complaint"

        if category == "complaint" or _has(low, HUMAN_REQUEST):
            route = "escalate"
        elif category == "store_info" and brand:
            route = "tool_call"
        elif category == "gift_cards" and (last4 or _has(low, ("balance", "not working", "isn't working"))):
            route = "tool_call"  # guardrail turns this into "clarify" if digits are missing
        elif category == "other":
            route = "clarify"
        else:
            route = "answer_kb"

        t = Triage(category=category, sentiment=sentiment, route=route, brand=brand,
                   gift_card_last4=last4 if category == "gift_cards" else None,
                   reason="keyword rules", source=self.name)
        return apply_guardrails(t, message).validate()


SYSTEM_PROMPT = """You triage customer messages for Northgate Outlets, an outlet shopping centre.
Return ONLY a JSON object with these keys:
  category: one of {categories}
  sentiment: one of {sentiments}
  route: one of {routes}
  brand: the store name exactly as listed below, or null
  gift_card_last4: 4-digit string if the customer gives gift card digits, else null
  reason: one short sentence explaining the route

Stores in the centre: {brands}

Category guide:
- store_info: opening hours, location, phone of the centre or a specific store
- returns_refunds: return policy or refund timing questions (not angry disputes)
- gift_cards: balance, expiry, replacement, gift card not working
- promotions: VIP club, coupons, sales, student discounts
- lost_found: lost items or lost people
- parking_access: parking, EV charging, wheelchairs, pets, shuttles
- complaint: the customer is unhappy and wants something fixed (rude staff, refused return, dirty facilities, accidents, damage)
- other: greetings, praise, out-of-scope questions, requests for a human

Routing policy:
- escalate: complaints; any safety issue (lost child, injury, accident, theft); legal threats; explicit requests for a human
- tool_call: hours/location/phone of a SPECIFIC store, or gift card balance/status when 4 digits are given
- clarify: greetings, praise, out-of-scope questions, or too vague to act on
- answer_kb: everything else answerable from centre policies
Watch for sarcasm: "oh great, another delay" is negative.
"""

FEW_SHOT = [
    ("Does Pocket Pantry open before 9 on weekdays?",
     {"category": "store_info", "sentiment": "neutral", "route": "tool_call", "brand": "Pocket Pantry",
      "gift_card_last4": None, "reason": "Hours for a specific store need the directory tool."}),
    ("Wow, love waiting 20 minutes for guest services. Super efficient.",
     {"category": "complaint", "sentiment": "negative", "route": "escalate", "brand": None,
      "gift_card_last4": None, "reason": "Sarcastic complaint about service needs a human."}),
    ("Do you validate parking?",
     {"category": "parking_access", "sentiment": "neutral", "route": "answer_kb", "brand": None,
      "gift_card_last4": None, "reason": "Parking policy is in the knowledge base."}),
]


class LLMClassifier:
    name = "llm"

    def __init__(self, client: ChatClient, stores: StoreDirectory, fallback: RulesClassifier):
        self.client = client
        self.stores = stores
        self.fallback = fallback
        self.fallbacks = 0
        self.system = SYSTEM_PROMPT.format(
            categories=", ".join(CATEGORIES), sentiments=", ".join(SENTIMENTS),
            routes=", ".join(ROUTES), brands=", ".join(stores.brands),
        )

    def _messages(self, message: str) -> list[dict[str, str]]:
        msgs = [{"role": "system", "content": self.system}]
        for user, out in FEW_SHOT:
            msgs.append({"role": "user", "content": user})
            msgs.append({"role": "assistant", "content": json.dumps(out)})
        msgs.append({"role": "user", "content": message})
        return msgs

    def classify(self, message: str) -> Triage:
        try:
            raw = self.client.complete(self._messages(message), json_mode=True)
            data = parse_json_object(raw)
            brand = data.get("brand")
            if brand:  # normalise to the canonical directory name, drop hallucinated stores
                brand = self.stores.match_brand(brand)
            last4 = data.get("gift_card_last4")
            last4 = str(last4) if last4 and re.fullmatch(r"\d{4}", str(last4)) else None
            t = Triage(
                category=data["category"], sentiment=data["sentiment"], route=data["route"],
                brand=brand, gift_card_last4=last4, reason=str(data.get("reason", "")), source=self.name,
            ).validate()
        except Exception as e:  # invalid JSON, unknown label, network error...
            self.fallbacks += 1
            t = self.fallback.classify(message)
            t.source = "llm->rules-fallback"
            t.reason = f"fallback: {type(e).__name__}"
        return apply_guardrails(t, message).validate()
