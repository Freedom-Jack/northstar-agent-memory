# 第二阶段复验与回滚

[试用与结论](../../research/northstar-stage2.md) · [冻结判据](protocol.md) · [知识](knowledge.md) · [方向](direction-results.md) · [控制](controls.md) · [回归](regression.md) · [文件清单](manifest.json)

## 恢复同一份候选

基线为 master 的 `6c4d78d3e32c20a1cd01a976b506e33798727a83` 加[开工前清单](before.json)记录的本地交接。保留了 53 个第一阶段独有文件及 README、ROADMAP 里全部原有文字。新增进度用成对注释隔开。未提交，不能只检出 HEAD。`manifest.json` 记录每个修改或新增文件的 Git 状态、来源与 LF 规范化 SHA-256，另记运行代码、依赖锁、环境和模型参数。清单本身靠外层 ZIP 散列校验。它能发现意外改动，不能证明独立时间戳或签名。

已在本地候选目录时，直接读下一节。在另一位置独立复验，先用本地已有 Git 对象克隆至全新目录，仅在这份空白副本覆盖解压随附的 `Northstar-stage2-overlay.zip`。整个过程不触碰原工作区。如果从项目打包，先在当前候选执行 `.\.venv\Scripts\python.exe -B -I experiments/northstar-stage2/freeze.py --pack <新的本地文件.zip>`。输出文件必须位于仓库外或被忽略的目录。打包仅取清单内文件，包括未提交的上一阶段合成资料，无本地配置、缓存和个人库。

```powershell
$repo = (Get-Location).Path
$archive = (Resolve-Path '<archive-dir>/Northstar-stage2-overlay.zip').Path
Get-FileHash -Algorithm SHA256 -LiteralPath $archive
$copy = Join-Path $env:TEMP ('northstar-replay-' + [guid]::NewGuid().ToString('N'))
git clone --local --no-hardlinks --no-checkout -- $repo $copy
if ($LASTEXITCODE -ne 0) { throw 'clone failed' }
git -C $copy checkout --detach 6c4d78d3e32c20a1cd01a976b506e33798727a83
if ($LASTEXITCODE -ne 0) { throw 'base mismatch' }
Expand-Archive -LiteralPath $archive -DestinationPath $copy -Force
Set-Location -LiteralPath $copy
uv sync --locked --offline
```

`--offline` 要求本机已有 Python 3.14 和锁定依赖缓存。没有缓存时需要另行准备。仓库的 `.venv` 应指向本检出。实机与模拟脚本都会从空工作目录检查绑定，版本号相同也拒绝误用安装版。Windows 要求普通用户可用的本机临时目录、DPAPI 和 SQLCipher。沙箱重定向目录首次没通过原存储保护检查，改在系统临时目录验证，未降低保护。Linux 和 macOS 的原有记录不能用来证明本次候选已在那些机器通过。

## 离线执行

以下命令从仓库根目录执行。第一条验证工作树、早期文件、运行时代码和宿主证据。第二条重放固定题及合成库。第三条走仓库原有回归。第四条留给实际体验。

```powershell
$py = '.\.venv\Scripts\python.exe'
$x = 'experiments/northstar-stage2'
& $py -B -I -X utf8 "$x/freeze.py"
& $py -B -I -X utf8 "$x/check.py"
uv run --offline --frozen pytest -q --disable-warnings --tb=short -rs
& $py -B -I -X utf8 "$x/trial.py"
```

如已装 Edge 且本机 uv 缓存包含 Playwright，可用下列命令复验桌面和窄屏界面、真实 MCP 子进程及模拟宿主。

```powershell
uv run --offline --locked --no-sync --with playwright python -B -X utf8 -I experiments/northstar-stage2/check.py --edge
```

`check.py` 按下列顺序执行，任何意外差异均使进程失败。结果存放在临时目录。需要逐步检查时可分别运行。

```powershell
$out = Join-Path $env:TEMP ('ns-check-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
& $py -B -I -X utf8 "$x/paired.py"
& $py -B -I -X utf8 "$x/direction_eval.py" --check "$x/direction-checked.json"
& $py -B -I -X utf8 "$x/direction_product.py" --check "$x/direction-product.json"
& $py -B -I -X utf8 "$x/knowledge.py" "$out/knowledge.json"
& $py -B -I -X utf8 "$x/replay.py"
& $py -B -I -X utf8 "$x/rollback.py" --out "$out/rollback.json"
& $py -B -I -X utf8 "$x/trial.py" --check
& $py -B -I -X utf8 "$x/host.py" --out "$out/sim.json"
```

三项附加定位可单独运行，结果不扩充主集。第一项要求仓库根目录的 Windows `.venv` 有可执行入口。第二项复核同一问题的两个问法。第三项重放旧式本地捕获进程的启动时限，不涉及原生 Codex 信任。

```powershell
& $py -B -I -X utf8 "$x/desk.py"
& $py -B -I -X utf8 "$x/short_question.py"
& $py -B -I -X utf8 "$x/startup.py" --out "$out/startup.json"
```

