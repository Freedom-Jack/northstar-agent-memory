# Northstar 第二阶段 2.2 · 试用、复验与回滚

2026-12-12。**建议先试原话对照与按需进度。** 旧经历的自动解释、主动提醒和普通回调仍有缺口。仅使用合成资料，没有开通个人自动采集或提醒，没有做第三阶段验收。源码版本号仍为 0.2.3，识别本次候选请用[清单](manifest.json)和运行时 SHA-256 `1a1ad1932dd39c3bc3d7708fbb55d43bb746f90d47d316a499ead4ad83d50368`。

[研究与分项建议](../../research/northstar-22.md) · [开发前协议](protocol.md) · [首轮之后的修复约定](followup.md) · [产品试验约定](delivery-protocol.md) · [回归结果](validation.md)

## 在这台电脑上试用

从当前仓库根目录或按下文还原的候选目录运行。使用 Windows、本地 Git 和本项目已同步的 Python 环境。读者启动时创建新的 SQLCipher 加密库并用 Windows DPAPI 保护密钥。不会读取个人安装中的会话。无需登录、联网、下载权重或授权模型。

```powershell
$py = '.\.venv\Scripts\python.exe'
$s = 'experiments/northstar-22'
& $py -B -I -X utf8 "$s/trial.py"
```

- 页面会列出示例问题。把“新课要怎么降低返工成本，先发一版试讲还是先逐页审完？”填进搜索框。先选「先自己想想」，再展开两处依据。草稿保留在当前页面，也可直接「对照经历」。
- 两种经历的顺序相反，留意哪一步的代价难以挽回。打开周报的「查看依据」，试着更正为“周报定稿后重印很贵，我决定先确认清样再开印，因为要降低返工成本。”重新比较后从依据中「看版本变化」。尝试「质疑这组对照」，从教案「找相关经历」，最后「跳过」。
- 查找“系统设计面试”，选中目标并打开「查看依据」和「这段对话还有哪些空白？」。这次已有 309 条发言。核对目标、最近讨论和证据，先选「先不要」。重新查看，再选「好，开始吧」，观察一道覆盖完整请求链路的练习。练习仅在接受后出现。
- 可加 `--no-browser`，自行在本机打开控制台临时链接，链接包含临时访问凭证，请勿分享。结束时在原终端按 Ctrl+C 清理。每次启动都是新库。试用设计用于合成示例，避免输入个人记录。

试用进程在内存中显式开启 `NORTHSTAR_COMPARE`、`NORTHSTAR_DISCOVERY`、`NORTHSTAR_DIRECTION` 和 `NORTHSTAR_TRAJECTORY`。退出即关闭。无外部推理回退。基础功能仍可沿用原比较和方向入口，不设两个新增开关即可沿用旧路径。维护层对跨句及句内引语的修正适用于新处理的输入。完全回到旧源码请使用独立回滚包。

## 证据索引

| 要复核的问题 | 原始输入、结果与判读 |
|---|---|
| 口语、追问、引语、立场与说话人 | [九种表述](knowledge/admission-confirmed.json) · [片段实验与逐组失败](knowledge/README.md) · [内嵌引语反例](knowledge/inline-assertions-before.json) |
| 新问题和从旧记录反查 | [四种规模最终窗口](knowledge/confirmed.json) · [相同窗口的离线展示](knowledge/display-final.json) · [反查重排](knowledge/followup.json) |
| 选中来源与解释成立是否一致 | [88 条逐题判读](generation-review.md) · [新增 12 条与阅读器 22 条](delivery-review.md) · [计数和成本](generation-counts.json) · [版本变化](versions-integrated.json) |
| 目标、覆盖、是否该提醒、实际同意 | [原规则](dialogue/baseline.json) · [135 条复测](dialogue/study-confirmed.json) · [38 个加密项目](dialogue/delivery-confirmed.json) · [25 个新增线程](dialogue/same-turn-vault.json) · [控制与耗时](dialogue/README.md) |
| 未采纳的反馈能否正确打开 | [8 个准确范围和 22 个拒绝](dialogue/feedback-confirmed.json) · [更正前后浏览器结果](dialogue/feedback-ui.json) |
| 空库、跨日期提问、同模型关开、普通回调 | [独立入口报告](journey/README.md) · [最终真实 CLI、MCP、回环服务、Edge](journey/integrated.json) · [四条真实本地模型回答](journey/local.json) |
| 前版可否保留 | [原工作区](before.txt) · [初始复跑](baseline.txt) · [兼容性与回滚](compatibility-integrated.json) · [权限控制](boundaries-integrated.json) |

按题目指定来源计数。对照回答由可见题目的独立复核者判读，分开标出替代答案和争议。机器核验可重算输入、候选顺序、展示、定位、用量和控制结果，不能证明解释语义成立。真人愿不愿意接受建议、几天后能否回忆和迁移均未测量。

## 一次复核

