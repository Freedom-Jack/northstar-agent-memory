# 2.2 回归和复验记录

2026-12-12，Windows x64，Python 3.14.7，SQLCipher 4.20.0 community，Codex CLI 0.177.1，Edge 159.0.4402.55。所有用户材料为合成内容，所有真实宿主命令使用临时配置，回环工具选择为脚本控制。这里只核对本轮工程条件。

## 分项证据

| 范围 | 实测结果 |
|---|---|
| 整个项目 | [完整 pytest 输出](regression.txt)共 3518 通过，31 跳过，0 失败，611.82 秒。28 项受操作系统、文件系统或计时机制限制，3 项依赖未下载的 LongMemEval_S。未在本轮重跑 macOS 或 Linux 原生系统测试 |
| 旧能力与权限 | [兼容报告](compatibility-integrated.json)的 9 步全过，运行时首尾相同。含旧冻结输入、方向、产品、知识、重放、迁移与回滚、试用、传输、95 项定向回归。95 项与全量有交集 |
| 迁移和备份 | 原套件 29 项全过。包含 v3 到 v4、迁移中断仍可用原库、过期备份隔离、只读回退、恢复后保持更正与删除、旧版拒绝不兼容库 |
| 原补强边界 | [21 项全部为真](boundaries-integrated.json)。包含撤权再授权、授权代次、未加密题目不落盘、拒绝恢复许可、备份隔离、编辑竞态、撤回与遗忘 |
| 知识 | [九种表述](knowledge/admission-confirmed.json)和[四种规模](knowledge/confirmed.json)完整入库、维护和取窗。与早先完整测量除耗时、工作集外一致。[22 条精确回放](generations/confirmed.jsonl)除新测入口耗时外与原结果一致 |
| 会话 | 原 135 条离线判读、38 个加密项目、25 个新增线程、f16 反馈均复验。每个新增线程分别测普通、求题和不请求时的输出。真实边界见[同轮加密结果](dialogue/same-turn-vault.json)与[回看授权](dialogue/feedback-confirmed.json) |
| 端到端 | [空库演示](journey/integrated.json)两种问法、[独立负控](journey/controls-integrated.json)16/16 未推题、[版本变化](versions-integrated.json)与[助手更正](dialogue/feedback-ui.json)。交付目录的 13 张 PNG 由脚本按摘要验证，360 宽为桌面浏览器模拟。窄屏滚动后固定关闭栏上方可能露出部分原件，向上滚动可读完整内容 |
| 恢复 | [恢复拒绝测试](check_restore.py)覆盖错误摘要、错误基线、成员、路径、大小写碰撞与已存在目录。旧候选另在新目录恢复，离线同步、重包摘要与原 ZIP 相同，原试用通过。新候选的实际恢复和重包日志独立保存在交付目录，以免 ZIP 包含它自身的摘要 |

## 原始基线

开发前先保存 [524 条 Git 状态](before.txt)并以旧清单重打包，与外部补强候选逐字节核对。在独立目录恢复后完成 [8 个命令](baseline.txt)，独立检查器从空库重建的 3 个产物全部逐字节一致。这里将一行外部路径替换为相对标识，其余输出原样保留并按 LF 归档。原日志 SHA-256 `1497909602f8d5559fc6548f276a6c52a02f8e64e9d336413564b7872f219d98`，原复核套件 `2e6598892749420d5843bffb99359699386d40cc4d208893c0cbeb027484d7de`。旧清单未改动。旧运行时 `364bf4c80f5c2a69c50e33144d2493f58847f247bceacbc866cc7b43874cdc7c`。

复验在[回滚说明](README.md)中的旧目录执行。`$review` 是解开的上一轮独立复核目录，需有原始复核文件和相关脚本，`$e5` 是它用的固定模型目录。旧计分器读取旧请求记录，不进行线上推理。

