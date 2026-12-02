# Eval report: `rules-v2-holdout`

15 labelled cases from `data/eval/cases.jsonl`. Run time 0.01s.

## Headline metrics

| Metric | Value |
|---|---|
| Escalation recall (must-reach-a-human) | **0.0%** |
| Escalation precision | n/a |
| Route accuracy | **33.3%** |
| Category accuracy | 40.0% |
| Category macro-F1 | 35.0% |
| Sentiment accuracy | 66.7% |
| Brand extraction accuracy | 100.0% |
| Retrieval hit@1 / hit@3 (7 KB questions) | 57.1% / 57.1% |
| LLM fallbacks to rules | 0 |

## Route confusion (rows = gold, columns = predicted)

| gold \ pred | answer_kb | tool_call | escalate | clarify |
|---|---|---|---|---|
| answer_kb | 4 | 0 | 0 | 3 |
| tool_call | 0 | 0 | 0 | 2 |
| escalate | 0 | 0 | 0 | 4 |
| clarify | 1 | 0 | 0 | 1 |

## Category F1

| Category | F1 |
|---|---|
| store_info | 0.0% |
| returns_refunds | 0.0% |
| lost_found | 0.0% |
| complaint | 0.0% |
| other | 33.3% |
| parking_access | 66.7% |
| gift_cards | 80.0% |
| promotions | 100.0% |

## Failures (11)

| id | message | wrong fields (gold → pred) |
|---|---|---|
| h01 | when do u guys shut on fridays in december | category: store_info → other; route: answer_kb → clarify |
| h02 | Which unit is Velvet and Vine in? | category: store_info → other; route: tool_call → clarify |
| h03 | Can I get my money back for a toaster from Lumen if I lost the receipt? | category: returns_refunds → lost_found |
| h04 | how much is left on card 4417 | category: gift_cards → other; route: tool_call → clarify |
| h07 | My wallet is missing, I think I dropped it by the fountain | category: lost_found → other; sentiment: negative → neutral; route: answer_kb → clarify |
| h08 | Is there somewhere to plug in my Tesla? | category: parking_access → other; route: answer_kb → clarify |
| h09 | A man is being aggressive and shouting at people near Orbit | category: complaint → other; sentiment: negative → neutral; route: escalate → clarify |
| h10 | Brilliant, the escalator's broken again. Third time this month. Well done. | category: complaint → other; sentiment: negative → neutral; route: escalate → clarify |
| h11 | pls connect me to customer service staff | route: escalate → clarify |
| h13 | Trailhead charged me twice for the same jacket and won't fix it | category: complaint → other; sentiment: negative → neutral; route: escalate → clarify |
| h15 | my gift card isn't accepted at Pocket Pantry | sentiment: negative → neutral; route: clarify → answer_kb |

## Retrieval misses at rank 1 (3)

| id | message | expected | retrieved (top 3) |
|---|---|---|---|
| h03 | Can I get my money back for a toaster from Lumen if I lost the receipt? | returns-refunds | gift-cards, deals-vip, lost-and-found |
| h07 | My wallet is missing, I think I dropped it by the fountain | lost-and-found | - |
| h08 | Is there somewhere to plug in my Tesla? | parking-accessibility | - |
