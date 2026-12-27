"""BM25, SVD or neural vectors, weighted rank fusion and a diversity pass."""
from collections import Counter
import re

import numpy as np

from model import request

STOP = set("a about after an and are at be by can do does for from how i in is it my of on or our the to we what when which with you should".split())


def tokens(text):
    return [w for w in re.findall(r"[a-z0-9]+(?:[-_][a-z0-9]+)*", text.lower()) if w not in STOP]


def normalize(matrix):
    return matrix / np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-10)


class RemoteVectors:
    """Batch a loopback embedding service. Validate order, shape and finiteness."""
    def __init__(self, texts, model):
        self.model = model
        self.docs = self.embed(texts)

    def embed(self, texts):
        vectors = []
        for start in range(0, len(texts), 32):
            batch = texts[start:start + 32]
            data = request("embeddings", {"model": self.model, "input": batch})["data"]
            rows = sorted(data, key=lambda item: item["index"])
            if [r["index"] for r in rows] != list(range(len(batch))):
                raise ValueError("Incomplete batch")
            vectors.extend(row["embedding"] for row in rows)
        matrix = np.asarray(vectors, dtype=float)
        if matrix.ndim != 2 or not matrix.shape[1] or not np.isfinite(matrix).all():
            raise ValueError("Invalid vector matrix")
        return normalize(matrix)

    def scores(self, query):
        return self.docs @ self.embed([query])[0]


class LatentSpace:
    def __init__(self, texts, rank=12):
        bags = [Counter(tokens(t)) for t in texts]
        self.vocab = sorted(set().union(*bags))
        counts = np.array([[bag[t] for t in self.vocab] for bag in bags], dtype=float)
        self.idf = 1 + np.log((1 + len(texts)) / (1 + (counts > 0).sum(axis=0)))
        weighted = normalize(np.log1p(counts) * self.idf)
        _, singular, vt = np.linalg.svd(weighted, full_matrices=False)
        self.basis = vt[:min(rank, int((singular > 1e-9).sum()))].T
        self.docs = normalize(weighted @ self.basis)

    def scores(self, query):
        bag = Counter(tokens(query))
        vec = np.log1p([bag[t] for t in self.vocab]) * self.idf
        return self.docs @ normalize((vec @ self.basis)[None, :])[0]


def reciprocal(scores, k=20):
    values = np.zeros_like(scores, dtype=float)
    for rank, i in enumerate(np.argsort(-scores, kind="stable")[:24], 1):
        if scores[i] > 1e-7:
            values[i] = (k + 1) / (k + rank)
    return values


class Search:
    def __init__(self, docs, embedding=None):
        self.docs = docs
        if not docs:
            return
        texts = [f"{d.section} {d.text}" for d in docs]
        sequences = [tokens(t) for t in texts]
        self.bags = [Counter(seq) for seq in sequences]
        self.bigrams = [set(zip(seq, seq[1:])) for seq in sequences]
        self.df = Counter(w for bag in self.bags for w in bag)
        self.lengths = np.asarray([sum(bag.values()) for bag in self.bags])
        self.vectors = RemoteVectors(texts, embedding) if embedding else LatentSpace(texts)

    def bm25(self, words):
        total = len(self.docs)
        norm = 1.4 * (0.25 + 0.75 * self.lengths / max(self.lengths.mean(), 1))
        score = np.zeros(total)
        for term in sorted(words):
            tf = np.asarray([bag[term] for bag in self.bags])
            weight = np.log1p((total - self.df[term] + 0.5) / (self.df[term] + 0.5))
            score += weight * tf * 2.4 / (tf + norm)
        return score

    def rank(self, query, mode="hybrid", limit=4):
        words = set(tokens(query))
        if not self.docs or not words:
            return []
        sparse = self.bm25(words)
        dense = self.vectors.scores(query) if mode != "bm25" else np.zeros(len(sparse))
        coverage = np.array([len(words.intersection(bag)) / len(words) for bag in self.bags])
        if mode == "hybrid":
            fused = 0.55 * reciprocal(sparse) + 0.45 * reciprocal(dense)
            # Preserve noun phrases such as "daily snapshots" across near ties.
            ordered = tokens(query)
            pairs = set(zip(ordered, ordered[1:]))
            phrase = np.array([len(pairs & terms) for terms in self.bigrams])
            scores = (0.50 * fused + 0.27 * coverage + 0.23 * np.maximum(dense, 0)
                      + 0.16 * np.minimum(phrase, 2))
        else:
            scores = sparse if mode == "bm25" else dense
        remaining = [int(i) for i in np.argsort(-scores, kind="stable")[:24] if scores[i] > 1e-6]
        chosen, hits = [], []
        while remaining and len(hits) < limit:
            def utility(i):
                if mode != "hybrid" or not chosen:
                    return scores[i]
                similarity = self.vectors.docs[chosen] @ self.vectors.docs[i]
                return scores[i] - 0.14 * max(0, float(similarity.max()))
            best = max(remaining, key=utility)
            p = self.docs[best]
            hits.append({"source": p.location, "index": best,
                         "bm25": round(float(sparse[best]), 4), "cosine": round(float(dense[best]), 4),
                         "coverage": round(float(coverage[best]), 4),
                         "score": round(float(utility(best)), 4)})
            remaining.remove(best)
            chosen.append(best)
        return hits

    def answer(self, question, mode="hybrid"):
        hits = self.rank(question, mode)
        evidence = []
        for hit in hits:
            # A structured identifier like OFFSET_GONE can stand on its own.
            anchors = {term for term in tokens(question) if "_" in term or term.isdigit()}
            supported = bool(anchors.intersection(self.bags[hit["index"]]))
            if not supported and hit["coverage"] < (0.50 if evidence else 0.4):
                continue
            if evidence and mode == "hybrid" and hit["score"] < .86 * hits[0]["score"]:
                continue
            p = self.docs[hit["index"]]
            evidence.append({"id": f"S{len(evidence)+1}", "title": p.section,
                             "text": p.text, "location": p.location, "revision": p.revision})
            if len(evidence) == 3:
                break
        answer = "\n".join(f'{e["text"]} [{e["id"]}]' for e in evidence)
        return {"answer": answer or "No passage clears the lexical support threshold.",
                "status": "answered" if evidence else "abstained", "evidence": evidence,
                "trace": {"method": mode, "ranking": hits}}
