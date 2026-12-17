# 在临时库试用阅读器

2026-12-12 · Windows，仓库根目录已同步锁定依赖。运行以下命令打开默认的项目估时示例。

```powershell
.\.venv\Scripts\python.exe -B -I -X utf8 experiments/northstar-repair/trial.py
```

页面顶部标明合成示例、模式与完整示例句。将示例句复制进检索框。每次运行只建立一个独立加密库。按 Ctrl+C 停止本机服务并清理临时库，再关闭浏览器页面。浏览器已显示的文字不会随库一起消失。

|追加参数|操作和观察|
|---|---|
|默认或 `--case knowledge`|点 **对照经历**。16 条经历里找到估价与评分的原话。点 **查看依据** 回到来源。试试 **质疑这组对照**，会去掉推断，保留两处原话。|
|`--case prefix`|点 **对照经历**。两条用户输入都没有“我决定”“我认为”前缀。卡片和来源都标明立场未确认。|
|`--case practice`|点 **查找**，打开 **查看依据**，点 **这段对话还有哪些空白？**。可以回看进度依据，选择 **先不要** 或 **好，开始吧**。接受后才会出现企业问答系统的需求与指标练习。|
|`--case requested`|同样打开会话。初次检查不发提议。主动点 **给我一项练习建议**，再选择是否开始。|
|`--local`|可与任一场景组合。只显示原文匹配或会话澄清与原话，不提供模型判断或练习。|

默认等同 `--replay`，使用 [measure.py](measure.py) 和本轮已有的模型回执。按模型、推理强度、任务、指令、结构与实际材料的摘要匹配。未匹配时明确拒绝，不联网补答。比如只改一个字、更正后再比较、打开没有回执的其他会话，都可能无法回放。此时仍可用 **查找**。试用脚本不含在线模式。试用说明仅插入临时服务的 HTML，读者脚本和真实 HTTP 接口与产品共用。

## 实测

在本机用 Edge 159.0.4402.55、SQLCipher 4.20.0 和独立 Windows 临时目录跑过下面两条命令。两种模式各覆盖四个场景、1280 和 360 像素宽度。已核对原件、立场、应用与限制、质疑、进度依据、提议与接受、拒绝、重复使用同一提议的拦截及临时库清理。未在浏览器中等待自然超时。窄屏是桌面浏览器视口。复跑旧的 [第二阶段旅程](../northstar-stage2/trial.py) 也通过，包括外部更正和过期确认拦截。

```powershell
$script = 'experiments/northstar-repair/trial.py'
uv --offline run --locked --no-sync --with playwright python -B -I -X utf8 $script --replay --check --browser msedge
uv --offline run --locked --no-sync --with playwright python -B -I -X utf8 $script --local --check --browser msedge
```

要求本机已有 Edge 和 Playwright 缓存。加 `--screens .local/trial-images` 可取合成截图，每次选择新的目录。无需浏览器时直接加 `--check` 运行 HTTP 检查。

[严格回放记录](ui-replay.json) 合计命中 17 次、刻意构造的 6 次不匹配均拒绝。[无模型记录](ui-local.json) 没有进入回放。两者新增在线推理均为零。这些是固定输入重复交互，不能累加成独立任务。无大纲面试中，“检索候选数”有本人练习，“检索与召回”列为建议范围，两者可能重叠。页面提示了范围和证据的局限，不能据此判断能力。
