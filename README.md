# Northstar

**换电脑或换账号，从 [PROJECT_HANDOFF.md](PROJECT_HANDOFF.md) 开始。** 当前开发分支为 `codex/northstar-development`。新电脑使用两个独立克隆，分别按 [AGENTS.md](AGENTS.md) 和 [CLAUDE.md](CLAUDE.md) 工作。下方早期阶段记录中的授权、命令及进度均以交接页为准。

Northstar 帮助人和助手找回做过的决定、当时的理由、原话与后来的变化，并把未完成的项目继续做下去。个人知识地图和 Agent 工具共用可追溯、可更正的本地记录。项目处于研发验证阶段。

**2026-12-17 · 交接快照**　11 已回传，独立检索仍为 29/40，跨进程接手在 macOS 受项目标识稳定性影响。12 的读取优化已纳入开发线，浏览器收益待验。先读[当前验收](docs/ACCEPTANCE.md)及[下一步](ROADMAP.md)，普通开发不需要个人库、模型或宿主绑定。

## 以往开发记录

**2026-12-16 · 11 已送独立验证，12 仅本地开发**　[跨月找回决定与真实文件续办](research/continuity11.md) · [验收进度](docs/ACCEPTANCE.md) · [11 验证说明](experiments/continuity/validation11.md) · [下一项阅读性能实验](experiments/continuity/linked12.md)

**2026-12-15 · 08 开发记录**　[同类任务的禁读偏好、回补与阅读体验](research/continuity08.md) · [增量验证](experiments/continuity/validation08.md)

一次特例后重新按长期偏好判断。受限执行器能在合成输入不全时先完成独立索引，再接收补齐事件。知识地图可标出原文中的理由和条件。原生 macOS 的自动续办仍受限，真实宿主效果、任意改写和长期收益尚待验证。

**2026-12-14 · 07 开发候选**　[在原授权内回补一项未完成的工作](experiments/continuity/README.md) · [历史偏好、验收边界与未验项](research/continuity07.md)

**2026-12-13 · 06 开发候选**　[从整体任务到实际产物](experiments/continuity/README.md) · [核对历史偏好](experiments/continuity/preferences.md) · [阶段性证据与未验项](research/continuity.md)

可在临时读者中选择一件工作，连续追问理由与更正。受限本地整理器能在一列缺数据时先做其他索引，补齐后再核查。最新修订待验证，真实助手持续执行未启用。

<!-- trace-05:start -->
**2026-12-13 · 这一处还没改好，整件事怎么往下做？** [打开本地试用](experiments/trace/README.md) · 看投入与回补（历史截图见私下开发归档） · 核对实测与更正（历史截图见私下开发归档） · [结果、失败与下一步](research/trace.md)

从会话进展看谁提出了计划、哪些工作能并行、什么仍需核对。临时执行器可实际生成作品并回来补缺。跨会话试一次“以后类似的头脑风暴都不要参考我的历史对话”，再换工作或明示一次例外。开发版只在现有授权内提供证据。真实宿主的自主接续和任意自然表达仍待验证。
<!-- trace-05:end -->

<!-- read-control-04:start -->
**2026-12-13 · 这次只看眼前的问题。** [试用临时库](experiments/read_control/README.md) · 选择范围（历史截图见私下开发归档） · [开发对照和残余风险](research/read_control.md)

在本地知识地图点「读取权限」，可以让一轮、整个会话或整个读者绑定暂停读取，再核对并恢复。未收到原话或不确定是否听懂时，请先手动停读。已送达的资料无法收回。停写、遗忘和来源授权单独管理。
<!-- read-control-04:end -->

<!-- progress-03:start -->
**2026-12-12 · 这几轮修改有进步吗？** [打开临时项目](experiments/progress/README.md) · 四版对照（历史截图见私下开发归档） · 整场练习（历史截图见私下开发归档） · [比较与失败](research/progress.md)

「会话进展」把最近问答、整体目的和历次可比结果放在一起。点版本看原话，核对作品，决定是否准备交接。切到面试会话可以分开看助手示范、自己试过和仍缺证据的部分。开发版只在已开启本地会话检查时提供此入口。宿主回调使用合成消息验证，实际助手回答质量待独立复核。
<!-- progress-03:end -->

