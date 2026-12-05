# mfg-agent · Manufacturing Assistant Agent

A small LLM agent for a manufacturing shop floor. It decides by itself which tool to use:

1. **Equipment-manual RAG**: answers questions about operation, alarms, maintenance and troubleshooting from two real, public equipment manuals (PDF, English), and cites the file and page it used. Users can ask in Chinese.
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

- `主轴一个星期没用了，开机前要做什么？` → searches the Haas manual and answers "run the 20-minute warm-up program O09220 (idle > 4 days)", citing `haas_mill_2023.pdf · p.95`
- `帮我排一下这批任务，尽量兼顾工期和电费` → runs NSGA-II and explains the recommended plan
- `IM-2 注塑机坏了，重新排一下` → re-optimizes without IM-2 and compares with the previous plan
- `阀浇口控制器显示 FUSE 报警，修好之前 IM-2 先停，重新排一下` → uses both tools in one conversation

## Project layout

| File | What it does |
|---|---|
| `download_manuals.py` | Downloads the two PDF manuals from the makers' websites into `data/pdfs/` and checks their SHA-256. The PDFs are copyrighted, so they are not in the repo |
| `ingest_pdf.py` | Reads the PDFs page by page with PyMuPDF, removes running headers/footers (lines repeated on >30% of pages, digits masked), splits each page with a sliding window (800 chars, 160 overlap, cut at sentence ends). Every chunk keeps its file and page number. Writes `data/chunks.jsonl` |
| `run_pdf_experiments.py` | Retrieval comparison on the PDFs: chunk size 400 / 800 / 1600 × vector / BM25 / hybrid × question language; a hit = a labeled page; writes `data/exp/pdf_results.md` |
| `ingest.py` | (Earlier version, synthetic Markdown manuals) Splits the manuals into chunks: first by `##` section, then long sections with a sliding window (400 chars, 80 overlap, cut at sentence ends). Each chunk gets a `doc title > section` prefix. Writes `data/chunks.jsonl` |
| `rag.py` | Batch embedding (text-embedding-v4), vector cache in `.npy`, cosine top-k retrieval, and a citation-style answer prompt that refuses when the manual has no answer |
| `optimizer.py` | NSGA-II from scratch: fast non-dominated sorting, crowding distance, binary tournament, uniform crossover, mutation, elitism. Objectives: makespan and energy (processing + idle). Choices: knee point, fastest, or lowest-energy plan |
| `agent.py` | Function-calling loop (max 6 steps), tool error handling, conversation memory, and a JSONL log of tool calls, latency and tokens |
| `api.py` | FastAPI wrapper around the agent: `GET /health` and `POST /chat`. A `session_id` keeps a multi-turn conversation (history held in memory); a failed model call rolls back that turn and returns 502. Interactive docs at `/docs` |
| `Dockerfile` | `python:3.12-slim` image that serves `api.py` with uvicorn on port 8000. API keys are passed at run time with `-e`, never baked into the image; `.dockerignore` leaves out the PDFs, experiment outputs and `.env` |
| `eval_rag.py` | Retrieval evaluation on hand-written questions phrased differently from the manuals: hit@1, hit@3, MRR |
| `hybrid.py` | BM25 keyword retrieval from scratch (jieba tokens, lowercased, stopword filter) and hybrid retrieval: vector top-20 + BM25 top-20 merged with Reciprocal Rank Fusion. Chinese questions skip BM25, because the manuals are English |
| `run_experiments.py` | Retrieval comparison: chunk size 200 / 400 / 800 × vector / BM25 / hybrid on the 50 evaluation questions; writes `data/exp/results.md` |
| `run_agent_eval.py` | Agent evaluation: runs 43 requests through the full agent loop with real tool execution (multi-turn items replay earlier turns first) and reports tool selection, argument accuracy, retries, fabricated numbers and extra calls; writes `data/exp/agent_eval.md` |
| `analyze_logs.ipynb` | Pandas analysis of the two evaluation runs: tokens / latency / tool calls per category, token cost of the fix, model vs. tool time, problem items; writes `data/exp/log_analysis.md` and `log_analysis.png` |
| `agent_score.py` | Scoring for the agent evaluation: tool-set match (required vs. allowed tools) and `optimize_schedule` argument match, with self-tests |
| `data/` | `eval_pdf_questions.jsonl` (54 Chinese + 20 English questions on the PDFs, each labeled with the answer page), and from the earlier version: 3 synthetic Markdown manuals, the shop data (7 machines, 24 jobs), 50 retrieval questions, 5 unanswerable questions and 43 agent requests (`eval_agent.jsonl`) |

