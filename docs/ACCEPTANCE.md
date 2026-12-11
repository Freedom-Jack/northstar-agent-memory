# Northstar 个人版验收

## 0.2.2 · 2026-12-11

验收仍覆盖个人记忆、后台整理、人的知识地图、focus、四宿主和桌面与单用户 Linux。Windows 与 Ubuntu 从同一 wheel（SHA-256 `c6c34a1006f8dbc13821c946808e18ccafe9ee8dc5ae1c785ea042cd2c739089`）分别完成干净安装与用户安装，四个环境各核对了 110 个运行时文件。[Windows](../experiments/desktop-delivery/windows-022-install.json) · [Ubuntu](../experiments/desktop-delivery/linux-022-install.json)

| 契约 | 初次运行 | 修复与复验 |
|---|---|---|
| AC04、AC08、AC09 历史视图与纠错 | 0.2.1 在独立 Edge 协议中通过 18/31 项。选过去日期时能看到今天的候选和操作，当时已确认的联系却消失。带历史日期的更正请求还改变了当前状态。 | 0.2.2 在同一浏览器、相同断言下通过 31/31。历史联系按当时已知状态读取，同时遵守读者现在的来源权限。历史视图拒绝写入，切换日期前发出的迟到响应会被丢弃。[冻结协议](../experiments/desktop-delivery/historical-relations-protocol.md) · [原版](../experiments/desktop-delivery/windows-021-historical-relations-before.json) · [最终版](../experiments/desktop-delivery/windows-022-historical-relations.json) |
| AC04、AC12、AC13 旧库迁移与恢复 | v2 的关系表只保留最后一次状态及其时间，更早的状态缺少直接记录。 | v3 按事件记录后续变更。在 Windows 实际安装两个冻结 wheel，分别迁移、撤销、再次确认、备份并从独立目录还原。三条有依据的历史及时间逐项匹配，较早状态仍为未知。[Windows 加密升级](../experiments/desktop-delivery/windows-relation-upgrade.json) · [复跑程序](../experiments/desktop-delivery/relation_upgrade.py) |
| AC05、AC12 Windows 资料保护 | 0.2.1 会把仅设置测试标记的持久目录，或仅使用临时位置的普通配置，判为合成测试位置。 | 已安装程序只在明确标记为合成且位于当前账号的 Windows 用户临时目录之下时豁免卷加密；旧采集登记和脱敏组件使用同一判定。[修复前](../experiments/desktop-delivery/windows-021-test-storage.json) · [修复后](../experiments/desktop-delivery/windows-022-test-storage.json) |
| AC03、AC05、AC09 草稿纠错的独立原文 | E001 的 P10 个人读者在 0.2.1 收到 352 词，五条参考依据中包含三条；另外两条仍可从资料库打开。 | 0.2.2 先找直接纠正，再从草稿出现前的授权原文逐个核对并列说法。相同题、日期和 700 词上限下，在 443 词内给出了五条依据并逐条打开。工作读者的两条私有来源仍被拒绝。另有独立中英文、多条原文的回归。此次不产生新回答，原语义评分保留 1/2。[双版本回执](../experiments/delivery-eval/evidence/e001-p10-source-inspection-022.json) · [中英文测试](../tests/product/test_draft_primary_sources.py) |
| AC06、AC14 交付与宿主 | 原有 12 个 D3 问题的真实回答和评分保留在原证据中。 | 0.2.2 重放时，12/12 个回答输入正文与来源 ID 均一致。Windows 当前项目已备份并重启，保留 SQLCipher、原登记和每日 24 次授权，Codex 和 Claude Code 工作区 stdio 分别报告 0.2.2 与 7 项工具。[D3 回放](../experiments/delivery-eval/evidence/desktop-022-D3-parity.json) · [活动配置](../experiments/desktop-delivery/windows-022-active.json) · [工作区绑定](../experiments/desktop-delivery/windows-022-stdio.json) |

Ubuntu 24.04.5 / WSL2 的原生 Chromium 160 独立执行了同一历史视图协议，31/31 项与 Windows Edge 的观测相同。Linux 上使用独立凭据与 SQLCipher，在五个进程中实际完成了同一对 wheel 的旧库升级、加密备份和恢复。[Linux 浏览器](../experiments/desktop-delivery/linux-022-historical-relations.json) · [Linux 加密升级](../experiments/desktop-delivery/linux-022-relation-upgrade.json)

