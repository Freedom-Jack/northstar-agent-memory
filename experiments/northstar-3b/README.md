# Northstar 第三阶段 B · 可复查开发候选

2026-12-12，Windows x64。候选源码 SHA-256 为 `bdedcd845d19da8d205f163c30a92257fc0dfbacbd82a38b5b9e4ea075dd03d4`。仅合成材料。没有启用个人版、连接个人账号、发起外部推理或执行留出验收。

[观察与产品结论](../../research/northstar-3b.md) · [预先约定](protocol.md) · [逐文件变化及摘要](manifest.json) · [学习](learning/README.md) · [会话](dialogue/README.md) · [实际传输与屏幕](transport/README.md)

## 如何核对原版

开始时 Git 指向 `6c4d78d3e32c20a1cd01a976b506e33798727a83`，有 26 项已跟踪修改、635 个新文件，详见[起始状态](validation/before.txt)。用旧版 freeze.py 核对并重包，运行时为 `1a1ad1932dd39c3bc3d7708fbb55d43bb746f90d47d316a499ead4ad83d50368`，[叠加包](validation/identity.txt)与原交付包中相同文件逐字节一致。旧版资料、首次结果、旧评测和失败均保留。本目录中的比较来自[原版重建](../northstar-22/README.md)和全新的临时库。原版交付包 SHA-256 为 `fb0dbf9f504a0576a72fbb631e1c5416834a9fc1e16beff3f0d674c43cd3f41a`。

公开复核首次在受重定向的临时目录被拒绝，[保留日志](validation/repeat-redacted.txt)。在原版根目录从标准本机临时目录运行指定脚本 s22-check.py --repeat，[五段复核完成](validation/repeat-standard.txt)。明确撤回仍交旧决定，改顺序仍给架构，改写后首组来源不全。该脚本仅用于确认原版。合成场景新老版使用同一份 [state.py](state.py)，工作目录和 Python 分别取要测的版本。逐行核对[旧版](before.jsonl)、[首轮](first.jsonl)、[终版](confirmed.jsonl)中的 originals、baselines、paths、history、changes、stale。不能把原文可查计作模型已正确理解。

## 从空目录还原

交付套件含独立候选 Northstar-3B.zip、restore.py、摘要、验证日志和旧版备份。先核对交付套件的外部 SHA-256，再解开套件。在解开的套件目录运行以下命令。Windows 使用 Python 3.14.7、uv 锁定依赖及已有离线缓存。复跑 CLI 路径需要本机可执行的 Codex CLI，本次 0.177.1。真实界面使用 Edge、已缓存的 Playwright。模型和依赖缓存不在包内。3B 的恢复无需 Git、原检出、原版叠加包或模型。

~~~powershell
$ErrorActionPreference = 'Stop'
$b = (Get-Location).Path
$dest = Join-Path $b ('copy-' + [guid]::NewGuid().ToString('N').Substring(0,8))
$sha = (Get-Content -Raw "$b/Northstar-3B.zip.sha256").Trim().Split(' ')[0]
python -B -I -X utf8 "$b/restore.py" --restore "$b/Northstar-3B.zip" $sha $dest
if ($LASTEXITCODE) { throw 'restore failed' }
Set-Location -LiteralPath $dest
$t = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Temp'
$env:TEMP = $t
$env:TMP = $t
$env:TMPDIR = $t
$env:PYTEST_DEBUG_TEMPROOT = $t
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$env:PYTHONUTF8 = '1'
$env:UV_OFFLINE = '1'
$env:HF_HUB_OFFLINE = '1'
uv sync --offline --locked
if ($LASTEXITCODE) { throw 'offline cache incomplete' }
$py = (Resolve-Path .venv/Scripts/python.exe).Path
$s = 'experiments/northstar-3b'
& $py -B -I -X utf8 "$s/freeze.py" --pack "$dest.zip"
if ($LASTEXITCODE -or (Get-FileHash -LiteralPath "$dest.zip").Hash -ne $sha) { throw 'repack differed' }
& $py -B -I -X utf8 "$s/verify.py" --fresh "$dest-run"
if ($LASTEXITCODE) { throw 'check failed' }
& $py -B -I -X utf8 -m pytest -q --disable-warnings --tb=short -rs tests/product/test_3b_state.py tests/product/test_3b_learning.py tests/product/test_3b_dialogue.py
if ($LASTEXITCODE) { throw 'focused regression failed' }
& $py -B -I -X utf8 -m pytest -q --disable-warnings --tb=short -rs
~~~

