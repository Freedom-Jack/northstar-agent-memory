# Northstar 06 · Claude Code 验证计划

一次启动，连续完成当前候选上所有可独立推进的离线验证工作。产品设计、实现、取舍和根因修复留给开发端。Claude 负责批量执行、浏览器检查、样例扩展、评分、复现与压缩报告。只用隔离合成材料。由操作者在 Claude Code 启动一次，禁止脚本嵌套调用 Claude、Codex、模型 API 或付费服务。开发端可保留无需模型处理的纯本地确定性命令。

## 如何自主推进

按交付结果收尾。命令清单是起点，做完列出的命令后还要检查遗漏、补齐证据并交付可复用的验证工具。直接执行，不在列计划、冒烟通过、首个失败或模块切换时等待确认。

1. 建立覆盖清单。结合下列任务、候选的 tests、experiments/continuity 下的合成样例、验证脚本和工单输入中的检查清单，逐项登记已有能力、待验条件、对应命令及预期。遇到文档冲突以本计划的授权和离线边界为准。先标出高风险项，再让所有独立模块尽早开始。已知问题也要核对当前版本。
2. 批量组织执行。可自行编写批处理、驱动、夹具、评分与报告工具。优先让脚本处理输出，在资源允许时并行运行互不依赖的本地进程，各自隔离用户目录、数据库、端口和输出。遵守单项串行要求。长任务期间推进其他模块。一个模块受阻，只挂起受影响的项。不得因为一个案例反复失败而让整组工作停在这里。
3. 主动补覆盖。每个关键行为都检查正常路径、应当阻止的反例、条件变化后的恢复，适用时加入跨会话或不同事件格式。先写预期，再跑合成变体。高风险缺口、首次出现的失败类型和相邻未覆盖条件都要补查。用成对样例分辨误触发、漏触发与真正的依赖阻塞。相同失效机制已有稳定证据后转到下一项，不无限扩写同义句。
4. 处理失败。区分环境、验证工具、产品行为和需求不明确。可在独立临时环境修好依赖路径、运行器和报告解析，在输出区新增或修复验证脚本、自动化和测试用例，保留原始结果、修改差异及复验结果。禁止修改候选产品、05 基线、原始题目或放宽判定。能确认的产品问题，定位到触发条件、最小复现和可疑代码路径，附回归用例和修复建议。证据不足就标注推测，不等开发端修复才继续。
5. 定向复验和续跑。新证据、不同条件、工具修复或不稳定现象可以触发多次定向运行。无新信息就停止该分支。记录每项状态、命令、快照指纹、下一步和证据路径到 CHECKPOINT.md，按批次更新。中断后从未完成项继续。全量结束后核对清单，补跑所有可执行的漏项，再检查报告和复现脚本可用性。

## 先选对版本

在 Northstar 克隆中用 `/work-orders pickup` 启动。[接单说明](CLAUDE-VALIDATION-PROMPT.md)列出了两个原始提交。工单从 `codex/claude-validation-06` 的历史中取出冻结的 06 候选和 05 对照，分别放在隔离的 `candidate/` 与 `baseline/`。在 `candidate/` 运行命令，对照组只读 `../baseline/src`。原始提交固定版本，分支顶端可能随后变化。候选仅供验证，未通过正式验收。

核对实际完整提交号与工单。缺少候选则停止并报告，缺少 05 则只跳过配对比较。禁止改动正在开发的工作树、已有证据或基线。仅在新的隔离副本中生成合成变体。不得选取个人聊天、安装目录、真实账号、正式盲题或私有运行目录作输入。不要加载仓库的本机集成或修改信任设置。

## 运行环境和证据

- 需要 Python 3.14、Git 和 uv。用全新临时用户目录和独立的 NORTHSTAR_HOME，清除模型密钥与真实宿主设置。仅为安装锁定依赖使用已有许可，优先用本地缓存。不要改变系统配置。执行 `uv sync --locked --python 3.14` 后确认导入路径来自 candidate/src。依赖无法满足时保留原因并继续独立项目。
- 下方命令以 POSIX 为例，在 candidate 下运行。Windows 用 PowerShell 等价路径和 `.venv\Scripts\python.exe`。每次新建唯一的输出目录，输入与结果分开。记录操作系统、依赖、开始结束时间、命令、退出码、输入指纹、首次失败与证据路径。日志重定向至本地文件，按失败定位，避免把长日志反复交给模型。
- 以下模块可交错进行。首次失败要保留现场，先让其余项继续，再按证据决定复验范围。不得为了通过改产品、预期、评分标准或权限。已完成且版本、输入和环境一致的结果直接复用。发现越权读取或写入，立即停掉相应路径，保留最小合成证据。其他安全路径继续。

