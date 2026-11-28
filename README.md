# mfg-agent · Manufacturing Assistant Agent

A small LLM agent for a manufacturing shop floor. It decides by itself which tool to use:

1. **Equipment-manual RAG**: answers questions about operation, alarm codes, maintenance and troubleshooting from equipment manuals, and cites the manual section it used.
2. **Multi-objective scheduling optimizer (NSGA-II)**: assigns machining and molding jobs to machines while minimizing both **makespan** and **energy use**. It returns the Pareto front and a recommended trade-off plan, and re-plans when a machine goes down.

The NSGA-II part reuses the method from my undergraduate thesis on multi-objective resource reconfiguration. Here it is applied to a civilian job-shop setting and exposed as a tool the LLM can call.

```
user question
    │
    ▼
LLM (qwen-plus or DeepSeek, function calling) ──► search_manual ──► embed query → cosine top-k over manual chunks
    │        ▲                ──► get_shop_info
    │        └── tool results ──► optimize_schedule ──► NSGA-II → Pareto front → pick knee point
    ▼
answer with citations / schedule + trade-off explanation
```

## Example questions

- `ALM 2010 气压不足是什么原因？` → searches the CNC manual and answers with the section it came from
- `帮我排一下这批任务，尽量兼顾工期和电费` → runs NSGA-II and explains the recommended plan
- `IM-2 注塑机坏了，重新排一下` → re-optimizes without IM-2 and compares with the previous plan
- `AGV 报 E04，处理完以后今天的任务还能按原计划完成吗？` → uses both tools in one conversation

## Project layout

| File | What it does |
|---|---|
| `ingest.py` | Splits the manuals into chunks: first by `##` section, then long sections with a sliding window (400 chars, 80 overlap, cut at sentence ends). Each chunk gets a `doc title > section` prefix. Writes `data/chunks.jsonl` |
| `rag.py` | Batch embedding (text-embedding-v4), vector cache in `.npy`, cosine top-k retrieval, and a citation-style answer prompt that refuses when the manual has no answer |
| `optimizer.py` | NSGA-II from scratch: fast non-dominated sorting, crowding distance, binary tournament, uniform crossover, mutation, elitism. Objectives: makespan and energy (processing + idle). Choices: knee point, fastest, or lowest-energy plan |
| `agent.py` | Function-calling loop (max 6 steps), tool error handling, conversation memory, and a JSONL log of tool calls, latency and tokens |
| `eval_rag.py` | Retrieval evaluation on hand-written questions phrased differently from the manuals: hit@1, hit@3, MRR |
| `hybrid.py` | BM25 keyword retrieval from scratch (jieba tokens, stopword filter) and hybrid retrieval: vector top-20 + BM25 top-20 merged with Reciprocal Rank Fusion |
| `run_experiments.py` | Retrieval comparison: chunk size 200 / 400 / 800 × vector / BM25 / hybrid on the 50 evaluation questions; writes `data/exp/results.md` |
| `data/` | 3 sample equipment manuals, the shop data (7 machines, 24 jobs), 50 evaluation questions and 5 unanswerable questions |

## Run it

```bash
pip install -r requirements.txt
export DASHSCOPE_API_KEY=sk-...                 # Alibaba Cloud Model Studio (DashScope)
export DASHSCOPE_BASE_URL=https://...           # optional: your workspace's OpenAI-compatible endpoint
# optional: use DeepSeek as the chat model (embeddings still come from DashScope)
# export CHAT_PROVIDER=deepseek DEEPSEEK_API_KEY=sk-...

python ingest.py      # build data/chunks.jsonl
python eval_rag.py    # retrieval evaluation
python run_experiments.py   # chunk size x retrieval method comparison
python optimizer.py   # run the optimizer alone and save pareto.png
python agent.py       # chat with the agent
```

## Results

**Retrieval comparison (`run_experiments.py`, 50 questions, text-embedding-v4, top-5).** A hit means the labeled manual section is retrieved.

| chunk size | chunks | avg len | method | hit@1 | hit@3 | MRR |
|---|---|---|---|---|---|---|
| 200 | 36 | 184 | vector | **90%** | 98% | **0.94** |
| 200 | 36 | 184 | BM25 | 74% | 88% | 0.81 |
| 200 | 36 | 184 | hybrid (RRF) | 88% | 92% | 0.91 |
| 400 | 27 | 225 | vector | 88% | 98% | 0.93 |
| 400 | 27 | 225 | BM25 | 76% | 88% | 0.82 |
| 400 | 27 | 225 | hybrid (RRF) | 86% | 94% | 0.91 |
| 800 | 24 | 239 | vector | 88% | 98% | 0.93 |
| 800 | 24 | 239 | BM25 | 74% | 90% | 0.83 |
| 800 | 24 | 239 | hybrid (RRF) | 84% | 98% | 0.90 |

What I learned:

- **Hybrid retrieval did not beat pure vector retrieval here.** The questions are deliberately colloquial and share few words with the manuals (e.g. "导轨油用完了能不能拿液压油顶一下"), so BM25 ranks are noisy, and equal-weight RRF sometimes pushes down a correct vector top-1. BM25 did rescue keyword-heavy questions that vector search missed, such as "刀具寿命到了" and "料筒还没热透就转螺杆".
- **Stopwords mattered for BM25.** Before filtering words like 的 / 什么 / 能, hybrid hit@1 was 80% / 84% / 84%; after, 88% / 86% / 84%.
- **Chunk size barely matters for these manuals.** Most sections are shorter than 400 characters, so going from 400 to 800 only changes 27 → 24 chunks. Larger chunks also make a section-level hit easier, so these numbers do not show the cost of big chunks (longer context, less precise citations).
- With 15 questions hit@1 was 93%; with 50 it is 88% (same setup). The earlier number was optimistic.

Takeaway: whether to add BM25 depends on how real users ask. It should help with alarm codes and part numbers; for paraphrased questions, embeddings already do well. Next I would try weighted RRF or a reranker, and test on real manuals and real user questions.

**Scheduling (`optimizer.py`):** when IM-2 is taken offline, molding becomes the bottleneck. The recommended plan moves from 21.5 h / 1324.1 kWh to 33.0 h / 1276.7 kWh.

![Pareto front](pareto.png)

## How this was built

Built with AI-assisted coding (Claude Code). I chose the problem and the architecture, ran the evaluation, reviewed the agent's answers against the manuals, and drove the fixes. For example, I found that the model was adding troubleshooting steps that are not in the manual, so I tightened the grounding rules in the prompt. I also found that it misread the trade-off between plans, so I made the optimizer return the fastest and lowest-energy plans explicitly.

## Limitations and next steps

- The three manuals are **synthetic sample documents** written for this project. Next step: real public equipment manuals (PDF parsing, page-level citations).
- The 50 evaluation questions were written by the same author as the manuals, which biases the evaluation. Next steps: reranking, weighted fusion, answer-level grading, and a refusal test on `data/eval_unanswerable.jsonl`.
- The scheduling model is simplified: jobs are independent, with no sequence-dependent setup or due dates.
- Planned: FastAPI endpoint and Docker image.
