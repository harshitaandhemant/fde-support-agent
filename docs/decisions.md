# Design decisions

Short records of the choices that shaped the system, and what would make me revisit each one.

### 1. Rules baseline first, LLM second
**Decision:** Build a keyword classifier before any LLM prompt.
**Why:** It gives a number to beat, a fallback when the LLM fails, and makes it obvious where the hard cases are.
**Result:** It scored 97.6% route accuracy on the dev set but only 33.3% on a held-out set, with 0% escalation
recall. The rules overfit to the messages I had seen. That gap is the business case for the LLM classifier.

### 2. Safety guardrails run after every classifier
**Decision:** A deterministic layer escalates any message with safety or human-request keywords, whatever the classifier said.
**Why:** The security lead's requirement is "every time", and no model is 100%. The guardrail is cheap insurance.
**Limitation:** Keywords miss paraphrases ("a man is being aggressive"), as the held-out set shows. The guardrail is a floor, not the main defence.

### 3. Deterministic replies for tools and handoffs
**Decision:** The LLM writes free-text answers only for knowledge-base questions. Tool results, escalation messages and safety instructions use fixed templates.
**Why:** A gift card balance or a lost-child instruction must be exactly right. Templates make those replies auditable.

### 4. BM25 instead of embeddings
**Decision:** Pure-Python BM25 over paragraph chunks.
**Why:** Six short FAQ documents; no vector DB for IT to run; fully explainable rankings.
**Revisit when:** the KB grows past a few hundred chunks, or retrieval misses come from vocabulary gaps
("plug in my Tesla" vs "electric vehicle charging"), which the held-out set already shows.

### 5. Any OpenAI-compatible endpoint, standard library only
**Decision:** One HTTP client for the `/chat/completions` API, configured by environment variables.
**Why:** Procurement had not picked a vendor. This runs against OpenAI, Groq, OpenRouter, or a local Ollama model with no code change and no dependencies to install.

### 6. Validate everything the model returns
**Decision:** Model output is parsed as JSON, labels are checked against the taxonomy, store names are normalised
against the directory, and gift card digits are regex-checked. Anything invalid falls back to the rules classifier and is counted.
**Why:** A hallucinated store name must never reach the directory tool, and malformed output must never crash a conversation.
