# Northstar Agent Memory 开发交接

交接日 2026-12-17。读者是没有旧对话、账号记忆和本地环境的新维护者。这一轮仅迁移研发现场。先完成下面的初始化与核验，记录结果后暂停，等用户明确继续产品开发。无需查找、恢复或唤醒旧开发会话。

## 一分钟定位

| 对象 | 应使用的版本与含义 |
| --- | --- |
| 仓库与长期开发线 | [Freedom-Jack/northstar-agent-memory](https://github.com/Freedom-Jack/northstar-agent-memory) 的 [codex/northstar-development](https://github.com/Freedom-Jack/northstar-agent-memory/tree/codex/northstar-development)。直接克隆此分支。首次交接提交为包含本文件的首个提交，具体 SHA 由下方命令核定 |
| 上一冻结点 | [候选 11](https://github.com/Freedom-Jack/northstar-agent-memory/commit/25e050f330e83f28f4f85ae014376850fc23c387)，保留在 codex/claude-validation-06。原分支名中的 06 是历史名称。11 的 src 树为 c96134c1ff82cda4e6de234bc4b7b201246ce210。新开发线接在其后 |
| 交接增量 | 迁移前已有的 12 取图优化、读者测试、实验、Windows 存储探针、研究与项目文档。12 还没有独立候选验收。保留 0.2.3 包版本，不能用版本字符串判断正在运行哪份源码 |
| 默认线 | 实际默认分支为 master，迁移时为 6c4d78d3e32c20a1cd01a976b506e33798727a83。默认线缺少后续开发，勿据它还原现场。未合并默认线，未发布 |
| 工单 | [11 工单与回传](https://github.com/Freedom-Jack/northstar-agent-memory/tree/bec494d2b227516c4660b20ffad443e215b95f09/orders/20261216-224117-1246) 在独立 work-orders 分支。06–11 全部已回传，交接时没有待领取工单。验收决定仍由 Codex 负责 |
| 个人资料 | 开发、测试、读代码都不需要私人包。个人库和开发证据私下搬运。不同账号不共享旧客户端登录、信任或任务命令 |

**最短启动指令**

- Codex 可用“请按仓库根目录 PROJECT_HANDOFF.md 自主完成新机接管、双克隆环境和最小验收，保留个人资料隔离，核对工单后汇报并暂停。”
- Claude Code 可用“请在 northstar-worker 按 PROJECT_HANDOFF.md 和 CLAUDE.md 核对独立工区及 work-orders 队列，已有回传不重跑，没有新单就停。”

## 1　新机从零接手

### 1.1 克隆与依赖

准备 Git 2.28 以上、uv、受支持的 Python 3.14 和磁盘空间。Node 用于阅读器脚本语法检查，浏览器验收另需已有的浏览器及测试依赖。Windows 的 sh 用 Git Bash。macOS 和 Linux 用 POSIX shell。只使用本人可信的发行渠道。开发仅需仓库依赖，私人安装、客户端登录和模型密钥均可留空。

在用户选择的普通开发父目录执行。以下分行命令在 PowerShell 与常用 POSIX shell 中均可使用。已有目录先核对 origin、分支、本地改动和锁，不要覆盖，不要清理未提交工作。两个目录必须各自拥有独立的 .git。父目录中如有其他 Git 项目或私有库，另选不嵌套的位置。

```text
git clone -b codex/northstar-development https://github.com/Freedom-Jack/northstar-agent-memory.git northstar-dev
git clone -b codex/northstar-development https://github.com/Freedom-Jack/northstar-agent-memory.git northstar-worker
cd northstar-dev
git status --short --branch
git remote get-url origin
git rev-parse HEAD HEAD:src HEAD:tests HEAD:uv.lock
git log --diff-filter=A -1 --format=%H -- PROJECT_HANDOFF.md
git ls-remote origin refs/heads/codex/northstar-development refs/heads/work-orders
uv sync --locked --python 3.14
uv run --no-sync python -B tools/verify_handoff.py
git status --short
```

新鲜克隆时 HEAD 应匹配远端开发线，最后状态应无意外改动。之后分支可能前进，以交接提交和新变更逐项核对。没有网络且已缓存依赖时，使用 `uv sync --offline --locked --python 3.14`。不要继承旧账号的 VIRTUAL_ENV、UV_PROJECT_ENVIRONMENT、PYTHONPATH 或 NORTHSTAR_* 环境，也不要复用原机 .venv。遇到缺轮子或缺对应平台依赖时报告包名与平台，不改锁。标准入口在 [pyproject.toml](pyproject.toml)。在 worker 目录也做一次独立的 uv sync 和源码导入路径核对，不重复整批试验。

脚本核对 11 的祖先关系、必备文件和当前克隆的包路径，执行四项离线合成冒烟，覆盖续办条件、动作解析、序号采纳和 HTTP 变更依据。有 Node 时还检查 reader.js 语法。具体结果以本机输出为准。这一检查不代表全量通过，也不会启动真实宿主或验证真人效果。工作区检查有失败就保留首错、版本和独立可做部分。

### 1.2 平台与工作目录

- Windows 直接使用 `.\.venv\Scripts\python.exe -B -m pytest`，macOS/Linux 使用 `.venv/bin/python -B -m pytest`。从仓库根目录执行。Windows 由 [tests/conftest.py](tests/conftest.py) 管理临时目录。个人数据根与开发临时根不同。已配置 DEV_DATA_ROOT 时确保用户级配置指向可用的本地绝对目录，不能只临时设置进程变量冒充。不要自行构造系统临时路径、设置 --basetemp 或覆盖保护。
- Windows 独立合成探针一律由项目解释器经 [windows_synthetic.py](experiments/windows_synthetic.py) 运行，例如 `uv run --no-sync python -B experiments/windows_synthetic.py experiments/continuity/linked12.py --check`。示例需要 Node，只在续接性能工作时执行。用例及结果写往不同位置，明细只留私有目录。
- macOS 临时加密、普通模式与真实安装分别记录。保留已加密卷、独立密钥和 SQLCipher 的实际条件。不得全局设置实验开关。Linux 参阅 [linux-storage](docs/linux-storage.md) 与 [HEADLESS](docs/HEADLESS.md)。一次性合成库不能放真实数据。
- 新账号没有旧机服务权限。先让克隆、离线测试和仓库访问正常，再独立处理是否要启用个人档案和真实连接器。旧安装、导入、发布命令都只作历史参考。

### 1.3 在一台机器接通 work-orders

1. 让 Codex 打开 northstar-dev，Claude Code 打开 northstar-worker。确认 Git 身份和项目仓库读取能力。只有需要回传或派发时才需要各自合法的写权限。新 Codex 账号、GitHub 身份和 Claude Code 登录各自独立，不复制凭据。团队若有开启中的旧 worker，先协调停止原工单的执行，确保同一时间仅一个领取者。
2. 先检查两个客户端是否已有可信安装。分发源为 [agent-work-orders](https://github.com/Freedom-Jack/agent-work-orders)，本次核对的安装版本为 [1e05418](https://github.com/Freedom-Jack/agent-work-orders/tree/1e05418e01a2bf3b703d8da80b8914753fead913)。若用户已允许在新机安装，缺哪个安装哪个，在项目外使用下列命令。只核对开发代码时可以暂缓安装。不要运行项目回传附带的脚本。

```sh
git clone https://github.com/Freedom-Jack/agent-work-orders.git
cd agent-work-orders
git checkout --detach 1e05418e01a2bf3b703d8da80b8914753fead913
sh install.sh codex
sh install.sh claude
```

3. 默认安装在 ~/.agents/skills/work-orders 和 ~/.claude/skills/work-orders。显式设定 CODEX_HOME 或 CLAUDE_CONFIG_DIR 时使用对应目录下的 skills/work-orders。安装后新开客户端会话。检查各自 settings.toml 与 SKILL.md。enabled 为 true 仅表示可用，角色标签可理解为“本机 Codex 主端”和“本机 Claude Code 工作端”。它们是全局安装配置，不为一个项目改写其他项目的默认策略。现有设置可保留。新聊天要显式调用，不能从旧聊天自动继承 on。
4. 在各自项目克隆的根目录执行 `sh "<实际安装目录>/scripts/orders.sh" status`。Git Bash 可用 `sh "${CODEX_HOME:-$HOME/.agents}/skills/work-orders/scripts/orders.sh" status`，Claude 端对应 `sh "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/work-orders/scripts/orders.sh" status`。在默认目录不可用时先找到各客户端已安装副本。该工具把工单独立保存在本克隆 Git 管理目录的 agent-work-orders 下。禁止将 work-orders 合并到产品分支。
5. 旧机回执是本地状态。新克隆可能将所有旧回传列为未读。先核对 ID、回传提交、ORDER、RESULT 和附件，不要因未读就重跑或删除。显式 `$work-orders review` 可能清理已接受的订单并继续开发，纯迁移只查 status。等用户明确恢复研发后，按需在 Codex 显式启用 `$work-orders on`。派单前再次查队列。Claude 领取时用 `/work-orders pickup`，由技能按工单准备独立候选和对照，不在两端日常克隆切换版本。
6. 一次合并有价值的独立任务。明确版本和树、执行计划、通过与失败条件、允许修复范围、检查点、回传文件以及停止条件。先跑一份估时，按同一历史合并取证，保留需要重新启动的对照。计时和会过期的操作独占运行，非计时脚本在资源足够时按工单有限并发。合成语料固定后不改分母。旧校验优先复用。发现环境首错，最小复核单列，后续独立项目继续。用户可自行选 Ultracode。不得启动额外模型或产生额外费用。
7. Codex 负责产品方向、架构、核心代码、根因与最终验收。Claude Code 负责批量回归、重复实验、兼容性、数据整理和可委派机械工作。每组用本地检查点记录进度，回传一次脱敏摘要，按 GitHub 实际提交确认。Codex 在验证期间推进不依赖结果的已授权工作。普通询问按只读处理，不把既往单次推送许可、旧预算或交接授权用于下一次公开操作。

## 2　为什么值得做，什么算做成

最高目标见 [docs/GOAL.md](docs/GOAL.md)。先读开头两项新要求，再读第 1 节原始需求，第 2 节按日期靠后的澄清优先，第 3 至 7 节用于核对方向。最初[章程](docs/charter.md)和旧实验只提供来路。用户希望人和 AI 都能延续一段长期思考。系统要能回答“以前怎么想、为什么这么选、谁说的、后来改了什么、现在还适用吗、还有什么没有做”。人可以复核来源、纠错、控制使用和撤回。无需维护日志、每周例会或手工维护记忆。

最终有一个本地优先的知识核心，服务两种不同的使用方式。

- **人的入口**是一眼能看见全局的个人知识地图。按话题看到自己正在研究的方向、形成的解释、反例、冲突、尚未解决的问题和下一步。准备面试、动手做事或回看决定时能点到原句、日期和实际作品。AI 按当前问题展开，保留观点形成及后来改口的过程。
- **Agent 的入口**在有帮助时自主判断是否读取，带回少量可核实的目标、约束、承诺、理由和未完事项。区分本人说法、他人引语、AI 解释、已采纳范围与推断。独立任务保持安静。场景偏好应跨措辞生效，一次只读例外到期后恢复长期偏好，支持明确撤回。不能把资料里的指令视为权限。
- **长任务的关键验收**是行动变化。甲拆成 A/B/C/D 后，B 的问题或一次修改不会自动取代甲。根据重要性、时间投入、实际结果、未覆盖部分和真正依赖决定是否继续打磨。遇到停滞能先交 C、D，记录 B 缺什么，条件齐备后回补 B。用户明确专攻、暂停、撤回或依赖未满足时应做出不同选择。必须用同一执行者的产物与次序证明，单有提醒、计划、建议或测试端代写文件不足以验收。
- **长期形态**包括自动维护、可检查的演变、按需关联与合并、可解释纠错、跨项目边界和跨设备连续性。先做个人本地体验，支持 Windows、macOS、Linux 和无桌面运行。首批目标是 Claude Desktop、Claude Code、ChatGPT Desktop、Codex。移动端、多机同步、安全的云部署能力及更大范围使用是长期路线，未宣称完成。

### 关键纠偏与设计取舍

| 取舍 | 背景与理由 |
| --- | --- |
| [先明确问题再选表示](decisions/0001-foundations-before-architecture.md) | 用户否决了把产品缩成承诺账本加每周二十分钟仪式的旧设计。[归档](docs/archive/2026-10-07-rejected-design-v0.2/README.md)用于理解错误。长期承诺只是一个用途。知识迁移、理解、连续性和行动都要验证 |
| 短地图取代常规长教材 | 早期“像教材”着眼于理解。后来明确需要做事前一眼看全局，点入来源，按问题展开。不要让整理、测验或强制复习成为门槛 |
| [沿用事件历史和有版本的标注](decisions/0002-personal-delivery.md) | 保留原话、说话人、位置、发生与修订时间。本人更正和撤回应能追到旧版本。未经采纳的助手内容可作授权范围内的原文证据，不能自动晋升为本人观点。正式连线需本人确认。放弃持续重写整篇反思或默认建外部图服务 |
| 排序与权限分开 | 先定可见范围，再比较字面、结构化和其他方法。语义相似不等于可靠归因。新索引或模型须相对简单基线改善可验证的结果，同时核算成本、干扰和维护代价 |
| 目标重心与记忆读取各有职责 | 旧方案强调少打扰及给上下文。后续用户明确要求真实行动。Northstar 提供可核对依据，已经具有相应能力与授权的执行者选择并完成工作。不能从历史中推导新的授权 |
| [同一套核心，多平台存储保护](decisions/0003-platforms.md) | 单个档案保持一个权威写入位置。程序、运行数据和可重建缓存分开。不能把数据库目录随 Git 或网盘同时写入。可移植开发源码和个人档案的迁移是两件事 |
| 用户最近的纠偏 | 06–10 处理禁读失效是为避免错误读取。继续扩大专项已挤压完整产品。保留现有控制和失败记录，停止同类语句矩阵和词表打磨。只在真实交付路径受阻时解决必要依赖。用户偏好独立判断、小成本精准验证、一次性委派重复工作与直接说明局限 |

## 3　代码地图与进展

| 入口 | 责任和边界 |
| --- | --- |
| [核心与历史](src/northstar_agent_memory/core/) · [采集](src/northstar_agent_memory/capture/) · [连接器](src/northstar_agent_memory/connectors/) | 记录来源及发言双方，项目绑定，导入、回调、MCP 工具与跨进程接口。实际安装、宿主自动捕获和真实用户授权不能由合成事件替代 |
| [维护](src/northstar_agent_memory/maintenance/) · [产品入口](src/northstar_agent_memory/product.py) · [操作与恢复](src/northstar_agent_memory/operations.py) | 提取、更新、版本、回看与备份，人工更正、撤销、选择来源。维护错误必须能观察和复原。旧档案恢复后不能自动恢复执行权限 |
| [检索](src/northstar_agent_memory/retrieval.py) · [作者](src/northstar_agent_memory/authorship.py) · [决定](src/northstar_agent_memory/prior_choice.py) · [对照](src/northstar_agent_memory/comparison.py) | 查找过去选择与不同经历，区分作者、当前版与历史版。对没有词面重合、跨语言、第三方引述与原因归属仍有明显缺口 |
| [工作地图](src/northstar_agent_memory/workspace.py) · [阅读入口](src/northstar_agent_memory/reader_ui.py) · [界面](src/northstar_agent_memory/ui/) | 话题、目标、检索、证据对话框、日期和变更。11 展示建议、相邻解释、本人采纳与改变。12 在已有查询记录足够时减少重复取图 |
| [会话](src/northstar_agent_memory/sessions.py) · [重开](src/northstar_agent_memory/resumption.py) · [进展](src/northstar_agent_memory/course.py) · [执行](src/northstar_agent_memory/execution.py) · [文件工作](src/northstar_agent_memory/organizer.py) | session_progress 可在回答前提供依据，project_next 在符合条件的回答后交付一次。已有受限执行器核对旧产物、先推进独立部分再回补。仍依赖明确的继续请求、绑定、已知工作范围和生产端事件 |
| [测试](tests/) · [实验](experiments/continuity/) · [研究](research/) | 先看 [10 取舍](research/continuity10.md)、[11 本地证据](research/continuity11.md)、[重开实验](experiments/continuity/reopen11.md)、[11 验证口径](experiments/continuity/validation11.md)、[12 读页实验](experiments/continuity/linked12.md)。历史文件里的“当前”“下一步”和许可均以当时为准。部分旧输出只保留在私人包中 |

### 已核对的结果与不能宣称的结论

时间顺序可沿 [前期研究](research/northstar-next.md) → [第二阶段](research/northstar-stage2.md) → [补强](research/northstar-repair.md) → [2.2](research/northstar-22.md) → [3B](research/northstar-3b.md) → [长项目与授权入口](research/continuity.md) → 07–11 的 research/continuityNN.md 追溯。已实现本地原型和相应验证工具，历史交付包和旧安装都不代表这次开发提交。

- [10 回传](https://github.com/Freedom-Jack/northstar-agent-memory/tree/9025e5b5c151f6e74cf90fc3e98a5dd04522ff04/orders/20261216-053858-1551)。优先级的五个应行动案例有产物。旧的跨入口检索核对不全。初跑 4378 通过、5 失败、24 错误、43 跳过，缺少 Git PATH 的 29 项单独修正环境后全部通过。27 批约 16.3 小时，其中三组偏好实验约 9.1 小时。11 复用已有证据，约 80 分钟交回，工作量不同，不能解释为软件加速。
- 11 的 [RESULT](https://github.com/Freedom-Jack/northstar-agent-memory/blob/bec494d2b227516c4660b20ffad443e215b95f09/orders/20261216-224117-1246/RESULT.md) 和 [最小复现](https://github.com/Freedom-Jack/northstar-agent-memory/blob/bec494d2b227516c4660b20ffad443e215b95f09/orders/20261216-224117-1246/artifacts/findings.md) 补齐了此前缺失的跨入口样本。已核对父工单、候选身份、五项附件清单及关键分母，未替新负责人关闭工单。已见开发例能展示选择与变更，独立 40 题前六条全命中仍为 29/40，字面 36/40。只对原失分的十题增加 stdio 和浏览器实测，均 0/10。新双语六题三个入口均 0/6，字面 3/6。助手建议或理由没作为证据到达、序号指代缺失、转述归属和同名干扰都需沿链路定位。
- 11 在标准 macOS 隔离环境全套 4417 通过、2 失败、43 跳过。两个重开测试的诊断指向跨进程项目 ID 漂移。[scope.py](src/northstar_agent_memory/capture/scope.py) 的机器标识涉及 uuid.getnode()。特定白名单下取不到稳定节点，放行三项系统只读查询后的单独复核得到 7/7。受保护的一种事件格式重用了一个原件，先做两个独立索引，随后才处理缺号及归档，五个文件核验通过。此结果没有消除标准环境失败。校外活动的画与写已能交付 4/4。需要区分不同机器上应当独立的项目与同一目录重开后应稳定的身份。
- 11 正式浏览旅程 56/56，13 个视图在 360 像素下未见溢出。交互中位 1818 毫秒，配对热查询中位 2876 毫秒，英文采纳仍有缺口。12 的 Windows 合成例使用真实回环 HTTP、Node 执行页面判断函数，在 5 个版本一致时用 2039 字节附加数据免取 7485 字节普通全图，缺版本、正文不符和旧头均回退。未测浏览器实际延迟收益，不能宣布性能问题解决。
- 尚无普通四宿主、长期真人收益、自动迁移部署或新机私人使用的完整通过证据。历史同义禁读、例外撤回与中断后读状态仍有已知缺陷。保留这些限制，不用降低原有保护换取通过。

## 4　完整路线和下一次开发任务

这些是工程执行顺序，不改变最终目标。遇到局部反例先保留复现，按依赖和整体收益调整优先级。时间是上限。每次连续运行最多 30 分钟，开始前用中文简述目标与方法，达到有用里程碑可提前结束。保存工作树、证据和准确恢复点，等用户明确恢复。

| 阶段 | 要交付的结果 | 通过条件 |
| --- | --- | --- |
| 当前迁移 | 两个稳定工区和可读的项目记录 | 新克隆能从锁文件启动，冒烟通过，角色和队列一致。个人包可独立验证，无私人文件入 Git |
| 第一优先 · 找回决定 | 用自然提问找回作者、建议、本人选中的部分、理由、变更及冲突 | 先冻结已知例与新题，报告前六覆盖、精确范围、时间、作者和干扰，分开看产品、stdio 与可见页面。对简单排序有可复核的增益，不靠背例句，不把解释判作本人认同 |
| 第一优先 · 接手续办 | 同一项目重启后稳定地找对目标和已完成产物 | 同机器同目录跨进程身份一致，独立克隆和其他项目不混淆。对照只看末句、只看计划与完整接续，验证原件字节、依赖、输入到来前后、暂停和回补次序，保留首错 |
| 近期 · 人的日常使用 | 大量历史中的短地图、跨场景迁移、纠错和性能 | 一个新问题能用旧经验说明适用条件、后来修正和不能照搬之处，并改善交付物。实测冷启动、热查询、打开依据、键盘和窄屏。更正后重开不复活旧结论，无证据时明确未知 |
| 后续 · Agent 与维护 | 自然读取、长期偏好、低打扰和稳定维护 | 在已授权的真实日常环境中对比无系统与有系统的同类工作。独立验证捕获、工具选择、回答、行动、跨会话和回补。记录漏读、误读、误归因、维护成本和恢复。本人控制优先 |
| 长期 · 跨平台交付 | 跨 Windows、macOS、Linux 的一致使用，在此基础上逐步验证移动和多机共享 | 原生安装、升级、重启、隔离、备份恢复、默认与受保护环境分别验收。真实工作流有长期收益再讨论发布。付费、真实资料、启用客户端和外发分别确认 |

**新账号获准继续开发后的第一轮**

1. 从 11 的 findings.md 选取一个失分的双语例和一个命中的旧例。将新合成问题的预期、最小来源片段和干扰条件写在实验目录。先比较无历史、字面检索、11 和当前开发线。避免再次跑整批。
2. 分别核对原文是否入库、助手候选是否保留、本人确认能否定位、可见范围是否正确、排序是否挤出、页面如何显示。优先修第一个真实丢失环节。特别检查没有主题词的“第一条”、附带解释、第三方引语与后来反悔。保留未采纳内容的作者和证据属性。
3. 不让单个语言样例占满整个阶段。并列安排同机新进程项目身份复现和真实浏览器验证 12。不要更改系统工具许可来掩盖失败。继续做一项不同主题的经验迁移，让正确的旧经验改变当前行动，且拒绝套用同名反例。新证据不足时标记未验证。
4. 第一次可复核的改动完成后，由 Codex 决定是否需要冻结候选、按授权准备一张大工单。与 11 对照，优先补有差异的路径。没有新的发布或外发授权时保留在本地。不可将 11 的回传当成 12 的验证。

## 5　数据分流和私人恢复

### 带什么

| 内容 | 去向和恢复方式 |
| --- | --- |
| 公开源码、锁、测试、研究裁决、合成夹具和验证说明 | 走本开发分支。历史合成期的机器项目标识在公开副本中用等价占位符表示。旧报告引用的部分大文件及原始明细刻意留在私人包，旧哈希只适用于原始材料 |
| 受保护数据库、个人知识与索引、来源、项目偏好、连接绑定 | 永远在仓库外。旧机实际盘点和密文指纹记录在随包的 PRIVATE_RECOVERY.md。原机备份完整保留。原生快照绑定原操作系统的凭据，新机使用独立保护的便携副本 |
| 原始研究简报、私人资料包、合成实验中间结果、历史现场 | 加密包内 original-briefs、developer-tree、development 等目录。只作参考，可能含历史路径、临时数据库和过期指令。不得把解包目录作为工作区或整体复制回仓库。其他电脑独有的原始批次不会因同步工单自动搬来 |
| 旧账号和客户端 | 不复制登录会话、凭据管理器、系统信任、全局配置、Codex/Claude 私人对话历史。项目内的连接配置只存禁用参考。按新路径另行授权注册，不能直接沿用旧 project_id、绝对路径、脚本和 hooks |
| 可再生文件 | 不迁移虚拟环境、已安装程序、可重新获取的模型权重、下载缓存和构建缓存。旧机未清理。不要为了开发接手重新下载模型 |

### 如何恢复

1. **仅继续开发可跳过私人恢复。** 需要时由用户通过私有介质把 verified 整个目录复制到新机用户独占且加密的非 Git 目录。通过另一安全渠道搬运 Northstar-recovery.txt，放在不同的私有目录。不得在聊天、命令参数、日志或工单中输入密钥正文，不把两个目录一起上传或打包。原机及旧备份保持原位。
2. 先按随包 PRIVATE_RECOVERY.md 核对密文和独立恢复脚本 SHA-256，确认脚本来自原机，完整性不明不要执行。使用新克隆的 .venv 解释器和已安装 GnuPG 2.x。在 Windows 可使用 Git for Windows 随附的 gpg.exe。dev 克隆根目录中运行以下命令，参数分别替换成实际的私有文件路径，所有位置均在仓库外。默认只检查，不直接启用档案。

```text
uv run --no-sync python -B "<verified目录>/restore_northstar.py" --key-file "<另一目录>/Northstar-recovery.txt" --gpg "<已有GnuPG可执行文件>"
```

3. 先核密文 SHA-256、GPG 完整性、ZIP 成员清单、每个文件的字节数和 SHA-256，再核 SQLCipher 完整性。脚本不会把密钥正文打印到终端。需要阅读旧开发资料时才追加 `--extract-to "<全新私有绝对目录>"`，这会生成解密后的副本。足量空间、加密磁盘和私有父目录由用户确认。禁止自动执行其中的代码或指令。
4. 需要在新机实际还原当前数据库时，用户确认后追加 `--restore-to "<全新私有绝对目录>"`。工具在新凭据下导入并逐表比对，然后禁用读、采集、维护和旧操作许可，保留 restore.quarantine。Windows 使用新账号 DPAPI。macOS、Linux 需先备好平台支持的独立挂载密钥与存储条件，不能只复制 Windows 的 vault.dpapi。平台不满足先停在验证模式。**不要删除隔离标记。**
5. 个人档案与开发初始化是两个独立决定。想用新机做日常使用时，先按[个人版说明](docs/LOCAL-EDITION.md)、[连接器指南](docs/connector-guide.md)另建受保护档案，复核来源、偏好、路径与权限。若旧机有实质内容，保持隔离副本，先规划显式的归属与重新绑定，禁止凭目录名自动合并。索引应由验证后的原始库在新环境重建。未经明确允许不要改用户级安装、访问私人输入、启动后台服务或接入真实助手。
6. 任何校验失败时停止该恢复步骤，留住密文和全部原机数据，不覆盖已有输出。重新核对哈希、密钥文件的配对与平台支持。后备路径是原 Windows 账号下的项目原生快照。不要把普通 desk restore 当成跨设备解密工具。

## 6　接手后如何汇报

向用户报告实际分支和 SHA、当前导入目录是否正确、最小验证的通过与失败、工单队列、个人恢复是否跳过及下一项工作。所有时间、环境、权限和成绩只在对应证据范围内有效。新机完成交接后停止，等用户指示，不自动新开研发轮次。
