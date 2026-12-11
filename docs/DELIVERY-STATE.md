# Local personal edition · execution record

## 0.2.2 交付核对 · 2026-12-11

**当前用户入口。** Windows 已从本机开始菜单实际打开 0.2.2 知识地图，新进程的本地页面返回 HTTP 200。注册项目、DPAPI/SQLCipher 和已有 Codex 计划每日 24 次的设置保留。升级前的五文件加密恢复副本保存在 `%LOCALAPPDATA%\Northstar\backups`。[开始菜单回执](../experiments/desktop-delivery/windows-022-start-menu.json) · [后台与备份](../experiments/desktop-delivery/windows-022-active.json)

**已修复。** 在相同的历史浏览协议下，原版 Edge 通过 18/31，最终 wheel 的 Windows Edge 和 Ubuntu Chromium 均通过 31/31。两个 OS 的真实加密旧库均经五个独立进程完成升级、备份与恢复。草稿复核 P10 从首先给出 3/5 条原始依据提高到 5/5 条，原来的 1/2 语义评分保留。Windows 合成存储的例外现在需要测试标记和用户临时目录两个条件。完整说明与逐项证据见[验收矩阵](ACCEPTANCE.md)。

**可恢复交付。** 安装包为 `dist/Northstar-0.2.2-local.zip`（SHA-256 `1a8073ebc25099f6674257cb5de39556c23fe09b4d1dda9e4479d78d400ea71b`），wheel 为 `c6c34a1006f8dbc13821c946808e18ccafe9ee8dc5ae1c785ea042cd2c739089`。同目录的 `Northstar-0.2.2-source-and-evidence.zip` 提供源码、测试和证据，`SHA256SUMS.txt` 保存三个发行版本的摘要。Ubuntu 原生进程使用 24.04.5 / WSL2，已导出回执并释放专用测试盘。

**发布更新 · 2026-12-11。** 本次获准发布源码、合成测试和脱敏证据。原始聊天、个人项目绑定和本地发行物留在本机。CI 从 Git 检出内容重建候选包，按新的 SHA-256 单独验收。Mac 原生运行需检查对应包的 `verify_release.py --install` 与 `macos_journey.py` 回执。下方旧版本的发布限制仅描述当时状态。

**剩余依赖。** Claude 登录后的 Code/Desktop 对话、普通 ChatGPT Chat 私人连接、Codex 交互式钩子审阅继续保留。202 题的最终回答语义对照需要独立回答模型与相应的评测计算资源。自然使用的长期收益仍需要时间观察。

0.2.2 最终完整回归在 Windows 上为 3,262 项通过、31 项跳过，Ubuntu 上为 3,278 项通过、15 项跳过，两边均无失败。后续从本节所列发行物和 [AC01–AC14 的实际证据](ACCEPTANCE.md) 恢复。

当前发布状态见[验收矩阵](ACCEPTANCE.md)，日常入口见[安装手册](LOCAL-EDITION.md)。Windows 和 Ubuntu 已完成实际安装，macOS 当前版本待该平台回执。用户已决定本轮保留部分宿主账号和信任缺口。本页顶部给出当前恢复位置，下方保留各版本当时的执行记录。

## Initial execution checkpoint

2026-12-11. Original user messages 001–013 (seven user turns), current execution brief, AC01–14, local charter and remote goal reviewed. GitHub master fetched and fast-forwarded from e71eaf9 to 18dd769. Local foundation files retained. The private handoff remains outside the Git index.

| Work | Responsible implementation | Verification required |
|---|---|---|
| Capture, four host adapters | connectors, existing Claude capture | separately test each host, distinguish protocol from client |
| Source-backed update and correction | maintenance, existing SQLite history | restart, correction, idempotence, source and time |
| Consent, delivery, map, focus | product and local client | actual capture to source and handoff, scopes and no-memory |
| Installation, upgrade, recovery | local operations | Windows fresh install, macOS execution, corruption and restore |
| Measurement | existing harness plus synthetic holdout | preregistered outcomes, relevant baselines, live model and host |

Initial judgment before reading the dossier: remote capture and replay justify extending the existing stores. Three separate outputs need testing: task-specific evidence, a short map of the person's own understanding, and a post-answer intervention grounded in the current goal. A local protocol result alone cannot establish that any actual Chat client can deliver them.

Recovery entry: read this file, current changes and the evidence ledger. Continue the implementation and test work above. No public push authorized or performed.