```powershell
$p = '.\.venv\Scripts\python.exe'
$d = 'experiments/northstar-repair'
& $p -B -I -X utf8 "$d/freeze.py"
& $p -B -I -X utf8 "$d/score.py"
& $p -B -I -X utf8 "$d/evaluate.py"
& $p -B -I -X utf8 "$d/boundaries.py"
& $p -B -I -X utf8 "$d/progress-replay.py" --check "$d/progress-final.json"
& $p -B -I -X utf8 "$d/progress-replay.py" --practice --check "$d/practice-final.json"
& $p -B -I -X utf8 "$d/trial.py" --check
& $p -B -I -X utf8 "$review/repair-check.py" --rerun --e5 $e5
```

## 首测与修复

- [暂停前的部分输出](interrupted.txt)在 34% 停止，已有失败标记，没有结尾堆栈，不能归因为单一原因。[第一次跑完的日志](mixed-tests.txt)有 1 项失败，3502 通过，31 跳过。运行时已经禁止截出“试过”的正向自述，早先收集的测试仍要求该条有卡片。同句完整否认与后句推翻分开测试。后句推翻时要求没有当前片段，也不得比较，原反例继续保留在[测试](../../tests/product/test_s22_knowledge.py)中。
- [第二次暂停](paused.txt)在 14%，[后一次暂停](paused-again.txt)在 4%。源码仍调整时中止的运行不作为结论。恢复后发现临时目录被宿主重定向，出现 `EncryptionRequired`，Windows 无法核实 BitLocker。单设 TEMP 仍不能覆盖 pytest 指定的目录。改为只在测试进程使用用户的 Windows 标准临时目录，完整重跑。没有关闭加密、改变卷、注册个人库或改全局环境变量。
- 进一步审查发现不含第一人称的被引断言可能被记作本人计划。对照[修改前](knowledge/inline-assertions-before.json)和[修改后](knowledge/inline-assertions-final.json)，并在真实维护测试里排除误归属。另有同条消息先立目标后取消、解除与暂停并存、单引号里的目标、延后计划误记，详见[各次控制结果](dialogue/README.md)。旧中间结果中存在开始与结束源码不一致的情况，终验固定使用本页列出的文件。
- [早期版本界面](versions.json)的测试在刷新请求完成前重载，服务器有连接中断日志。脚本改为等地图按钮加载再重开和关闭，重跑成功。[独立入口](journey/README.md)另保留第一次 CSP 等待失败、否定控制失误、普通回调未采集以及本地模型虚构成效的记录。没有通过放宽页面安全策略或修改用户信任解决测试问题。

## 复算当前候选

当前目录为新候选。使用正常 Windows 账户、本地缓存及 [README](README.md) 的临时目录约定。测试按项目原约定使用临时路径，触及加密功能的试用和浏览器实测使用一次性加密库。Edge 及 Playwright 只用于浏览器验证。所有产物写到新目录。模型权重、在线服务、个人账户和消息推送均不是下列命令的前置条件。

```powershell
$py = '.\.venv\Scripts\python.exe'
$s = 'experiments/northstar-22'
$d = 'experiments/northstar-repair'
$n = Join-Path '.local' ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $n
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
& $py -B -I -X utf8 -m pytest -q --disable-warnings --tb=short -rs
& $py -B -I -X utf8 "$d/boundaries.py" --out "$n/boundaries.json"
uv run --offline --locked --no-sync --with playwright python -B -I -X utf8 "$d/compatibility.py" --edge --out "$n/compatibility.json"
uv run --offline --locked --no-sync --with playwright python -B -I -X utf8 "$s/versions.py" --screens "$n/versions" --out "$n/versions.json"
& $py -B -I -X utf8 "$s/trial.py" --check
```

[连续演示说明](journey/README.md)提供真实 CLI 和脚本化传输对照的重跑命令。旧版与新版分别在各自检出中验证，不能仅凭版本号判断。