最终全量回归各收集 3,293 项。Windows 为 **3,262 通过、31 跳过、0 失败**，耗时 504.52 秒；Ubuntu 为 **3,278 通过、15 跳过、0 失败**，耗时 401.87 秒。首次全量运行各有一项错误，原因是模拟采集被中断的测试仍使用旧回调签名。更新夹具以接收实际目标目录后，保留原有中断恢复、敏感值移除和不丢失来源的断言，随后重跑两套完整测试。当前真实 Windows 开始菜单也已启动新的 0.2.2 进程并收到 HTTP 200。[Windows 完整日志](../experiments/desktop-delivery/windows-022-regression.txt) · [Ubuntu 完整日志](../experiments/desktop-delivery/linux-022-regression.txt) · [实际开始菜单](../experiments/desktop-delivery/windows-022-start-menu.json)

**外部验收状态。** macOS 原生旅程仍缺已授权的 Mac 或 CI 运行。按用户决定，Claude 登录后的 Code/Desktop 对话、普通 ChatGPT Chat 的私人连接和 Codex 交互钩子信任保留。202 题的来源检索已有实测，最终回答的完整语义对照尚未运行。长期效果仍需自然使用观察。各项适用的历史证据见下文。

## 0.2.1 · 2026-12-11

本版沿用 AC01–AC14。Windows 和 Ubuntu 分别从同一 wheel 安装到干净环境和用户环境，每处均逐字节核对了全部 110 个运行时文件。wheel SHA-256 为 `ec59a2c40c64200e53407b383594b665734a1db05d3e61ca0d049ab68535fed3`。[Windows 安装回执](../experiments/desktop-delivery/windows-021-install.json) · [Ubuntu 安装回执](../experiments/desktop-delivery/linux-021-install.json)

| 状态 | 本次新增的实际证据 |
|---|---|
| 已实现，分支测试通过 | Mac 根据目标设备、容器、卷 ID 与加密状态决定能否持久化数据，覆盖注册、旧文件入口、备份与恢复。默认 Mac 资料目录可以通过需确认的标准入口删除。相关七组测试在 Windows 上 370 通过、2 跳过，Mac 卷属性由夹具提供。[卷保护回归](../tests/core/test_macos_protection.py) · [裁决与来源](../decisions/0003-platforms.md) |
| 已集成验证 | Windows、Ubuntu 分别验证中文采集到地图和原文、读者认证、更正后新进程可见、重启后补处理、加密备份恢复、选择性遗忘与整库擦除。两份安装回执列出了各步骤。 |
| 已实际运行 | Windows 11 用户级 0.2.1 已重启，原登记项目、SQLCipher 与现有 Codex 计划每日 24 次设置均保留，后台返回 `ok`。在 Edge 158 中查询合成原文、提交更正并复查了刷新和历史日期。已登录 Codex 的两线程与真实模型维护见下方 0.2.0 独立回执。[真实项目](../experiments/desktop-delivery/windows-021-active.json) · [浏览器旅程](../experiments/desktop-delivery/windows-021-browser.json) |
| 已知失败与修复 | 最小 Ubuntu 没有系统时区库，首次回归的两项 `Pacific/Auckland` 测试失败。发行依赖现为各平台安装同一锁定版本的时区数据。在仍缺系统时区文件的环境中分别核对了该地点冬夏的本地日期与 UTC 偏移。[修复回执](../experiments/desktop-delivery/linux-021-timezone.json) |
| 全量回归 | Windows 11 为 3,252 通过、31 跳过、0 失败，耗时 520.30 秒。Ubuntu 24.04.5 / WSL2 为 3,269 通过、14 跳过、0 失败，耗时 447.88 秒。各自收集 3,283 项。两个平台的跳过项保留在各自分母中。[Windows 日志](../experiments/desktop-delivery/windows-021-regression.txt) · [Linux 日志](../experiments/desktop-delivery/linux-021-regression.txt) |
| 已回放 | D3 的 12 个现有问题交给固定回答模型的内容和消息 ID 均与最初冻结版本相同。回放没有再次请求模型。[逐例摘要](../experiments/delivery-eval/evidence/desktop-021-D3-parity.json) |
| 已集成验证 | 从 Windows 真实工作区的 Codex、Claude Code 配置各自启动已安装的 MCP 进程，完成协议握手。两个入口都报告版本 0.2.1 并列出 7 项工具。此项测到工作区绑定和 stdio 边界，账号内的行为另见宿主矩阵。[回执](../experiments/desktop-delivery/windows-021-stdio.json) · [复跑程序](../experiments/desktop-delivery/installed_stdio.py) |
| 缺原生回执 | Mac 专用旅程使用自行创建的明文与加密 APFS 卷，涵盖默认资料目录、备份还原、删除、LaunchServices 启动与 Chromium 中的原文更正。当前缺已授权的 Mac 执行环境。[原生验收程序](../experiments/desktop-delivery/macos_journey.py) · [三平台 CI](../.github/workflows/desktop.yml) |
| 本轮按用户选择保留 | Claude 登录后的 Code/Desktop 对话、普通 ChatGPT Chat 私人连接、Codex 交互式钩子审阅。工作区 stdio、导出和包装器的结果分别保留在宿主矩阵。[四宿主记录](connector-guide.md) |

