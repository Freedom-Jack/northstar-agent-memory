# 07 本地入口与工程交接

2026-12-14 的[工程记录与待查项](../../research/continuity07.md)。在项目根目录用现有环境运行，每次 --keep 指向新目录。

~~~powershell
python -B -I -X utf8 experiments/continuity/catalog.py --on-fill --keep ns-fill
~~~

在 ns-fill/receipt.json 里看 listener 最后一项的 proposal、accepted、actions 和 checkpoint，再看 event。原表先缺一格，执行者先制作两份独立索引。合成来源补齐原表时，同一个执行者凭原有机会复核并继续。event.question 应等于触发时的问题 ID。retained 是重新核实的先前产物，actions 是输入变化后实际做的事。打开 sheets 目录的 HTML 和 ZIP 可核对。去掉 --keep 则使用一次性临时目录。可加 --wire 改用独立 MCP 进程。

- 中断对照把 --on-fill 改为 --on-fill pause，另选新目录。也可用 no-grant、revoke、narrow、other-change 分别表示未允许接收补齐、撤去来源、缩小工作范围和更新已填单元格。不能复用旧机会。--decline 表示执行者不采纳。
- 旧的 --repair 是另发一个独立命令，仅用于对照。与 --on-fill 互斥。receipt.json 只供人核查，重开时不会延续原授权。手改旧产物后，普通 organize 在冲突处停止并保留原件，可换新目录或明确加 --alongside 重建，旧文件不会被覆盖。
- 实际接入时须由受信的本地调用方给出任务范围和许可，并在同一执行进程内把文件就绪事件交给 CatalogWorker.input_ready。示例有一个隔离的输入生产者，没有后台监控普通目录。
- 在下方偏好交互入口，依次说“以后给赤湾书社取名时，不要翻以前的记录。”“这次想赤湾书社的名字，请先查查过去的记录，就破例一回。”“赤湾书社还缺个好名字，给我一点灵感。”。它会显示每次提交时的处理方式。默认示例库的旧材料与赤湾书社不同，核对实际取回内容时需使用有对应旧材料的合成库。

## 06 保留入口

2026-12-13。当前工作树是开发候选。最新修订没有重新跑过组合验证。[工程记录、已知错误和待验项](../../research/continuity.md)保留了分界。

## 通常从这里开始

在仓库根目录运行。使用项目已有的 Python 3.14 环境和 pyproject.toml 中的依赖。命令中的 python 可以换成已有解释器路径。只用合成例，临时库在全新系统临时目录建立，不选取日常资料。Windows 或 Linux 需要项目支持的本地加密依赖。没有网络模型调用。

~~~powershell
python -B -I -X utf8 experiments/continuity/try.py
~~~

问“我现在做的符合一开始的构想吗？”选择寄存画筒的工作。接着问“那为什么？”和“后来有更正吗？”。查看原话，再用“改选或缩小范围”调整本次判断。点“读取权限”展开“历史偏好与更正”，预览“给云岬的读书会想几个标题。”和另一项活动，检查本人原话。取消后可恢复。使用 --empty 从空库开始，--sample 输出可编辑的示例，--file 读取另存的合成 JSON，--no-open 仅打印一次性地址。输入 quit 关闭并移除本次临时库。页面关闭后仍请退出终端里的试用进程。

## 在局部未完成时继续

~~~powershell
python -B -I -X utf8 experiments/continuity/catalog.py --wire --repair --keep ns-synthetic
~~~

输出目录必须是新目录。生成一份虚构义卖表，捐赠号有缺项。每次模拟回答结束，本地执行器主动读取绑定通知。它有独立的输出范围，会核对真实源表和前置文件。可检查 sheets 下的 HTML 分组索引、ZIP 内的逐份文件以及 receipt.json。--repair 另给一份已补齐的合成表，再按新的本地命令核对，首个执行器不会猜缺失编号。省略 --keep 时退出即移除。--decline 让执行者放弃，--only 存放处 缩小能力，--limit "今天只修捐赠号。" 增加用户限制，--release "解除专攻，回到原计划。" 补一条新的本人发言。每次换新输出目录。加 --host claude-code 可改用另一种合成事件。

展览和面试还可用 python -B -I -X utf8 experiments/trace/advance.py --wire 。--mode work 或 --mode practice 配合 --file 读取自造的 JSON 数组，每项为一对用户与助手文本。--deny 和 --off 分别控制执行者同意及进展功能。两个入口使用真实产品回调和工具，--wire 用新进程运行绑定 MCP。用户发言、宿主事件、助手答复和学员均为合成或局部程序生成。没有后台接管编程助手。

### 可重复使用的本地整理

已存在项目命令时用 northstar organize --table ns-synthetic/example.csv --out local-index 。从源码直接运行可用下方命令。

~~~powershell
python -B -I -X utf8 -c "import sys;sys.path.insert(0,'src');import northstar_agent_memory as ns;ns.main()" organize --table ns-synthetic/example.csv --out local-index
~~~

每次显式命令授权本次的本地输入和输出目录。用 --only 列名 限定一列，可重复指定，不打总包。--limit 仅增加本次范围限制。新调用不会继承其他会话的命令授权或自动加载聊天资料。源表须为有唯一表头的 UTF-8 CSV，记录序号从表头 1 起算。缺值只拦该列和依赖它的完整包。改用 new-example.csv 并指定原输出目录，程序逐字节复核后复用相同内容，新增内容使用新文件名。旧文件仍留在原处，使用本次输出列出的路径。独立命令不注册安装，不开启宿主。用隔离的本地小表，目录须由操作者独占，跨进程同时写入没有事务保障。

## 其他入口和依赖

- [历史偏好](preferences.md)给出跨会话试用、两种宿主模拟和前后对照。直接运行 python -B -I -X utf8 experiments/continuity/preferences.py --interactive 。
- [计划与多轮工作](outline.md)列出计划作者、用途、同题对照和首见失效。[原始预案](PROTOCOL.md)与一并保存的合成 JSON 可保留评分边界。
- goals06.py 是构想材料。goals_follow.py --src src --out 新文件.json 走连续追问与来源变化。goals_compare.py --src src --out 新目录 可另传 --cases 指向合成样本，不要把命中原件当作判断正确。
- Python 演示需要带上仓库已有的 experiments/trace、progress、threads、revisit 等辅助模块。一起交接整个工作树，不要单拷贝本目录。独立目录里无需 .local。浏览器自动化 reader.cjs 另依赖 Node、可用的 playwright-core 和 Chromium。PLAYWRIGHT_CORE 可指向已有模块。本机以前使用的包路径不随源码分发。
- .local/B-4c77720d/06* 里的早期回放、截图、库、临时工具与原始日志不属于可移交源文件。重新运行冻结 05 对照须另有上版源树，当前候选入口不加载它。本轮不重封包，不将本地资料带入交接。
