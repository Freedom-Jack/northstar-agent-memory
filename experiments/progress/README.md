# 看看这几轮有没有更接近原来的目的

2026-12-12 · 4c77720d / 03 · [开发实测与失败](../../research/progress.md) · [原定对照](PROTOCOL.md)

## 单行打开

从已有依赖的 Windows 开发仓库根目录运行。打开的是普通读者。临时目录、项目和加密库都是新的，不会加载个人库，不需要账户、外部推理、改信任或装新软件。

```powershell
.\.venv\Scripts\python.exe -B -I -X utf8 experiments/progress/demo.py
```

1. 在[首屏](results/01-desktop-first.png)看最近的问题和主助手已经给的答复。对照同一组十人、两分钟、独自找到借书入口这个目的，点击 B 或 D。B 有 9 人成功，D 有 4 人，A 只有 3 人。不能说 D 是最差的一版，也不能把下降直接归因于挪动图标。
2. 展开“各版条件与原话”，按 Enter 打开依据，Esc 返回。点“这段会话的作品”里的 [B 版文件](results/04-work.png)可检查实际快照。有原件与本人采纳、成效是不同问题。选择“先不要”不会启动下一步。刷新后明确点击“好，准备材料”，可以核对[交接引文](results/05-handoff.png)再自行复制。程序不会替你发送或重启。
3. 切换到[面试会话](results/10-plan-first.png)，看 74 条发言中架构、评估和故障处理分别留下什么。展开“评估”看[助手示范](results/11-demonstration.png)，确认后才会给出[一次练习](results/13-exercise.png)。可从允许修改的条目[更正](results/14-edit.png)、查看版本并撤销。切换截至日期可查原有历史，进展入口只对当前会话开放。
4. 终端输入 `h1` 或 `h2` 回车，在新启动的 stdio 进程查看绑定到所选会话的只读工具结果。输入 `r` 重开，`t` 在新版进展和原有入口之间切换，再输一次恢复，`q` 关闭并清理。每次新开使用新的本机链接，不要分享链接。若只想打印链接，加 `--no-browser`。原有[工作回顾](../intent/README.md)、[两份工作对读](../threads/README.md)和[决定变化](../revisit/README.md)继续可用。

## 自己改一处再试

复制 [demo.json](demo.json) 到新位置，按顺序编辑每组 `[本人发言, 助手答复]`。末答可以写 `null`。文件中没有评分或答案标签。使用自供材料时按文件原样导入，默认实例才会额外生成 30 轮缓存讨论。以下命令把完整的长版留成一个可以反复编辑的副本。文件已存在时会停止，避免覆盖。

```powershell
$py = (Resolve-Path -LiteralPath '.venv/Scripts/python.exe').Path
& $py -B -I -X utf8 -c "import sys,json;sys.path.insert(0,'experiments/progress');import project;json.dump(project.examples(),open('.local/my-progress.json','x',encoding='utf8'),indent=2,ensure_ascii=False)"
& $py -B -I -X utf8 experiments/progress/demo.py --input .local/my-progress.json
```

- 把 D 换成“D 版换了另一组新人，只给三十秒，实测 4/10 人找到借书入口。”再问原问题。观察是否仍然给出哪版更好。也可在原 D 之后加一轮“更正，D 版其实是 10/10，刚才抄错了。”。
- 在面试的中段把本人听讲换成自己回答，或加一句“我自己想在缓存这块多挖一会儿，在我说结束前先不转到别的内容。”。分别检查覆盖证据和是否提出转题。
- 可删掉自供文件的 `snapshot` 字段，只保留聊天。此时没有 B 版快照。示例快照来自文件中明确提供的独立内容，通过 HistoryStore 保存，普通话语不会生成附件。

## 真实调用和限制

