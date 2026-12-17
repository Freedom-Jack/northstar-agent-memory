# 整场工作的进度从哪里判断

2026-12-12 · 4c77720d / 03 · 本地合成开发记录

[启动与复跑](../experiments/progress/README.md) · [首屏](../experiments/progress/results/01-desktop-first.png) · [窄屏](../experiments/progress/results/07-mobile-first.png) · [练习依据](../experiments/progress/results/10-plan-first.png) · [原定对照](../experiments/progress/PROTOCOL.md)

## 先看一个实际取舍

主助手已经回答“再把图标往右挪一点呢？” 移动四个像素可以作为一次局部试验。在这场对话里，本人希望初访者能在两分钟内独自找到借书入口。相同十人的成功数是 3、9、7、4。选择 B 做对照有具体依据。D 低于 B，也高于 A。使用者可能已经熟悉了任务，各次也可能还有其他改变。这些数字不足以证明移动图标造成下降。

普通读者可从 [B 的原话](../experiments/progress/results/02-middle.png)核对为什么要加文字，从[文件快照](../experiments/progress/results/04-work.png)看到按钮原件。文件名含 B，只能据此找原件核对，不能推出用户采用了这个文件。没有快照的会话不生成作品。收到明确同意后[准备交接](../experiments/progress/results/05-handoff.png)，不调用重启、发信或发送到其他对话的接口。

同一问法改为 3、5、7、9，或 D 更正成 10，提示保留当前结果再小试，不主动劝回 B。更换人群和时限时，缺的是同口径的对照。只查键盘时，局部范围优先。遇到“C 最好、D 最差”的答复，列出与记录有出入的句子与对应的原始数字。查[回包摘录](../experiments/progress/results/receipts.json)、[实际绑定工具](../experiments/progress/results/tool-dip.json)、[更正](../experiments/progress/results/tool-repair.json)和[错答](../experiments/progress/results/tool-conflict.json)。

## 采用的做法及原因

遵循 [GOAL 的后续约定](../docs/GOAL.md)中主助手先回答、检查整体目的和实际工作、两句话征求同意。基于当前获准会话按需重建，不调用新模型。把过去的原话、检查程序的判断、回应的时机与行动权限分开。

- 每次检查绑定项目、读者和会话，按实际顺序读取可见版本。保留人和助手的配对、原文片段、日期及版本。更正后不让旧答复替新版作证。完整授权快照参与同意校验，包含没有出现在首屏的内容。撤回或隐藏的内容不能从原始摘录补回。会话范围下看不到完整变更时，保留可追溯的历史变更或说明缺口，停止提出下一步。
- 版本比较从整段记录取版号、目的、对象、测量、单位、组别、限时、协助与明确更正。按原目标和本期范围分开，保留被更正的位置。最高成功数与最低耗时的方向不同。不同对象、换组、缺少同一批样本依据、仅偏好、未测，均不能据此排出优劣。助手反馈和实际答复可与本人记录核对，不给 AI 所提方案授予采纳状态。相关实现见 [trials](../src/northstar_agent_memory/trials.py) 与 [session_check](../src/northstar_agent_memory/session_check.py)。
- 练习按用户提出的范围和顺序记录。保留助手示范、本人回答、指出的具体缺口、后续修订和未验证状态。面试例中有 74 条发言，缓存被反复讨论。只听示范时可询问是否试评估，已亲自回答过评估时可转向故障处理。若刚有实质尝试，显式查看仍有下一步可选，主动提示可以保持安静。评价的是可见证据，未见练习不能推断不会。见 [练习证据](../src/northstar_agent_memory/practice_evidence.py) 和 [实际回包](../experiments/progress/results/tool-heard.json)。
- 只有提问与已经送出的答复匹配、状态允许、目标相关、存在具体可用行动时，才考虑主动提示。用户自己的计划、未回答、插话、拒绝、限制及任务切换优先。同一缺口或同一组成绩用摘要去重。检查不改写助手答复。绑定 MCP 读取不给行动票据。由宿主在当前上下文核对，输出质量仍取决于宿主。普通读者与回调拥有各自确认边界，拒绝和含糊回答也消耗机会。15 分钟过期，权限、版本、内容、关闭与新请求参与复核。回调在检查前占用本轮位置，中断时可将其作废。见 [会话实现](../src/northstar_agent_memory/sessions.py)及[同意和中断检查](../tests/product/test_session_check.py)。

## 同批记录，改变目的、结果与约束

[21 组输入](../experiments/progress/cases.py)在同一个临时项目内由 ChatGPT 和 Claude 两种选定导出生成，走导入和自动维护。分别测服务器的普通读者接口和新启动的绑定 stdio MCP。原先 02R 使用解包源码。变体共享题材和发言，不能当成 21 个独立用户。找全要求预先列出的同题关键片段全部出现在原话或回包引文里，有些题只需目标和限制。完整和去重原文是强对照。下表字符数是所有变体累加，不是模型 token 数。原话基线用字符串列表，工具多了结构与来源地址。