## Checkpoint · Windows integration and first freeze

Completed source reconciliation, dependency lock/sync, scope identity and consent boundary, source-backed maintenance, ordinary host tools, a local map, recovery operations and after-answer focus. Local synthetic two-thread Codex capture/recall and native source look-up observed. The Claude Code client connected to MCP but lacked a signed-in model. Production-volume BitLocker verification from the current Windows account is access-denied; enrollment is isolated from tests. Project configs installed locally without altering global trust. No Mac runner connected yet.

The first frozen context trial returned 4/8 for full helpful evidence and 4/4 for avoiding unnecessary context. Those failures remain on the record. A separate replication was frozen before fixes. Next actions: complete revised passage/correction/assistant routing, run original regressions and independent replication, complete Windows installation/restore/UI and audit per AC01–14.

## Checkpoint · encrypted Windows profile and prospective evaluation

The registered Windows profile was converted with the user's explicit approval to current-user DPAPI plus SQLCipher 4.20.0. A fresh process verified the key/integrity and preserved project registration. A separate encrypted synthetic CLI journey exercised capture → maintenance → corrected current view → worker restart → encrypted backup/restore → forgetting and full erasure. The archive and original store did not contain the plaintext canary. The encrypted snapshot does not promise recovery after a lost Windows identity.

Prospective D2 recovered 6/8 helpful sets and passed 10/12 downstream. Final D3 recovered 8/8 and passed 12/12, with 4/4 inappropriate contexts withheld. Earlier failures remain in [all prospective waves](../experiments/delivery-eval/evidence/prospective-summary.json). An independent source-selection regression exposed a retired turn via raw retrieval. The repair suppresses ID-only retirement dependencies even if deselected, and all 12 final model inputs retained frozen parity. Real approved Codex restart used a second thread, kept generated context out of the new user's transcript, and recovered its random goal ID.

The nine previously supplied private development checkpoints ran only inside a disposable SQLCipher profile without an external model. Case labels did not enter storage or retrieval. An unavailable future reference was excluded. Per-case numerical diagnostics remain under ignored `.local/`. Next actions are to finish clean-wheel deployment, verify bilingual model lookup and accepted-handoff smoke, inspect the complete regression log, and finalize each external account/host boundary.

## Checkpoint · cross-session delivery and release preparation

The authorized real Windows account now has a populated program installation, a verified encrypted profile containing its original project registration, and a separately verified running worker. The only real registration is the requested project. The private handoff was not imported into that profile. A separate synthetic installation crossed signed-in host capture → metered background extraction → second host/source lookup → authenticated reader edit → separate process → encrypted restore. All 14 checks passed. The first isolated wheel repeated the same checks in 29.26 s. The real browser tested refresh, historical date control, edit, and source. Cross-language query-only model retrieval and authorized restart were exercised. The full Windows suite passed 3,202 tests with 8 skips after fixes for old scope migration, snapshot sidecars and secret scrubbing performance.

E001 exposed materially worse qualitative answers than the archive baseline despite passing short-code retrieval. Separate runs retain all 15 semantic questions and the real erasure audit, including failures. Corrections cover disclosed identifiers in admin echoes, explicit terminal goals, ownership questions, quoting and scope checks. The optional plan arm uses only synthetic data and preserves costs. Remaining local work at this checkpoint is exact final release build and rerun, launcher installation, maintenance authorization fencing and final known-case verification. Interactive native hook review, account-authenticated Claude surfaces, the ordinary ChatGPT tunnel and a real Mac runtime still require their own receipts. A persistent model policy for the real project requires the user's separate per-destination consent; local maintenance remains available meanwhile.

## 交付状态 · 2026-12-11

Windows 0.2.0 已装入用户级工具目录，实际项目也有已启动并验证的开始菜单入口。用户分别授权了真实注册资料的加密转换、此项目今后用现有 Codex 计划维护。独立进程核对结果为一个已登记项目、OpenAI、每 UTC 日 24 次、后台运行、最近状态 ok。没有自动导入既往的全账户聊天。两个真实 reader 在同一加密项目同时具有不同权限，已验证原文、助手记录、地图、关系、focus 以及跨项目交付都服从绑定权限。

