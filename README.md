# Support triage agent: a forward-deployed engagement, end to end

An LLM support agent for **Northgate Outlets**, a fictional outlet shopping centre. It reads shopper messages from chat or SMS,
works out what each one needs, and then answers from centre policy, calls a live tool, asks a follow-up question, or hands off to a human.

The point of this repo is less the agent and more **how it was built**: discovery and success criteria first, a measurable
baseline, an eval harness, a held-out test set, and guardrails for the cases where a mistake is expensive.

```
$ python -m supportagent "kestrl sports timings on sunday?"
[store_info | neutral | tool_call | Kestrel Sports]
Kestrel Sports is in unit A12. Hours: Mon-Sat 10:00-21:00, Sun 11:00-19:00. Phone: +1-555-0112.

$ python -m supportagent "I can't find my son, he's 6, we were near Little Sprout Kids"
[lost_found | negative | escalate | Little Sprout Kids]
Please go to the nearest staff member or security officer right now. I've alerted our security team with your message.
```

## How it works

```mermaid
flowchart LR
    M[Shopper message] --> C{Triage classifier<br/>LLM, or rules fallback}
    C --> G[Safety guardrails<br/>deterministic overrides]
    G -->|answer_kb| R[BM25 retrieval over policies<br/>→ grounded LLM answer]
    G -->|tool_call| T[Store directory /<br/>gift card system]
    G -->|escalate| H[Human handoff<br/>urgent or normal queue + summary]
    G -->|clarify| Q[Follow-up question]
```

1. **Triage**: each message gets a category (8 classes), sentiment, route (4 classes), store name and gift card digits.
   The LLM classifier returns JSON, which is validated against the taxonomy. If the output is invalid or the API is down, the rules classifier takes over.
2. **Guardrails**: a deterministic layer runs after any classifier. Safety and "talk to a human" messages always escalate. Tool calls missing a
   required argument become a follow-up question instead of a failed call.
3. **Respond**: policy questions get answers grounded in the retrieved KB text, with sources. Tool results, handoffs and
   safety instructions use fixed templates, because those replies have to be exactly right.

## Results

Two labelled sets live in `data/eval/`: a **dev set** (42 cases, used while building) and a **held-out set**
(15 cases, never used for tuning).

| Run | Set | Escalation recall | Route acc. | Category acc. | Sentiment acc. | Retrieval hit@1 |
|---|---|---|---|---|---|---|
| Rules v1 | dev | 88.9% | 90.5% | 90.5% | 97.6% | 86.4% |
| Rules v2 (plural handling) | dev | 88.9% | 97.6% | 97.6% | 97.6% | 95.5% |
| **Rules v2** | **held-out** | **0.0%** | **33.3%** | **40.0%** | **66.7%** | **57.1%** |
| LLM classifier | dev | *run it: see below* | | | | |
| LLM classifier | held-out | *run it: see below* | | | | |

**What this shows:** after one round of fixes, the rules look excellent on the dev set and then miss every held-out
escalation: aggressive behaviour, sarcasm ("Brilliant, the escalator's broken again"), "connect me to customer service staff", and a double charge.
Hand-written rules fit the messages they were written against. That is why:

- the LLM classifier is the primary path, and the rules are the fallback;
- the guardrails are a safety floor, not the main defence;
- **escalation recall on held-out data** is the release-blocking metric (see `docs/discovery.md`).

Full reports with confusion matrices and every failure are in [`reports/`](reports/).

## Quickstart

```bash
git clone https://github.com/<you>/fde-support-agent && cd fde-support-agent
export PYTHONPATH=src            # or: pip install -e .

python -m supportagent "Is parking free?"          # rules mode, no API key needed
python -m supportagent                              # interactive chat
python -m pytest -q                                 # 13 tests
python evals/run_evals.py                           # writes reports/eval_rules.md
```

### With an LLM

Works with any OpenAI-compatible endpoint (OpenAI, Groq, OpenRouter, or a local Ollama model):

```bash
cp .env.example .env              # fill in one provider
set -a && source .env && set +a

python -m supportagent --provider llm --json "Oh great, ANOTHER 40 minute wait to get out of the parking lot."
python evals/run_evals.py --provider llm --tag llm-dev
python evals/run_evals.py --provider llm --tag llm-holdout --cases data/eval/holdout.jsonl
```

LLM runs also report call count, average latency and token usage, so you can compare cost and accuracy across models.

## Repo layout

```
docs/discovery.md      stakeholders, message audit, success criteria, routing policy
docs/decisions.md      design decisions and when to revisit them
data/kb/               centre policies (the RAG corpus)
data/stores.json       store directory + gift card records (mock backend)
data/eval/             dev set (42) and held-out set (15), hand-labelled
src/supportagent/
  classifiers.py       rules baseline, LLM classifier, guardrails
  agent.py             triage -> route -> respond
  retriever.py         dependency-free BM25
  tools.py             store directory and gift card tools
  llm.py               OpenAI-compatible client (stdlib only, retries, usage stats)
evals/run_evals.py     metrics, confusion matrix, failure tables -> reports/
tests/                 unit tests, including the LLM path with a fake client
.github/workflows/     CI: tests + eval, fails on new missed escalations
```

No third-party runtime dependencies: everything uses the Python standard library, so it runs on a locked-down client laptop.

## What I'd do next in a real engagement

- **Label more held-out data from production logs** (after PII redaction) and track metrics per release.
- **Embeddings or query expansion** for retrieval: "plug in my Tesla" doesn't match "electric vehicle charging" with BM25.
- **LLM-as-judge for answer faithfulness**: check that every KB answer is supported by its retrieved sources.
- **Shadow mode**: run the agent beside human agents for two weeks and compare routes before it replies to anyone.
- **A small HTTP service** (FastAPI) with request logging, so handoffs land in the client's ticketing system.