<!-- intent-02r:start -->
**2026-12-12 · 多次对话，一件工作。** [打开临时项目](experiments/intent/README.md) · 首屏（历史截图见私下开发归档） · [换标题、同名干扰与反例](research/intent.md)

用自己的话问“现在做出来的东西，是否符合我最初的构想？” 可以直接对照目标和现场记录，沿不同会话找到当初的做法、困难和修订。可检查为什么放在一起、补入一条、移出或撤销。自动归属仍有误判风险。以下保留此前的版本说明。
<!-- intent-02r:end -->

<!-- threads-02:start -->
**2026-12-12 · 从今天的问题回到当时的工作。** [打开临时项目](experiments/threads/README.md) · 工作全貌（历史截图见私下开发归档） · 对读两份工作（历史截图见私下开发归档） · [数据与失败](research/threads.md)

试问“现在做出来的东西，是否符合我最初的构想？” 从目标、后来调整、做法和现场记录分别回到原件。也可以沿日期、问题、来源或阶段挑两份工作，核对理由后再确认联系。跨领域问题的自动检索仍有明显缺口，尚未验证真人收益或回答模型的判断。以下保留历次候选。
<!-- threads-02:end -->

<!-- revisit-01:start -->
**2026-12-12 · 改过主意后重拾决定，本地合成试用。** [一条命令打开临时读者](experiments/revisit/README.md) · [对照、反例和限制](research/revisit.md)

从今天有效的做法可回到当时的观察、之前的理由和变更原话，也可更正、重开、撤销，并核对新会话收到的依据。范围不明确的变更留待确认。模型最终回答、真人收益和个人安装尚未验证，未开启自动执行或推荐。以下为历次研究状态。
<!-- revisit-01:end -->

<!-- northstar-3b:start -->
**2026-12-12 · 第三阶段 B，合成开发候选。** [结论与失败](research/northstar-3b.md) · [独立恢复与复验](experiments/northstar-3b/README.md)

撤回、改向和本人练习依据现在影响交接与读者建议。新题中 17 组现行状态核对一致，6 个知识问题只有 2 个说清了如何迁移。真实本机模型仍会误读撤回，未开放自动结论、主动提醒或个人部署。历史版本说明和原评测保留在下方。
<!-- northstar-3b:end -->

<!-- s22:start -->
**2026-12-12 · 第二阶段 2.2 本地试用候选**　[工程结论与限制](research/northstar-22.md) · [试用、复验和回滚](experiments/northstar-22/README.md)

在已同步依赖的 Windows 源码目录运行 `.\.venv\Scripts\python.exe -B -I -X utf8 experiments/northstar-22/trial.py`。临时加密库含印刷、备课和 309 条发言的面试准备。可以先回想、看依据、改正记录、核对会话进度，接受后才出题。关闭终端中的试用进程后清理。无需在线模型。自动类比、主动提醒和普通宿主采集均未作为可用能力开放。此候选没有安装到个人环境。
<!-- s22:end -->

Northstar 是个人本地记忆与专注工具。它从授权会话保留带来源的原话，整理项目目标、决定、理由和未决问题。新对话可以按任务取用这些材料，人可以在知识地图查看它们何时形成、如何变化，并回到原文或工作产物。

