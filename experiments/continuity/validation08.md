# 08 离线增量验证

候选和 07 基线由工单固定。只处理合成数据，按来源、宿主格式、版本、运行环境分层。保持产品判断与输入数据独立。旧反例是公开开发用例，新题先固定预期、再运行。没有新的真人或模型授权。各步骤相互独立，保留首个失败并继续其余可做项。

## 准备

在两个隔离检出中核实完整提交及 src 树，用 Python 3.14 与锁定依赖。使用独立环境与临时用户目录、全新 NORTHSTAR_HOME，禁用外部模型和真实账号，网络限本地回环，原始材料及检查点留在私有输出区。不可遍历已有个人资料。对照用同一输入、候选的兼容驱动和各自的 src，确认实际导入路径。无合适环境时仅记阻塞。Windows 使用项目 pytest 受管目录，独立 Python 合成脚本用 experiments/windows_synthetic.py 包装。不要手工改临时目录策略。

先做一次最小平台探针。保留原生 macOS 的实际 read_off 结果及能力字段，不能用路由正确替代交付，不能改保护、测试跳过条件或用模拟通知补数。仅在已授权且已经具备保护条件的环境测通知交付。无额外平台开通、安装或账户操作。

## 检查点一 · 拒读、例外与可见证据

在候选上执行聚焦检查，再按下列入口做匹配对照。示意中的 OUT 代表每次新建的独立结果路径，SRC 代表对应版本源码目录，HOST 分别为 codex 和 claude-code。

```text
python -B -m pytest tests/connectors/test_preference06.py tests/connectors/test_history_use05.py tests/connectors/test_project_notice05.py tests/product/test_continuity07.py tests/connectors/test_changed_reader.py -k "test_08 or managed_single_turn or changed_reader_two_topics" -q --tb=short
python -I -B -X utf8 experiments/continuity/preferences_compare.py experiments/continuity/preferences-development.json OUT --src SRC --host HOST
python -I -B -X utf8 experiments/continuity/preferences_compare.py experiments/continuity/preferences-reserve.json OUT --src SRC --host HOST
```

复用可核实的 07 checkpoint 和同题基线。补齐上一轮花园、电台及英文命名题，已跑过的 07 同条件结果不重复跑。另拟至少两组新领域的中英文对照，改变时间词、限定、语序、创作产物、主体省略、近名不同主体、同主体不同操作、问旧事实再独立评价。试同会话及换会话、明确例外前后同一末问、转述或粘贴例外、永久改口及撤销局部覆盖、撤回来源、忘记和恢复权限。另在可行处用 07 生成合成偏好后仅换 08 进程重开，核实旧摘要、本人查看与更正。不要把纯函数拼出的旧摘要算成升级通过。

每题先有命中正例，分开计主动提示、原件、push、改写 pull、实际标记和来源。拒读时任一返回旧内容均为披露。额外记误封与无关材料。仅工具参数不得请求例外。模拟单轮启动器单列。不得运行真实助手。

## 检查点二 · 工作分配和结果

复现上一轮恢复困难、依赖、本人验收及安全反例，新增不同领域中英文改写。固定末问，改变投入、有无进展、重要性、余量和依赖，含零时间、明确专攻、普通追问、换目标、暂停叠加、撤权、假设、引述、否定或存疑的检查陈述。不同对象和单纯检查不能算同意。已有 07 限制跨进程不能自动丢失。比较关闭、仅给计划、07、08 可比部分，缺失的比较明确标识。

```text
python -I -B -X utf8 experiments/continuity/turns.py STORY --prepare
python -I -B -X utf8 experiments/continuity/turns.py STORY --src SRC --out OUT
python -I -B -X utf8 experiments/continuity/catalog.py --wire --host HOST --on-fill filled --keep OUT
python -I -B -X utf8 experiments/trace/advance.py --wire --host HOST --mode practice --keep OUT
```

同一新 STORY 仅生成一次。后两项在各自检出运行。分列回答前、答后一次交付、重复、过期、已有推进、执行与回补。试 --limit 和 --release、--on-fill 的 no-grant、narrow、pause、revoke、other-change，另看 --repair 与 --alongside、改动成品、输入补齐后断线、已有受限消费者和显式重开。独立核表、行号、文件字节、摘要与包成员，核对先做了哪些独立内容、补齐前缺了什么、同一执行者是否回来。核查面试是否实练并回到具体弱点。没有文件或作答，不能计入实做。通知不可用时继续 owner 本地整理、course.inspect 和其他独立验证。已知受阻的组合不反复重跑。

## 检查点三 · 人的阅读与平台

单独运行既有环境中的官方脚本，两版同机、串行，不和其他负载重叠。

```text
node experiments/continuity/reader.cjs OUT PYTHON SRC
```

保留原定等待和退出状态，记录首屏、详情、交互中位数、总耗时、检查通过数及页面错误。失败才另做有限的诊断副本，不能顶替官方结果。用额外隔离样例检查本人决定、已采纳与未采纳解释、相邻观察、条件与理由、旧版、更正重开、撤销和撤权。检查长文本、非 BMP 字符、窄屏、键盘及原话链接。核对概览和查询返回的 reading_cues 只标注该版本可见原文。无标注不能推断没有理由。量出同一请求实际打开库的次数，独立核实并发撤权、旧标签页和跨请求隔离。不要把连接数或成功定位当成理解改善。

## 检查点四 · 回归与交付

仅对 08 做一次完整离线回归 `python -B -m pytest tests -q --tb=short`。将平台故障、非平台新增回归、旧缺陷、不可比与未测分开。任何重跑必须有具体原因并限制到受影响部分。每个检查点记录输入身份、环境、首个失败、最小复现、分子分母和剩余项，全部可做项完成后按工单一次回传。个人使用、真实宿主效果、完整平台验收和发行均不在本次授权内。
