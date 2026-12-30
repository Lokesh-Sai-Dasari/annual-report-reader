"""Step 1: how often is the right page found?  Writes the ranked pages for step 2 to out/ranked.json."""
import argparse
import json
from pathlib import Path

import numpy as np

from reader.data import build_store, download, keyword_search


def fuse(*rankings: list[int], k: int = 60) -> list[int]:
    """Reciprocal rank fusion: a page scores 1/(60+rank) in each list, and the scores are added."""
    score = {}
    for ranking in rankings:
        for rank, page in enumerate(ranking):
            score[page] = score.get(page, 0) + 1 / (k + rank + 1)
    return sorted(score, key=lambda p: (-score[p], p))


def measure(ranked: list[list[int]], gold: list[int]) -> dict:
    place = [r.index(g) + 1 if g in r else None for r, g in zip(ranked, gold)]
    return {f"top_{k}": sum(p is not None and p <= k for p in place) / len(gold) for k in (1, 3, 5, 10)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test", choices=["dev", "test"])
    ap.add_argument("--smoke", action="store_true", help="40 questions, keyword search only, no GPU")
    ap.add_argument("--embedder", default="BAAI/bge-m3")
    ap.add_argument("--reranker", default="BAAI/bge-reranker-v2-m3")
    a = ap.parse_args()
    frames = [download("dev"), download("test")] + ([] if a.smoke else [download("train")])
    questions = {"dev": frames[0], "test": frames[1]}[a.split]
    if a.smoke:
        questions = questions.head(40)
    db = build_store(frames)
    ids = dict(db.execute("SELECT file, id FROM pages"))
    gold = [ids[f] for f in questions.file_name]
    text = list(questions.question)
    ranked = {"keyword": [keyword_search(db, q) for q in text]}
    if not a.smoke:
        from sentence_transformers import CrossEncoder, SentenceTransformer
        page_ids, bodies = zip(*db.execute("SELECT id, body FROM pages ORDER BY id"))
        model = SentenceTransformer(a.embedder, device="cuda")
        model.max_seq_length = 2048
        P = model.encode(list(bodies), batch_size=16, normalize_embeddings=True)
        Q = model.encode(text, batch_size=64, normalize_embeddings=True)
        order = np.argsort(-(Q @ P.T), axis=1)[:, :50]
        ranked["meaning"] = [[page_ids[j] for j in row] for row in order]
        ranked["both"] = [fuse(x, y)[:50] for x, y in zip(ranked["keyword"], ranked["meaning"])]
        del model
        judge = CrossEncoder(a.reranker, device="cuda", max_length=2048)
        body = dict(zip(page_ids, bodies))
        pairs = [(q, body[p]) for q, r in zip(text, ranked["both"]) for p in r[:20]]
        s = np.asarray(judge.predict(pairs, batch_size=16)).reshape(len(text), 20)
        ranked["both_reranked"] = [[r[j] for j in np.argsort(-row, kind="stable")] for r, row in zip(ranked["both"], s)]
    result = {"split": a.split, "questions": len(text), "pages": len(ids),
              "found": {name: measure(r, gold) for name, r in ranked.items()}}
    Path("out").mkdir(exist_ok=True)
    Path(f"out/search_{a.split}.json").write_text(json.dumps(result, indent=1))
    Path(f"out/ranked_{a.split}.json").write_text(json.dumps(
        {"question_ids": list(questions.id), "gold": gold, "ranked": {n: [r[:10] for r in v] for n, v in ranked.items()}}))
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