**源码版本 0.2.3，2026-12-11。** Windows、macOS 和 Linux 使用同一套来源、版本和权限规则，各机器独立存放个人资料。Windows 上已登录的 Codex 可以取用前一会话的依据，Linux 单用户服务可在后台整理，并通过 SSH 阅读知识地图。macOS 使用 FileVault 或已解锁的加密 APFS 卷。各平台的运行记录和宿主限制见[逐项验收](docs/ACCEPTANCE.md)和[对应提交的 CI 结果](https://github.com/Freedom-Jack/northstar-agent-memory/actions/workflows/desktop.yml)。[原始产品目标](docs/GOAL.md) · [早期设计](docs/design/revision-2026-10-23/DESIGN.md)

<!-- repair:start -->
**2026-12-12 · 第二阶段补强试用版，未发布。** 在 Windows 仓库用 `.\.venv\Scripts\python.exe -B -I -X utf8 experiments/northstar-repair/trial.py` 启动临时加密示例。默认只回放完全一致的合成请求。另有无模型模式和需主动开启的现有套餐模式。[使用和回退](experiments/northstar-repair/README.md) · [开发对照与限制](research/northstar-repair.md)。从问题对照原话有改善，反查只给线索，主动提醒保持关闭。请将候选与个人资料隔离。

以下保留补强前的记录。
<!-- repair:end -->
<!-- stage2:start -->
**本地第二阶段候选，未发布。** [从新问题对照旧经历，也可在选定会话里问下一步](research/northstar-stage2.md)。两项入口默认关闭。在已同步依赖的 Windows 仓库运行 `.\.venv\Scripts\python.exe -B -I -X utf8 experiments/northstar-stage2/trial.py` 可打开临时加密示例。此检出会升级笔记库至 v4，请勿指向日常资料。[复现和回滚](experiments/northstar-stage2/README.md)

以下是第一阶段结束时的记录。

<!-- stage2:end -->
**当前研究进度。** 2026-12-11 完成[学习与会话方向的第一阶段架构复核](research/northstar-next.md)。[合成对照与实机记录](experiments/northstar-next/README.md)及[下一轮实施交接](research/northstar-next-handoff.md)单独列出。候选机制尚未进入产品。

## 从这里开始

首次从 Git 克隆的用户可以直接从源码运行。仓库不含个人记忆、宿主配置或本地构建包。如果已有发行包，解压后运行 `uv run --no-project --python 3.14 verify_release.py --install`。它先核对包内文件，创建干净环境执行合成旅程，再安装用户级命令。保留生成的 `northstar-install-evidence.json` 可供比对。

下面是 Windows 上从源码启动的命令。在 Linux 上将保险库登记命令换成 `uv run northstar capture enroll --vault --create-key`。无桌面服务器可以通过 SSH 阅读知识地图。Mac 使用 FileVault 启动盘或已解锁的加密 APFS 卷。[安装与使用](docs/LOCAL-EDITION.md) · [Linux 服务](docs/HEADLESS.md)

```powershell
uv sync --locked --python 3.14
uv run northstar capture enroll --vault
uv run northstar desk init .
uv run northstar desk start
uv run northstar desk map --project .
```

地图最初为空。可以用 `uv run northstar desk remember --project . "我们决定保留原始潮位读数，因为要重新校准。"` 试一次。日常使用通过项目连接器采集，或从聊天导出文件中选择特定会话。一条决定可以有新版本，显式撤回或纠正会改变下次读取的内容。候选工作联系由本人确认后进入正式地图。

- [安装、授权范围、模型、停止和恢复](docs/LOCAL-EDITION.md)
- [四个宿主的安装、实际可用入口和权限](docs/connector-guide.md)
- [逐项验收与运行证据](docs/ACCEPTANCE.md)
- [设计选择、反例和替代方案](decisions/0002-personal-delivery.md)
- [可恢复的执行状态](docs/DELIVERY-STATE.md) · [当前路线图](ROADMAP.md)

## 数据与开发

个人聊天和原始产物保存在专属数据目录中。Windows 默认为 `%LOCALAPPDATA%\Northstar\data`，macOS 默认为 `~/Library/Application Support/Northstar`，Linux 默认为 `~/.local/share/northstar` 并支持 XDG。模型维护通过每个项目选定的已有计划运行。更换项目、选择来源和本次关闭读取都通过本地授权层生效。删除 Northstar 中的记录后，原始宿主聊天、已交付的上下文和独立备份各自保留。

`src/northstar_agent_memory/` 包含本地存储、维护、检索、宿主适配器和阅读器。`research/` 记录一手材料及局限。`experiments/` 记录公开合成实验和复现入口。运行 `uv run --locked pytest -q` 执行隔离回归。运行有账号的宿主验证见连接器指南。私人资料包、真实聊天、运行凭据和个人数据目录不进入 Git。

### Windows 本机存储

NORTHSTAR_HOME 优先。设置 DEV_DATA_ROOT 后，Windows 默认使用 projects/northstar-agent-memory/data。已有旧工作区时先迁移再切换。合成测试读取当前用户 Windows 环境配置中的 DEV_DATA_ROOT，在其 cache/northstar-agent-memory/tests 下创建独立临时目录，退出 pytest 时清理。没有该配置时使用 Windows 用户临时目录。独立合成实验用项目解释器执行 python -B experiments/windows_synthetic.py experiments/脚本路径.py，显式指定的结果目录独立保留。测试目录与真实数据分开，设置进程 TEMP 或测试标志不能把普通目录变成测试目录。