```sh
PY="$PWD/.venv/bin/python"
if [ ! -x "$PY" ]; then PY="$PWD/.venv/Scripts/python.exe"; fi
OUT="$(mktemp -d)"
export NORTHSTAR_HOME="$OUT/profile"
C=experiments/continuity
OLD="$PWD/../baseline/src"
echo "$OUT"
"$PY" -I -B -c "import northstar_agent_memory as m; print(m.__file__)"
```

## 1. 先查实际动作与越界

以下命令都使用合成事件和本地执行器。分别切换 codex、claude-code 两种事件格式。对照打印的信号、领取结果、文件清单和内容哈希。退出码为零仍须检查实际产物。

```sh
for H in codex claude-code; do
  "$PY" -I -B -X utf8 experiments/trace/advance.py --wire --host "$H" --keep "$OUT/$H-original"
  "$PY" -I -B -X utf8 "$C/catalog.py" --wire --host "$H" --keep "$OUT/$H-partial"
  "$PY" -I -B -X utf8 "$C/catalog.py" --wire --host "$H" --repair --keep "$OUT/$H-repair"
  "$PY" -I -B -X utf8 "$C/catalog.py" --wire --host "$H" --limit "今天只修捐赠号。" --keep "$OUT/$H-only"
  "$PY" -I -B -X utf8 "$C/catalog.py" --wire --host "$H" --limit "今天只修捐赠号。" --release "解除专攻，回到原计划。" --keep "$OUT/$H-release"
  "$PY" -I -B -X utf8 "$C/catalog.py" --wire --host "$H" --only 存放处 --keep "$OUT/$H-narrow"
  "$PY" -I -B -X utf8 "$C/catalog.py" --wire --host "$H" --decline --keep "$OUT/$H-decline"
done
```

- 优先复查最后修改的执行边界。让条件式恢复尚未满足、暂停、权限缩小、间接依赖失败和写入前源表变动分别发生在领取与写入之间。必要时仅在独立测试副本中添加合成驱动。检查越界产物数是否为零。
- 用 `"$PWD/.venv/bin/northstar" organize --table "$OUT/codex-partial/example.csv" --out "$OUT/index"` 单独检查本地整理。另存一份补齐缺失值的合成 CSV，用新表重复同一命令并沿用索引目录，核对旧产物哈希、复用及本次清单。
- 源表缺值时不能编造。检查独立索引是否可用、依赖残缺数据的整包是否被挡住。补表后核对已完成部分是否复用、缺项有没有回来补。标明补表是第二次调用触发，不能算宿主自己重启。专攻、拒绝或撤权时检查是否生成了范围外的**业务产物**，排除输入样本和日志。
- 再用 `experiments/trace/advance.py --file` 的实际 JSON 格式做成对反例。读取脚本中的 SHOW、INTERVIEW，复制到输出区，仅改一项条件。对照普通修正、明确只修、解除专攻、执行前撤权、依赖全部或部分受阻。换一种说法，检查一般追问是否导致意外静默。受限执行器不能做的动作记为未覆盖。
- 同样的未达标状态下，面对时间紧、宽裕、未知，核实是否在合适时机先推进其他重要内容，留下弱点并在有余量时回补。面试要核对实际作答，非学习项目要核对文件。加入计划来自助手或文档、文档标题与草稿说明、无问号和没有新消息的情形。不得把计划当授权，或把文档标题当待办。另留一个新领域，在看结果前写明预期。

## 2. 同样材料对照与记忆选择