## Run it

```bash
pip install -r requirements.txt
export DASHSCOPE_API_KEY=sk-...                 # Alibaba Cloud Model Studio (DashScope)
export DASHSCOPE_BASE_URL=https://...           # optional: your workspace's OpenAI-compatible endpoint
# optional: use DeepSeek as the chat model (embeddings still come from DashScope)
# export CHAT_PROVIDER=deepseek DEEPSEEK_API_KEY=sk-...

python download_manuals.py   # fetch the two PDF manuals into data/pdfs/
python ingest_pdf.py         # build data/chunks.jsonl from the PDFs
python run_pdf_experiments.py   # chunk size x method x language comparison
python optimizer.py   # run the optimizer alone and save pareto.png
python agent.py       # chat with the agent
```

### As an HTTP API

```bash
uvicorn api:app --reload        # then open http://127.0.0.1:8000/docs
curl -X POST http://127.0.0.1:8000/chat -H "Content-Type: application/json" \
     -d '{"question": "What does alarm 253 mean?"}'
# reply: {"session_id": "...", "answer": "...", "tool_calls": [...], "seconds": ...}
# pass the same session_id with the next question to continue the conversation
```

### With Docker

Run `ingest_pdf.py` once first: the image copies `data/chunks.jsonl`, plus `data/chunk_vectors.npy` if you have already asked a question locally (otherwise the container embeds the chunks on its first request).

```bash
docker build -t mfg-agent .
docker run --rm -p 8000:8000 \
  -e DASHSCOPE_API_KEY=$DASHSCOPE_API_KEY \
  -e DASHSCOPE_BASE_URL=$DASHSCOPE_BASE_URL \
  mfg-agent
```

## Results

**Retrieval on real PDF manuals (`run_pdf_experiments.py`, text-embedding-v4, top-5).** Two public manuals: the Haas Mill Operator's Manual 2023 (187 pages) and the Mold-Masters SVG valve-gate controller manual for hot-runner injection molds (56 pages). 54 questions in Chinese (how operators here would ask) and 20 in English as a same-language control. Each question is labeled with the page(s) that answer it, checked against the PDF; a hit means a retrieved chunk comes from a labeled page.

hit@1 (hit@3 in brackets), chunk size 800 = the default:

| method | Chinese (54) | English (20) |
|---|---|---|
| vector | **83%** (94%) | 80% (95%) |
| BM25 | 6% (9%) | 65% (75%) |
| hybrid, equal-weight RRF | 69% (87%) | 70% (95%) |
| hybrid, Chinese skips BM25 | **83%** (94%) | 70% (95%) |

Across chunk sizes 400 / 800 / 1600, vector hit@1 on Chinese questions is 80% / 83% / 78%; on English, hybrid at 1600 is best (90%). Full table: `data/exp/pdf_results.md`.

What I learned:

