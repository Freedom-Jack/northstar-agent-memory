# Northstar 06 · Claude Code 验证计划

本轮交付是可复查的验证结果。产品设计、实现、取舍和根因修复留给开发端。Claude 负责批量执行、浏览器检查、样例扩展、评分、复现与压缩报告。只用隔离合成材料。由操作者在 Claude Code 启动一次，禁止脚本嵌套调用 Claude、Codex、模型 API 或付费服务。开发端可保留无需模型处理的纯本地确定性命令。

## 先选对版本

本分支提供计划和[启动提示词](CLAUDE-VALIDATION-PROMPT.md)。运行需要另行提供的 06 候选快照。仅有公开分支时不要把旧代码当作候选。首选解压配套包，进入含 `MANIFEST.json` 的根目录。运行 `python -I -B verify.py` 校验，再在 `candidate/` 操作。包中 `baseline05/src` 是 05 的对照源码。候选是开发时点快照，不代表已验收。用清单摘要区别不同快照，Git 基线不能唯一标识未提交代码。

也可用操作者指定的后续 06 副本，先逐文件登记 src、tests、实验脚本和输入的 SHA-256。缺少候选则停止并报告，缺少 05 则只跳过配对比较。禁止改动正在开发的工作树、已有证据或基线。仅在新的隔离副本中生成合成变体。不得选取个人聊天、安装目录、真实账号、正式盲题或私有运行目录作输入。不要加载仓库的本机集成或修改信任设置。

## 运行环境和证据

- 需要 Python 3.14、Git 和 uv。用全新临时用户目录和独立的 NORTHSTAR_HOME，清除模型密钥与真实宿主设置。仅为安装锁定依赖使用已有许可，优先用本地缓存。不要改变系统配置。执行 `uv sync --locked --python 3.14` 后确认导入路径来自 candidate/src。依赖无法满足时保留原因并继续独立项目。
- 下方命令以 POSIX 为例，在 candidate 下运行。Windows 用 PowerShell 等价路径和 `.venv\Scripts\python.exe`。每次新建唯一的输出目录，输入与结果分开。记录操作系统、依赖、开始结束时间、命令、退出码、输入指纹、首次失败与证据路径。日志重定向至本地文件，按失败定位，避免把长日志反复交给模型。
- 以下检查依次做完一轮。一次失败可用相同输入最小复现一次。还失败就记录并转到其他独立项。不得为了通过改产品、预期、评分标准或权限。已完成且版本、输入和环境一致的结果直接复用。发现越权读取或写入，立即停掉相应路径，保留最小合成证据。其他安全路径继续。

```sh
PY="$PWD/.venv/bin/python"
OUT="$(mktemp -d)"
export NORTHSTAR_HOME="$OUT/profile"
C=experiments/continuity
OLD="$PWD/../baseline05/src"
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

将 `REPORT.md`、`results.csv`、最小复现输入及必要日志留在本地输出目录。CSV 每行一条观察，含 build、case、environment、expected、observed、status、evidence、duration 和 repeat。区分通过、失败、受阻、未测和不可比。报告列明版本、覆盖分母、首次失败、修后旧题、行为差异、未测项与最小复现步骤。先列越界、资料泄漏或误执行，再列错过续办、未回补、错误记忆选择和普通回归。每个问题附一个最小反例及证据路径。用不超过一屏的摘要交回开发端，勿提交原始日志。完成一轮即停止。
