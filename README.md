[![FolioRAG — Hybrid retrieval](docs/overview.svg)](index.html)

[![Regression checks](https://github.com/Djordje3002/FolioRAG/actions/workflows/ci.yml/badge.svg)](https://github.com/Djordje3002/FolioRAG/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-395578)
![Mode](https://img.shields.io/badge/Default-offline-147861)

# FolioRAG

A developer asks how long a snapshot lasts. Search finds two plausible answers, 35 days and 48 hours. One applies to daily backups, the other to a warming search index. FolioRAG exposes the ranking, source lines and revision behind that choice.

**[Download the interactive demo](https://github.com/Djordje3002/FolioRAG/raw/refs/heads/main/index.html)** · [Run locally](#run-locally) · [Evaluation](#evaluation) · [Model integration](#model-integration)

Open the downloaded HTML file and change the example question. Each replay includes the actual answer, evidence and internal trace captured from the Python pipeline. The file works offline. Start the local service to ask new questions.

## Run locally

Use Python 3.11 or newer. The default path needs no API key or model download.

```sh
git clone https://github.com/Djordje3002/FolioRAG.git
cd FolioRAG
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py ask "How long can consumers rewind acknowledged events?"
python app.py serve
```

Open [the local app](http://127.0.0.1:8311). In another terminal, the same pipeline accepts JSON.

```sh
curl -s http://127.0.0.1:8311/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"What should I do after OFFSET_GONE?"}'
```

## An example worth inspecting

Run the query with and without the hybrid ranking stage. Open the returned `trace.ranking` list and compare the two snapshot passages.

```sh
python app.py ask "How long are daily snapshots retained?" --method bm25
python app.py ask "How long are daily snapshots retained?" --method hybrid
```

The hybrid answer cites [archive.md, line 2](handbook/archive.md#L2). The [48-hour search policy](handbook/indexes.md#L5) contains the phrase “is retained,” but misses the “daily snapshots” qualifier. A [regression test](test_pipeline.py) checks both sides of that distinction.

```mermaid
flowchart LR
    A[Markdown files] --> B[SQLite snapshots]
    B --> C[Workspace and revision]
    C --> D[BM25]
    C --> E[SVD or neural embeddings]
    D --> F[Rank fusion]
    E --> F
    F --> G[Phrase and diversity scoring]
    G --> H{Enough support?}
    H -->|Yes| I[Answer and line citations]
    H -->|No| J[Abstain]
```

## Retrieval design

1. [Ingest](indexer.py) reads UTF-8 Markdown, retains heading and line boundaries and hashes each file. The SQLite writer reuses unchanged content and atomically publishes a new manifest. An unchanged manifest reuses its snapshot ID.
2. **Scope first.** Only passages in the selected workspace and snapshot enter the fitted vocabulary, document frequencies and vector matrix. This prevents unrelated workspaces from influencing the rankings. The workspace flag is a local namespace, not an authentication mechanism.
3. [Rank](retrieval.py) combines BM25 with a 12-dimensional truncated SVD of weighted text counts. An optional embedding service replaces SVD. The hybrid path fuses the top 24 ranks from each channel with weights 0.55 and 0.45 and a reciprocal-rank constant of 20.
4. **Rerank and gate.** Add term coverage, cosine similarity and ordered bigram matches. Penalize similarity to already selected results. Structured identifiers such as `OFFSET_GONE` can qualify independently. Competing secondary sources must reach 86% of the leading hybrid score.
5. **Answer.** The offline path quotes up to three passages. Each citation contains the path, line range and full content fingerprint. Optional model synthesis runs after retrieval and keeps the original extract available.

## Evaluation

[34 labeled questions](questions.json) cover 28 answerable requests and 6 unsupported ones across 24 passages. Run `python app.py evaluate` to see all first-choice misses. The full ranking is scored before abstention.

| Retrieval path | MRR@3 | Recall@3 | nDCG@3 |
| --- | ---: | ---: | ---: |
| BM25 | **0.8214** | 0.8571 | **0.8308** |
| Latent semantic search | 0.7917 | **0.8929** | 0.8176 |
| Hybrid with reranking | **0.8214** | 0.8571 | **0.8308** |

The hybrid path answered 21 of the 28 supported questions. All 21 included at least one labeled passage. It abstained on all six unsupported questions. This is evidence coverage only. It cannot establish that every claim is correct.

**What the baseline tells us.** Lexical search ties hybrid on these aggregate ranking measures. SVD finds more relevant passages in the first three positions but puts the best one first less often. The small corpus has limited vocabulary overlap. Questions like “How long can I look up spans after an incident?” expose that weakness. This is a development benchmark used during tuning, with no claim of held-out performance.

## Index your own Markdown

```sh
python app.py ask "How do I restore a snapshot?" --docs handbook --workspace docs --db private.sqlite
python app.py serve --workspace docs --db private.sqlite --snapshot 1
```

Use the ID from the first response when reopening an existing database. Change `--docs` to any trusted Markdown directory. Omit `--snapshot` to capture edits and deletions. Old manifests still reference historical text, so deletion from a current directory does not erase it from the database.

The passage store persists between runs. Vector fitting and document frequencies are rebuilt at startup. The dense count matrix and exact SVD are intentionally sized for small handbooks. For larger collections, persist a sparse index and version the embedding model alongside each manifest.

## Model integration

**[CPU model experiment](docs/inference.md)** · With MiniLM vectors, hybrid recall@3 rose from 85.71% to 92.86% on the same development questions. The Qwen 2.5 1.5B example passed the source checks. The report compares the first and revised output contracts and shows the questions, source answers and any accepted summaries.

The default answer uses source excerpts. For generative RAG, start a local OpenAI-compatible server with JSON Schema output support and substitute its loaded model ID below.

```sh
export RAG_URL=http://127.0.0.1:1234/v1
python app.py serve --model YOUR_CHAT_MODEL
python app.py serve --embedding YOUR_EMBEDDING_MODEL --model YOUR_CHAT_MODEL
```

The second command is an alternative that also calls the local embeddings endpoint. It sends the selected passages in batches of 32. Embedding failures stop the query.

[The model adapter](model.py) accepts loopback HTTP only. It builds a JSON Schema for `/chat/completions` from required source IDs. The model writes a sentence per ID. The application attaches the original source text and validates coverage, vocabulary and numeric tokens. Handbook summaries must preserve the stated quantities. Valid output appears in `model_summary` alongside the baseline. If synthesis fails, the response keeps the baseline and reports `offline fallback`. A matching quote alone cannot prove entailment. Check the evidence before trusting a generated interpretation.

## Reproduce the checks

```sh
python -m unittest discover -v
python app.py evaluate
python preview.py --check
```

[GitHub Actions](.github/workflows/ci.yml) runs the Python checks on 3.11 and 3.13. [Browser checks](browser_check.py) use Chrome and Playwright on 3.11 to run every example offline at phone width and against the local service at desktop width. [Model tests](test_model.py) use a loopback HTTP fixture. They validate the protocol and rejection behavior without measuring a particular model's quality.

After editing the bundled synthetic examples, run `python preview.py --record` and review the HTML diff before committing. Recorded examples become public when committed. Keep private inputs outside the repository's tracked files.

## Scope

This is a local engineering demonstration. The HTTP service binds to loopback and has no user authentication, rate limiting or deployment infrastructure. The downloadable replay contains synthetic data only.

**Explore the other projects** · [FaultlineGraph](https://github.com/Djordje3002/FaultlineGraph) · [MetricLens](https://github.com/Djordje3002/MetricLens)
