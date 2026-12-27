# CPU inference replay

[Recorded run](https://github.com/Djordje3002/FolioRAG/actions/runs/52166825603) · [Integration code](../inference_check.py) · [Workflow](../.github/workflows/inference.yml)

This experiment separates two questions. Does a neural embedding model find different evidence? Can a small chat model produce a summary that clears the citation checks?

## Compare two encoders

Both arms use the same lexical search, rank fusion, phrase matching and diversity pass. The vector encoder changes. Each run uses all 28 answerable questions in the synthetic handbook benchmark.

| Vector encoder | Recall@3 | MRR@3 |
| --- | ---: | ---: |
| SVD | 0.8571 | 0.8214 |
| all-minilm:22m | 0.9286 | 0.8810 |

Switching from SVD to MiniLM inside the hybrid pipeline raised mean recall@3 from **85.71% to 92.86%** on this development set. The MRR@3 gain was 0.0596. This comparison scores the ranking before the answer threshold. It does not measure the accuracy of the final text.

## What changed after the first run

In [the first model replay](https://github.com/Djordje3002/FolioRAG/actions/runs/52166142754), only one of three summaries passed the citation check. That response cited a real dependency but omitted the leading incident hypothesis. The other two projects fell back to their deterministic answers.

The [second replay](https://github.com/Djordje3002/FolioRAG/actions/runs/52166526949) fixed the required source IDs before requesting prose. It accepted the handbook and sales summaries. The incident explanation fell back to the retrieved answer.

The final variant narrows the model’s role in the graph pipeline to paraphrasing the measurement. Graph code provides the service and evidence paths. The validator checks the required facts for each project. **3 of 3** summaries passed the revised checks in this run. These three examples informed the change, so this comparison demonstrates a regression fix on known inputs.

## Check the generated response

The workflow uses Qwen 2.5 1.5B on CPU with a local Ollama server and one question from each project. The companion repositories are pinned to specific revisions in the workflow. Acceptance requires valid references, literal supporting quotes and numeric token checks. The application keeps the original answer in every case.

### FolioRAG

**How long can consumers rewind acknowledged events?**

Accepted by the citation validator.

> Consumers can rewind a partition to any offset inside the replay window of 72 hours. [S1]

<details>
<summary>Compare with the retrieved answer</summary>

> Relay keeps acknowledged events for 72 hours. Consumers can rewind a partition to any offset inside that replay window. [S1]

</details>

### FaultlineGraph

**What links checkout and reports at 10:09?**

Accepted by the citation validator.

> Leading hypothesis — storage. Disk queue depth exceeded 900 on primary [E03]
> checkout → payments → ledger → storage [L03] [L05] [L06]
> reports → ledger → storage [L10] [L06]

<details>
<summary>Compare with the retrieved answer</summary>

> Leading hypothesis at 10:09 UTC — storage. Disk queue depth exceeded 900 on primary. [E03]
> checkout → payments → ledger → storage [L03] [L05] [L06]
> reports → ledger → storage [L10] [L06]
> Next check — Compare disk queue depth with write latency. Check whether a scheduled compaction overlaps the spike. [R01]

</details>

### MetricLens

**Net sales by region in February**

Accepted by the citation validator.

> North · Net sales = 265.00 USD [Q1]
> South · Net sales = 124.10 USD [Q2]
> West · Net sales = 382.00 USD [Q3]

<details>
<summary>Compare with the retrieved answer</summary>

> North · Net sales = 265.00 USD [Q1]
> South · Net sales = 124.10 USD [Q2]
> West · Net sales = 382.00 USD [Q3]
> Completed order value less refunds. Canceled orders contribute nothing. Refunds are assigned to the original order month. [D1]

</details>

Three prompts are an integration check. They do not establish general factual accuracy or model reliability. A partial summary can pass even if it omits useful context. Repeated runs may differ with server, model revision and hardware.

## Reproduce

The manual workflow runs all three checkouts on a single hosted runner. For a local replay, clone the three repositories as siblings, install FolioRAG's requirements, and start Ollama with the two model IDs below.

```sh
ollama pull all-minilm:22m
ollama pull qwen2.5:1.5b
export RAG_URL=http://127.0.0.1:11434/v1
python inference_check.py
```

The script uses a fresh in-memory index, sends synthetic examples to loopback and records every fallback alongside successful responses. See the workflow logs for the model IDs downloaded in the recorded run.
