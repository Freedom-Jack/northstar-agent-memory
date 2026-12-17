# 从一次局部追问回到整件事

这里是 2026 年 12 月 13 日的 05 合成试用。试用程序启用本地整理和会话检查，建立新临时库。没有真实账号、网络推理、宿主安装或信任修改。请只输入合成资料。用本项目已有 Python 环境，从工程或还原目录运行。若当前目录没有虚拟环境，请将第一行改为已获准的 Python 可执行文件绝对路径。

## 打开普通读者

~~~powershell
$py = (Resolve-Path .venv/Scripts/python.exe).Path
& $py -I -B -X utf8 experiments/trace/try.py --all
~~~

打开程序打印的本机地址。选「会话进展」，从「等待独立项」看还有什么没做完。打开「技术面试」看剩余时间、本人回答和回补的依据。切换到「说明卡」，计划来自本次明确指定的文件快照，可以点回原件。另有「口述录音」可查看助手的原计划和复核结果。

在「工作全貌」提问“我现在做的，符合一开始的构想吗？” 有多件事时，选想让新手自己排好传单的那一项。也可问“拼版桌现在做出来的东西，符合最初的构想吗？请分开看两个要求。” 核对排版和拆版，查看为什么六人更正成两人。用「改选或缩小范围」检查命中以外的记录。「本次移出」「本次纳入」「撤销本次调整」仅影响这次对照。点「查看原话」或「查看产物」，Esc 返回。更正已维护条目会产生版本，按页面操作撤销。只允许查看的内容不显示编辑。试「仅查原话」回到普通搜索。

- 去掉 --all 就只装入拼版桌及干扰项。--off 关闭新对照。--empty 打开空项目，可直接加无标题合成便笺。--file 接受仿照 [demo.json](demo.json) 新写的合成记录。
- 在原终端输入 restrict 可收窄到无来源，all 恢复本次绑定的来源。quit 或 Ctrl+C 停止服务。手动关闭浏览器标签。临时库随进程正常结束而移除。重新运行会得到另一个新库。
- [首屏](results/03-named.png) · [手机宽度](results/04-phone.png) · [回补与依据](results/04b-return.png) · [计划原件](results/04c-doc.png)

## 让执行端实际走下一步

~~~powershell
& $py -I -B -X utf8 experiments/trace/advance.py --wire --keep .\trial-output
~~~

输出目录必须尚不存在。用 --host claude-code 可改用另一种合成事件，另换输出目录。去掉 --keep 及目录名只看终端，去掉 --wire 则在进程内直接走 MCP 请求。打开 work/log.json 看原问题、回调时机、领取、重复领取、每个动作及文件哈希。观察场地索引和素材清单是否在人物卡还没修好时就生成。打开 show.zip 核对人物卡的复姓。practice 目录有三道题和求解结果，最后回到编程题检查尾元素和空输入。

用 --deny 演示即便收到材料也无权执行。--off 关闭整体进度新通道。--mode work 或 --mode practice 只试一个领域。--file 接受本机虚构的问答数组，每行一对用户和助手话语，例如按下列内容新建 UTF-8 JSON 文件。

~~~json
[
  ["请在本地做出整套采风展览，只有三分钟。场地索引依赖人物卡。","我打算先制作人物卡，再生成场地索引，然后制作素材清单，最后打包展览。"],
  ["人物卡里名字不对，请先改一下。","人物卡还有问题，核对仍失败。"]
]
~~~

可改时间、顺序和依赖，追加一对“现在我只想专攻人物卡。”“好。”。入口只给临时展览和小练习这两组固定本地能力授权，不识别的工作会停止。不会执行消息里的代码。使用者可另写合成输入尝试其他题材，通过普通会话进展核查选择。演示结束程序退出。指定 --keep 时仅保留合成结果，换空目录可重跑。

这里的执行助手是受限的本地程序，练习由另一个合成角色计算作答。Stop 为本地模拟，--wire 实际新启绑定的 MCP 标准输入输出进程。一次读取须由执行侧在答完后调用 project_next。可用材料不表示授权。进展判断可用 session_progress 重读。未让任何真实宿主自动续跑。

## 跨会话沿用或更改读取偏好

~~~powershell
& $py -I -B -X utf8 experiments/trace/context.py --interactive
~~~

每行开同一临时项目和读者绑定的新会话。先说“给这次展台的入口想几个点子。”，再说“以后类似的头脑风暴都不要参考我的历史对话。”，重问第一句。换成校对任务，或明确说“这次头脑风暴例外，请先查以前的讨论。”，再问第一句。用“取消关于头脑风暴的长期偏好。”恢复默认。每轮显示当前判断和三项实际读取检查。stop 结束本轮，quit 关闭。去掉 --interactive 自动重放 18 轮。支持 --off、--host claude-code 及 --out 新文件名。

偏好只在当前项目、读者和可读的本人依据内沿用。读取开关、来源选择和当轮限制优先。偏好不能解除整场停读。明确确认范围请在「读取权限」操作。没有可靠输入身份时只能收紧当前有问题文本的工具请求，不能承诺其他调用也被挡住。已进入宿主的材料无法收回。

## 复核与恢复

~~~powershell
& $py -I -B -X utf8 experiments/trace/alignment.py
& $py -I -B -X utf8 experiments/trace/movement.py --out .\new-movements
& $py -I -B -X utf8 experiments/trace/evaluate.py --candidate src --default-only --out .\new-evidence
~~~

alignment 是 16 题函数对照。movement 在 14 种环境实际生成或拒绝生成合成产物。evaluate 为八题独立库，每次开启新工具进程。拿到 04 还原目录后，去掉 --default-only 并加 --baseline 旧版src路径，可同时测原件、关工作视图、明许助手和清空来源。测试材料只经导入进入产品，预期不传入判断器。浏览器自动重放另需本机已有 Node、Playwright Core 和 Chromium。可用 PLAYWRIGHT_CORE 指向现有目录，分别运行 node experiments/trace/reader.cjs 新目录 Python路径 和 node experiments/trace/course.cjs 新目录 Python路径。

普通部署可按需将进程环境中的 NORTHSTAR_COURSE、NORTHSTAR_TRACE、NORTHSTAR_HISTORY_USE 独立设为 0。重开不带对应值的新进程即恢复。原有明确停读和权限检查保留。示例启动时隔离环境，直接用上述 --off。切回旧版请将旧包还原到另一个目录，仅用新的合成库，避免用旧进程打开新库。两个版本的源码包和校验文件相互独立。详细数据、失败和取舍见[工程记录](../../research/trace.md)。
