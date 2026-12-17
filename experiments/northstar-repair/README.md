# 第二阶段补强候选 · Windows 试用和独立恢复

本地开发版，2026-12-12。运行时 `364bf4c80f5c`，版本字符串仍为 0.2.3。请用当前检出的解释器。旧安装与检出的源码不能仅凭版本号区分。所有演示创建临时 DPAPI / SQLCipher 合成库，不读取个人历史，不设置原生信任，不安装服务。个人自动提醒关闭。

[结论与失败原因](../../research/northstar-repair.md) · [旧候选](../northstar-stage2/README.md) · [新旧比较](scores.json) · [本轮测试](validation.md) · [回滚试验](compatibility.md) · [控制与权限](boundaries.json)

## 先操作一次

在仓库根目录的 PowerShell 中运行。需要 Windows 可用的普通临时目录、Python 3.14 和项目已同步的锁定依赖。

```powershell
$py = '.\.venv\Scripts\python.exe'
$d = 'experiments/northstar-repair'
& $py -B -I -X utf8 "$d/trial.py"
```

浏览器里复制页面示例，点「对照经历」。展开两处依据，核对作者和日期，再试「质疑这组对照」。关闭页面后在终端按 Ctrl+C 结束并清理。可单独改用以下命令。

| 命令尾部 | 可以试什么 |
|---|---|
| `trial.py --case prefix` | 没有决定前缀的两段话。发言原文保留“立场未确认” |
| `trial.py --case practice` | 查找目标，打开依据，检查空白。点「先不要」或「好，开始吧」观察有无实际题目 |
| `trial.py --case requested` | 第一次只有进度，另点「给我一项练习建议」再选择是否开始 |
| `trial.py --local` | 关闭模型，只查原话。可与前三个场景组合 |
| `live_reader.py --live` | 主动授权临时项目通过当前 ChatGPT 登录处理新的自然问题、最多 16 段合成原文及归属 |
| `live_reader.py --live --practice` | 同一在线模式，改用一段合成面试对话，先查找“面试” |

`trial.py` 默认严格离线。请求内容、提示、结构、模型配置的摘要有差异就明确拒绝。此模式只用记录过的模型响应，检索、权限、版本、界面和答复流程照常运行。`--local` 不需要回执。在线模式每个新建项目每 UTC 日最多四次模型尝试，消耗已有套餐额度，请勿输入私人内容。无可用登录、网络或预算时查原文，练习不启动。试用配置随临时库销毁。真实套餐探测没有验证长期可用性。

## 独立复现

```powershell
$py = '.\.venv\Scripts\python.exe'
$d = 'experiments/northstar-repair'
& $py -B -I -X utf8 "$d/freeze.py"
& $py -B -I -X utf8 "$d/score.py"
& $py -B -I -X utf8 "$d/evaluate.py"
& $py -B -I -X utf8 "$d/boundaries.py"
& $py -B -I -X utf8 "$d/progress-replay.py" --check "$d/progress-final.json"
& $py -B -I -X utf8 "$d/progress-replay.py" --practice --check "$d/practice-final.json"
& $py -B -I -X utf8 "$d/trial.py" --check
uv run --offline --frozen pytest -q --disable-warnings --tb=short -rs
```

- `freeze.py` 校验 HEAD、全树差异、旧清单、锁文件、运行时和关键原始结果。输出放库外或 `.local/`，否则多出的文件会使整树检查失败。`score.py` 逐项核对来源编号、命中、动作、回执和计数，解释是否得当还需读[具体回答](delivery-final.json)。`evaluate.py` 以新建加密库跑真实产品接口，模型适配器只接受原请求摘要。先验证逐个目标版本的来源摘要，再忽略临时写入时间和随机条目编号，保留来源、消息、时间、角色、范围、版号、文字、提议与实际练习。重新推理不保证同一措辞或成绩。
- [界面](ui.md)、[原版兼容](compatibility.md)、[词法及 E5](retrieval.md)、[会话](progress-results.md)、[启动](startup.md)附单独命令。前两个可用 Edge 和已有 Playwright 缓存。旧协议中的临时输出请写在库外。`audit/` 是外部合成复核附件原样副本，基线请在旧包恢复的目录按原说明执行，不能拿它检查已改的全树。
- 本轮真实线上调用已结束。`measure.py` 默认只查回执，`--live` 仅用于开发测量。`natural.py --live --out 新路径`、`../northstar-stage2/native.py --live --out 新路径`、`live_reader.py --live --probe 新路径` 是独立重新取证入口，会消耗新的套餐额度。离线复验不需要它们。重放历史时，`goal` 只测了 [runs/goal](runs/goal/) 列出的 26 个前序，`practice` 只测 [runs/practice](runs/practice/) 的五个，不能对未测题声称有回执。

