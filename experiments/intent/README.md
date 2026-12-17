# 不记得标题时，从目标找回一件工作

2026-12-12 · 4c77720d / 02R · [实验与失败](../../research/intent.md) · [同问异果](PROTOCOL.md) · [较长记录](DISTANCE.md)

## 直接试一遍

在已有项目依赖的 Windows 开发目录执行。启动器新建临时项目，将 [7 段虚构对话](demo.json)编码成两种选定导出，经正常导入和本地维护打开普通读者。启动器没有导入评分脚本。没有账号、在线模型或配置更改步骤。

```powershell
.\.venv\Scripts\python.exe -B -I -X utf8 experiments/intent/demo.py
```

1. 在[全貌](results/01-home.png)里找一件早先想做的事，或直接问“现在做出来的东西，是否符合我最初的构想？” 对照[宽屏](results/02-review-first.png)和[手机宽度](results/04-narrow-first.png)。当前材料里只有一个明确目标。若有多个目标，先选择想核对的那个。
2. 看当时希望谁在什么条件下完成哪件事。实测的八位邻居自己选对了品种，目标还有一条是不用留下手机号。实际做法里说不用留，现场记录没有逐人核对，不能据此断言始终达标。沿“做法与经过”看试用小灯的设想、雨天的困难、后来盖章的决定和完成记录。点“查看原话”核对来源。AI 建议与本人回应分开展示。
3. 打开“为何归入这件工作”，把一次结果“移出这件工作”。重新查询，检查结果是否消失。终端输入 `r` 回车重开，回到“已移出或忽略”撤销调整。若发现文字本身有错，可在允许更正的原文里更正、核对版本、撤销。暂未归类的发言可以调整归属，原件仍只读。
4. 点“核对线索”。[晚上的消息](results/10-clue.png)只说“那次”，无法自动确定是哪次试用。核对后可以忽略，也可以选“算入这件工作”，观察[正反两侧并存](results/12-added.png)，再撤销。还有“从其他记录补入”。调整仅表示这条发言该放在此处核对，不能赋予一条建议事实地位。
5. 自行添加一次相反的现场观察，例如“周四管理员不在。头一次来换种子的八人里有七人把收获月份当成播种月份，选错了。” 名字可另起，也可不填。再问同一问题。要把工作拿去比较，可切到“对读工作”，选择两处原话并保留或撤销确认。

终端指令需回车。`h` 输入一个问题，在新 stdio MCP 进程请求材料，无回答模型。`t` 切换工作视图，`r` 重开当前临时库，每次使用新链接。`q` 关闭服务并清理临时库。可加 `--empty` 从空项目试用，或 `--no-browser` 仅打印本机链接。不要分享带票据的链接。原有 [02 试用](../threads/README.md)与[决定变更试用](../revisit/README.md)可继续运行。

## 入口与权限

默认在当前获准项目中按目标读。普通 `recall` 以 `mode=pull` 配合核对目标的提问，`plain=true` 回原检索。显式 `workspace` 可不选先浏览，带 `query` 定向，歧义时从可见工作选择 `work_id`，或用 `left`、`right` 对读。带 `query` 或所选工作编号的 `handoff` 会给出同一主线。默认不把待核池传给助手。停用工作入口可在启动服务的进程设 `NORTHSTAR_WORKSPACE=0`，去掉该变量恢复默认。演示在自己的进程打开工作入口，支持临时切换。停用入口保留数据，拒读使用原有权限或本轮明确要求。

归属纠正只开放给本地读者，使用前重查当前可见原件和两端版本。维护暂停时不接受变更，历史只读。确认后若文本被修改，需要按新版本重新核对。只允许已经完成维护且确有本人原文或获准工作记录的端点。临时库里不会自动执行或替使用者批准任何提议。

## 复跑

从仓库根目录运行，各命令使用新的输出目录。01 和 02 的原始归档不参与当前版本的导入。仅对照时需要还原出的 02b。

```powershell
$py = (Resolve-Path -LiteralPath '.venv/Scripts/python.exe').Path
$prev = '.local/B-4c77720d/02b-delivery/recovered'
& $py -B -I -X utf8 experiments/intent/measure.py .local/intent-now
& $py -B -I -X utf8 experiments/intent/measure.py .local/intent-prev --src "$prev/src"
& $py -B -I -X utf8 experiments/intent/fresh.py . .local/intent-fresh
& $py -B -I -X utf8 experiments/intent/fresh.py $prev .local/intent-fresh-prev
& $py -B -I -X utf8 experiments/intent/distance.py . .local/intent-long
& $py -B -I -X utf8 experiments/intent/distance.py $prev .local/intent-long-prev
$env:PLAYWRIGHT_CORE = (Resolve-Path -LiteralPath '.local/B-4c77720d/tools/package').Path
node experiments/intent/reader.cjs .local/intent-reader $py
node experiments/threads/reader.cjs .local/intent-previous-reader $py
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$cases = Get-Content experiments/intent/regression.txt
& $py -B -I -X utf8 -c "import sys,pathlib,pytest;sys.path.insert(0,str(pathlib.Path('src').resolve()));sys.exit(pytest.main(sys.argv[1:]))" -p no:cacheprovider -q --disable-warnings --tb=short -rs @cases
```

浏览器脚本使用已备好的 Playwright Core 与 Chromium。只有自动化测试依赖它们。可用 `--condition natural --case done failed` 缩小 measure 的复跑范围。原始收包会写进指定目录。包内保留评分、失败和关键画面。

## 还原包

先用独立交付摘要核对压缩包和恢复脚本 SHA-256。恢复不覆盖已有目录，不装依赖。解释器继续使用已有开发环境的版本。

```powershell
$py = (Resolve-Path -LiteralPath '.venv/Scripts/python.exe').Path
$d = '.local/B-4c77720d/02R-delivery'
$sha = ((Get-Content -LiteralPath "$d/SHA256SUMS" | Where-Object { $_ -match 'Northstar-Intent-02R.zip$' }) -split ' ')[0]
& $py -B -I -X utf8 "$d/snapshot.py" restore "$d/Northstar-Intent-02R.zip" $sha "$d/second-copy"
& $py -B -I -X utf8 "$d/second-copy/experiments/intent/demo.py"
```

`snapshot.py build` 的参数是完整 02b 原包和一个新目录。封包含已有未提交工作，文本规范成 LF，保留原有截图和历史材料。校验按清单逐项进行。