| 提供材料 | 片段找全 | 引文或原话字符 | 紧凑 JSON 字符 |
|---|---:|---:|---:|
| 拒读 | 0/21 | 0 | 672 |
| 末尾两条 | 0/21 | 813 | 960 |
| 首尾各两条 | 0/21 | 1,941 | 2,214 |
| 全量原话 | 21/21 | 15,747 | 18,459 |
| 精确去重 | 21/21 | 11,797 | 13,759 |
| 02R 工具 | 3/21 | 1,192 | 39,765 |
| 首轮候选 | 20/21 | 4,322 | 71,440 |
| 03 工具 | 21/21 | 4,472 | 73,949 |

[原版](../experiments/progress/results/initial.json) · [首轮](../experiments/progress/results/first.json) · [复跑](../experiments/progress/results/second.json) · [终版](../experiments/progress/results/verified.json) · [汇总](../experiments/progress/results/summary.json)

- 关闭读取 21/21 为空。7 组要求不转题的情况，02R 有 4 组无建议，首轮候选为 6 组，终版 7 组。工具与普通读者在观察字段上 21/21 一致。原版也可能在两处给出同一个错误判断。
- [复算程序](../experiments/progress/compare.py)检查可直接观测的方向、数值、练习和限制。候选按这些检查通过 21/21。它写于初次观察之后，用了本版增加的结构字段。没有把旧版缺字段计为助手判错率。原话能否支持正确回答、助手是否真正引用对、用户是否更愿意采纳，均没有在这里得分。
- 工具摘引较少，但带全部地址、状态和解释后的 JSON 总量超过去重原话五倍。本轮没有证明节约上下文或响应时间。检查、签发和确认时需多次重读并核对授权。并发开发环境下的各次用时仅供追查，不作延迟基准。

## 走到哪里，哪里还会失败

1. [旧读者](../experiments/progress/results/before.png)漏掉中间表现，旧工具让人练“使用场景”。首轮漏掉不同目标、没有保留切换后的范围，[首次版本反例](../experiments/progress/results/trials-first.json)保留。另测广播找不同窗口、相同设备上不同清单、计时反向和改目标后的新测量，见[版本检查](../tests/product/test_trials.py)。
2. 整批导入时，校刊切换发言被另一处维护记录自动标为已替换。单独导入这段对话能识别换任务。最初把该句直接丢掉使旧面试练习重新出现。现在多会话中只展示可核对的[历史变更和不确定性](../experiments/progress/results/tool-article.json)，没有把旧立场变成现行。误判替换的根因仍待单独研究。另有用户补上评估对照时说“分别算错误率和延迟”，首轮把它当成重写练习大纲，现保留原计划并显示有修订、效果未验证。
3. [矿石展柜](../experiments/progress/check_limits.py)的局部和无关末问里，14 条应安静的变体在[首次](../experiments/progress/results/audit-first.json)有 9 条误提示，[第二次](../experiments/progress/results/audit-second.json)仍有 1 条，[最后](../experiments/progress/results/audit-final.json)为 0 条，相关问题仍提示。这些题已用于开发。另一份[练习反证](../experiments/progress/check_practice.py)保留 [11/12](../experiments/progress/results/practice-verified.json) 的结果。“如果我练过评估”预期记讨论，检查器保守地记未见证据，没有冒记练过。
4. 读者[首轮](../experiments/progress/results/reader-run1.json)在后端交接尚未接齐时没有呈现材料，[下一轮](../experiments/progress/results/reader-run2.json)在更正完成前读了旧页面。等待实际更正后，[终版](../experiments/progress/results/reader-final.json) 72/72 项、19 个状态，旧的[跨会话工作入口](../experiments/progress/results/earlier-reader.json) 71/71 项、27 个状态。真实 Chromium 自动化，未做真人理解测试。
5. [Codex](../experiments/progress/results/codex.json) 与 [Claude Code](../experiments/progress/results/claude-code.json)直接调用产品回调，使用合成事件和预先写好的助手答复。前者测对照交接，后者用缩短的练习会话。都实际捕获、维护、在答复后提示一次，明确同意后收到对应材料，重复不再给，拒读返回空。没有运行真实宿主进程，无法断定宿主显示了回调文字。[新进程复核](../experiments/progress/results/carry.json)在本地同意后从 9 段原话和一个快照地址重新读到逐字相符的材料，文件 SHA-256 一致。权限缩窄后同样 10 个请求在普通工具分发层都被拒绝。已复制的文字不受后续撤权控制。
6. 首次沙箱测试有 [16 个磁盘加密检查错误](../experiments/progress/results/unit-sandbox.txt)，75 项通过。保留原保护逻辑，使用系统临时目录和正常系统探测重跑。[相关回归范围](../experiments/progress/regression.txt)内 [699 项通过，927 条警告](../experiments/progress/results/regression.txt)。未跑整个仓库全量。警告未逐条归因。

本轮没有新增外部模型或账户。检查依赖明确的目标、版号、指标和能识别的表达，无法判断任意截图的视觉效果、所有设计的真实质量或口头表达能力。前面 02R 的跨域检索短板仍在。下一步应在未用于调试的长对话中，测主助手回答是否能同时说对中间较好版、最新更正、不可比条件和未答问题。再单独核对高密度同项目检索的选取、总上下文和耗时。