### 公开固定测试集

来源检索评测使用冻结的 0.2.0 wheel。全部 202 个测试 ID 均有结果。175 道提问时已有标注来源的非拒答题包含 321 个可见证据回合。Northstar 找回 218 个，相同每题返回条数的 BM25 找回 229 个，相同 8k token 上限的 BM25 找回 287 个。对应的证据全部找齐题数为 105、110、149。开发集上的等条数优势没有复现。7 道证据全部在提问之后的非拒答题和 20 道拒答题单列。此项没有外部模型调用，仅计量证据取回。最终回答的正确性和人的长期收益各需单独验证。[完整分母、冻结条件与复现方法](../experiments/delivery-eval/public-heldout-retrieval.md)

### 独立语义评分的边界

在 Windows 的 RTX 2060 上用 Qwen3-4B-Q4_K_M 和现有评分提示处理冻结的 153 个开发探针，20 次推理均在本机完成。50 个正确改写接纳 49 个，103 个负例误收 10 个，误收率为 9.71%，其 Wilson 95% 上限为 16.96%。该配置通过原先规定的点估计门槛。预期标签由本次 Codex 会话根据公开 DEV 参考资料编写，缺独立人工复评。0.2.1 的用户安装不需要下载此模型。[判定回执](../experiments/delivery-eval/evidence/local-judge-qwen4b-calibration.json) · [探针构造及局限](../experiments/delivery-eval/dev-judge-calibration.md)

同一离线裁判随后复核了 D3 已冻结的 12 题、4 组共 48 份既有回答，全部与该场景的确定性判定一致，38 个正确、10 个错误。复核使用 7 次本地推理，没有产生新回答。这批材料衡量的是简短、可精确核对的事实。[交叉复核](../experiments/delivery-eval/evidence/local-judge-qwen4b-D3.json)

202 道留出题尚无同一回答模型在全部对照下的最终答案。既有八组方案需生成 1,474 个最终回答，并处理 9,026 个独立的会话观察输入。评分前的模型调用至少为 10,500 次。本项目目前授权的每日 24 次适用于已登记项目的日常维护与判断。独立评分者、回答模型和这项评测的计算额度分别核验。[测算、历史结果核对和复现办法](../experiments/delivery-eval/offline-semantic-feasibility.md)

## 0.2.0 原始验收记录

2026-12-11。范围包括 Windows、macOS、Linux 的个人记忆、AI 与人的理解结构、focus、四个宿主、后台维护和恢复。Linux 另覆盖无桌面单用户部署。源码基线为 GitHub master `18dd7698c7ffefba7e430b900029246d9ea33b5d` 加当前工作区改动。此处“实测”指列出的操作系统、数据、宿主版本和操作。合成聊天、真实模型与真实宿主分别记录。

### 行为、入口与证据

下表中“实现”指可从正常入口执行的代码。以下状态逐层记录，每一栏只覆盖所列范围。

