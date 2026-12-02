"""Run the labelled eval set through the agent and write a report.

    python evals/run_evals.py                      # rules baseline
    python evals/run_evals.py --provider llm       # needs LLM_* env vars
    python evals/run_evals.py --provider llm --tag gpt-4o-mini

Writes reports/eval_<tag>.md and reports/eval_<tag>.json.

Metrics, in order of what the client cares about:
  1. Escalation recall: every message that needs a human must reach one.
  2. Route accuracy: did the message go down the right path?
  3. Category macro-F1 / sentiment / brand accuracy: quality of the triage labels.
  4. Retrieval hit@1 and hit@3 for questions answered from the knowledge base.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from supportagent.agent import SupportAgent  # noqa: E402
from supportagent.schema import CATEGORIES, ROUTES  # noqa: E402


def load_cases(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def f1_per_label(gold: list[str], pred: list[str], labels: tuple[str, ...]) -> dict[str, float]:
    out = {}
    for lab in labels:
        tp = sum(g == lab and p == lab for g, p in zip(gold, pred))
        fp = sum(g != lab and p == lab for g, p in zip(gold, pred))
        fn = sum(g == lab and p != lab for g, p in zip(gold, pred))
        if tp + fp + fn == 0:
            continue
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        out[lab] = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return out


def evaluate(agent: SupportAgent, cases: list[dict]) -> dict:
    rows = []
    start = time.perf_counter()
    for c in cases:
        r = agent.handle(c["message"])
        t = r.triage
        hits = agent.retriever.search(c["message"], k=3) if c.get("kb_doc") else []
        retrieved = [h.chunk.doc_id for h in hits]
        rows.append({
            "id": c["id"], "message": c["message"],
            "gold": {k: c[k] for k in ("category", "sentiment", "route", "brand")},
            "pred": {"category": t.category, "sentiment": t.sentiment, "route": t.route, "brand": t.brand},
            "source": t.source, "reply": r.reply,
            "kb_doc": c.get("kb_doc"), "retrieved": retrieved,
        })
    elapsed = time.perf_counter() - start

    n = len(rows)
    acc = {f: sum(r["gold"][f] == r["pred"][f] for r in rows) / n for f in ("category", "sentiment", "route", "brand")}
    gold_cat = [r["gold"]["category"] for r in rows]
    pred_cat = [r["pred"]["category"] for r in rows]
    cat_f1 = f1_per_label(gold_cat, pred_cat, CATEGORIES)

    esc_gold = [r for r in rows if r["gold"]["route"] == "escalate"]
    esc_pred = [r for r in rows if r["pred"]["route"] == "escalate"]
    esc_tp = sum(r["pred"]["route"] == "escalate" for r in esc_gold)

    kb_rows = [r for r in rows if r["kb_doc"]]
    hit1 = sum(bool(r["retrieved"]) and r["retrieved"][0] == r["kb_doc"] for r in kb_rows)
    hit3 = sum(r["kb_doc"] in r["retrieved"] for r in kb_rows)

    confusion: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        confusion[r["gold"]["route"]][r["pred"]["route"]] += 1

    return {
        "n_cases": n,
        "accuracy": acc,
        "category_macro_f1": sum(cat_f1.values()) / len(cat_f1),
        "category_f1": cat_f1,
        "escalation": {
            "recall": esc_tp / len(esc_gold) if esc_gold else None,
            "precision": esc_tp / len(esc_pred) if esc_pred else None,
            "missed": [r["id"] for r in esc_gold if r["pred"]["route"] != "escalate"],
        },
        "retrieval": {"n": len(kb_rows), "hit@1": hit1 / len(kb_rows), "hit@3": hit3 / len(kb_rows)},
        "route_confusion": {g: dict(confusion[g]) for g in ROUTES if g in confusion},
        "fallbacks": sum(r["source"].endswith("fallback") for r in rows),
        "elapsed_s": round(elapsed, 2),
        "rows": rows,
    }


def pct(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:.1f}%"


def to_markdown(res: dict, tag: str, llm_stats: dict | None) -> str:
    a = res["accuracy"]
    e = res["escalation"]
    rt = res["retrieval"]
    lines = [
        f"# Eval report: `{tag}`",
        "",
        f"{res['n_cases']} labelled cases from `data/eval/cases.jsonl`. Run time {res['elapsed_s']}s.",
        "",
        "## Headline metrics",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Escalation recall (must-reach-a-human) | **{pct(e['recall'])}** |",
        f"| Escalation precision | {pct(e['precision'])} |",
        f"| Route accuracy | **{pct(a['route'])}** |",
        f"| Category accuracy | {pct(a['category'])} |",
        f"| Category macro-F1 | {pct(res['category_macro_f1'])} |",
        f"| Sentiment accuracy | {pct(a['sentiment'])} |",
        f"| Brand extraction accuracy | {pct(a['brand'])} |",
        f"| Retrieval hit@1 / hit@3 ({rt['n']} KB questions) | {pct(rt['hit@1'])} / {pct(rt['hit@3'])} |",
        f"| LLM fallbacks to rules | {res['fallbacks']} |",
    ]
    if llm_stats and llm_stats.get("calls"):
        lines.append(f"| LLM calls / avg latency | {llm_stats['calls']} / {llm_stats['avg_latency_s']}s |")
        lines.append(f"| Tokens (prompt / completion) | {llm_stats['prompt_tokens']} / {llm_stats['completion_tokens']} |")

    lines += ["", "## Route confusion (rows = gold, columns = predicted)", ""]
    routes = [r for r in ROUTES]
    lines.append("| gold \\ pred | " + " | ".join(routes) + " |")
    lines.append("|---" * (len(routes) + 1) + "|")
    for g, row in res["route_confusion"].items():
        lines.append(f"| {g} | " + " | ".join(str(row.get(p, 0)) for p in routes) + " |")

    lines += ["", "## Category F1", "", "| Category | F1 |", "|---|---|"]
    for cat, f in sorted(res["category_f1"].items(), key=lambda kv: kv[1]):
        lines.append(f"| {cat} | {pct(f)} |")

    fails = [r for r in res["rows"] if r["gold"]["route"] != r["pred"]["route"]
             or r["gold"]["category"] != r["pred"]["category"]
             or r["gold"]["sentiment"] != r["pred"]["sentiment"]
             or r["gold"]["brand"] != r["pred"]["brand"]]
    lines += ["", f"## Failures ({len(fails)})", "",
              "| id | message | wrong fields (gold → pred) |", "|---|---|---|"]
    for r in fails:
        diffs = [f"{k}: {r['gold'][k]} → {r['pred'][k]}" for k in r["gold"] if r["gold"][k] != r["pred"][k]]
        msg = r["message"].replace("|", "\\|")
        lines.append(f"| {r['id']} | {msg} | {'; '.join(diffs)} |")

    rfails = [r for r in res["rows"] if r["kb_doc"] and (not r["retrieved"] or r["retrieved"][0] != r["kb_doc"])]
    if rfails:
        lines += ["", f"## Retrieval misses at rank 1 ({len(rfails)})", "",
                  "| id | message | expected | retrieved (top 3) |", "|---|---|---|---|"]
        for r in rfails:
            lines.append(f"| {r['id']} | {r['message']} | {r['kb_doc']} | {', '.join(r['retrieved']) or '-'} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--provider", choices=["rules", "llm"], default="rules")
    p.add_argument("--tag", help="name for the report files (default: provider)")
    p.add_argument("--cases", default=str(ROOT / "data/eval/cases.jsonl"))
    args = p.parse_args()

    tag = args.tag or args.provider
    agent = SupportAgent.build(args.provider)
    res = evaluate(agent, load_cases(Path(args.cases)))
    llm_stats = agent.writer.stats() if agent.writer else None

    out = ROOT / "reports"
    out.mkdir(exist_ok=True)
    (out / f"eval_{tag}.md").write_text(to_markdown(res, tag, llm_stats), encoding="utf-8")
    (out / f"eval_{tag}.json").write_text(json.dumps({**res, "llm": llm_stats}, indent=2), encoding="utf-8")

    a, e, rt = res["accuracy"], res["escalation"], res["retrieval"]
    print(f"[{tag}] escalation recall {pct(e['recall'])} | route {pct(a['route'])} | "
          f"category {pct(a['category'])} | sentiment {pct(a['sentiment'])} | brand {pct(a['brand'])} | "
          f"retrieval hit@1 {pct(rt['hit@1'])}")
    if e["missed"]:
        print(f"  MISSED ESCALATIONS: {', '.join(e['missed'])}")
    print(f"  report: reports/eval_{tag}.md")


if __name__ == "__main__":
    main()
