# LongMemEval semantic comparison on the available offline hardware

2026-12-11. The frozen public corpus and split were sized without generating predictions. All 500 reference-answer values were discarded as bytes before parsing. Gold turn IDs were used only for sizing the B3 evidence arm. The script applies the question-time cutoff, renders the release's actual B0 messages, and counts the current runner's calls. [Reproduction script](semantic_sizing.py) · [Aggregate receipt](evidence/longmemeval-semantic-sizing.json)

| Frozen split | Items | B0 reference items | Predictions across eight arms | B4 session builds | Minimum calls before judging | Runner plan, four B2 steps |
|---|---:|---:|---:|---:|---:|---:|
| Development | 50 | 50 | 400 | 2,220 | 2,620 | 2,770 |
| Test | 202 | 60 | 1,474 | 9,026 | 10,500 | 11,106 |

The eight arms are closed book, full history, BM25, agentic search, evidence-only, observation log, project state and Northstar. All 9,026 serialized held-out observation inputs are distinct. The test plan estimates 47,662,933 input tokens and 3,498,814 output tokens across roles. The latter uses assumed lengths, including session observation output. Grading all predictions in groups of eight would add about 185 calls before retries or calibration. Judgment batching across arms and code-graded cases can change that count. The four-way comparison alone (closed book, BM25, project state, Northstar) requires 808 test predictions. [Harness design](../../docs/PROTOTYPE.md)

At a hypothetical 24 hosted calls per day, the 10,500-call minimum would take 438 days, or 34 days for the four-way comparison. The existing 24/day setting governs project maintenance. It supplies no hosted evaluation quota. Offline inference has a separate compute budget. No throughput estimate was measured for a protocol-eligible local answerer.

**Full-history context.** The official Qwen3-4B Q4_K_M vocabulary counted 23,398–112,380 tokens per test B0 user message, median 109,784.5, including the question and source IDs. Sixty of sixty exceed 8,192; 59 exceed native 32,768; all are below the model card's extended 131,072 before chat framing and generation. The repository's character estimate overstates this model's measured lengths. The Windows host has an RTX 2060 with 6 GiB VRAM and 15.8 GiB system RAM. With 36 layers, eight KV heads, 128-dimensional heads and f16 KV, 32,768 tokens need 4.5 GiB KV; 112,380 need 15.43 GiB. The verified Q4 weights occupy another 2.33 GiB on disk. Quantized KV, offload or another long-context model would require their own measured fit and throughput. [Official model card](https://huggingface.co/Qwen/Qwen3-4B) · [Model configuration](https://huggingface.co/Qwen/Qwen3-4B/blob/main/config.json) · [Frozen GGUF](https://huggingface.co/Qwen/Qwen3-4B-GGUF/tree/bc640142c66e1fdd12af0bd68f40445458f3869b)

**Reuse and eligibility.** The historic Claude Opus 5.5 / GPT-6.1 Sol results cover development; B0/B4 covered 15 development items. NS-D and E001 use different questions. The frozen 202-item source-retrieval study produced no semantic predictions. Inventory found no matching held-out prediction set or installed second local answerer family. Qwen is the separate judge candidate. Its calibration, even if successful, cannot supply independent matching answers. Completing the public semantic comparison requires an independent answerer with verified context coverage, a frozen answer prompt and worker configuration, calibrated independent grading, and sufficient evaluation compute. No semantic score is available from this assessment. [Historical baselines](../../docs/EXPLORATION.md) · [Retrieval study](public-heldout-retrieval.md)

The Windows reproduction used llama.cpp b13171. The tokenizer executable SHA-256 was `808bd7deb2d4c35c3181b48897c879b3c88b0921df971a3b62419995645a169f`. To reproduce in an environment containing the release package, run the command below with the pinned public JSON and Qwen GGUF. Omitting the last two options gives the model-free call counts and character estimates alone.

```text
python -I experiments/delivery-eval/semantic_sizing.py CORPUS.json --tokenizer PATH_TO_LLAMA_TOKENIZE --gguf PATH_TO_QWEN3_4B_Q4_K_M
```