目录须事先不存在。路径宜短。验证器拒绝摘要错、基线错、篡改成员、碰撞、越界和目标已存在等 17 种情况。源码文字按 LF 校验，截图按原始字节，清单自身由压缩包摘要覆盖。重包使用固定顺序和时间，压缩器版本变化可能影响压缩结果。开发目录用 freeze.py --freeze --pack 加未用的目标路径制作包，依赖已复原的旧版、原套件及截图，只能创建新清单。

* 省略 --fresh 只核对源码、截图及保存的各路回执。加入它后从空库重做跨进程重启、边界、22 组决定、旧试用、三个学习库、真实回环工具与长谈证据传输。重新比对进模型前的证据，默认不生成。完整界面和采纳撤回复跑见[独立命令](transport/replay.md)，会话压缩、按钮和口头接受的加密批量复跑见[会话命令](dialogue/README.md)。
* 实验仅在子进程开启 NORTHSTAR_DISCOVERY、NORTHSTAR_TRAJECTORY，传输另开 NORTHSTAR_COMPARE、NORTHSTAR_DIRECTION。未绑定不返回进度。旧版关闭和原文条件使用同模型同预算。直接给齐材料只用于诊断。学习副试验 E5 和模型生成都依赖另备固定权重，本次交付不附权重。
* 要重做旧数据迁移，在能读取上述原始提交的开发检出中运行 `& $py -B -I -X utf8 experiments/northstar-stage2/rollback.py --out NEW.json`。这个旧脚本通过 Git 单独导出历史源码，独立包默认只核对已留存的 [29 项结果](rollback.json)。另有 [21 项权限和存储边界](boundaries.json)、[重启和重建](restart.json)及[试用输出](trial.json)。新库未向既有个人数据写入任何补丁。

## 测试记录和剩余问题

首次决定测试有[三个失败](validation/state-unit-first-redacted.txt)，修后[20 项通过](validation/state-thread.txt)。[相邻 70 项](validation/adjacent.txt)、[交叉 119 项](validation/integration-first.txt)及各分项测试有重叠。旧规则采纳后撤回和练习对象混淆的第一次错误见 transport 中的 first 系列。学习、会话均保留各自首次输出。

[完整首轮](validation/full-redacted.txt)共 3628 项，3592 通过、5 失败、31 跳过，用时 972.04 秒。[运行前](validation/runtime-before.txt)与[运行后](validation/runtime-after.txt)源码摘要相同。28 项受平台、文件系统和计时机制限制，3 项需要未下载的 LongMemEval_S。未做原生 Linux 或 macOS 复测。日志副本对路径及斜杠做归一化，首行记录原件摘要。

采集调用第 90 百分位 0.340 秒高于 0.100 秒限制。真实子进程正常退出但未读到预期提示。两个长重复输入和一次大量匹配的脱敏耗时超过原阈值。再次全量运行的前段仍有五处失败。两轮总结果和独立目录复查以交付套件的外层记录为准，避免把候选自身摘要写回候选。

新增[诊断入口](capture_checks.py)只调用这五项原测试，记录测试进程返回值、系统忙碌比例和每个用例自己的临时队列。在相应版本根目录，用各自解释器、上面的环境变量和同一个脚本绝对路径运行 `& $py -I -B -X utf8 $case NEW.json`。顺序为 [2.2](validation/old-1.json)、[3B](validation/new-1.json)、[3B](validation/new-2.json)、[2.2](validation/old-2.json)，通过数依次 4、5、5、5。首组旧版大量匹配耗时 0.503 秒，限制 0.500 秒。两版三份采集源码和两份测试的摘要相同，四次子进程都有占位与内容。满载可能放大测时波动，未确认首轮缺记录的根因，不能承诺在高负载下每条都采到。没有放宽限时或改动断言。

交付止于工程验证。学习效果、普通宿主自动回调、任意表达下的正确性及未见题仍待独立检验。
