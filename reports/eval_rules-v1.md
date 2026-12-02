# Eval report: `rules-v1`

42 labelled cases from `data/eval/cases.jsonl`. Run time 0.01s.

## Headline metrics

| Metric | Value |
|---|---|
| Escalation recall (must-reach-a-human) | **88.9%** |
| Escalation precision | 100.0% |
| Route accuracy | **90.5%** |
| Category accuracy | 90.5% |
| Category macro-F1 | 91.2% |
| Sentiment accuracy | 97.6% |
| Brand extraction accuracy | 100.0% |
| Retrieval hit@1 / hit@3 (22 KB questions) | 86.4% / 95.5% |
| LLM fallbacks to rules | 0 |

## Route confusion (rows = gold, columns = predicted)

| gold \ pred | answer_kb | tool_call | escalate | clarify |
|---|---|---|---|---|
| answer_kb | 20 | 0 | 0 | 2 |
| tool_call | 0 | 7 | 0 | 1 |
| escalate | 1 | 0 | 8 | 0 |
| clarify | 0 | 0 | 0 | 3 |

## Category F1

| Category | F1 |
|---|---|
| other | 72.7% |
| parking_access | 80.0% |
| gift_cards | 90.9% |
| complaint | 92.3% |
| store_info | 93.3% |
| returns_refunds | 100.0% |
| promotions | 100.0% |
| lost_found | 100.0% |

## Failures (4)

| id | message | wrong fields (gold → pred) |
|---|---|---|
| c14 | Do your gift cards expire? | category: gift_cards → other; route: answer_kb → clarify |
| c28 | Are dogs allowed inside the outlet? | category: parking_access → other; route: answer_kb → clarify |
| c38 | Oh great, ANOTHER 40 minute wait to get out of the parking lot. Fantastic planning. | category: complaint → parking_access; sentiment: negative → positive; route: escalate → answer_kb |
| c39 | kestrl sports timings on sunday? | category: store_info → other; route: tool_call → clarify |

## Retrieval misses at rank 1 (3)

| id | message | expected | retrieved (top 3) |
|---|---|---|---|
| c09 | How long does a refund take to show on my card? | returns-refunds | deals-vip, gift-cards, returns-refunds |
| c27 | Can I borrow a wheelchair for my mother? | parking-accessibility | - |
| c28 | Are dogs allowed inside the outlet? | parking-accessibility | lost-and-found, returns-refunds, parking-accessibility |
