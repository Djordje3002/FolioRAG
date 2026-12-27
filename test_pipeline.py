import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from app import evaluate
from indexer import ingest, load, split_markdown
from retrieval import Search, RemoteVectors, reciprocal


class IndexTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.note = self.root / "guide.md"
        self.note.write_text("# Sync\nA pause lasts 5 seconds.\n")

    def test_version_and_deletion(self):
        one = ingest(self.db, self.root, "a")
        self.assertEqual(one, ingest(self.db, self.root, "a"))
        self.note.write_text("# Sync\nA pause lasts 10 seconds.\n")
        two = ingest(self.db, self.root, "a")
        self.note.unlink()
        three = ingest(self.db, self.root, "a")
        self.assertIn("5 seconds", load(self.db, "a", one)[0].text)
        self.assertIn("10 seconds", load(self.db, "a", two)[0].text)
        self.assertEqual(load(self.db, "a", three), [])

    def test_scope_before_scoring(self):
        snap = ingest(self.db, self.root, "a")
        self.assertEqual(load(self.db, "b", snap), [])
        self.assertEqual(Search([]).answer("sync")["status"], "abstained")

    def test_rollback(self):
        ingest(self.db, self.root, "a")
        self.note.write_text("bad revision")
        with patch("indexer.split_markdown", side_effect=ValueError), self.assertRaises(ValueError):
            ingest(self.db, self.root, "a")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0], 1)

    def test_lines_and_content(self):
        self.assertEqual(list(split_markdown("# H\none two\nthree\n\nnext", 2)),
                         [("H", 2, 2, "one two"), ("H", 3, 3, "three"), ("H", 5, 5, "next")])
        snap = ingest(self.db, self.root, "a")
        search = Search(load(self.db, "a", snap))
        item = search.answer("pause")["evidence"][0]
        self.assertEqual(item["location"], "guide.md#L2-L2")
        self.assertIn(item["text"], self.note.read_text())

    def test_out_of_vocabulary(self):
        snap = ingest(self.db, self.root, "a")
        search = Search(load(self.db, "a", snap))
        for mode in ("dense", "hybrid", "bm25"):
            self.assertEqual(search.rank("corporate insurance", mode), [])

    def test_fusion_rejects_zero_and_sorts_ties(self):
        weights = reciprocal(np.array([1, 0, 1]))
        self.assertEqual(weights[1], 0)
        self.assertGreater(weights[0], weights[2])

    def test_embedding_order_and_protocol(self):
        rows = [{"index": 1, "embedding": [0, 1]}, {"index": 0, "embedding": [2, 0]}]
        with patch("retrieval.request", return_value={"data": rows}):
            np.testing.assert_allclose(RemoteVectors(["a", "b"], "local").docs, np.eye(2))
            with self.assertRaises(ValueError):
                RemoteVectors(["a"], "local")

    def test_phrase_disambiguates_snapshots(self):
        from app import ROOT
        snap = ingest(self.db, ROOT / "handbook", "a")
        answer = Search(load(self.db, "a", snap)).answer("How long are daily snapshots retained?")
        self.assertIn("35 days", answer["answer"])
        self.assertNotIn("48 hours", answer["answer"])

    def test_regression(self):
        results = evaluate()["hybrid"]
        self.assertGreaterEqual(results["recall@3"], 0.82)
        self.assertGreaterEqual(results["answers_with_gold_evidence"], 20)
        self.assertEqual(results["negative_abstentions"], [6, 6])
