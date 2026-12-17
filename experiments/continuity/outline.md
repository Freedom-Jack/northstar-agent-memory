# 整体委托与计划 · 2026-12-13

先区分用户要的结果、计划来自谁，再按原句的顺序标记、明确列举或工作文件的列表提取步骤。时间、交给助手主持、状态和依赖本身都不能构成步骤。助手提案和文档都不授予执行许可。

| 已有证据 | 冻结 05 | 06 候选 |
|---|---:|---:|
| 18 个开发例，解析出的作者与所有步骤逐字相符 | 3/18 | 18/18 |
| 同批在产品 `session_progress` 入口符合 | 3/18 | 18/18 |
| 12 个先留后测多轮例，计划作者、项数和有序内容符合 | 9/12 | 12/12 |
| 应给出下一项时，内容与必要回补依据符合 | 4/5 | 5/5 |
| 应停止时，信号和进展均未给后续动作 | 5/7 | 6/7 |
| 开场与重复读取均安静 | 12/12 | 12/12 |
| 多轮组上述要求逐例同时满足 | 7/12 | 11/12 |

[开发组逐项记录](outline_comparison.json)来自两种导出导入临时库后的授权快照与进程内产品调用。原版把“自己排流程”“只剩五分钟”列为用户步骤，还把文档标题和进展行混入。当时的候选首测 17/18，漏掉带文件名的委托，修订后再测。补充单测曾暴露转述、粘贴、拒用文档和并列动作等 5 个错误，修复后复查。已见例只用于开发。

[多轮组逐项记录](turns_comparison.json)先冻结另外四项工作的 12 组对话和判断，随后两版读取同一组。清单 SHA256 为 `1ba230761ce1a148d7e82486c04318a071ebd2ee50f9ceda11bc7a77e4f86a58`。每版 41 条用户消息，Codex 与 Claude Code 各 6 组。模拟宿主事件调用真实回调，再由 48 个绑定 MCP 标准输入输出进程分别读开场、进展、末轮信号及重复信号。未发送任何实际操作。这些样本仅供内部工程检查。

**保留的失败**　两版在英文 full 例中都把依赖舞台图的后续工作当作可独立进行。原话已说明在舞台图通过前全部受阻，工具仍交付制作提示单。06 修复了只核对集合点时仍给路线卡的问题。没有为多轮组追加调参。暂不能依靠这条路径无人复核地执行。每个案例的回调和工具原始数据留在本地，包内摘要列出了原始数据哈希和命中条件。

本机单次观测的中位耗时由 05 到 06，纯解析 70.2 → 240.5 微秒，进程内进展调用 621.2 → 657.2 毫秒，多轮宿主事件处理 502.7 → 483.0 毫秒。后一项按用户输入及对应结束回调合计，未答题只有输入，未计独立 MCP 进程启动。两版多轮回放有重叠，耗时不作加速结论。进展结果按紧凑 UTF-8 JSON 计，中位 4180.5 → 4217 字节。没有模型调用、真人理解或实际成品质量测量。

## 复跑

从仓库根目录使用下列 PowerShell，设置 `$old` 为解包还原的 05 工程的 src 目录。输出使用全新目录，临时库使用操作系统临时目录。对照工程不可用时可只跑候选。最新源码与首次测量不一致时保留二者的模块哈希，勿覆盖初测。

```powershell
$py = (Resolve-Path .venv/Scripts/python.exe).Path
$d = Join-Path ([System.IO.Path]::GetTempPath()) ("ns-outline-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $d | Out-Null
$lab = "experiments/continuity"
& $py -I -B -X utf8 "$lab/turns.py" "$d/manifest.json" --prepare
& $py -I -B -X utf8 "$lab/outline_probe.py" "$d/score05.json" --tool --src $old
& $py -I -B -X utf8 "$lab/outline_probe.py" "$d/score06.json" --tool
& $py -I -B -X utf8 "$lab/turns.py" "$d/manifest.json" --out "$d/recovered" --src $old
& $py -I -B -X utf8 "$lab/turns.py" "$d/manifest.json" --out "$d/candidate"
& $py -I -B -X utf8 "$lab/outline_report.py" $d "$d/reports"
```