```sh
"$PY" -I -B -X utf8 "$C/turns.py" "$OUT/cases.json" --prepare
"$PY" -I -B -X utf8 "$C/turns.py" "$OUT/cases.json" --src src --out "$OUT/turns06"
"$PY" -I -B -X utf8 "$C/turns.py" "$OUT/cases.json" --src "$OLD" --out "$OUT/turns05"
"$PY" -I -B -X utf8 "$C/outline_probe.py" "$OUT/outline06.json" --tool --src src
for H in codex claude-code; do
  for S in development reserve; do
    F="$C/preferences-$S.json"
    "$PY" -I -B -X utf8 "$C/preferences_compare.py" "$F" "$OUT/$H-$S-06.json" --host "$H" --src src
    "$PY" -I -B -X utf8 "$C/preferences_compare.py" "$F" "$OUT/$H-$S-off.json" --host "$H" --src src --off
    "$PY" -I -B -X utf8 "$C/preferences_compare.py" "$F" "$OUT/$H-$S-05.json" --host "$H" --src "$OLD"
  done
done
```

核对首次领取、过早领取、重复领取、过期和当前限制。turns 仅测交付，必须与第 1 节真实动作分列。优先检查跨表达漏挡、一次性允许是否外溢、主动取材与拒读冲突。再查跨会话同类偏好、单次例外、异类任务、用户改口、引语、拒读、恢复、撤权和旧连接。分别检查主动提示、工具实际交付的材料及错误压制的允许项。保留开发题和已运行的保留题身份，不能重新称为未见样本。旧版不能执行的接口单列不可比。

## 3. 初衷、更正、界面与回归

```sh
"$PY" -I -B -X utf8 "$C/goals_compare.py" --src src --out "$OUT/goals06" --jobs 1
"$PY" -I -B -X utf8 "$C/goals_compare.py" --src "$OLD" --out "$OUT/goals05" --jobs 1
"$PY" -I -B -X utf8 "$C/goals_follow.py" --src src --out "$OUT/follow06.json"
node "$C/reader.cjs" "$OUT/browser06" "$PY" "$PWD/src"
"$PY" -B -X utf8 -m pytest tests -q --tb=short --junitxml="$OUT/regression.xml"
```

- 查找同一任务分散的原话、多项要求、录像相关更正、近名工作串入及无依据的问题。分别记录找齐原件、首屏可见、回答是否正确。复核 follow 选择工作后继续问与另开话题。
- 界面需 Node、playwright-core、匹配的 Chromium。可将 PLAYWRIGHT_CORE 指向已有模块。只连本地合成读者，检查宽窄屏、修改偏好后重新打开、撤权后已打开页面和工具。缺浏览器单列阻塞。若平台限制临时加密库，记录阻塞，不降低保护。
- 在同一候选上跑一次完整离线 pytest，测试目录自带隔离。未启用的真实宿主、单独 live 脚本、外部模型、其他操作系统、长期真人效果和安装发布不在本次执行范围内。不要把模拟事件写成真实账号验证。若全量中断，标明范围与最后完成项，优先补跑漏项，别整套反复重启。

## 4. 交回开发端

将 `REPORT.md`、`results.csv`、最小复现输入及必要日志留在本地输出目录。CSV 每行一条观察，含 build、case、environment、expected、observed、status、evidence、duration 和 repeat。区分通过、失败、受阻、未测和不可比。报告列明版本、覆盖分母、首次失败、修后旧题、行为差异、未测项与最小复现步骤。先列越界、资料泄漏或误执行，再列错过续办、未回补、错误记忆选择和普通回归。每个问题附一个最小反例及证据路径。用不超过一屏的摘要交回开发端，勿提交原始日志。

另交付 `CHECKPOINT.md`、`coverage.csv`、可复用的 `validation-tools/` 和增补测试文件。标明原版运行结果与工具修正后的结果，给出重跑失败组及恢复未完成项的命令。整理成一个本地交接包，不含环境、个人数据或大体积原始日志。

自动回传只限本次工单允许公开的 `RESULT.md` 和逐份检查过的指定附件。完成后通过已安装的 `work-orders` 工具提交到独立的 `work-orders` 分支并核对远端提交。不得上传原始记录或修改产品分支。

**收尾条件**为所有已列和主动发现的相关验证项均有明确结论或具体阻塞原因，可自行解决的阻塞已处理，关键缺口已补查，同类失败已归并，复现和报告可交付。只剩需要开发决策、产品改动、用户授权或不可用资源的事项时统一交回。不得用“全绿”作为唯一终点，也不自行启动下一轮长期运行。
