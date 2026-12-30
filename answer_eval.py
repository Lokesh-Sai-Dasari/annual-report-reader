"""Step 2: answer every question four ways and score them.  Needs an OpenAI-compatible model server."""
import argparse
import json
import sqlite3
import statistics
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from openai import OpenAI

from reader.answer import DIRECT_PROMPT, FORMULA_PROMPT, decide, is_correct, read_number
from reader.data import build_store, download


def summarise(rows: list[dict]) -> dict:
    n, right = len(rows), sum(r["correct"] for r in rows)
    out = {"questions": n, "correct": right, "accuracy": right / n,
           "no_number": sum(r["value"] is None for r in rows)}
    if "released" in rows[0]:
        kept, held = [r for r in rows if r["released"]], [r for r in rows if not r["released"]]
        out |= {"released": len(kept), "released_share": len(kept) / n,
                "accuracy_released": sum(r["correct"] for r in kept) / max(len(kept), 1),
                "held": len(held), "held_that_were_right": sum(r["correct"] for r in held),
                "held_why": {k: sum(r["reason"].split(":")[0] == k for r in held)
                             for k in sorted({r["reason"].split(":")[0] for r in held})}}
        found = [r for r in rows if r["page_found"]]
        out["accuracy_when_page_found"] = sum(r["correct"] for r in found) / max(len(found), 1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test", choices=["dev", "test"])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--search", default="both_reranked")
    ap.add_argument("--top", type=int, default=3)
    ap.add_argument("--base-url", default="http://localhost:8000/v1")
    ap.add_argument("--model", default="Qwen/Qwen2.5-7B-Instruct")
    ap.add_argument("--workers", type=int, default=32)
    a = ap.parse_args()
    client = OpenAI(base_url=a.base_url, api_key="none", timeout=300)
    frames = [download("dev"), download("test"), download("train")]
    q = {"dev": frames[0], "test": frames[1]}[a.split].reset_index(drop=True)
    db = build_store(frames, "out/reader.db")
    body = dict(db.execute("SELECT id, body FROM pages"))
    saved = json.loads(Path(f"out/ranked_{a.split}.json").read_text())
    assert saved["question_ids"] == list(q.id)[:len(saved["question_ids"])]
    n = min(a.limit or len(q), len(saved["gold"]))
    ranked, gold_page = saved["ranked"][a.search], saved["gold"]

    def ask(system, question, pages):
        user = "\n\n".join(f"[Page {i + 1}]\n{p[:9000]}" for i, p in enumerate(pages)) + f"\n\nQuestion: {question}"
        r = client.chat.completions.create(model=a.model, temperature=0, max_tokens=200, messages=[
            {"role": "system", "content": system}, {"role": "user", "content": user}])
        return r.choices[0].message.content

    def one(i):
        question, gold = q.question[i], float(q.program_answer[i])
        top = ranked[i][:a.top]
        found = {"page_found": gold_page[i] in top}
        out = {}
        for name, pages in (("memory_only", []), ("pages_direct", [body[p] for p in top])):
            said = ask(DIRECT_PROMPT, question, pages)
            value = read_number(said)
            out[name] = dict(reply=said, value=value, correct=is_correct(value, gold)) | found
        for name, ids in (("pages_formula", top), ("right_page_formula", [gold_page[i]])):
            pages = [body[p][:9000] for p in ids]
            said = ask(FORMULA_PROMPT, question, pages)
            d = decide(said, pages)
            out[name] = d | dict(reply=said, correct=is_correct(d["value"], gold), page_found=gold_page[i] in ids)
        return dict(id=q.id[i], question=question, gold=gold, pages=top, **out)

    def scorable(i):
        try:
            return float(q.program_answer[i]) == float(q.program_answer[i])
        except (TypeError, ValueError):
            return False
    todo = [i for i in range(n) if scorable(i)]
    with ThreadPoolExecutor(a.workers) as pool:
        rows = list(pool.map(one, todo))
    methods = ["memory_only", "pages_direct", "pages_formula", "right_page_formula"]
    result = {"split": a.split, "model": a.model, "search": a.search, "top": a.top,
              "skipped_no_numeric_answer": n - len(todo),
              "methods": {m: summarise([r[m] for r in rows]) for m in methods},
              "median_reference_value": statistics.median(r["gold"] for r in rows)}
    Path(f"out/answers_{a.split}.json").write_text(json.dumps(result, indent=1))
    Path(f"out/rows_{a.split}.json").write_text(json.dumps(rows))
    with sqlite3.connect("out/reader.db") as audit:
        audit.executemany("INSERT INTO answers VALUES (?,?,?,?,?,?,?)", [
            (r["id"], "pages_formula", r["pages_formula"]["formula"], r["pages_formula"]["value"],
             int(r["pages_formula"]["released"]), r["pages_formula"]["reason"], json.dumps(r["pages"])) for r in rows])
    print(json.dumps(result, indent=1))
    if result["methods"]["pages_direct"]["no_number"] > len(rows) / 2:
        raise SystemExit("most direct answers held no number: check the replies in out/rows_*.json")


if __name__ == "__main__":
    main()
