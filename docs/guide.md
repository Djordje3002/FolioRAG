# FolioRAG guide

[Back to the project](../README.md) · [HTTP API](#http-api) · [Local model](#local-model) · [Checks](#checks)

Run these commands from the repository root after completing the [quick start](../README.md#run-locally). Use one server at a time on the default port.

## Index a handbook

Use the virtual environment from the [quick start](../README.md#run-locally). From the repository root, point `--docs` at a trusted directory of UTF-8 Markdown files. The following example uses the bundled handbook and a separate database.

```sh
python app.py ask "How do I restore a snapshot?" --docs handbook --workspace docs --db private.sqlite
```

Find `trace.snapshot` in the response. If the ID is 1, reopen that exact snapshot with the following command.

```sh
python app.py serve --workspace docs --db private.sqlite --snapshot 1
```

Omit `--snapshot` and pass the same `--docs` directory to ingest edits and deletions. Each run reads the Markdown files at startup. A running server keeps its selected snapshot. Historical snapshots retain old content even after deletion from the source directory.

A workspace separates the retrieval vocabulary and index statistics. Anyone with database access can still read the other workspaces. Keep sensitive files and indexes outside the repository.

## Understand the ranking

| Stage | Implementation |
| --- | --- |
| Chunking | [indexer.py](../indexer.py) preserves headings and line ranges. The target is 115 words. A long single line can exceed that target. |
| Keyword channel | BM25 uses document frequencies fitted to the selected snapshot. |
| Vector channel | The default uses up to 12 singular vectors from a weighted term matrix. The optional embeddings endpoint replaces that projection. |
| Fusion | Each ranking contributes up to 24 candidates. Reciprocal rank fusion uses a constant of 20 with weights of 0.55 for BM25 and 0.45 for vectors. |
| Reranking | [retrieval.py](../retrieval.py) adds coverage, cosine similarity and adjacent word matches, then penalizes redundancy. |
| Answer selection | The first citation normally requires 40% query coverage. Additional citations need 50%. A matching structured identifier or number can bypass the coverage test. Secondary hybrid results must also reach 86% of the top score. |

Scores are useful for comparing passages within a query. They are not probabilities. The database persists text and revision history. The application rebuilds search statistics and the vector matrix at startup, so memory use grows with the corpus and vocabulary.

## Evaluate retrieval

```sh
python app.py ask "How long are daily snapshots retained?" --method bm25
python app.py ask "How long are daily snapshots retained?" --method dense
python app.py ask "How long are daily snapshots retained?" --method hybrid
```

The [evaluation code](../app.py) compares the first three retrieved section names against [the labels](../questions.json). For questions with multiple relevant passages, recall gives partial credit. The score called nDCG gives more weight to relevant passages near the top.

The optional [CPU experiment](inference.md) compares MiniLM with SVD under the same hybrid ranking rules. Its script also exercises chat generation across all three repositories, so it expects the other two checkouts as sibling directories.

## HTTP API

Start `python app.py serve`. In a second terminal, request the built-in examples or submit a question of up to 480 characters.

```sh
curl -s http://127.0.0.1:8311/examples
curl -s http://127.0.0.1:8311/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"How long can consumers rewind acknowledged events?"}'
```

The [HTTP service](../runtime.py) returns the answer, evidence, trace, generation mode and elapsed time. It binds to loopback and defaults to port 8311. Set `--port` to choose another port. The demo has no user authentication or rate limiting. Keep it local.

## Local model

The default pipeline runs without a model. For a generated summary, start an OpenAI-compatible server on loopback with JSON Schema support. The [recorded CPU run](inference.md) used Ollama with Qwen 2.5 1.5B. With that model already installed and the server listening on port 11434, run the following command.

```sh
RAG_URL=http://127.0.0.1:11434/v1 python app.py serve --model qwen2.5:1.5b
```

For neural retrieval, add `--embedding all-minilm:22m` to the server command after loading that model. The client sends the selected snapshot to the local embeddings endpoint in batches of up to 32 passages. An embedding failure stops retrieval. The optional chat model receives selected passages and must preserve their quantities.

[The adapter](../model.py) checks required source IDs, word overlap and numeric tokens. On success, `model_summary` appears alongside the original answer. On a failed generation check the original answer remains available and `generation` reads `offline fallback`. These checks cannot establish the meaning of every sentence. Compare the interpretation with its evidence.

## Checks

```sh
python -m unittest discover -v
python app.py evaluate
python preview.py --check
```

- [Pipeline tests](../test_pipeline.py) cover index rollback, snapshot isolation, ranking and citation locations.
- [Model tests](../test_model.py) exercise the HTTP contract with a local fixture. The separate [CPU report](inference.md) records real model output on the synthetic examples.
- [GitHub Actions](../.github/workflows/ci.yml) runs Python 3.11 and 3.13. The 3.11 job also runs [Chrome checks](../browser_check.py) on the offline file at phone width and the live server at desktop width.

After changing the bundled examples, use `python preview.py --record` to regenerate the offline demo. Review the HTML diff before committing because recorded examples are public. Keep private data outside the tracked files.
