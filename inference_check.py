"""A CPU integration probe across three independent retrieval strategies.

Run in FolioRAG with sibling checkouts of FaultlineGraph and MetricLens.
Only synthetic examples are used. The server must be running on loopback.
"""
from contextlib import closing
import json
import sqlite3
import subprocess
import sys
from time import monotonic

from app import ROOT
from indexer import ingest, load
from retrieval import Search

CHAT = "qwen2.5:1.5b"
EMBED = "all-minilm:22m"


def compare_embeddings():
    with closing(sqlite3.connect(":memory:")) as db:
        snap = ingest(db, ROOT / "handbook", "demo")
        docs = load(db, "demo", snap)
    questions = [(q, gold) for q, gold in json.loads((ROOT / "questions.json").read_text()) if gold]
    for backend in [None, EMBED]:
        search = Search(docs, backend)
        recalls, rr = [], []
        for question, gold in questions:
            ranked = search.rank(question, "hybrid", limit=3)
            matches = [j for j, row in enumerate(ranked, 1) if docs[row["index"]].section in gold]
            recalls.append(len(matches) / len(gold))
            rr.append(1 / matches[0] if matches else 0)
        print(json.dumps(dict(backend=backend or "SVD", cases=len(rr),
                              recall_at_3=round(sum(recalls) / len(rr), 4),
                              mrr_at_3=round(sum(rr) / len(rr), 4))), flush=True)


def exercise(folder, question, extra=()):
    start = monotonic()
    command = [sys.executable, "app.py", "ask", question, "--model", CHAT, *extra]
    raw = subprocess.check_output(command, cwd=folder, timeout=110)
    result = json.loads(raw)
    if result["status"] != "answered" or not result["evidence"]:
        raise AssertionError(result)
    print(json.dumps({"project": folder.name, "query": question, "generation": result["generation"],
                      "elapsed_s": round(monotonic() - start, 2), "draft": result["answer"],
                      "model_summary": result.get("model_summary")}, ensure_ascii=False), flush=True)
    return result["generation"] == CHAT and bool(result.get("model_summary"))


if __name__ == "__main__":
    compare_embeddings()
    runs = [
        (ROOT, "How long can consumers rewind acknowledged events?", ["--embedding", EMBED, "--db", ":memory:"]),
        (ROOT.parent / "FaultlineGraph", "What links checkout and reports at 10:09?"),
        (ROOT.parent / "MetricLens", "Net sales by region in February"),
    ]
    accepted = sum(exercise(*example) for example in runs)
    print(f"Passed citation checks: {accepted}/{len(runs)}. Inspect each summary for meaning.")
    if not accepted:
        raise SystemExit("Every call fell back to baseline. Check model connectivity and output format.")
