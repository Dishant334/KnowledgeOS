# Code RAG evaluation report

_2026-11-29 02:11 | 8 questions (7 answerable, 1 out of scope) | corpus: 24 source files, 129 chunks | split: test | chunking: ast, header off, identifiers whole, files, project map off, code prompt, top-5, 3000 tokens_

Generator: **ollama (qwen3:8b)** | RAGAS judge: **ollama (qwen3:8b)** | embeddings: BAAI/bge-large-en-v1.5 + BM25 | reranker: BAAI/bge-reranker-base | cost: 0


## 1. Retrieval quality (no LLM, exact string matching)

Higher is better. Hit@5 and Recall@5 say whether the answer was found; Precision@5 and MRR say how clean and well ordered the results are. The last two rows show what survives the prompt's 3000-token budget.

| metric | dense | hybrid | hybrid+rerank |
|---|---|---|---|
| Hit@5 (all needed passages found) | 0.71 | 0.57 | 0.71 |
| Recall@5 | 0.75 | 0.75 | 0.79 |
| Precision@5 (fraction of chunks that are relevant) | 0.20 | 0.23 | 0.26 |
| MRR (right chunk near the top) | 0.61 | 0.79 | 0.79 |
| Needed passage actually reached the LLM (Hit in prompt) | 0.71 | 0.57 | 0.71 |
| Chunks that fit in the prompt (of 5) | 5.0 | 5.0 | 5.0 |

## 2. RAGAS (LLM-as-judge, 0 to 1)

Judge: ollama (qwen3:8b). Use the DIFFERENCES between columns; a small local judge is noisy in absolute terms. Scored samples per metric: dense: faithfulness -, answer_relevancy -, context_precision -, context_recall -; hybrid: faithfulness -, answer_relevancy -, context_precision -, context_recall -; hybrid+rerank: faithfulness 7/7, answer_relevancy 7/7, context_precision 7/7, context_recall 7/7.

| metric | dense | hybrid | hybrid+rerank |
|---|---|---|---|
| Faithfulness (no hallucination) | - | - | 0.82 |
| Answer relevancy | - | - | 0.66 |
| Context precision | - | - | 0.94 |
| Context recall | - | - | 1.00 |

## 3. Answer behaviour (exact checks)

| metric | dense | hybrid | hybrid+rerank |
|---|---|---|---|
| Answers correct (matches golden answer) | 0.71 | 0.71 | 0.71 |
| False refusals (said no although answerable) | 0.00 | 0.00 | 0.00 |
| Cites an expected file | 1.00 | 1.00 | 1.00 |
| Citation precision | 1.00 | 1.00 | 1.00 |
| Cites the expected file AND its lines | 0.71 | 0.86 | 0.86 |
| Citation line precision (citations on target) | 0.71 | 0.79 | 0.76 |
| Refuses out-of-scope questions | 1.00 | 1.00 | 1.00 |

## 4. Cost and speed

Cost per query is 0 (local models only). Latencies come from a laptop that was also doing other work: read them as rough.

| metric | dense | hybrid | hybrid+rerank |
|---|---|---|---|
| Retrieval latency p50 (ms) | 374 | 288 | 2502 |
| Generation latency p50 (s) | 5.8 | 5.6 | 7.0 |
| Generation latency p95 (s) | 9.8 | 14.1 | 19.1 |
| Tokens per question | 1452 | 1633 | 1748 |

## 5. Hit@5 by question type

| type (n) | dense | hybrid | hybrid+rerank |
|---|---|---|---|
| direct (2) | 0.50 | 0.50 | 0.50 |
| distractor (1) | 1.00 | 1.00 | 1.00 |
| global (1) | 0.00 | 0.00 | 1.00 |
| multi (1) | 1.00 | 0.00 | 0.00 |
| paraphrase (2) | 1.00 | 1.00 | 1.00 |

## 6. Questions still failing in 'hybrid+rerank' (where to look next)

- c18 (direct): How many long-term memory facts can one user have at most?  ->  'The maximum number of long-term memory facts a user can have is determined by the constant `MAX_MEMORIES_PER_U'
- c23 (multi): After how long is an empty chat treated as abandoned, and what is removed with it?  ->  'An empty chat is treated as abandoned after **2 hours** (as defined by the `ABANDONED_AFTER` variable, which i'
- c24 (global): Where in the project is the Retry-After header handled?  ->  'The **Retry-After** header is handled in multiple parts of the project:\n\n1. **In the `reject` function** [1], '

_commit 60ac105_
