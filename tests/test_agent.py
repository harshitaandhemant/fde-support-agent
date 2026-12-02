import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from supportagent.agent import SupportAgent  # noqa: E402
from supportagent.classifiers import LLMClassifier, RulesClassifier  # noqa: E402
from supportagent.llm import parse_json_object  # noqa: E402
from supportagent.retriever import BM25Retriever  # noqa: E402
from supportagent.tools import StoreDirectory  # noqa: E402

DATA = ROOT / "data"


@pytest.fixture(scope="module")
def stores():
    return StoreDirectory.from_file(DATA / "stores.json")


@pytest.fixture(scope="module")
def agent():
    return SupportAgent.build("rules")


class FakeClient:
    """Stands in for ChatClient so LLM-path logic is tested without network calls."""

    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.calls = reply, error, 0

    def complete(self, messages, json_mode=False):
        self.calls += 1
        if self.error:
            raise self.error
        return self.reply


# --- tools -------------------------------------------------------------------

def test_brand_matching_handles_aliases_and_typos(stores):
    assert stores.match_brand("is velvet and vine open?") == "Velvet & Vine"
    assert stores.match_brand("kestrl sports hours") == "Kestrel Sports"
    assert stores.match_brand("where is the apple store") is None


def test_gift_card_lookup(stores):
    assert stores.check_gift_card("4417")["balance"] == 85.50
    assert stores.check_gift_card("0000") == {"ok": False, "error": "card_not_found", "last4": "0000"}


# --- retrieval ---------------------------------------------------------------

def test_retriever_finds_expected_doc():
    r = BM25Retriever.from_dir(DATA / "kb")
    assert r.search("do gift cards expire")[0].chunk.doc_id == "gift-cards"
    assert r.search("borrow a wheelchair")[0].chunk.doc_id == "parking-accessibility"


# --- routing & guardrails ----------------------------------------------------

def test_tool_route_for_specific_store(agent):
    r = agent.handle("What time does Kestrel Sports close today?")
    assert r.triage.route == "tool_call"
    assert r.tool_calls[0]["tool"] == "get_store_info"
    assert "A12" in r.reply


def test_frozen_gift_card_is_explained(agent):
    r = agent.handle("My gift card 2268 isn't working at checkout")
    assert "frozen" in r.reply


def test_gift_card_without_digits_asks_for_them(agent):
    r = agent.handle("what's my gift card balance")
    assert r.triage.route == "clarify"
    assert "last four digits" in r.reply


def test_lost_child_is_urgent(agent):
    r = agent.handle("I can't find my son, he's 6")
    assert r.triage.route == "escalate"
    assert r.handoff["queue"] == "urgent"
    assert "staff member or security" in r.reply


# --- LLM path (offline) ------------------------------------------------------

def test_llm_output_is_parsed_and_brand_normalised(stores):
    reply = json.dumps({"category": "store_info", "sentiment": "neutral", "route": "tool_call",
                        "brand": "kestrel", "gift_card_last4": None, "reason": "hours"})
    clf = LLMClassifier(FakeClient(reply), stores, RulesClassifier(stores))
    t = clf.classify("when does kestrel close")
    assert (t.route, t.brand, t.source) == ("tool_call", "Kestrel Sports", "llm")


def test_llm_hallucinated_store_is_dropped(stores):
    reply = json.dumps({"category": "store_info", "sentiment": "neutral", "route": "tool_call",
                        "brand": "MegaMart", "gift_card_last4": None, "reason": ""})
    t = LLMClassifier(FakeClient(reply), stores, RulesClassifier(stores)).classify("megamart hours?")
    assert t.brand is None
    assert t.route == "answer_kb"  # guardrail: no brand -> cannot call the store tool


def test_invalid_llm_output_falls_back_to_rules(stores):
    clf = LLMClassifier(FakeClient("sorry, I can't do that"), stores, RulesClassifier(stores))
    t = clf.classify("Is parking free?")
    assert t.source == "llm->rules-fallback"
    assert clf.fallbacks == 1
    assert t.category == "parking_access"


def test_unknown_label_falls_back(stores):
    reply = json.dumps({"category": "billing", "sentiment": "neutral", "route": "answer_kb"})
    t = LLMClassifier(FakeClient(reply), stores, RulesClassifier(stores)).classify("Is parking free?")
    assert t.source == "llm->rules-fallback"


def test_guardrail_overrides_llm_on_safety(stores):
    # Model wrongly says this is a calm KB question; guardrail must still escalate.
    reply = json.dumps({"category": "parking_access", "sentiment": "neutral", "route": "answer_kb",
                        "brand": None, "gift_card_last4": None, "reason": "parking"})
    t = LLMClassifier(FakeClient(reply), stores, RulesClassifier(stores)).classify(
        "Someone hit my car in Lot B and drove off")
    assert t.route == "escalate"


def test_parse_json_tolerates_fences():
    assert parse_json_object('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_object('Here you go: {"a": 2} thanks') == {"a": 2}