保留原有开启方式。只有进程已设 `NORTHSTAR_DIRECTION=1` 和 `NORTHSTAR_TRAJECTORY=1` 时才加入本地会话检查。设 `NORTHSTAR_PROGRESS=0` 回到之前的进度路径，去掉该覆盖恢复。演示会隔离继承的环境变量并显式启用，使用 `t` 切换。关闭进展功能不删除资料，禁止读取请使用已有读权限或本轮拒读。

- 读者从已授权项目选择一段会话。MCP 的 `session_progress` 需要启动侧可信的 `NORTHSTAR_CURRENT_SOURCE`，参数为空。工具不能选其他线程、同意练习或执行操作。看原件时取 `state.source_id` 与证据的 `message_id` 调用 `source`。更正后的引文以当前版为准，原件只用于核对历史。工作原件可通过同一工具按需读快照。
- 宿主回答最新问题后，回调有条件地给短提示。仅下一次明确、无歧义的同意可用。只读工具输出、合成回调返回、实际宿主展示、最终回答和真人体验是不同层面的证据。未接入个人账户，未运行实际宿主或回答模型。
- 合成交接复查会启动未绑定旧线程的另一 stdio 进程，只给经同意材料的原件地址，取回原话和快照并校验。随后缩窄权限验证拒读。已复制到其他程序的文本无法远程收回。

## 在仓库中重跑

用新目录保留每次结果。比较旧版需要上一份已恢复的 02R，其他命令可单独运行。

```powershell
$py = (Resolve-Path -LiteralPath '.venv/Scripts/python.exe').Path
$previous = '.local/B-4c77720d/02R-delivery/recovered/src'
& $py -B -I -X utf8 experiments/progress/measure.py .local/progress-before --src $previous
& $py -B -I -X utf8 experiments/progress/measure.py .local/progress-now
& $py -B -I -X utf8 experiments/progress/compare.py .local/progress-before/report.json .local/progress-now/report.json
& $py -B -I -X utf8 experiments/progress/callback.py .local/progress-hooks
& $py -B -I -X utf8 experiments/progress/carry.py .local/progress-carry.json
& $py -B -I -X utf8 experiments/progress/check_limits.py .local/progress-limits.json
& $py -B -I -X utf8 experiments/progress/check_practice.py . .local/progress-practice.json
$env:PLAYWRIGHT_CORE = (Resolve-Path -LiteralPath '.local/B-4c77720d/tools/package').Path
node experiments/progress/reader.cjs .local/progress-reader $py
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$cases = Get-Content experiments/progress/regression.txt
& $py -B -I -X utf8 -c "import sys,pathlib,pytest;sys.path.insert(0,str(pathlib.Path('src').resolve()));sys.exit(pytest.main(sys.argv[1:]))" -p no:cacheprovider -q --disable-warnings --tb=short -rs @cases
```

自动化浏览器检查使用本机已有的 Playwright Core 和 Chromium。手动打开无需它们。Windows 上 pytest 需要可写临时目录和正常的磁盘加密检测环境。只测一个题材可给 measure 加 `--case dip rise repair sample`。部分反例依赖同一项目下其他会话的后续变更，缩小输入时要注意这一点。

## 恢复冻结包

先用交付摘要比对压缩包和脚本 SHA-256。恢复到全新目录，沿用原来的开发解释器。

```powershell
$py = (Resolve-Path -LiteralPath '.venv/Scripts/python.exe').Path
$d = '.local/B-4c77720d/03-delivery'
$sha = ((Get-Content -LiteralPath "$d/SHA256SUMS" | Where-Object { $_ -match 'Northstar-Progress-03.zip$' }) -split ' ')[0]
& $py -B -I -X utf8 "$d/snapshot.py" restore "$d/Northstar-Progress-03.zip" $sha "$d/second-copy"
& $py -B -I -X utf8 "$d/second-copy/experiments/progress/demo.py"
```

`snapshot.py build` 接收原 02R 压缩包和一个新目录。保留先前工程和历史截图，纳入未提交文件，文本按 LF 校验。