发布 wheel SHA-256 为 `5d44df712a8fa644932577dab2cf032cfe332e36805c9f4be3974601cec2eaea`。实际安装的 109 个运行时文件与该 wheel 字节相同。内置验证器重新安装到独立环境通过。已安装的程序在 27.81 秒内通过 14 项真实跨会话、维护和恢复检查。最终完整 Windows 回归为 3,221 通过、8 跳过。[发布验收](ACCEPTANCE.md) · [运行证据](../experiments/desktop-delivery/windows-installed-live.json) · [完整回归](../experiments/desktop-delivery/windows-regression.txt)

E001 原文搜索 25/30，本地规则 20/30，授权模型维护 17/30。后续两个已知失败的独立重跑得 1/4。再修复长对话中只重复“仍暂停”而漏掉原始原因与复核条件的问题，最新 P09 已从 E11、E18 找回全部相关原文片段；那次只验证来源，尚无新回答分数。全部原成绩保留。长期收益与整体优于简单搜索仍未建立。[E001 全部结果](../experiments/results/E001-results.md)

**恢复执行入口**。先读此处、验收矩阵和四宿主指南，再核对安装 wheel 摘要与用户新提供的设备或账户信息。直接继续以下尚缺的外部证据。

1. 实体或已授权虚拟 Mac 上解压交付包，执行 `uv run --no-project --python 3.14 verify_release.py --install`，收集独立旅程、实际磁盘保护及原生入口回执。
2. Claude Code 已连接 MCP，Claude Desktop 已用户级安装且实际启动，均需用户在宿主登录/审阅后，才可跑真实的跨聊天来源取用。已隔离的 CLI、MCP 与未登录 Desktop 探针见[本机记录](../experiments/desktop-delivery/windows-claude-hosts.md)。
3. 用户通过项目内 Codex `/hooks` 审阅后，重新检查正常交互式会话的 prompt/stop 捕获。普通 ChatGPT 的私人 tunnel 和 App 授权就绪后，在普通 Chat 中执行独立的实际来源读取，分别记录自动能力缺口。
4. 如获得另一已授权模型族和校准条件，按既有协议评分未打开的 202 个公开留出 ID。软件安装和本地日常维护不依赖这一项。原始私人包不入 Git，未向远端推送。

## 跨平台续作 · 2026-12-11

用户明确了 Windows、macOS 和未来 Linux 云端形态，并决定本轮保留账号和宿主信任缺口。实现围绕一份来源、一个项目权限模型和一个 wheel。Linux 无桌面单用户服务已可用。macOS 仍是独立验收对象。多租户共享、跨机同步和公网服务没有部署。

- 已实现并核验 Linux XDG、老资料定位、设备身份、无桌面 CLI、浏览器与 stdio、当前用户外部密钥、SQLCipher、备份和恢复。首次 Ubuntu 全量运行发现采集超时、依赖旧储存行为的夹具、早期保护失败的错误处理，以及源码伴随包缺少 .gitignore。每个失败均保留原断言意图，在原生 Ubuntu 单独复验。两个现存配置不会被自动合并。
- 已完成 Windows 与 Ubuntu 的用户安装，最终 wheel 摘要为 `f402a1d7384019d1bb88e334e622284cc5be94bbf62ca38c385ede4f447589fd`。两台运行环境各有 110 个文件与发行 wheel 一致。已实际验证 Windows 运行中的个人配置仍只授权登记项目的现有 Codex 计划，每 UTC 日上限 24 次。已验证空登录和保存的 API key 都会在模型调用前被拒绝。实际 Codex 套餐登录为阳性对照。
- Ubuntu 的普通用户在 systemd 255 下启动、重启和停止后台任务，在 Linux Chromium 160 中查阅与更正原文。Windows 最终安装的真实双线程旅程通过 14/14 项。应用保持同一套来源、纠正、权限、恢复语义。[平台验收](ACCEPTANCE.md) · [Linux 服务](HEADLESS.md) · [设计裁决](../decisions/0003-platforms.md)
- E001 最新修复在单个已知 P09 问题上获得 2/2，新答案与独立匿名评分共两次套餐请求。P10 最近一次评分仍为 1/2。原整组结果和三轮前瞻结果照原分母保留。最终版本重跑了 D3 的全部 12 个交付包及源 ID 核对。[P09 回执](../experiments/results/E001-P09-followup-05/summary.json) · [D3 核对](../experiments/delivery-eval/evidence/platform-release-D3-parity.json)

本轮保留的宿主项有普通 ChatGPT Chat 私人连接、Claude 登录后的对话与 Codex 交互钩子审阅。待取得 macOS 实机或已授权的 macOS CI，可从同一安装包运行验证器，再单独记录磁盘保护与宿主实测。未来研究另需独立评分者和自然使用时间。完整状态按 [AC01–AC14](ACCEPTANCE.md) 逐项恢复。

