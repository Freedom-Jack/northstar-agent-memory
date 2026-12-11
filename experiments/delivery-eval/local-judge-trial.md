# Development calibration of a local Qwen judge

This trial tests whether an account-free, independently sourced model can grade answers under Northstar's existing QA rubric. It is a separate evaluation tool. The installed application and its production provider settings were left intact.

The evaluator pinned Qwen3-4B Q4_K_M model revision `bc640142`, the b13171 Windows x64 Vulkan distribution of llama.cpp, the exact 0.2.1 QA evaluator, a new independent development probe ledger, the batch order, decoding options and acceptance criteria before submitting a single grading prompt. The GGUF and native archive matched the SHA-256 values published by their maintainers, and the extracted native executables and libraries matched that archive. [Qwen weights](https://huggingface.co/Qwen/Qwen3-4B-GGUF/tree/bc640142c66e1fdd12af0bd68f40445458f3869b) · [llama.cpp release](https://github.com/ggml-org/llama.cpp/releases/tag/b13171) · [Frozen conditions](evidence/local-judge-qwen4b-freeze.json)

All 50 items come from the previously frozen public development split. An OpenAI Codex collaborator authored 50 reference-grounded positive paraphrases, 50 wrong but topical answers, 36 vague answers, 9 superseded answers supported by dated development evidence, and 8 incomplete answers. All 10 development abstention items are represented. No positive was identical to the normalized reference, five contained the full reference, and no negative contained it. These labels were independently constructed without access to the judge's predictions. They have no independent human adjudication, and the two smallest negative groups have limited precision. The final 202 items supplied no inputs. [Probe curation receipt](evidence/longmemeval-dev-judge-probe-freeze.json)

The release's QA judge mixes different items in batches of eight, shuffles probes with the original seed, and uses its existing category-specific prompt, output schema, fallback for malformed batches, and acceptance rules. A local transport submits those messages to the pinned model with temperature zero and thinking disabled, and returns the labels to the original release scorer. The judge receives a question, reference and proposed response, plus the release's grading instructions. It does not receive the expected calibration label or a model-generated retriever answer.

The service bound only to authenticated IPv4 loopback, disabled web UI, enabled llama.cpp offline mode, and loaded the model from a verified local path. The client disabled proxies and refused redirects. The NVIDIA RTX 2060 served an 8,192-token context with one active slot. Private resumable responses retained only labels, pairing IDs, timings and usage. Content, model rationales and per-probe grades are excluded from public receipts. [Calibration driver](local_judge_trial.py)

## Measured calibration

The release scorer accepted this candidate under its point-estimate rule. It accepted 49 of 50 positives (98.0%) and falsely accepted 10 of 103 negatives (9.71%). The required rates were at least 85% and strictly below 10%, respectively, with at least 60 negatives. One additional false acceptance would have failed the negative gate. The reported Wilson 95% upper bound on the false-accept rate was 16.96%. A stricter rule requiring that upper bound to be below 10% would fail. Several probes share each underlying question and source, and the study used newly authored labels. [Measured calibration](evidence/local-judge-qwen4b-calibration.json)

| Negative type | False accepts | Number tested |
| --- | ---: | ---: |
| Wrong but on topic | 5 | 50 |
| Vague | 4 | 36 |
| Superseded | 1 | 9 |
| Incomplete | 0 | 8 |

Twenty local requests used 28,246 input and 7,562 output tokens. Wall time was 239.814 seconds, including 35.978 seconds to load the model. The native process peaked at 5,433,987,072 bytes of resident memory. Whole-device NVIDIA memory use was sampled at 10 MiB before loading, 3,634 MiB after loading, and 3,680 MiB at the end. Downloaded weights, runtime archive and extracted binaries occupied 2,647,973,152 bytes. External inference calls and metered cost were zero.

All results are scoped to this Qwen quantization, native build, QA prompt and schema, non-thinking decoding options, and batch size. This establishes an evaluation-only candidate for short reference-based QA. It supplies no performance result for the final 202 public questions, a long-context answerer, the E001 0–2 narrative rubric or live Claude/ChatGPT host behavior.

## Check against known direct answers

A separate preregistration bound the same local judge and scorer, all 48 existing signed-in GPT-6 Astra answers from D3, their 12 original questions and exact reference targets, the fixed four arms, and the original deterministic score file. The evaluator hid the arm and original score from the judge. It supplied no new model-generated answers and used no subscription. The judge agreed with the original grading on all 48 responses, comprising 38 correct and 10 incorrect. The seven offline requests took 41.79 seconds in total including load, and used 7,791 input and 1,740 output tokens. Four arms share the same questions, and some responses are repeated. These data show concordance for short, already known cases. [D3 freeze](evidence/local-judge-qwen4b-D3-freeze.json) · [D3 result](evidence/local-judge-qwen4b-D3.json) · [Driver](local_judge_concordance.py)

The two native server processes exited after their runs. The dedicated scratch directory's GGUF, native runtime archive and extracted binary files were removed. The curation, small private scoring caches and aggregate receipts remain. Reproducing the study requires the immutable probe inputs named in the freeze plus the verified first-party downloads. [Cleanup receipt](evidence/local-judge-scoped-cleanup.json)
