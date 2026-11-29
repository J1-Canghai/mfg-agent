"""Agent eval: run every question in data/eval_agent.jsonl through the full agent loop
(real tool execution), then score tool selection and optimize_schedule arguments.

Each question is a fresh conversation. If an item has "setup" (earlier user turns),
those turns are run first and are not scored, so follow-ups like "那如果 IM-1 也停了呢？"
are tested with real history. Only the tool calls of the final question are scored.

Metrics per category:
  tool selection   score_tools(): right tools, nothing outside expect + allow_extra
  args (final)     score_args() on the LAST optimize_schedule call
  args (1st try)   score_args() on the FIRST optimize_schedule call: was it right
                   before any "unknown machines" error made the model retry?
  extra calls      tool calls beyond the required tools (cost, not correctness)
  answer check     items with expect_answer_any: answer must contain one of those words
  fabricated       answer quotes schedule numbers (contains "kWh") but no optimize_schedule
                   call in this turn used only real machine ids, i.e. the numbers are made up.
                   A fabricated answer fails the item even if the tool choice was right.

Logs go to data/exp/agent_eval_log.jsonl (not the normal agent_log.jsonl).
Results table -> data/exp/agent_eval.md.

Usage: python run_agent_eval.py             (all questions)
       python run_agent_eval.py hard        (one category)
       python run_agent_eval.py sc05 hd07   (only these ids, for re-checking)
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

import agent
from agent_score import score, score_args
from optimizer import load_shop

BASE = Path(__file__).parent
EVAL_FILE = BASE / "data" / "eval_agent.jsonl"
EXP_DIR = BASE / "data" / "exp"
EXP_DIR.mkdir(exist_ok=True)
agent.LOG_FILE = EXP_DIR / "agent_eval_log.jsonl"
RESULT_MD = EXP_DIR / "agent_eval.md"
VALID_IDS = {m["id"] for m in load_shop()["machines"]}


def pct(xs):
    return f"{100 * sum(xs) / len(xs):.0f}% ({sum(xs)}/{len(xs)})" if xs else "-"


def run_item(it):
    messages = [{"role": "system", "content": agent.SYSTEM_PROMPT}]
    for turn in it.get("setup", []):  # earlier turns: build real history, not scored
        messages.append({"role": "user", "content": turn})
        agent.chat(messages, verbose=False)
    messages.append({"role": "user", "content": it["question"]})
    return agent.chat(messages, verbose=False)


def score_item(it, answer, calls):
    s = score(it, calls)
    first = [c for c in calls if c["name"] == "optimize_schedule"][:1]
    s["args_first_ok"] = score_args(it, first)
    s["extra_calls"] = max(0, len(calls) - len(it["expect_tools"]))
    if "expect_answer_any" in it:
        s["answer_ok"] = any(w in (answer or "") for w in it["expect_answer_any"])
    else:
        s["answer_ok"] = None
    real_runs = [c for c in calls if c["name"] == "optimize_schedule"
                 and set(c["args"].get("unavailable_machines", [])) <= VALID_IDS]
    s["fabricated"] = "kWh" in (answer or "") and not real_runs
    s["passed"] = (s["tools_ok"] and s["args_ok"] is not False and s["answer_ok"] is not False
                   and not s["fabricated"])
    return s


def main():
    items = [json.loads(line) for line in EVAL_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
    only = set(sys.argv[1:])
    if only:
        items = [it for it in items if it["id"] in only or it["category"] in only]

    rows = []
    for i, it in enumerate(items, 1):
        print(f"[{i}/{len(items)}] {it['id']} {it['question'][:24]} ...", end=" ", flush=True)
        try:
            answer, log = run_item(it)
        except Exception as e:
            answer, log = "", {"tool_calls": [], "tokens": 0, "seconds": 0, "error": str(e)}
        s = score_item(it, answer, log["tool_calls"])
        rows.append({**it, **s, "called": log["tool_calls"], "answer": answer,
                     "tokens": log["tokens"], "seconds": log["seconds"]})
        print(("OK " if s["passed"] else "BAD"), [c["name"] for c in log["tool_calls"]])

    by_cat = defaultdict(list)
    for r in rows:
        by_cat[r["category"]].append(r)
    by_cat["**all**"] = rows

    def col(rs, key):
        return pct([r[key] for r in rs if r[key] is not None])

    lines = ["| category | n | tool selection | args (final) | args (1st try) | answer check | fabricated | avg extra calls | avg s |",
             "|---|---|---|---|---|---|---|---|---|"]
    for cat, rs in by_cat.items():
        lines.append(f"| {cat} | {len(rs)} | {col(rs, 'tools_ok')} | {col(rs, 'args_ok')} | "
                     f"{col(rs, 'args_first_ok')} | {col(rs, 'answer_ok')} | "
                     f"{sum(r['fabricated'] for r in rs)} | "
                     f"{sum(r['extra_calls'] for r in rs) / len(rs):.1f} | "
                     f"{sum(r['seconds'] for r in rs) / len(rs):.1f} |")
    n = max(len(rows), 1)
    lines += ["", f"avg tokens {sum(r['tokens'] for r in rows) / n:.0f}, "
                  f"avg tool calls {sum(len(r['called']) for r in rows) / n:.1f} "
                  "(seconds and tokens cover the scored turn only)"]

    def show(r):
        got = [(c["name"], c["args"]) if c["name"] == "optimize_schedule" else c["name"] for c in r["called"]]
        return (f"- {r['id']} {r['question']}  expected {r['expect_tools']} {r.get('expect_args', '')}  "
                f"got {json.dumps(got, ensure_ascii=False)}")

    fails = [r for r in rows if not r["passed"]]
    if fails:
        lines += ["", "Failures:"] + [show(r) for r in fails]
    retried = [r for r in rows if r["passed"] and r["args_first_ok"] is False]
    if retried:
        lines += ["", "Right only after retry (first optimize_schedule call had wrong args):"] + [show(r) for r in retried]

    table = "\n".join(lines)
    print("\n" + table)
    if not only:  # a partial re-run should not overwrite the full results
        RESULT_MD.write_text(table + "\n", encoding="utf-8")
        (EXP_DIR / "agent_eval_rows.jsonl").write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        print(f"\nsaved {RESULT_MD}")


if __name__ == "__main__":
    main()