最终用户入口及两个 Chat 模板已绑定 Windows 用户级安装。开始菜单实际打开地图得到 HTTP 200，已运行的项目后台保持授权的模型与每日上限。Windows 全量 3,239 通过、31 跳过，Ubuntu 全量 3,256 通过、14 跳过。Linux 来宾重新启动后自动处理了此前积压的来源；独立 SSH 转发环境中的 Chromium 能查到该场景的合成原文。已导出 Linux 运行资料，释放专用测试磁盘。安装包 SHA-256 为 `bc8a8fb59e7f3798cf31c1a391820fea2c392df43cafe06ed6c3d5c4af4f8837`。交付目录中的 `SHA256SUMS.txt` 同时列出安装包、源码与证据包、wheel 的摘要。

## 0.2.1 恢复点 · 2026-12-11

Windows、macOS 和单用户 Linux 仍在同一个发布范围。Linux 面向未来服务器部署；真实多租户云服务和跨机器同步需要另外的产品工作。Windows 和最小 Ubuntu 已从 wheel `ec59a2c40c64200e53407b383594b665734a1db05d3e61ca0d049ab68535fed3` 完成干净安装及用户安装。真实 Windows 配置已经重启，登记项目、加密及每日 24 次授权仍有效。[验收矩阵](ACCEPTANCE.md) · [活动配置回执](../experiments/desktop-delivery/windows-021-active.json)

本轮修复了 Mac 写入位置保护、默认配置擦除、诊断目标卷，以及最小 Linux 缺时区资料的问题。原生 Mac 验收已准备好独立的加密/明文卷、实际应用入口和浏览器旅程。当前环境没有 Mac；公开仓库中启动新验收分支需要获得发布授权，或使用另行授权的私人 Mac runner。用户明确保留的 Claude 登录、普通 ChatGPT 私人连接、Codex 钩子信任均按独立宿主项记录。[Mac 程序](../experiments/desktop-delivery/macos_journey.py) · [平台裁决](../decisions/0003-platforms.md)

202 个固定公开问题的来源评测已经完成。原文 BM25 在相同 token 上限、相同回合数两种对照中都找回了更多已标注证据。后续涉及这些 ID 的检索复跑只用于回归，新的算法决策需在其他材料上检验。独立语义评分还需要通过冻结的校准和回答阶段。[来源评测回执](../experiments/delivery-eval/public-heldout-retrieval.md) · [仅用开发问题的裁判校准](../experiments/delivery-eval/dev-judge-calibration.md)

截至 2026-12-11 17:39 UTC，此版本全量回归完成。Windows 3,252 通过、31 跳过；Ubuntu 3,269 通过、14 跳过。Linux 的首次失败、修复后冬夏转换和整套复验已导出，专属来宾的 5,274,337,280 字节测试磁盘已释放。真实 Windows 安装保持运行。[Ubuntu 时区修复](../experiments/desktop-delivery/linux-021-timezone.json) · [Windows 双宿主协议握手](../experiments/desktop-delivery/windows-021-stdio.json)

Qwen 离线裁判已在 153 个 DEV 探针上通过预定点估计门槛，正例 49/50、负例误收 10/103。独立复核 D3 的 48 份现成简短回答，38 个正确、10 个错误均与确定性评分相符。已释放此次离线推理的临时权重和二进制文件，冻结条件、私有恢复记录与聚合回执保留。202 题的完整语义对照仍缺可执行同一协议的独立回答模型和相应评测算力或单独授权。当前项目的每日 24 次继续用于已登记用途。[裁判实测](../experiments/delivery-eval/evidence/local-judge-qwen4b-calibration.json) · [已知回答交叉复核](../experiments/delivery-eval/evidence/local-judge-qwen4b-D3.json) · [最终对照的规模](../experiments/delivery-eval/offline-semantic-feasibility.md)

恢复入口为本机 `dist/Northstar-0.2.1-local.zip`、`dist/Northstar-0.2.1-source-and-evidence.zip` 和同目录的 `SHA256SUMS.txt`。先核对 wheel 摘要，在已获许可的 Mac 上从安装包运行 `verify_release.py --install` 与 `macos_journey.py`。用户保留的四宿主验收项待各自条件发生变化再分别检查。原始资料未进入 Git，本轮没有向公共远端推送。
