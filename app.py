"""Run a snapshot against a question or evaluate the fixture corpus."""
import json
from math import log2
from pathlib import Path
import sqlite3
from contextlib import closing

from indexer import ingest, load
from retrieval import Search
from runtime import ROOT, run

EXAMPLES = [
    "How long can consumers rewind acknowledged events?",
    "What should I do after OFFSET_GONE?",
    "How long are daily snapshots retained?",
    "What triggers a canary rollback?",
    "What is the price of premium support?"
]


def configure(p):
    p.add_argument("--docs", type=Path, default=ROOT / "handbook")
    p.add_argument("--db", default=str(ROOT / "folio.sqlite"))
    p.add_argument("--workspace", default="engineering")
    p.add_argument("--snapshot", type=int)
    p.add_argument("--method", choices=["bm25", "dense", "hybrid"], default="hybrid")
    p.add_argument("--embedding", help="Optional loopback embeddings model ID")


def engine(args):
    with closing(sqlite3.connect(args.db)) as db:
        snapshot = args.snapshot
        if snapshot is None:
            snapshot = ingest(db, args.docs, args.workspace)
        docs = load(db, args.workspace, snapshot)
    search = Search(docs, args.embedding if args.method != "bm25" else None)

    def ask(question):
        result = search.answer(question, args.method)
        result["trace"].update(snapshot=snapshot, workspace=args.workspace, passages=len(docs))
        return result

    return ask


def evaluate():
    cases = json.loads((ROOT / "questions.json").read_text())
    with closing(sqlite3.connect(":memory:")) as db:
        snap = ingest(db, ROOT / "handbook", "eval")
        search = Search(load(db, "eval", snap))
    reports = {}
    for mode in ["bm25", "dense", "hybrid"]:
        ranks, recall, ndcg, misses = [], [], [], []
        refused = negatives = supported = answered = 0
        for question, relevant in cases:
            result = search.answer(question, mode)
            if not relevant:
                negatives += 1
                refused += result["status"] == "abstained"
                continue
            answered += result["status"] == "answered"
            supported += any(e["title"] in relevant for e in result["evidence"])
            ranked = [search.docs[h["index"]].section for h in result["trace"]["ranking"][:3]]
            positions = [i for i, section in enumerate(ranked, 1) if section in relevant]
            ranks.append(1 / positions[0] if positions else 0)
            recall.append(len(positions) / len(relevant))
            ideal = sum(1 / log2(i + 2) for i in range(min(3, len(relevant))))
            ndcg.append(sum(1 / log2(i + 1) for i in positions) / ideal)
            if not positions or positions[0] != 1:
                misses.append({"question": question, "retrieved": ranked[:1]})
        reports[mode] = {
            "questions": len(ranks), "mrr@3": round(sum(ranks) / len(ranks), 4),
            "recall@3": round(sum(recall) / len(recall), 4),
            "ndcg@3": round(sum(ndcg) / len(ndcg), 4),
            "answered": answered, "answers_with_gold_evidence": supported,
            "negative_abstentions": [refused, negatives], "top1_misses": misses
        }
    return reports


if __name__ == "__main__":
    run("FolioRAG", 8311, EXAMPLES, engine, configure, evaluate)