知识重算忽略临时项目和记录内部编号、写入时间、Python 版本与计时，保留来源、消息、角色、原始日期、版本、范围、排序和解释。每轮重新核对出处。方向重算对照原始记录，唯独忽略计时。`direction-final.json` 记录较早的一次修复。后续归属过滤改动后，[复算记录](direction-checked.json)除代码摘要及计时外逐项一致。没有按此轮表现修改评分标准。

## 保留的差异和失败

- [原协议](../northstar-next/README.md)与[四个补测附件](review/)在改动前复跑。15 组冻结模型请求通过摘要复核，离线检索、Focus、存储、补测和旧 12 题重现。复原 0.2.3 时应使用相同 HEAD 与 `before.json` 的文件集合，在另一份基线目录移除两个文档中新加的标记段。勿在候选上要求所有旧断言通过。
- [候选差异](after.json)保留原 `links`、`packets`、12 题逐行结果、单库和双库微实验、原补测与锚点的可比性。f05 的旧入口缺可信线程且有并行目标，现返回选择会话。f10 的模型输入保留原目标。两个原生事件序列各自引用本线程目标。旧存储渲染器读取被隔离的恢复库时真实抛出 `KeyError('topics')`。复验先断言每个接口实际返回 `read_off`，再仅给旧渲染器空集合。旧工作库的补测另用允许空目标的检查。
- `MAP-251 → SUN-978 → 撤回` 的旧脚本故意拼接原件和新版本，`if_recipe_copied` 仍重现风险。产品当前读面、按需对照、来源、历史和关系分别检查。[更正与对照](../../tests/product/test_comparison.py)及[跨入口控制](../../tests/product/test_stage2_controls.py)验证旧原话只在授权路径可追溯，不能以未分类副本重入当前检索。旧实验未被改写。
- [最早一次模拟](host-sim-edge.json)运行期间代码变化，身份检查失败。[冻结后模拟](host-sim-checked.json)通过。实机另见 [host-live.json](host-live.json)，普通回调另见 [native.json](native.json)。阅读器自动化初次等待表达式受内容安全策略阻止，改等实际按钮消失，验证通过，策略保持原样。

## 已消费的套餐和实机复验边界

本轮调用前重新检查了现有 Codex ChatGPT 登录，临时加密合成配置、无 API 密钥，未新增付费服务。旧阶段调用与预算分开。实测 6 次独立模型判断、3 个显式线程、1 次原生探测。故障预留 3 次未用。请求模型与推理设置能核对，服务实际底层模型未知。套餐如何扣量及未来价格未核实。

| 记录 | 输入量 | 缓存读取 | 输出 | 本机耗时 |
|---|---:|---:|---:|---:|
| 6 次判别，gpt-6-luna low | 33,579 未缓存 | 5,888 | 751 | 30.064 秒 |
| 3 次显式 Codex，默认模型 low | 94,484 含缓存 | 80,768 | 294 | 54.07 秒，含完整界面旅程 |
| 1 次原生探测，默认模型 low | 15,425 含缓存 | 11,392 | 8 | 5.4 秒 |

不含 `--live` 的复核不会启动上述真实模型。今后如另有权限和预算，先检查套餐及隔离配置，再用新目录保存。`paired.py --live --out <新目录>` 最多 6 次，`host.py --live --browser msedge --out <新文件>` 最多 3 次，`native.py --live --out <新文件>` 一次。Edge 命令要用上方带 Playwright 的解释器。不能把仅有注册或回调事件视为用户看见，也不能以模拟覆盖真实失败。

## 退出和恢复

1. 试用按 Ctrl+C，关掉浏览器页面。试用脚本只给进程设置两个开关。原安装、信任设置和个人库不动。通过 `desk` 或 `connect` 使用候选时，须先指向准备好的独立合成配置。不要让可编辑安装指向日常资料。
2. 已有测试配置仍需保留数据时，对同一个项目和读者运行 `northstar desk cancel-next --project <目录> --session <读者>`，需要暂停写入时运行 `northstar desk control --project <目录> capture off` 和 `northstar desk control --project <目录> update off`。读者、捕获和更新控制分立。将 `NORTHSTAR_COMPARE`、`NORTHSTAR_DIRECTION` 设为 `0` 并重启候选宿主与阅读器。开关只隐藏新增入口。版本、遗忘和授权保护仍然有效。
3. [实际加密回滚](rollback.json)涉及原版 v3、迁移中断重试、同水位恢复、旧快照隔离和 v4 拒绝降级。关闭候选后可继续用支持 v4 的程序。需要旧版时，保留新库，在独立的原版检出及未升级的原版合成副本操作。旧程序不能直接打开升级后的库。不得以旧快照覆盖新库或绕过隔离。
4. 恢复只写新目录。`operations.restore(..., current=可信现用目录)` 要求权限、来源、遗忘和版本一致，到发布前若有撤权或写入冲突则保持隔离。无可信 current 时保持隔离。恢复不延续待接受动作。无法访问当前状态时，保留备份用于独立核查，不可当成可用的个人库。宿主原件、已交付内容、独立备份及操作系统保存的副本不在本地遗忘保证内。

到本阶段为止。新题、真人延迟回忆与陌生情境迁移只记录为后续可能的独立检查。
