# 入口复验与资源边界

只用 Windows 临时合成库。工作目录是要测的检出，解释器必须与它匹配。对照输入、失效条件和分母见 [四题协议](protocol.md)、[会话诊断协议](progress-protocol.md)、[采纳相邻控制](attribution.md)。旧版原料和工具来自 [2.2 journey](../../northstar-22/journey/README.md)，沿用 [本地已固定权重及构建摘要](../../northstar-22/models.md)。没有联网或付费分支。

## 直接检查已存回执

在 3B 根目录运行。可选的 $screens 指交付包下同时含 old-ui-screens、first-ui-screens 和 ui-screens 的 screens 目录。仅核对现有文本与来源、读者与哈希，不做模型生成。若无图可省略整组 --screens 参数。

~~~powershell
$e = (Resolve-Path 'experiments/northstar-3b/transport').Path
$py = '.venv/Scripts/python.exe'
& $py -B -I -X utf8 "$e/verify.py" --screens $screens
~~~

验证器按每次实际输入重建模型请求，核对 CLI 收到的提问、MCP 执行状态与原话、角色、日期、有效片段、模型输出与 CLI 回传、授权控制和浏览器操作。只能验证记录内部的一致性。它没有能力自动证明一段回答理解了事实，尤其不能把包含题目关键词当作正确。

## 重新运行真实传输和读者

依赖 Python 3.14、项目锁定的包、Codex CLI 可执行文件、离线已缓存的 Playwright 和 Edge。运行使用独立 HOME、CODEX_HOME、临时本地项目、SQLCipher、DPAPI、四个仅本进程开启的比较和会话开关。显式路径只在实验进程把订阅校验替换为固定回环地址，不读取登录信息、安装产品、写入信任或挂载回调。CLI 使用 --ephemeral 和 --ignore-user-config，禁用 shell、图像、插件、子代理和网络搜索。临时目录下的 Codex 提示无法创建辅助命令别名，实际 CLI 路径仍可用。本次旧版和候选只用现有离线资源。

~~~powershell
$t = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Temp'
$env:TEMP = $t
$env:TMP = $t
$env:TMPDIR = $t
$env:PYTEST_DEBUG_TEMPROOT = $t
$env:UV_OFFLINE = '1'
$e = (Resolve-Path 'experiments/northstar-3b/transport').Path
$py = '.venv/Scripts/python.exe'
$n = Join-Path '.local' ('transport-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $n
& $py -B -I -X utf8 "$e/pipeline.py" --out "$n/incoming.json"
& $py -B -I -X utf8 "$e/progress.py" --out "$n/progress.json"
& $py -B -I -X utf8 "$e/verify.py" --replay "$n/incoming.json" --replay-progress "$n/progress.json"
uv run --offline --locked --no-sync --with playwright python -B -I -X utf8 "$e/view.py" --out "$n/ui.json" --screens "$n/ui-screens"
uv run --offline --locked --no-sync --with playwright python -B -I -X utf8 "$e/attribution.py" --out "$n/adoption.json"
~~~

不传 --models 时，CLI 走同样的取证路径，最后一个答复是明确的空模型提示。此时只核对送进模型前的真实数据。若本机进程安全策略把 TEMP 指向链接，金库会拒绝注册，需标准临时目录，无需削弱加密。时间、随机采集 ID、浏览器像素随环境变化。若要检验新运行的浏览器路径，可在根目录运行下列调用。

~~~powershell
& $py -B -I -X utf8 -c "import sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); import verify; n=Path(sys.argv[2]); verify.browser(n/'ui.json',False,n); verify.attribution(n/'adoption.json',False)" "$e" "$n"
~~~

## 复算本地模型

重新推理另计成本。使用原始工作区 .local/s22 下既有 Qwen3-4B-Q4_K_M.gguf 与 vulkan.zip，模型及执行文件不在候选内。$models 指它们已核实的目录。生成使用本机受限 llama.cpp 进程与固定摘要，单次最多 512 输出 token、路由最多 64，温度 0、种子 22。不同驱动和消耗会影响复现，不要求新一轮的回答逐字一致。

~~~powershell
& $py -B -I -X utf8 "$e/pipeline.py" --models $models --out "$n/full.json"
& $py -B -I -X utf8 "$e/progress.py" --models $models --out "$n/answers.json"
~~~

四题脚本分别产生 12 条实际 CLI 问答、4 条直接给齐资料的本地推断和 4 次路由选择。会话脚本产生 3 条 CLI 问答和 1 条给齐推断。[结构字段附加诊断](structure-protocol.md)用同一份已核对候选材料另做 4 次推断，用 $e/structure.py --models $models --out "$n/structure.json" 重跑。无参数只核对原回执，已包含在 verify.py 中。复验 2.2 时应先把 $e 和输出路径换成绝对路径，进入独立还原的 2.2 根目录，用它的解释器执行相同的 pipeline.py 并加 --baseline，用同一 view.py、attribution.py 而不运行新工具专用的 progress.py。脚本不涉及默认产品模型设置或个人账户。

## 实验设计的限制

- 真实的 Codex CLI 接受问题、广告中的工具名和结果来自真实 MCP，生成和最终回答来自同一个本机模型。测试适配器决定调用顺序，关闭时直接运行临时 CLI，原文与增强走项目显式入口。真实的个人桌面开启效果、原生回调、主动建议、模型自发决定调工具、人与真实应用的持续交互均未实测。
- 增强依据经过检索和权限控制，再打开来源核对。原文对照无目标编号提示，排序在实验进程对完全相同的已许可合成发言做 BM25，按排序实际开来源。为隔离证据选择，四题下游都只收到日期、作者或归属、立场和摘录，工具内部的推断、种类或状态没有作为标准答案加入。这样可以测选材和模型理解，无法测会不会自行读懂全部工具字段。
- 进度诊断另走带只读来源绑定的 CLI。根据工具返回给模型一份紧凑视图，只取有限字段，无建议授权。原文取首轮及收尾一问一答。完整线程在读者中已有 310 条发言，最后一个局部答复为合成脚本原文。诊断另问一次新的复查问题。这里没有把 310 条都说成模型真实生成。
- 人工判读由本次开发对话执行。两种屏宽来自同一台电脑的无头 Edge。开关与线程绑定在临时配置内生效。没有真人延迟学习、真实手机或个人宿主结论。
