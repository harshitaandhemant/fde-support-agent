"""The support agent: triage -> route -> respond.

Design choice: the LLM is used where language understanding pays off (triage and
writing grounded answers). Tool results, handoffs and safety messages are
formatted deterministically, because those are the replies where a wrong word
costs the client most.
"""

from __future__ import annotations

from pathlib import Path

from .classifiers import SAFETY, Classifier, LLMClassifier, RulesClassifier, _has
from .llm import ChatClient, LLMConfig
from .retriever import BM25Retriever
from .schema import AgentResponse, Triage
from .tools import StoreDirectory

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"

ANSWER_PROMPT = """You are the Northgate Outlets support assistant. Answer the customer using ONLY the
context below. Keep it to 2-3 friendly sentences. If the context does not answer the question,
say you are not sure and suggest visiting guest services. Do not invent prices, dates or policies.

Context:
{context}
"""


class SupportAgent:
    def __init__(self, classifier: Classifier, retriever: BM25Retriever, stores: StoreDirectory,
                 writer: ChatClient | None = None):
        self.classifier = classifier
        self.retriever = retriever
        self.stores = stores
        self.writer = writer  # optional LLM for answer generation

    @classmethod
    def build(cls, provider: str = "rules") -> "SupportAgent":
        stores = StoreDirectory.from_file(DATA / "stores.json")
        retriever = BM25Retriever.from_dir(DATA / "kb")
        rules = RulesClassifier(stores)
        if provider == "rules":
            return cls(rules, retriever, stores)
        if provider == "llm":
            client = ChatClient(LLMConfig.from_env())
            return cls(LLMClassifier(client, stores, rules), retriever, stores, writer=client)
        raise ValueError(f"unknown provider {provider!r}")

    # ------------------------------------------------------------------

    def handle(self, message: str) -> AgentResponse:
        t = self.classifier.classify(message)
        handler = {
            "answer_kb": self._answer_kb,
            "tool_call": self._tool_call,
            "escalate": self._escalate,
            "clarify": self._clarify,
        }[t.route]
        return handler(message, t)

    def _answer_kb(self, message: str, t: Triage) -> AgentResponse:
        query = message if not t.brand else f"{message} {t.category.replace('_', ' ')}"
        hits = self.retriever.search(query, k=3)
        sources = list(dict.fromkeys(h.chunk.doc_id for h in hits))
        if not hits:
            reply = "I'm not sure about that one. Guest services near Entrance A can help in person."
        elif self.writer is not None:
            context = "\n\n".join(f"[{h.chunk.doc_id}] {h.chunk.text}" for h in hits)
            try:
                reply = self.writer.complete([
                    {"role": "system", "content": ANSWER_PROMPT.format(context=context)},
                    {"role": "user", "content": message},
                ]).strip()
            except Exception:
                reply = hits[0].chunk.text
        else:
            reply = hits[0].chunk.text
        return AgentResponse(message, reply, t, sources=sources)

    def _tool_call(self, message: str, t: Triage) -> AgentResponse:
        if t.category == "gift_cards" and t.gift_card_last4:
            result = self.stores.check_gift_card(t.gift_card_last4)
            call = {"tool": "check_gift_card", "args": {"last4": t.gift_card_last4}, "result": result}
            if not result["ok"]:
                reply = (f"I couldn't find a gift card ending {t.gift_card_last4}. "
                         "Please double-check the digits or visit guest services.")
            elif result["status"] != "active":
                reply = (f"The card ending {t.gift_card_last4} is currently {result['status']}, so it can't be "
                         "used at checkout. Guest services can unlock it with your receipt and photo ID.")
            else:
                reply = f"Your gift card ending {t.gift_card_last4} has a balance of ${result['balance']:.2f}."
            return AgentResponse(message, reply, t, tool_calls=[call])

        result = self.stores.get_store_info(t.brand or "")
        call = {"tool": "get_store_info", "args": {"brand": t.brand}, "result": result}
        if not result["ok"]:
            reply = "I couldn't find that store in our directory. Could you check the name?"
        else:
            h = result["hours"]
            reply = (f"{result['brand']} is in unit {result['unit']}. Hours: Mon-Sat {h['mon_sat']}, "
                     f"Sun {h['sun']}. Phone: {result['phone']}.")
        return AgentResponse(message, reply, t, tool_calls=[call])

    def _escalate(self, message: str, t: Triage) -> AgentResponse:
        urgent = _has(message.lower(), SAFETY)
        handoff = {
            "queue": "urgent" if urgent else "guest_services",
            "category": t.category,
            "brand": t.brand,
            "sentiment": t.sentiment,
            "summary": message[:280],
        }
        if t.category == "lost_found" and urgent:
            reply = ("Please go to the nearest staff member or security officer right now. "
                     "I've alerted our security team with your message.")
        elif urgent:
            reply = ("I'm sorry this happened. I've flagged it as urgent and a team member will contact you "
                     "shortly. If anyone is hurt or in danger, please call emergency services.")
        else:
            reply = ("I'm sorry about this. I've passed your message to our guest services team, "
                     "who will follow up with you directly.")
        return AgentResponse(message, reply, t, handoff=handoff)

    def _clarify(self, message: str, t: Triage) -> AgentResponse:
        if t.sentiment == "positive":
            reply = "Thank you, that's lovely to hear! I'll pass it on to the team. Anything else I can help with?"
        elif t.category == "gift_cards":
            reply = "Happy to check that. What are the last four digits of your gift card?"
        elif len(message.split()) <= 3:
            reply = "Hi! I can help with store hours, returns, gift cards, deals, parking and lost items. What do you need?"
        else:
            reply = ("I can only help with questions about Northgate Outlets, like stores, hours, gift cards, "
                     "deals and parking. Is there something there I can help with?")
        return AgentResponse(message, reply, t)
