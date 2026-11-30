# Codebase evaluation: side-by-side comparison

Reference (first column): **zip_nomap**. Every other cell shows its difference from the reference. All numbers were recomputed from each run's raw samples with the same code.

## Runs

| run | chunking | chunks | questions | RAGAS judge | commit |
|---|---|---|---|---|---|
| zip_nomap | ast, header off, identifiers whole, zip, project map off, code prompt, top-5, 3000 tokens | 129 | 17 | none | a64163c |
| zip_map | ast, header off, identifiers whole, zip, project map on, code prompt, top-5, 3000 tokens | 131 | 17 | none | a64163c |

## Retrieval configuration: `dense`

### Retrieval quality (exact)

| metric | zip_nomap | zip_map |
|---|---|---|
| Hit@5 (all needed passages found) | 0.86 | 0.86 (=) |
| Recall@5 | 0.92 | 0.92 (=) |
| Precision@5 (fraction of chunks that are relevant) | 0.23 | 0.23 (=) |
| MRR (right chunk near the top) | 0.77 | 0.73 (-0.04 worse) |
| Needed passage actually reached the LLM (Hit in prompt) | 0.86 | 0.86 (=) |
| Chunks that fit in the prompt (of 5) | 5.0 | 5.0 (=) |

### Answer behaviour (exact)

| metric | zip_nomap | zip_map |
|---|---|---|
| Answers correct (matches golden answer) | 0.86 | 0.86 (=) |
| False refusals (said no although answerable) | 0.00 | 0.00 (=) |
| Cites an expected file | 0.00 | 0.00 (=) |
| Citation precision | 0.00 | 0.00 (=) |
| Cites the expected file AND its lines | 0.93 | 0.93 (=) |
| Citation line precision (citations on target) | 0.75 | 0.85 (+0.09 better) |
| Refuses out-of-scope questions | 1.00 | 1.00 (=) |

### Speed (rough)

| metric | zip_nomap | zip_map |
|---|---|---|
| Retrieval latency p50 (ms) | 340 | 332 (-9 better) |
| Generation latency p50 (s) | 5.8 | 6.5 (+0.7 worse) |
| Generation latency p95 (s) | 14.9 | 12.5 (-2.4 better) |
| Tokens per question | 1681 | 1743 (+62 worse) |

## Retrieval configuration: `hybrid`

### Retrieval quality (exact)

| metric | zip_nomap | zip_map |
|---|---|---|
| Hit@5 (all needed passages found) | 0.93 | 0.86 (-0.07 worse) |
| Recall@5 | 0.95 | 0.92 (-0.04 worse) |
| Precision@5 (fraction of chunks that are relevant) | 0.24 | 0.23 (-0.01 worse) |
| MRR (right chunk near the top) | 0.77 | 0.77 (=) |
| Needed passage actually reached the LLM (Hit in prompt) | 0.93 | 0.86 (-0.07 worse) |
| Chunks that fit in the prompt (of 5) | 5.0 | 5.0 (=) |

### Answer behaviour (exact)

| metric | zip_nomap | zip_map |
|---|---|---|
| Answers correct (matches golden answer) | 0.86 | 0.93 (+0.07 better) |
| False refusals (said no although answerable) | 0.00 | 0.00 (=) |
| Cites an expected file | 0.00 | 0.00 (=) |
| Citation precision | 0.00 | 0.00 (=) |
| Cites the expected file AND its lines | 1.00 | 0.93 (-0.07 worse) |
| Citation line precision (citations on target) | 0.90 | 0.77 (-0.13 worse) |
| Refuses out-of-scope questions | 1.00 | 1.00 (=) |

### Speed (rough)

| metric | zip_nomap | zip_map |
|---|---|---|
| Retrieval latency p50 (ms) | 313 | 306 (-7 better) |
| Generation latency p50 (s) | 5.8 | 6.3 (+0.5 worse) |
| Generation latency p95 (s) | 13.1 | 17.9 (+4.9 worse) |
| Tokens per question | 1698 | 1693 (-4 better) |

## Retrieval configuration: `hybrid+rerank`

### Retrieval quality (exact)

| metric | zip_nomap | zip_map |
|---|---|---|
| Hit@5 (all needed passages found) | 0.79 | 0.79 (=) |
| Recall@5 | 0.90 | 0.90 (=) |
| Precision@5 (fraction of chunks that are relevant) | 0.23 | 0.23 (=) |
| MRR (right chunk near the top) | 0.80 | 0.80 (=) |
| Needed passage actually reached the LLM (Hit in prompt) | 0.79 | 0.79 (=) |
| Chunks that fit in the prompt (of 5) | 5.0 | 5.0 (=) |

### Answer behaviour (exact)

| metric | zip_nomap | zip_map |
|---|---|---|
| Answers correct (matches golden answer) | 0.86 | 0.93 (+0.07 better) |
| False refusals (said no although answerable) | 0.00 | 0.00 (=) |
| Cites an expected file | 0.00 | 0.00 (=) |
| Citation precision | 0.00 | 0.00 (=) |
| Cites the expected file AND its lines | 0.93 | 0.86 (-0.07 worse) |
| Citation line precision (citations on target) | 0.77 | 0.74 (-0.04 worse) |
| Refuses out-of-scope questions | 1.00 | 1.00 (=) |

### Speed (rough)

| metric | zip_nomap | zip_map |
|---|---|---|
| Retrieval latency p50 (ms) | 2474 | 2769 (+295 worse) |
| Generation latency p50 (s) | 7.0 | 6.2 (-0.8 better) |
| Generation latency p95 (s) | 14.3 | 13.0 (-1.3 better) |
| Tokens per question | 1768 | 1839 (+71 worse) |

## Which questions changed outcome

A question counts when its retrieval hit or its answer correctness differs from the reference run.

### zip_map vs zip_nomap, `dense`: 0 question(s)

- none

### zip_map vs zip_nomap, `hybrid`: 2 question(s)

- c11 (multi): What upload size limit does the backend enforce, and what does the frontend say when a file is bigger?  ->  retrieval hit 1 -> 0
- c14 (global): Which parts of the project produce or handle a 429 Too Many Requests response?  ->  answer correct 0 -> 1

### zip_map vs zip_nomap, `hybrid+rerank`: 1 question(s)

- c13 (global): In which files is the 20 MB file size limit written down?  ->  answer correct 0 -> 1