- **Cross-lingual retrieval works with a multilingual embedding model, keyword search does not.** Chinese questions share no words with English pages. The 6% BM25 "hits" are only questions that contain English tokens (G90, M97, FUSE, N/Z). For all other Chinese questions every BM25 score is 0, and the top result is simply the last chunk (the contact page).
- **Equal-weight RRF lets a useless ranker drag down a good one.** Hybrid fell from 83% to 69% on Chinese questions, and to 48% at chunk size 1600. Routing by language (skip BM25 when the question contains Chinese) brought it back to 83% without hurting English.
- **Most vector misses are near misses.** Of the 9 Chinese questions not ranked first, 6 have the answer at rank 2–3, usually behind a neighbouring page (asked for p.167, got p.168). Two are not in the top 5: "手轮点动的倍率有哪几档？" retrieved the jog/override keys page instead of the jog-mode page, and a question that does not name the machine ("开门之前要先确认什么？"), which retrieved the injection-mold controller's safety pages instead of the mill's. A real system should filter by machine.
- **In the agent, the model translates the query itself.** Asked in Chinese, it called `search_manual("long-term shutdown startup preparation")` and answered in Chinese with the right page.

**Earlier: retrieval on the synthetic manuals (`run_experiments.py`, 50 questions, text-embedding-v4, top-5).** A hit means the labeled manual section is retrieved.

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

**Agent evaluation (`run_agent_eval.py`, 43 requests, qwen-plus, one run each; run while the agent still used the synthetic manuals).** 32 basic requests (manual lookup, shop info, task summary, scheduling, two-step, no tool needed) plus 11 harder ones: machines referred to by description ("那台慢的旧铣床", "IM-250 二号机"), a machine that does not exist ("CNC-9 坏了"), three multi-turn follow-ups ("那如果 IM-1 也停了呢？"), and a request that needs two tools.

| | tool selection | schedule args (final) | schedule args (1st try) | fabricated answers | avg extra tool calls | avg latency |
|---|---|---|---|---|---|---|
| before | 98% (42/43) | 90% (18/20) | 75% (15/20) | 3 | 0.6 | 9.9 s |
| after | **100%** (43/43) | **100%** (20/20) | **100%** (20/20) | **0** | 0.4 | 9.3 s |

"1st try" scores the first `optimize_schedule` call, before any tool error made the model retry. "Fabricated" means the answer quotes kWh figures although no scheduling call in that turn used valid machine ids.

What I found before the fix:

- **The model invented machine ids from machine names.** "2 号注塑机" became `IM-250-2` (the model name plus a number), even though it had just called `get_shop_info`, which lists the real id `IM-2`. Descriptions were also misread: "那台慢的旧铣床" was first mapped to `CNC-1` instead of the slow `CNC-3`.
- **After a tool error it sometimes made up a result.** For `IM-250-2` the tool returned `unknown machines`. Instead of retrying, the model wrote "已按 IM-2 重新优化：38.2 小时，496.8 kWh". Those numbers came from no tool call (real plans are around 1,300 kWh). For "CNC-9 坏了" it correctly said CNC-9 does not exist, then still reported a plan with invented numbers. My first answer check only looked for "不存在" and passed that answer; I only caught it by reading the answers, which is why I added the fabrication check.
- **Results were not stable across runs.** The same `IM-250-2` request was retried correctly in one run and fabricated in the next.
- A 100% score on the first 32 requests was not a sign of a strong agent. Those requests used exact machine ids, so they were too easy.

The fix:

1. The `unavailable_machines` schema is built from `shop.json`: an `enum` of the 7 valid ids, plus an id → name / type / speed list in the description. The model can only pick real ids and can match "slow old mill" to the right machine.
2. An unknown-id error now returns the list of valid machines, so a retry has what it needs.
3. A prompt rule: after a tool error, never write schedule numbers. Either call again with corrected arguments or report the error.

Caveats: one run per setup on 43 requests that I wrote and that the fix was designed against, so "after" is an upper bound, not a general accuracy. The enum works because the shop has 7 machines; a real plant with hundreds would need a lookup tool instead. One remaining flaw: for CNC-9 the fixed agent answered without calling any tool but cited `get_shop_info` as its source (it read the machine list from the schema), so citation accuracy is not measured yet.

**Log analysis (`analyze_logs.ipynb`, Pandas).** Where do the agent's time and tokens go, and what did the fix cost? Uses the per-request rows of both evaluation runs above (43 + 43). Tool time was measured by re-running every logged tool call locally; model time = total latency − tool time.

