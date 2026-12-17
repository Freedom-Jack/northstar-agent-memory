# 第二阶段补强 · 能否在原文中找齐两段经历

2026-12-12，Windows 临时合成库。[事前协议](retrieval-protocol.md) · [脚本](retrieval.py) · [含本地 E5 的逐题排序](retrieval-e5.json) · [仅项目依赖的逐题排序](retrieval-local.json)

**保留原文检索和原有低成本融合，暂不把 E5 作为产品依赖。** 审计的跨情境题，前二找齐的次数是原文 3/6、E5 2/6。前八时 E5 找齐 4/6，与旧融合相同。E5 给旧库带来少数互补线索，也会挤掉原有强命中。实验没有评定展示质量。原文 BM25 没有词元重合就停止，以下没有用零分材料填满候选窗口。用其他方法补齐的窗口需单独计分。

## 归属和原件

无前缀的两条原话本来都可用原文检索查到。提炼器没有给它们分类，旧入口又只接纳能识别为实践自述的未分类话语。新证据池保留既有记录，对未分类的完整用户输入做保守筛选。只在授权原文里检查，不补回有分类、改写、退役或受抑制的整段话。去掉两句前缀后，旧池可用 0/2，新池 2/2。详见原始输出的 `no_prefix`。

|原话|归属|
|---|---|
|真实开发先跑通一条工作流，因为要尽早发现交付障碍，不急着画完整架构。|用户发言原文，未确认立场|
|面试先解释全局架构有助于对方理解取舍，然后才讲局部实现。|用户发言原文，未确认立场|

两条都保留 `archived_user_turn`、`source_passage` 和 `stance=unconfirmed`。没有改写为决定、实践或成功表现。明确实践自述只加 `self_report`。未归类的长消息、多行、带引号及疑似转引或请求的内容可能漏掉。语法筛选无法完整识别所有省略转引。用户发言只表示这段文字的消息来源，不能直接认定用户认同内容。

## 结果

表中每格为「至少一条正确 / 两条都正确」的题数。两组各六题。旧库 48 来源中 46 条可参与。未采纳助手和粘贴材料排除，采纳后的助手仍保留原说话者。相同正文只取一次。旧原文基线去首部格式，产品原文 BM25 保留全文。两者都不拼标题。旧融合前二逐题与独立复核 30 次输出一致，旧 BM25 前二与原函数在 49 次检索中全部一致。

|方法|审计前二|前八|前十六|旧库前二|前八|前十六|
|---|---:|---:|---:|---:|---:|---:|
|原 BM25|5 / 3|5 / 3|5 / 3|3 / 0|3 / 2|3 / 2|
|全文 BM25|5 / 3|5 / 3|5 / 3|3 / 0|3 / 2|3 / 2|
|旧候选仅原文|4 / 2|4 / 3|4 / 3|3 / 0|3 / 2|3 / 2|
|旧候选融合|3 / 2|6 / 4|6 / 4|5 / 5|5 / 5|5 / 5|
|E5 INT8|5 / 2|6 / 4|6 / 6|3 / 1|6 / 3|6 / 5|

已知一段找另一段时，各方向有六题，三元组依次代表前二、前八、前十六命中数。A 为题面第一段，B 为第二段，两个方向共享同一对材料。

|方法|审计 A → B|审计 B → A|旧库 A → B|旧库 B → A|
|---|---|---|---|---|
|原 BM25|2, 2, 2|2, 2, 2|2, 2, 2|2, 2, 2|
|全文 BM25|1, 3, 3|1, 3, 3|2, 3, 3|3, 3, 3|
|旧候选仅原文|1, 2, 2|1, 2, 2|2, 2, 2|2, 2, 2|
|旧候选融合|2, 4, 4|1, 4, 4|5, 6, 6|5, 6, 6|
|E5 INT8|1, 5, 6|1, 4, 6|2, 4, 5|4, 5, 5|

全部方法前二均找到两组字面阳性 2/2、反查 4/4、旧库 p0 1/1。六个负例在所有方法下都产生候选。两种 BM25、旧裸排和旧融合各返回 10 条，E5 返回 12 条，因此还需要判断可否展示。

- 审计前二中，全文 BM25 找齐 k3、k5、k6。E5 找齐 k1、k6，k2 两段分列 15 和 1，k3 为 5 和 1，k4 为 2 和 3，k5 为 9 和 3。审计全库只有 16 条，E5 前十六的 6/6 必然成立，六题共取回 96 条，84 条在指定目标以外。
- 旧库 p1–p6 前二中 E5 仅找齐 p3。p6 两段在第 10 和 6 位，扩到前十六才补上旧融合的遗漏。p5 的第一段仍未入前十六。完整问题、原话和每题顺序见两个 JSON 的 `cases` 与 `records`。这些题和答案开发时已知。

