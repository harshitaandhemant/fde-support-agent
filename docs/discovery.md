# Discovery notes: Northgate Outlets support assistant

*Northgate Outlets is a fictional client. This document shows how I scope a forward-deployed engagement before writing code.*

## The ask

Northgate's guest-services team answers shopper messages from web chat and SMS. Volume peaks during
holiday sales, and response times slip from minutes to hours. They want an assistant that handles
routine questions and sends everything else to a human, with context attached.

## Who I talked to (and what each cared about)

| Stakeholder | What they need |
|---|---|
| Head of guest services | Fewer routine tickets; no angry customer stuck talking to a bot |
| Security lead | Lost children, injuries and incidents reach staff immediately, every time |
| Marketing (VIP Club) | Promotions answered accurately; never invent a discount |
| IT | No new infrastructure to babysit; works with whichever LLM vendor procurement approves |

## Message audit

I sampled and hand-labelled real-looking messages. They fall into eight categories:
store info, returns and refunds, gift cards, promotions, lost and found, parking and access,
complaints, and other. Three things stood out:

1. Many questions are about **one specific store** (hours, unit, phone). These need live directory data, not a FAQ.
2. **Gift card** questions split into policy questions (answerable from FAQ) and balance lookups (need the card system).
3. A small share of messages are **urgent or emotional**. They are rare, but they are where the client's reputation is at stake.

## Success criteria (agreed before building)

| Priority | Criterion | Target |
|---|---|---|
| 1 | Escalation recall: messages that need a human reach one | 100% on the eval set; any miss blocks release |
| 2 | Route accuracy | ≥ 90% |
| 3 | Answers grounded in centre policy, never invented | Spot-check: 0 invented policies |
| 4 | Tool calls only with valid arguments | 0 failed tool calls caused by missing arguments |
| 5 | Works offline / degrades safely if the LLM is down | Rules fallback, tested |

## Out of scope for v1

Processing refunds, changing gift card status, and multilingual support. These need write access to client
systems and sign-off from their legal team.

## Routing policy

| Route | When |
|---|---|
| `escalate` | Complaints, safety issues (lost child, injury, accident, theft), legal threats, explicit requests for a human |
| `tool_call` | Hours/location/phone for a *specific* store; gift card balance/status when 4 digits are given |
| `clarify` | Greetings, praise, out-of-scope questions, or missing information (e.g. gift card digits) |
| `answer_kb` | Everything else answerable from centre policies |