| 层级 | 范围与可核查材料 |
|---|---|
| implemented | AC01–AC14 的本地程序入口在下表中逐项列出。普通 Chat 平台没有开放或验证的被动能力单独列为缺口。 |
| unit-tested | 解析、身份、分词、引用偏移、来源选择、时间/版本、额度、重放、错误和恢复分支。按 `tests/capture`、`core`、`maintenance`、`product`、`connectors`、`eval` 分组复跑。 |
| integration-tested | Windows 与 Ubuntu 的 SQLCipher、独立进程、MCP stdio、认证阅读器、安装与恢复。另覆盖同项目所有者与受限 reader、工作产物和各适配器协议。 |
| live-verified | Windows 原生开始菜单、Edge、已登录 Codex 的两线程来源、模型维护、focus 与实际重启，Claude Code MCP 连接。Ubuntu 普通用户安装、独立密钥、Chromium、GIO 参数启动与无桌面 systemd 用户服务另有独立回执。 |
| blocked | 当前版本缺已连接的 Mac 或授权的 macOS runner。用户决定本轮保留 Claude 的登录、普通 ChatGPT Chat 私人连接授权及 Codex 常规交互式钩子信任这几项宿主缺口。 |
| not-run | 跨厂商校准后的最终 LongMemEval 语义评分、真实用户长期认知收益和跨机 DPAPI 密钥恢复。公开开发集来源取回已单独运行。 |

