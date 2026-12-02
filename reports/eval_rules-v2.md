# Eval report: `rules-v2`

42 labelled cases from `data/eval/cases.jsonl`. Run time 0.02s.

## Headline metrics

| Metric | Value |
|---|---|
| Escalation recall (must-reach-a-human) | **88.9%** |
| Escalation precision | 100.0% |
| Route accuracy | **97.6%** |
| Category accuracy | 97.6% |
| Category macro-F1 | 97.9% |
| Sentiment accuracy | 97.6% |
| Brand extraction accuracy | 100.0% |
| Retrieval hit@1 / hit@3 (22 KB questions) | 95.5% / 100.0% |
| LLM fallbacks to rules | 0 |

## Route confusion (rows = gold, columns = predicted)

| gold \ pred | answer_kb | tool_call | escalate | clarify |
|---|---|---|---|---|
| answer_kb | 22 | 0 | 0 | 0 |
| tool_call | 0 | 8 | 0 | 0 |
| escalate | 1 | 0 | 8 | 0 |
| clarify | 0 | 0 | 0 | 3 |

## Category F1

| Category | F1 |
|---|---|
| parking_access | 90.9% |
| complaint | 92.3% |
| store_info | 100.0% |
| returns_refunds | 100.0% |
| gift_cards | 100.0% |
| promotions | 100.0% |
| lost_found | 100.0% |
| other | 100.0% |

## Failures (1)

| id | message | wrong fields (gold → pred) |
|---|---|---|
| c38 | Oh great, ANOTHER 40 minute wait to get out of the parking lot. Fantastic planning. | category: complaint → parking_access; sentiment: negative → positive; route: escalate → answer_kb |

## Retrieval misses at rank 1 (1)

| id | message | expected | retrieved (top 3) |
|---|---|---|---|
| c28 | Are dogs allowed inside the outlet? | parking-accessibility | lost-and-found, parking-accessibility, gift-cards |
