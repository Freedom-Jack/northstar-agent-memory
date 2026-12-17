# 从今天的问题回到两份工作

2026-12-12 · 4c77720d / 02 · [开发结果及未解决的问题](../../research/threads.md) · [目标对照协议](PROTOCOL.md) · [两份工作对照协议](PAIRS.md)

## 直接试用

在有本项目依赖的 Windows 开发目录运行。没有读取个人库、修改安装或注册宿主的步骤。

```powershell
.\.venv\Scripts\python.exe -B -I -X utf8 experiments/threads/demo.py
```

首次会在临时目录通过两种选定导出导入器写入 24 段虚构经历，建立 22 份工作的索引，并存放 9 份独立的文本快照。整理完会打开本机读者。可加 `--no-browser` 自行打开本轮终端打印的回环链接，请勿分享该链接。加 `--empty` 可从空项目开始，只在临时库里尝试新的合成内容。启动程序只用 [demo.json](demo.json)、[dense.json](dense.json) 和录入工具，不载入题目、答案和评分程序。

1. 打开[工作全貌](results/01-home.png)，试问“现在做出来的东西，是否符合我最初的构想？” 如有多份候选，按目标选择。“潮位尺”里早先想让初访者断网也能自己校准。海风让语音听不清，于是改用照片。照片能打开，只能证明部件可用。[目前还缺现场结果](results/03-no-trial.png)。点“另看他人与 AI 的说法”核对站长的转述。
2. 用“添加发言”，工作名称填“潮位尺”。可填“我在码头旁观了五名新手尝试校准潮位尺，断网且没人提示，五人都独自完成了校准。” 点“保存并重查”，再问同一问题。[现场记录](results/08-recheck.png)应能指回发言。再加“断网后我看五名新手校准潮位尺，四人中途放弃，剩下一人需要指导员帮忙。” 对照两次尝试，核对条件和时间。点“仅查原话”可对照普通检索，再回到刚才的工作。
3. 写下“今天带新人校对，是要帮他成功，还是要独立考核？” 点“对读工作”，按当时的问题、日期、来源和阶段找线索。可以先自己挑。示范用“小木作周六班”和“黎明乐团复选”。[并排看](results/12-pair.png)为什么一处全程提示，一处不打拍子。用“查看原话”或“查看产物”看[快照](results/16-preview.png)，按 Esc 返回。把查找框改成“当时各自的实测结果是什么？”，点“用上面的问题追问这两项”。回车直接查找会开始新问题。
4. 可换一端，或点“确认联系”。在终端按 `r` 回车重开，从“已确认联系”回到这两项。可以撤销确认，在原话中更正、核对历史版本并撤销上次变更。确认只表示本人愿意把两处原话放在一起看。更改原话后请重新核对联系。历史日期只读。

终端命令均需回车。`h` 接受一个问题，启动新的项目绑定 stdio MCP 客户端请求材料，没有回答模型。`t` 在旧视图和工作视图间切换并重新打开，`r` 保留本次临时库重新打开。每次用新链接。`q` 关闭服务并清理本次临时目录，再次运行会建立独立新库。浏览器另存的文件由使用者保留。

## 接入边界

普通读者遇到目标、工作产物或适合按工作浏览的多主题库会优先展示工作全貌。单个决定或存在变动的主题仍有原入口。环境变量 `NORTHSTAR_WORKSPACE=1` 可在当前进程优先打开工作视图，`0` 关闭该视图和工具扩展，去掉变量后恢复默认。演示启动时在自己的进程选择 1。开关不删除数据。关闭视图后，改变决定的维护和本轮拒读仍生效。要阻止读取需使用原有读权限或明确要求本轮不读。

- 当前项目的 `recall` 使用 `mode=pull` 和自然问题。核对目标时返回原话及 `workspace`，加 `plain=true` 可与此前的普通检索路径比较。实验另有纯词项和原话时间排序。
- 只读工具 `workspace` 不选工作时可浏览。查询可传 `query`。从可见的 `works[].id` 选取 `work_id` 或分别传 `left` 和 `right`，可保留问题继续核对。查看他人与助手原文需在选定后显式加 `include_others=true`。按日期用 `as_of`。新会话 `handoff` 可显式带上目标问题或工作编号。没有跨项目的自动扩展。
- 新增发言和确认联系只在普通读者中进行。添加要求允许记录和维护、当前项目下完整的来源授权及本地模式。选定导出按既有采集维护，发言走本地记忆写入和维护。重查会重新检查来源、角色、事件时间、版本和权限。合成文件快照由独立工作事件写入，未把发言本身当作文件。

## 重跑开发检查

从项目根目录运行。每条命令都选一个尚不存在的输出目录。下例中 `$old` 指独立还原的 01 源码。跑当前版无需 01。网页检查另需本机已有的 Playwright Core 和匹配的 Chromium。

```powershell
$py = (Resolve-Path -LiteralPath '.venv/Scripts/python.exe').Path
& $py -B -I -X utf8 experiments/threads/measure.py .local/threads-now
& $py -B -I -X utf8 experiments/threads/pairs.py .local/pairs-now
$old = (Resolve-Path -LiteralPath '.local/B-4c77720d/01-delivery/recovered/src').Path
& $py -B -I -X utf8 experiments/threads/measure.py .local/threads-prev --src $old --old
& $py -B -I -X utf8 experiments/threads/pairs.py .local/pairs-prev --src $old --old
& $py -B -I -X utf8 experiments/threads/boundaries.py $old .local/threads-boundaries
$env:PLAYWRIGHT_CORE = (Resolve-Path -LiteralPath '.local/B-4c77720d/tools/package').Path
node experiments/threads/reader.cjs .local/threads-browser $py
node experiments/threads/git-browser.cjs .local/threads-git-browser
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$cases = Get-Content experiments/threads/regression.txt
& $py -B -I -X utf8 -c "import sys,pathlib,pytest;sys.path.insert(0,str(pathlib.Path('src').resolve()));sys.exit(pytest.main(sys.argv[1:]))" -p no:cacheprovider -q --disable-warnings --tb=short -rs @cases
```

## 冻结与恢复

交付目录附带 `snapshot.py`、`SHA256SUMS` 和 `THREADS-MANIFEST.json`。先把归档和恢复程序的 SHA-256 与独立交付摘要核对。使用现有解释器还原到一个全新目录，包内含源码、读者资源、实验、文档、测试和前版原有材料，不包含用户库、虚拟环境或浏览器。

```powershell
$dir = '.local/B-4c77720d/02b-delivery'
$sha = ((Get-Content -LiteralPath "$dir/SHA256SUMS" | Where-Object { $_ -match 'Northstar-Threads-02.zip$' }) -split ' ')[0]
& $py -B -I -X utf8 "$dir/snapshot.py" restore "$dir/Northstar-Threads-02.zip" $sha "$dir/second-copy"
& $py -B -I -X utf8 "$dir/second-copy/experiments/threads/demo.py"
```

恢复按路径及逐文件内容校验，拒绝覆盖。需要重新封包时用 `snapshot.py build`，参数为已核对的 01 原包和新目录。构建从 Git 列出的跟踪和未忽略的未跟踪文件取材，文本规范为 LF，保留 01 中已归档的历史截图。