## 成本和证据界限

一次独立套餐推理或一次外层 Codex 请求计一次，内部再发语义请求另计。76 份独立请求服务 77 个索引，f02 和 f05 逐字输入相同，共用一份。未缓存输入 385,566，缓存读取 158,976，输出 14,871 token，按请求累加 498.365 秒。跨情境全窗口所在的 32 次请求中位 6.286 秒，首轮会话中位 7.047 秒。每个独立记录有 [原请求、回执和尝试标记](receipts/)。请求模型 gpt-6-luna，low，单次超时 120 秒，实际服务模型和套餐折算未知。适配器请求字段的输出量不等于服务端硬截断。

另有自然显式宿主 1 次及其内部判断 1 次、普通原生探测 1 次和 Edge 在线验证 1 次，合计 **80/80**。宿主原始用量分别见 [natural](natural.json)、[native](native.json) 和 [live-reader](live-reader.json)。外层宿主返回的输入统计含缓存，保留原口径。外层事件并不等于底层网络请求数。没有购买 API 服务或修改个人预算。E5 试验模型和分词器只在忽略目录，不随候选分发。

## 开关和退出

- 产品开关默认关闭。`NORTHSTAR_COMPARE=1` 和 `NORTHSTAR_DIRECTION=1` 分别开启旧比较和方向入口。另加 `NORTHSTAR_REASONING=1` 时改走本轮判断。还须在隔离的加密配置中对指定项目执行 `.\.venv\Scripts\northstar.exe desk reasoning --project 项目ID openai` 才能使用模型。用户授权某项目维护模型不等于同意此次处理。跨项目与历史日期不走新模型。自动提醒没有开启入口，普通原生回调在语义模式下不生成提议。
- 选定会话可用 `desk next --project 项目ID --session 读者 来源ID`，明确求题加 `--practice`。在阅读器接受，或用 `desk respond --project 项目ID --session 读者 来源ID 凭据 回复`。凭据限同一项目、读者和线程，15 分钟有效，首次回复即失效。`desk cancel-next --project 项目ID --session 读者` 作废待答提议。练习只返回文本。`desk reasoning --project 项目ID off` 取消模型授权并清理待答状态。关闭本进程或移除三个环境变量，恢复原入口状态。所有命令仅用于独立合成配置。不要对日常安装执行这些配置命令。
- 退回上一候选时恢复旧包到新目录。二阶段会将旧库升级至 v4。不得让更老的写入器打开升级后的资料。使用升级前独立备份并核对当前授权，历史副本可能仍含后来遗忘的内容，不能用它回填当前库。旧凭据永不随备份恢复。本次没有迁移任何个人库。

## 从候选包恢复

交付物是相对本地提交 `6c4d78d3e32c20a1cd01a976b506e33798727a83` 的**完整文字叠加包**，含此前未提交材料。不要只检出 HEAD，也不要在当前工作区覆盖解压。旧 ZIP 的 SHA-256 为 `bd6cc2dfd6ef3a25985f514ae4c783679bb88c681fef9b968560492ddebb555c`。新 ZIP 的哈希见同目录独立校验文件。结合交付记录核对来源，再运行恢复脚本。该脚本也作为独立文件与压缩包一起提供。

```powershell
# 在含有上述提交的本地仓库运行。把路径改为交付目录，目标必须不存在。
$artifacts = '<delivery-dir>'
$zip = Join-Path $artifacts 'Northstar-repair-overlay.zip'
$hash = ((Get-Content -LiteralPath "$zip.sha256" -Raw).Trim() -split '\s+')[0]
$dest = Join-Path ([IO.Path]::GetTempPath()) ('northstar-recovered-' + [guid]::NewGuid().ToString('N'))
python -B -I -X utf8 (Join-Path $artifacts 'restore_candidate.py') $zip $hash $dest
Set-Location -LiteralPath $dest
uv sync --locked --offline
.\.venv\Scripts\python.exe -B -I -X utf8 experiments/northstar-repair/freeze.py
.\.venv\Scripts\python.exe -B -I -X utf8 experiments/northstar-repair/trial.py --check
```

离线同步要求已缓存锁定依赖。另一台机器首次准备环境需自行取得锁定依赖。旧包改用 `Northstar-stage2-overlay.zip`、对应哈希、新目标及 `experiments/northstar-stage2/freeze.py`。新旧清单都校验全树，务必分开。两者均不包含个人资料、依赖环境或安装器。