完整交付目录含 `Northstar-22-overlay.zip`、其校验文件、`restore_candidate.py`、`screens` 和 `rollback`。下面以源码目录下的实际交付位置为例。若使用外带副本，把 `$bundle` 设为相应目录。新目录需要 Git 可读取原始提交。模型、个人数据、解释器、依赖缓存和 .git 都没有装进叠加包。

```powershell
$repo = (Get-Location).Path
$bundle = (Resolve-Path '.local/Northstar-22-delivery').Path
$py = (Resolve-Path '.venv/Scripts/python.exe').Path
$s = 'experiments/northstar-22'
$t = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Temp'
$env:TEMP = $t
$env:TMP = $t
$env:TMPDIR = $t
$env:PYTEST_DEBUG_TEMPROOT = $t
& $py -B -I -X utf8 "$s/check_release.py" --trial --screens "$bundle/screens"
```

命令仅影响当前终端的临时目录。单独执行 `check_release.py` 可离线核对已存结果、源码和恢复拒绝控制。`--trial` 使用一次性加密库重演 25 个额外线程、试用主流程和原 21 项边界。`--screens` 比对三组浏览器图片。完整复算无需重新生成任何回答。要重新测量各组而非核对回执，见[检索](knowledge/README.md)、[会话](dialogue/README.md)、[连续演示](journey/README.md)、[本地模型](models.md)与[全部回归](validation.md)。

## 从原始提交独立恢复

先将独立交付记录中的可信摘要与 `Northstar-22-overlay.zip.sha256` 第一列比对。校验文件用于查错，不能单独证明来源。以下命令在现有仓库根目录运行。使用已有 uv 离线缓存，缺少时需先按项目锁文件准备依赖。本轮 Windows 实测为 Python 3.14.7。

```powershell
$archive = Join-Path $bundle 'Northstar-22-overlay.zip'
$sha = ((Get-Content -Raw "$archive.sha256").Trim() -split '\s+')[0]
$dest = Join-Path "$repo/.local" ('restore-22-' + [guid]::NewGuid().ToString('N'))
& $py -B -I -X utf8 "$bundle/restore_candidate.py" $archive $sha $dest --repo $repo
if ($LASTEXITCODE) { throw 'restore failed' }
Push-Location -LiteralPath $dest
try {
    uv sync --locked --offline
    if ($LASTEXITCODE) { throw 'dependency sync failed' }
    & .\.venv\Scripts\python.exe -B -I -X utf8 "$s/check_release.py" --trial --screens "$bundle/screens"
    if ($LASTEXITCODE) { throw 'release check failed' }
    & .\.venv\Scripts\python.exe -B -I -X utf8 "$s/freeze.py" --pack "$dest-repacked.zip"
    if ($LASTEXITCODE -or (Get-FileHash "$dest-repacked.zip").Hash -ne $sha) { throw 'zip mismatch' }
} finally { Pop-Location }
```

还原程序只向不存在的目录写入，创建本地独立副本并检出 `6c4d78d3e32c20a1cd01a976b506e33798727a83`。校验清单成员、内容、路径和大小写冲突。新清单覆盖 Git 报告的全部文本叠加项，按 LF 规范化。ZIP 本身的摘要在包外保存。重包逐字节一致性按本轮相同系统和压缩实现验证。请保留现有工作区，勿将任一叠加包直接解压覆盖个人项目。

## 回到补强候选

日常试用结束只需关闭进程。若要复查旧候选，在原仓库根目录并用同一组变量执行下列命令。两个候选分别使用独立目录。没有对个人数据库执行升级或降级。有关迁移与旧备份隔离的结论只来自临时合成库，不能用旧备份把已遗忘的资料带回使用。

```powershell
$old = Join-Path "$repo/.local" ('prior-' + [guid]::NewGuid().ToString('N'))
$prior = '3b466bb3ed9e2dac435d68b17ef4b05341a18de7a2b23ebe0b720b6fbc1d4bd4'
& $py -B -I -X utf8 "$bundle/rollback/restore_candidate.py" "$bundle/rollback/Northstar-repair-overlay.zip" $prior $old --repo $repo
if ($LASTEXITCODE) { throw 'rollback restore failed' }
Push-Location -LiteralPath $old
try {
    uv sync --locked --offline
    if ($LASTEXITCODE) { throw 'dependency sync failed' }
    & .\.venv\Scripts\python.exe -B -I -X utf8 experiments/northstar-repair/freeze.py
    if ($LASTEXITCODE) { throw 'prior identity failed' }
    & .\.venv\Scripts\python.exe -B -I -X utf8 experiments/northstar-repair/trial.py --check
    if ($LASTEXITCODE) { throw 'prior trial failed' }
} finally { Pop-Location }
```

更早的实验目录和清单是冻结证据，各自在相应还原目录中运行。当前目录以本轮清单为准。到 2.2 为止，暂未进行正式验收、部署、推送、发布或信任变更。