## 本机费用和耗时

Python 3.14.7，NumPy 2.5.4，CPU 推理。外部推理 0 次，新增付费 0。E5 两个文件合计 135,137,323 字节。首次导入、哈希校验与加载共 5,619 毫秒。模型用两个计算线程，按 16 条分批，两个库各只在内存建立一次向量，计 53 次本地推理、111 段输入。没有持久化向量。另一次仅项目依赖的运行中，四种词法排序的全部 49 次结果以及归属检查一致。

下表按含 E5 的同一次运行计毫秒。每格先列单题中位数，再列全部查询合计。BM25 每次重算词频，旧排序的逐题准备时间单列。E5 另列单次建库。机器负载和首次启动都会影响计时。

|阶段|审计库 30 次|旧库 19 次|
|---|---:|---:|
|原 BM25|0.67 / 23.99|1.31 / 26.75|
|全文 BM25|0.64 / 24.09|1.38 / 28.59|
|旧裸排准备|0.33 / 12.13|0.69 / 14.05|
|旧裸排查询|0.19 / 7.37|0.34 / 6.82|
|旧融合准备|1.28 / 47.99|2.81 / 55.03|
|旧融合查询|0.30 / 10.61|0.53 / 10.16|
|E5 建库一次|160.77|338.46|
|E5 查询|10.52 / 305.47|9.14 / 178.54|

## 复现

仓库根目录，已同步锁定依赖。每次指定新的结果文件。原题附件在 [audit](audit/)。首次试跑在评分前因 Windows 换行校验停止，已核对原文件和 LF 归一化的 SHA-256，脚本按后者校验。

两份原始输出的 `comparison_sha256_lf` 记录初测时的模块摘要。随后收紧了未加标点的转引识别。再跑下列 18 项针对性回归全部通过。两种环境也分别重新计算了证据池、无前缀归属、49 次排序和分组分数，逐项与对应初测一致。耗时与模块摘要不纳入一致性断言。

```powershell
$run = 'experiments/northstar-repair/retrieval.py'
New-Item -ItemType Directory -Path .local -Force
.\.venv\Scripts\python.exe -B -I -X utf8 $run .local/retrieval-new.json
.\.venv\Scripts\python.exe -B -I -X utf8 -m pytest -p no:cacheprovider -q tests/product/test_repair_pool.py tests/product/test_comparison.py
```

选跑本地 E5 时，需要独立的空目录与以下两个文件。由公开源准备权重和分词器，脚本在载入前校验两项 SHA-256。离线命令要求 uv 已缓存对应版本，首次联网准备隔离依赖时可去掉 `--offline`。不向外部发送语料。

```powershell
$model = '.local/retrieval-e5'
New-Item -ItemType Directory -Path $model -ErrorAction Stop
$base = 'https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78'
Invoke-WebRequest "$base/tokenizer.json" -OutFile "$model/tokenizer.json"
Invoke-WebRequest "$base/onnx/model_int8.onnx" -OutFile "$model/model_int8.onnx"
uv run --offline --isolated --locked --with onnxruntime==1.32.0 --with tokenizers==0.23.3 python -I -B -X utf8 $run .local/retrieval-new-e5.json --e5 $model
```

## 资料和适用范围

均于 2026-12-12 核对。Wang 等的 [Multilingual E5 技术报告](https://arxiv.org/html/2402.05672v1) 发表于 2024-02-08，查阅训练方法、MIRACL 设置与表 4。公开基准未衡量本项目的两段经历对照。另读 [原模型卡的许可、编码样例与 FAQ](https://huggingface.co/intfloat/multilingual-e5-small) 及 [开源池化实现](https://github.com/microsoft/unilm/blob/master/e5/utils.py)，动态页面未使用单一发布日期。原模型标记为 MIT。本实验保留检索前缀、掩码均值和 L2 归一化，只使用相对排序。读过第三方 [Xenova 转换说明](https://huggingface.co/Xenova/multilingual-e5-small) 及 [2025-07-22 固定提交](https://huggingface.co/Xenova/multilingual-e5-small/commit/761b726dd34fb83930e26aab4e9ac3899aa1fa78)，核对 [INT8 文件](https://huggingface.co/Xenova/multilingual-e5-small/blob/main/onnx/model_int8.onnx) 与 [分词器](https://huggingface.co/Xenova/multilingual-e5-small/blob/main/tokenizer.json) 的公开大小、SHA-256。转换页没有另列独立授权，候选包不分发模型。本轮没有比较浮点原版或其他编码器，不能推断量化影响。

Hope 等 [Accelerating Innovation Through Analogy Mining](https://doi.org/10.1145/3097983.3098038) 于 2017-08-04 发表，仅核对摘要。作者在产品描述中区分目的与机制。这为单独验证配对依据提供动机，不能作为本轮成效证据。