| 契约 | 实现和验证方法 | 实际结果及边界 |
|---|---|---|
| AC01 采集 | `connect run`、原生钩子、选定导出会话增量导入、Git 工作事件。按角色和项目引用源记录 | **真实 Codex 会话、集成测试**。新线程获得前一线程的随机标识。真实 Git 提交由回调识别，较早提交被排除。重复、截断、范围与重试有回归。常规交互钩子仍需宿主信任，见 [C01–C10](connector-guide.md)。 |
| AC02 自动维护 | 新材料经持久任务、租约、版本化原文锚点进入地图与读取面。选择模型时由后台进程调已有计划，配额暂停可恢复 | **模型和 Windows 进程实测**。两段合成会话产生实际 Codex 模型调用，记录来源与用量。中断、幂等和恢复有回归。见[维护证据](../experiments/maintenance-evidence-2026-12-11.md)。 |
| AC03 归属 | 用户原话、转引、系统推断、未采纳与已采纳助手输出单独标识。引用返回原文和角色 | **集成测试、宿主来源读取实测**。长篇 E001 中首次呈现漏掉第三方作者，保留原结果。产品修复增加来源标题和显式归属查询的证据类型覆盖。来源标题本身不能证明作者身份。 |
| AC04 变化和时间 | 保存理由、版本、发生与获知时间。当前与 as-of 可读，过期计划区分有无后续证据；历史地图仅允许查阅 | **SQLite 集成、浏览器旅程**。修复跨来源撤销的旧决定从原文回流、限制后仍见未来引用等路径。较晚导入的早期事实不会自动改写此前已知状态。自然语言退休目标和复杂情境仍按 E001 单独计。 |
| AC05 权限控制 | 登记项目、有效 worktree、设备身份、来源选择、显式跨项目授权、一轮或会话静音、读写更新独立控制 | **集成、真实宿主对照**。同名/中文目录和另一台机器的身份逻辑有测试，实际多机同步未实现。受限来源和冻结 scope 同时约束地图、工具及上下文。普通 Chat 无逐消息钩子时可主动关闭该 reader。 |
| AC06 适当使用 | 按任务决定推送或保持空，显式拉取可补原文。对照无历史、项目状态与原文搜索 | **三次预先冻结的模型评测**。首测依次答对 8、10、12/12，原文搜索均 12/12。总计 12 个不合适情境中，产品没有自动提供多余材料，原文搜索有 9 次。完整证据命中 18/24。小样本显示收益与取舍。[逐轮结果](../experiments/delivery-eval/evidence/prospective-summary.json) |
| AC07 中英文 | 中文双字、编号、日期、英语检索和带范围的可选模型查询翻译。翻译只生成检索词 | **真实跨语言模型调用及引用测试**。中文查询找回无共同内容词的英文依据，同名诱饵被排除。限定来源和精确编号有负例。同语种和跨语种总体准确率未建立。[维护与检索证据](../experiments/maintenance-evidence-2026-12-11.md) |
| AC08 人的知识结构 | 项目地图 → 主题/子主题 → 当前理解、变化与条件 → 原文或工作快照。可回到宿主继续工作 | **Windows Edge 与真实 MCP**。浏览器搜索、更正、实际快照下载均有运行记录，SHA-256 一致。人是否更理解自己仍需使用观察。[桌面旅程](../experiments/desktop-delivery/) · [连接器记录](connector-guide.md) |
| AC09 纠正与掌控 | 自然纠正、显式更正/撤回、撤销、乐观版本、候选联系确认 | **集成、浏览器和新进程**。更正后新查询和恢复后的地图一致。记录跨来源替代以及有选择的遗忘。正常维护无需人逐项审核。 |
| AC10 Focus | 在宿主已答后判断目标偏差；摘录实际回复和依据，冷却，用户主动同意后可消费 handoff 或重启 Codex | **模型判断、真实两线程恢复**。对齐、偏离、换目标与重复抑制四个实例有模型调用记录。普通 recap 也能完成短测试，长期优越性未知。[模型记录](../experiments/delivery-eval/evidence/focus-model-repaired.json) · [真实重启 C09](connector-guide.md) |
| AC11 四宿主 | Codex、Claude Code、Claude Desktop Chat 和 ChatGPT Chat 各自配置、权限、可读面及导入路径 | **局部实测，分项受阻**。Codex 显式路径有真实模型、调用和来源。Claude Code 2.1.332 安装并真实连接 MCP，登录状态为 false。Claude Desktop 18.57950.2 用户级安装并启动，未登录隔离配置在 40 秒内没有发起 MCP 握手。普通 ChatGPT Chat 缺私人 tunnel 和账号授权。两个普通 Chat 的被动捕获或主动 focus 没有已验证接口。[四宿主能力表](connector-guide.md) · [Claude 本机证据](../experiments/desktop-delivery/windows-claude-hosts.md) |
| AC12 安装运行 | 锁定依赖、同一 wheel、诊断、后台启停、本地安装/卸载、旧项目来源显式绑定 | **Windows、Ubuntu 普通账户实测，Mac 待验**。实际 Windows 注册配置已转为 SQLCipher。Ubuntu 另验证 XDG、旧资料连续性、用户服务重启和独立密钥恢复。当前 Mac CI 配置可运行，尚无本版本的 Mac 回执。[手册](LOCAL-EDITION.md) · [三平台 CI 配置](../.github/workflows/desktop.yml) |
| AC13 恢复与遗忘 | 一致性快照、清单校验、独立目录恢复、派生 SQL 索引重建、整库/单来源删除、防重导入 | **实际加密库与故障测试**。损坏备份拒绝，模拟中断可恢复，纠正后地图可重复。E001 真实删除后扫描无原始 canary；另一允许来源曾带出已删除来源标识，已增加专门修复与回归。原宿主和独立备份保持各自保留周期。[加密旅程](../experiments/desktop-delivery/windows-vault-journey.json) |
| AC14 成本和全链路 | 每项目 UTC 日模型调用限额，累计 token、待处理和错误类型。本地规则可单独使用 | **有实测、仍有外部边界**。D3 十二个产品答案的模型中位延迟 3.58 秒，输入 75,001（含缓存）、输出 78。订阅路径未产生按次 API 账单，仍消耗套餐额度。后台模型、显式翻译和 focus 各有单独记录。[D3](../experiments/delivery-eval/evidence/NS-D3-candidate-03/) |

### 怎样复核

**连续运行证据**。一个独立的 Windows 加密配置在 72.33 秒内走完 14 项检查。两个真实 Codex 会话共享了随机决定标识，后台使用 gpt-6-luna 完成两个独立来源的已计量调用，共 12,673 个输入 token 和 30 个输出 token。认证读者界面查看原话并完成更正。另一个进程读取了该更正，随后从备份还原出的配置也返回相同结果。两个模型调用与本地规则共同工作，这次运行没有分离各自对分类质量的贡献。[完整记录](../experiments/desktop-delivery/windows-live-journey.json) · [复现脚本](../experiments/desktop-delivery/live_journey.py)

