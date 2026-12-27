# FolioRAG

Ask a question about a Markdown handbook and see exactly which revision and lines support the answer. FolioRAG combines keyword and vector search, shows how the passages ranked, and can decline to answer when the evidence is weak.

**[Download the offline demo](https://github.com/Djordje3002/FolioRAG/raw/refs/heads/main/index.html)** &nbsp; · &nbsp; [Run locally](#run-locally) &nbsp; · &nbsp; [Evaluation](#evaluation) &nbsp; · &nbsp; [API and models](docs/guide.md)

[![FolioRAG ranks three passages and cites the 72-hour replay window in relay.md](docs/overview.svg)](https://github.com/Djordje3002/FolioRAG/raw/refs/heads/main/index.html)

[![Regression checks](https://github.com/Djordje3002/FolioRAG/actions/workflows/ci.yml/badge.svg)](https://github.com/Djordje3002/FolioRAG/actions/workflows/ci.yml) &nbsp; Python 3.11+ &nbsp; · &nbsp; SQLite · NumPy · Optional MiniLM &nbsp; · &nbsp; No API key required

## Two policies, one misleading match

> **How long are daily snapshots retained?**  
> The archive retains daily snapshots for **35 days**. [View the source](handbook/archive.md#L2)

The handbook also says [48 hours](handbook/indexes.md#L5). That rule applies to a temporary copy of a search index. Both keyword search and vector search rank it first when run separately.

| Passage | BM25 | Vector similarity | Final hybrid score |
| --- | ---: | ---: | ---: |
| Daily archive | 5.43 | 0.849 | **0.968** |
| Search index | **5.79** | **0.857** | 0.765 |

The phrase **daily snapshots** changes the ranking. The archive moves to first place, and the search policy falls below the cutoff for a second citation. The [regression test](test_pipeline.py) checks that the answer includes 35 days and leaves out 48 hours.

Open the downloaded HTML, choose the daily snapshots question and expand **Inspect full trace** to see all four candidates. The demo replays five recorded examples. Use the local app for new questions.

## Run locally

```sh
git clone https://github.com/Djordje3002/FolioRAG.git
cd FolioRAG
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py ask "How long are daily snapshots retained?" --method hybrid
python app.py serve
```

Open [FolioRAG on port 8311](http://127.0.0.1:8311). To compare the same question in the terminal, replace `hybrid` with `bm25` or `dense`. The [guide](docs/guide.md) covers your own Markdown files, historical snapshots and local models.

## How retrieval works

```mermaid
flowchart TD
    A[Markdown files] --> B[SQLite snapshot]
    B --> C[Select workspace and revision]
    C --> D[BM25]
    C --> E[SVD or MiniLM]
    D --> F[Weighted rank fusion]
    E --> F
    F --> G[Score phrases and reduce repetition]
    G --> H{Enough evidence?}
    H -->|Yes| I[Quote passages with line citations]
    H -->|No| J[Abstain]
```

- [Indexing](indexer.py) preserves headings and line ranges, reuses unchanged content and commits the complete file list in one transaction. Reopening an old snapshot reproduces its source text.
- [Ranking](retrieval.py) fits the vocabulary and vectors **after** selecting a workspace and revision. It combines the two rankings, rewards matching phrases and discounts passages similar to earlier selections.
- [Generation](model.py) is optional. A local language model can summarize the selected passages. The original excerpts remain visible if the summary fails source or numeric checks.

## Evaluation

The [development set](questions.json) has 28 answerable questions and 6 unsupported questions over 24 passages. Recall@3 measures the share of relevant passages retrieved in the first three results. MRR@3 rewards putting the first relevant result near the top.

| Search method | Recall@3 | MRR@3 |
| --- | ---: | ---: |
| BM25 | 85.71% | 0.8214 |
| Latent semantic search (SVD) | 89.29% | 0.7917 |
| Hybrid with SVD, the default | 85.71% | 0.8214 |
| Hybrid with MiniLM, [CPU experiment](docs/inference.md) | **92.86%** | **0.8810** |

The default hybrid method fixed the snapshot example but tied BM25 across the full set. Replacing SVD with MiniLM improved recall by about **7.1 percentage points**.

**Retrieval and answering are separate decisions.** The default system answered 21 of 28 supported questions. All 21 included a labeled passage. It declined the other seven and all six unsupported questions. The examples informed tuning, so the results describe this handbook only.

Run `python app.py evaluate` for the three offline methods and their misses. The [model report](docs/inference.md) includes the MiniLM run, the generated answers and the earlier citation failures.

---

**Related projects** &nbsp; [FaultlineGraph](https://github.com/Djordje3002/FaultlineGraph) for incident analysis · [MetricLens](https://github.com/Djordje3002/MetricLens) for verified analytics
