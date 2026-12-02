"""Tools the agent can call for live data.

In a real engagement these wrap the client's store directory API and gift-card
processor. Here they read data/stores.json so the project runs offline. The
interfaces (inputs, outputs, error shapes) are what matter: the agent never
sees raw backend responses, only these normalised dicts.
"""

from __future__ import annotations

import difflib
import json
from pathlib import Path
from typing import Any


class StoreDirectory:
    def __init__(self, data: dict[str, Any]):
        self._stores = data["stores"]
        self._cards = data.get("gift_cards", {})
        self._names: dict[str, str] = {}
        for s in self._stores:
            self._names[s["brand"].lower()] = s["brand"]
            for a in s.get("aliases", []):
                self._names[a.lower()] = s["brand"]

    @classmethod
    def from_file(cls, path: str | Path) -> "StoreDirectory":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    @property
    def brands(self) -> list[str]:
        return [s["brand"] for s in self._stores]

    def match_brand(self, text: str) -> str | None:
        """Find a brand mentioned in free text. Tolerates small typos ("kestrl")."""
        low = text.lower()
        # Longest names first so "velvet and vine" wins over "velvet".
        for name in sorted(self._names, key=len, reverse=True):
            if name in low:
                return self._names[name]
        words = [w.strip("?,.!'") for w in low.split()]
        for w in words:
            if len(w) < 5:
                continue
            close = difflib.get_close_matches(w, list(self._names), n=1, cutoff=0.85)
            if close:
                return self._names[close[0]]
        return None

    # --- tools exposed to the agent -------------------------------------------------

    def get_store_info(self, brand: str) -> dict[str, Any]:
        canonical = self._names.get(brand.lower()) or self.match_brand(brand)
        for s in self._stores:
            if s["brand"] == canonical:
                return {
                    "ok": True,
                    "brand": s["brand"],
                    "unit": s["unit"],
                    "phone": s["phone"],
                    "hours": s["hours"],
                }
        return {"ok": False, "error": "store_not_found", "brand": brand}

    def check_gift_card(self, last4: str) -> dict[str, Any]:
        card = self._cards.get(str(last4))
        if card is None:
            return {"ok": False, "error": "card_not_found", "last4": last4}
        return {"ok": True, "last4": last4, **card}


TOOL_SPECS = [
    {
        "name": "get_store_info",
        "description": "Look up unit number, phone and opening hours for one store in the centre.",
        "parameters": {"brand": "string, store or brand name"},
    },
    {
        "name": "check_gift_card",
        "description": "Look up balance and status of a centre gift card by its last four digits.",
        "parameters": {"last4": "string, exactly 4 digits"},
    },
]