扩充 Linux 适配前，Windows 安装的 109 个运行时文件与当时的 wheel 字节一致。当时的真实双线程旅程 14/14，耗时 27.81 秒。后台两次调用共 12,671 输入、193 输出 token。生产项目的保险库由单独进程核验，实际开始菜单打开的本地地图返回 HTTP 200。保留该次结果与后续发布包分别核查。[早期干净安装](../experiments/desktop-delivery/windows-release-install.json) · [实际安装的连续旅程](../experiments/desktop-delivery/windows-installed-live.json) · [Edge 记录](../experiments/desktop-delivery/windows-edge-vault-journey.json)

1. 运行 `uv sync --locked` 和 `uv run --locked pytest -q`。普通回归隔离个人目录和供应商账号。性能阈值与覆盖行为独立检查。
2. 运行 `uv run --locked --with playwright python -I experiments/desktop-delivery/journey.py --vault --browser msedge`。Windows 创建独立的合成配置，通过浏览器和另外的 CLI 进程检索、纠正、停止维护、还原和删除。Mac 在临时合成配置使用相同入口，不带 Windows 保险库开关。
3. 已有登录的 Codex 可运行 `uv run --locked python -I tests/connectors/live_restart.py` 复验主动同意后的重启。真实模型实验使用已有计划，请预留套餐额度。[实验协议与完整原始成绩](../experiments/delivery-eval/README.md)
4. 查看[独立审查](../experiments/delivery-eval/independent-review.md)、[研究裁决](../decisions/0002-personal-delivery.md)和[恢复执行状态](DELIVERY-STATE.md)。复核重点是授权边界、实际源证据、最新更正和复原后的状态。

扩充 Linux 适配之前的 Windows 回归为 3,221 通过、8 跳过，耗时 514.37 秒。[该次回归日志](../experiments/desktop-delivery/windows-regression.txt)

### 同一发行包的跨平台验证

独立 Ubuntu 24.04.5 WSL2 x86-64 使用普通账户 UID 1000、Python 3.14.7 和 SQLCipher 4.20.0。Linux 上的验证器从 wheel 在干净环境安装，核对实际用户安装的每个运行时文件，采集中文来源，拒绝未授权 HTTP 请求，再用已授权读者查看原文并纠正。重启、恢复和选择性删除均从独立进程核查。Windows 运行同一验证器。[Windows 安装](../experiments/desktop-delivery/windows-platform-install.json) · [Linux 安装](../experiments/desktop-delivery/linux-release-install.json)

Linux Chromium 160 真实点击主题、检索并查看原文、切换历史日期和提交更正。另一轮用 systemd 255 用户管理器启动随包服务，积压的数据自动处理，重启更换 MainPID，随后从已安装 CLI 取回正确引用，停止后写锁释放。单元验收共 12 项。GIO 直接解析生成的桌面入口并验证实际 argv，运行时未登录图形桌面。[Chromium](../experiments/desktop-delivery/linux-chromium-vault.json) · [最终 wheel 的 systemd 回执](../experiments/desktop-delivery/linux-systemd-final.json) · [桌面与 MCP](connector-guide.md)

发布 wheel 的 SHA-256 为 `f402a1d7384019d1bb88e334e622284cc5be94bbf62ca38c385ede4f447589fd`。Windows 与 Linux 的干净环境和实际用户安装各有 110 个运行时文件，均与这份 wheel 逐字节匹配。Windows 最终安装实跑两个新的 Codex 线程与两次后台套餐调用，14 项检查通过，耗时 26.81 秒，后台用量 12,674 输入和 30 输出 token。实际项目的原登记、SQLCipher 和每日 24 次的授权均在更新后核验，后台进程已启动。最终版本的 12 个 D3 情景与对应冻结版本的上下文和来源 ID 完全一致。[真实双线程与恢复](../experiments/desktop-delivery/windows-final-live.json) · [实际项目运行状态](../experiments/desktop-delivery/windows-active-install.json) · [冻结情景复核](../experiments/delivery-eval/evidence/platform-release-D3-parity.json)