| category | n | avg tokens before → after | change | avg latency after | of which tools |
|---|---|---|---|---|---|
| no_tool | 2 | 882 → 1152 | +31% | 2.4 s | 0% |
| summary | 4 | 1733 → 2278 | +31% | 2.5 s | 0% |
| shop_info | 5 | 2485 → 3438 | +38% | 4.1 s | 0% |
| manual | 9 | 2702 → 3234 | +20% | 6.3 s | 8% |
| schedule | 10 | 4458 → 4429 | −1% | 14.2 s | 22% |
| hard | 11 | 4822 → 4808 | 0% | 11.6 s | 20% |
| multi_step | 2 | 4682 → 7903 | +69% | 18.2 s | 23% |
| **all** | 43 | 3545 → 3970 | **+12%** | 9.3 s (was 9.9) | |

What it shows:

- **The fix is not free.** The enum and the id → name list are part of the tool schema, which is sent with every request. Requests that call no tool at all went up by about 270 tokens, which is roughly the size of that fixed overhead. Lookup-type requests became 20–38% more expensive.
- **Scheduling requests did not get more expensive, because they stopped retrying.** Average tool calls dropped from 2.3 to 2.0 (schedule) and 1.7 to 1.5 (hard); the saved retry rounds cancel the larger schema. Overall: +12% tokens, −6% latency, and no fabricated answers.
- **Latency is mostly model rounds, not tools.** Even for scheduling, NSGA-II takes about 3 s of 14 s; 77–100% of the time is LLM calls. Making the optimizer faster would barely help; cutting model rounds would. One candidate: the model still calls `get_shop_info` before most scheduling requests, although the schema now already lists the machines.
- Latency correlates 0.81 with the number of tool calls and 0.96 with tool time. The second number looks like "tools are slow", but the time split shows otherwise: requests that run the optimizer also need more model rounds. Correlation alone would have pointed at the wrong fix.
- multi_step tokens rose 69% with the same number of tool calls. With only 2 requests and one run I have not explained this yet.

![log analysis](data/exp/log_analysis.png)

**Scheduling (`optimizer.py`):** when IM-2 is taken offline, molding becomes the bottleneck. The recommended plan moves from 21.5 h / 1324.1 kWh to 33.0 h / 1276.7 kWh.

![Pareto front](pareto.png)

## How this was built

Built with AI-assisted coding (Claude Code). I chose the problem and the architecture, ran the evaluation, reviewed the agent's answers against the manuals, and drove the fixes. For example, I found that the model was adding troubleshooting steps that are not in the manual, so I tightened the grounding rules in the prompt. I also found that it misread the trade-off between plans, so I made the optimizer return the fastest and lowest-energy plans explicitly.

## Limitations and next steps

- The manuals are now real PDFs, but the questions and page labels are still mine, written after reading the pages, so they are easier than real user questions. Text only: figures and tables that are images in the PDF are not read (no OCR).
- The shop data still uses made-up machine names (HR-850, IM-250) that do not match the manuals; the agent evaluation has not been re-run on the PDF manuals.
- Next for retrieval: filter by machine, and rerank to fix the neighbouring-page misses.
- The 50 questions on the synthetic manuals were written by the same author as the manuals, which biases that evaluation. Next steps: reranking, weighted fusion, answer-level grading, and a refusal test on `data/eval_unanswerable.jsonl`.
- The agent evaluation uses single runs at temperature 0.2 on author-written requests. Next steps: repeat each request several times to measure variance, add more paraphrased and multi-turn requests, and check that cited sources match the tools actually called.
- The scheduling model is simplified: jobs are independent, with no sequence-dependent setup or due dates.
- The API keeps sessions in process memory: they are lost on restart and not shared between workers. A real deployment would store them in Redis or a database, add authentication and rate limits, and stream the answer instead of waiting 6–15 s for the full reply.
