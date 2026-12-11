# Research to working prototype

## 当前执行阶段 · 2026-12-11

0.2.3 为两个本机 HTTP 入口移除了反向域名查询。[第一次 CI](https://github.com/Freedom-Jack/northstar-agent-memory/actions/runs/48867958649) 的 macOS 回归通过 3,253 项、跳过 40 项，本机 HTTP 测试耗时 35.6 秒，随后发行包的独立阅读器进程在 30 秒内未返回地址。已用禁用域名查询的测试复现依赖，并保留原启动时限。发行安装、原生 APFS 与完整回归在[每次推送](https://github.com/Freedom-Jack/northstar-agent-memory/actions/workflows/desktop.yml)独立执行，按相同 wheel 的 SHA-256 核查结果。下方为历次版本的记录。

0.2.3 的[首次重建](https://github.com/Freedom-Jack/northstar-agent-memory/actions/runs/48869320477)已通过 Mac 安装旅程。原生验收发现空镜像创建参数和 APFS 容器容量分别导致建盘失败与第二卷创建失败。测试程序改用 2 GiB 可写镜像，保留明文拒绝和加密卷读写两项要求。英文 Windows 环境还暴露出中文快捷方式改名后目标为空的问题。改用原生 Unicode Shell Link 接口，并在非当前代码页路径测试完整读写。不同构建以 wheel 摘要为准。

0.2.2 恢复了按历史日期查看当时已确认联系的能力，历史模式现在拒绝改变当前状态。修复版在冻结的真实 Edge 旅程中通过 31/31，原版为 18/31。已把旧加密库升级、草稿纠错的原文依据以及 Windows 测试资料边界纳入复验。[交付核对](docs/DELIVERY-STATE.md) · [修复回执](experiments/desktop-delivery/windows-022-historical-relations.json)

0.2.1 已在 Windows 与最小 Ubuntu 安装并通过个人资料恢复旅程。Mac 目标卷检测和默认目录操作的模拟回归已完成，独立的 APFS 与 LaunchServices 旅程等待获准使用的 Mac。公开测试集的 202 题已完成来源评测，两种 BM25 对照的证据召回均较高。后续语义比较沿用预先登记的门槛，长期效果需要自然使用记录。[本版证据](docs/ACCEPTANCE.md) · [来源检索评测](experiments/delivery-eval/public-heldout-retrieval.md)

Windows 和 Ubuntu 已运行个人版。macOS 与两者共享存储和读写逻辑，使用原生磁盘保护和启动入口，当前版本仍缺该平台独立回执。Linux 支持桌面与无桌面的单用户部署。用户已决定本轮保留部分宿主账号和信任缺口。设备验收、来源质量和长期使用价值分别追踪。[跨平台裁决](decisions/0003-platforms.md) · [交付状态](docs/DELIVERY-STATE.md) · [验收矩阵](docs/ACCEPTANCE.md)

## 2026-09-24 基础研究路线的原始记录

以下内容记录初始阶段当时的判断和预期实验顺序。

## 0 — Establish the problem (initial pass complete)

Deliverables: [charter](docs/charter.md), [foundation synthesis](research/foundations.md), three focused evidence reviews, an explicit process decision, and a synthetic goal/decision evaluation case.

Established user priority: remember decisions, reasons, personal goals and thoughts for both human and AI; support understanding and cross-conversation continuity as well.

Remaining uncertainty: real input types, preferred interaction, maintenance tolerance, and actual failure frequency. The literature review is selective, not exhaustive. No user interviews, memory benchmarks, or product trials have been run.

## 1 — Compare workflows before architecture (next)

Run [E001](experiments/README.md) with an archive/search baseline, a maintained narrative, and explicit records. Use the same synthetic evidence and the existing probes. Start manually; a short script is justified only to remove repetitive comparison work.

Record failures, time spent, corrections, and what the person/AI can reconstruct. Add independent heldout cases before choosing a design. Obtain a few voluntarily supplied real examples only when needed to test whether the synthetic scenarios reflect actual use.

Exit: one target workflow, scored comparisons, a written maintenance budget for the pilot, and an explanation of which differences require structure. If simple notes win, select them. If the comparison is inconclusive, change the discriminating case instead of expanding infrastructure.

## 2 — Select a bounded design

Write a decision record selecting representation, update semantics, human workflow, review policy, retrieval/context assembly, and storage. Trace each choice to observed needs. Record what remains tentative and how data can be exported or migrated.

Exit: concrete examples of capture, review, resumption, correction, historical inspection and deletion; an implementation plan small enough to test end to end; known unsupported cases.

## 3 — Build the smallest useful vertical slice

Candidate slice, subject to phase 1: manually capture a source/note; maintain a decision and its related goal; resume work from a concise current view; inspect reasons/history; correct or remove material; produce a task-scoped context packet for an AI.

Choose dependencies only after the design. Automated imports and provider adapters can wait. Add tests for meaningful update, provenance, selection, export and deletion behaviors. Use the synthetic probes as acceptance material, with additional heldout cases.

Exit: runnable local prototype with documented setup, an honest limitation list, repeatable evaluation and a recovery/export path. A demo of recall alone is insufficient.

## 4 — Test practical value

Run a proposed two-week individual pilot with baseline comparison and a delayed follow-up. Adjust duration before starting if it cannot observe the intended benefit. Measure ability to recover personal direction and decision rationale, assisted task success, sampled unassisted understanding, and total upkeep. Log missed or annoying reminders as well as helpful ones.

Exit: evidence to keep, narrow, redesign, or stop the approach. Report person-specific usability findings without claiming general efficacy or years-long reliability.

## 5 — Integrate and extend only where justified

Add selected AI interfaces, source imports, larger-corpus retrieval or richer organization when observed use warrants them. Verify the provider capabilities at that time. Test task-scoped disclosure, stale context, conflicting edits, source instructions, versioning and deletion across copies.

## Next-session starting point

Read the charter and E001 protocol. Prepare the three candidate representations from the fictional timeline, measure preparation/review time, and execute the probes without exposing their rubric to the answerer. Do not repeat the literature survey unless a specific design uncertainty needs evidence.