Linux 的数据库密钥独立于数据备份。移走原资料、把凭据挂载到新路径后，新 CLI 能恢复同一来源 ID 和原文。错误密钥、丢失密钥、篡改及不安全文件权限均拒绝。另用专属临时 LUKS2 文件系统验证了卷级保护。实测环境限于所列架构与发行版，尚未在公共云、多租户实例或 Linux 的已登录商业聊天宿主运行。[密钥、恢复与 LUKS 实测](../experiments/desktop-delivery/linux-storage.json) · [Linux 单用户部署](HEADLESS.md)

Linux 另完成三项实测。① 已启用但未启动的服务在专用 WSL 发行版重新启动后、首次以普通账号登录前自动运行。积压来源已处理，新 CLI 查到原记录和消息 ID，13/13 项通过。此次发行版的 PID 1 发生变化，底层 WSL 内核持续运行。② 两个隔离 Linux 网络环境间通过真正的 OpenSSH 端口转发，Chromium 在隧道内搜索并点开正确原文，隧道关闭后客户侧端口拒绝连接。③ 未登录的原生 Linux Claude Code 2.1.332 返回本地 MCP 已连接，其项目范围绑定仍等待宿主授权。Codex CLI 0.177.1 从真实项目配置读到启用的 stdio 服务。[来宾重启](../experiments/desktop-delivery/linux-systemd-boot-final.json) · [SSH 与浏览器](../experiments/desktop-delivery/linux-ssh-final.json) · [Linux 原生宿主](../experiments/desktop-delivery/linux-cli-hosts.json)

Windows 的原项目开始菜单快捷方式、Codex 和 Claude Code 项目绑定已改为同一个用户级安装。两份现有 Chat 本机模板也指向该安装。原入口实际启动后，本地知识地图返回 HTTP 200，两份项目配置中的 stdio 命令均返回工具清单。宿主信任与登录按用户选择保留。[日常入口回执](../experiments/desktop-delivery/windows-installed-entrypoints.json)

最终全量回归各收集 3,270 项。**Windows 3,239 通过、31 跳过、0 失败**，耗时 485.88 秒。**Ubuntu 3,256 通过、14 跳过、0 失败**，耗时 438.38 秒。Linux 首次最终验证退出码为 0，但来宾临时目录中的日志在实例停止后被清理。随后按相同条件重跑，将标准输出直接写入交付工作区。所有 Linux 证据导出核验后已移除专用测试发行版。Windows 的实际用户安装继续运行。[Windows 完整日志](../experiments/desktop-delivery/windows-final-regression.txt) · [Linux 完整日志](../experiments/desktop-delivery/linux-final-regression.txt) · [初次失败与复现条件](../experiments/desktop-delivery/platform-regression.md)

### 泛化和外部边界

**复杂个人任务的实测取舍**。同一冻结版本在 E001 的 15 个语义问题上，本地规则得到 20/30，启用现有模型计划得到 17/30，原文搜索得到 25/30。模型维护使用了 13 次套餐调用。后来单独修复已知的 P09 后，新回答获盲评 2/2，准确交代最初原因、暂停条件和复核日。该题原有 0/2 和完整比较的分母都保留。P10 最近一轮仍为 1/2。整套结果尚未证明产品优于简单检索。[全部版本、分项与评分局限](../experiments/results/E001-results.md)

公开 LongMemEval 的固定开发集共 50 个。40 个有可见标注证据的非拒答问题共 72 个合格证据回合，Northstar 取回 42 个，BM25 在相同 8k 上限取回 55 个，在相同回合数取回 39 个。7 个未来证据被排除。这里测量的是证据取回，未评分回答正确性；202 个测试 ID 保留给有校准的跨模型语义评分。[开发集明细](../experiments/delivery-eval/evidence/longmemeval-complete-dev-retrieval.json)

三次小样本模型评测不能代替复杂个人场景。E001 包含 21 个事件和 16 个问题，保留第一轮回答、删除审核、盲评与失败记录。[E001 记录](../experiments/results/E001-run-01/) 已见过的私人开发资料在本机加密回放，个别参考证据超出历史截点。未把私人原话、提示、答案或每案成绩放入公开材料。长期认知收益、真实日常误提醒频率与持续数周后的维护效果仍待观察。
