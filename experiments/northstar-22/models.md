# 本地模型、账目和复算

2026-12-12。公开开发输入。**默认试用不启动生成器。** 本轮在线请求为零。上一轮 80 次仅在恢复的旧候选内核验已有回执，未沿用额度。知识比较与显式宿主共记录 129 次本地模型尝试，其中 CPU 第三条中途停止。暂停前大库文件为空，另按可能已有一条在途计算上界 130/140。没有为填满预算追加调用。模型未附在叠加包里。

## 试验与成本

使用[受限本机进程](local_model.py)，只监听随机回环端口，临时密钥，关闭联网下载、工具和思维输出。生成请求只有问题、临时候选顺序、归属和正文，最多 16 段，温度 0、种子 22、输出上限 512 token。评测编号和预期配对保留在实验外层。计时含本地 HTTP 请求，不含启动进程和校验模型文件。阅读器的 22 次另计入口时长，计至比较回复，不包含随后逐条打开原文。各批首个请求有明显冷启动代价。

| 记录 | 尝试次数 | 请求中位秒 | 最慢秒 | 有回执的输入与输出 token |
|---|---:|---:|---:|---:|
| [CPU 预试](generations/first.jsonl) | 3 | 88.593 | 102.164 | 1468 / 240 |
| [第一次 Vulkan，两种窗口](generations/gpu.jsonl) | 44 | 3.383 | 53.689 | 32424 / 5134 |
| [修后两种窗口](generations/revised.jsonl) | 44 | 4.785 | 119.696 | 28961 / 6026 |
| [109 段新增题](generations/dense-resumed.jsonl) | 12 | 2.760 | 77.115 | 7663 / 1257 |
| [实际阅读器](generations/product.jsonl) | 22 | 2.423 | 59.864 | 14507 / 1535 |
| [显式宿主有无记忆](journey/local.json) | 4 | 另计 | 另计 | 786 / 227 |

两种窗口分别是原 BM25 加哈希和 BM25 正分加 E5 补位。每种配置完整跑同一批 22 道题，没有按题挑选方法。模型、提示和引文方式一同变化，差异不能拆成单因素因果效应。阅读器 22 次比较共 158.723 秒，中位 4.713 秒，最大 60.827 秒。该组真实取回 4 组 8 处原件，两组跨域错配，两组字面题由规则正确对照。相同的 22 条[产品回放](generations/confirmed.jsonl)严格核对输入并重新验证授权、投影和打开原话。显式宿主四次共 20.191 秒，加载另用 44.21 秒。工具选择由适配器控制，原回答来自中间运行时，在末版只核对所有生成输入摘要。原始用量和结果见[统计](generation-counts.json)、[逐题复核](generation-review.md)和[产品复核](delivery-review.md)。

本机 RTX 2060 6 GB，首轮 Vulkan 运行期间一次采样的空闲显存由约 5296 MiB 降至约 1949 MiB。该差值含其他系统负载，没有独立测量生成器峰值。两种生成权重分别为 2,497,280,256 与 2,740,937,888 字节。CPU 两次响应各约 89 和 102 秒，第三次中断并完整转到 Vulkan，不在两批对照中计分。E5 只用 CPU。工作集、重算和修订用时另见[检索报告](knowledge/README.md)，不能将该值当作生成器内存。

## 依赖来源

以下文件于 2026-12-12 核对。使用固定提交、文件长度及完整 SHA-256，分发物只包含脚本和合成记录。本地已有缓存位于原工作区的 `.local/s22` 和 `.local/repair-1797052954169/e5`。在不同目录还原后使用原缓存的绝对路径。

- [Qwen3-4B Q4_K_M](https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/bc640142c66e1fdd12af0bd68f40445458f3869b/Qwen3-4B-Q4_K_M.gguf)，保存为 `Qwen3-4B-Q4_K_M.gguf`。SHA-256 `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5`。
- [Qwen3.5-4B Q4_K_M，Unsloth 转换](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/resolve/e87f176479d0855a907a41277aca2f8ee7a09523/Qwen3.5-4B-Q4_K_M.gguf)，保存为 `Qwen3.5-4B-Q4_K_M.gguf`。SHA-256 `00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4`。
- [llama.cpp b13171，Windows Vulkan x64](https://github.com/ggml-org/llama.cpp/releases/download/b13171/llama-b13171-bin-win-vulkan-x64.zip)，保存为 `vulkan.zip`。SHA-256 `71436f810fce3195ce5f90603184cc14da31f5401c60d1624ef8c723ff74a0cd`。CPU 预试构建[同版本 x64](https://github.com/ggml-org/llama.cpp/releases/download/b13171/llama-b13171-bin-win-cpu-x64.zip)摘要 `5d91f747a77f5418ba825ec7f6b7a51c31fdbada720a51ad6ba3c3982525fbef`。最终适配器仅支持已校验的 Vulkan 版。
- E5 使用[固定模型和分词器](../northstar-repair/retrieval.md)，摘要与文件长度由 [ranking.py](../../src/northstar_agent_memory/ranking.py)核对。ONNX Runtime 1.32.0，tokenizers 0.23.3。实验读取有效输入后临时计算，未在库中写入向量。

## 无新生成的复算

使用[试用说明](README.md)中的 Windows 临时环境。`$repo` 指最初包含本机缓存的工作区，当前目录是待验证的 2.2 检出。第一条脚本不需要权重，后面两条从空库重算 E5，然后用已存回执复演 22 条。

```powershell
$s = 'experiments/northstar-22'
$py = '.\.venv\Scripts\python.exe'
$e5 = Join-Path $repo '.local/repair-1797052954169/e5'
$models = Join-Path $repo '.local/s22'
$dest = Join-Path '.local' ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $dest
$uvargs = @('run','--offline','--isolated','--locked','--with','onnxruntime==1.32.0','--with','tokenizers==0.23.3','python','-I','-B','-X','utf8')
& $py -B -I -X utf8 "$s/verify.py"
uv @uvargs "$s/knowledge/benchmark.py" --candidate --e5 $e5 --out "$dest/benchmark.json"
uv @uvargs "$s/delivery.py" --e5 $e5 --replay "$s/generations/product.jsonl" --out "$dest/product-replay.jsonl"
```

## 选择重新生成时

以下为复现实验的独立本地运行方法，**会产生新推理**，不属于上述验证步骤。本轮已经停止生成。每行按顺序为 44、44、12、22 次上限。相同输入下不同硬件及运行库可能产生不同回答。显式宿主四条由[入口脚本](journey/README.md)的 `--qwen` 选项单独控制。先确认新结果文件不存在，避免重复运行。

```powershell
& $py -B -I -X utf8 "$s/compare_run.py" --directory $models --out "$dest/first-vulkan.jsonl"
& $py -B -I -X utf8 "$s/compare_run.py" --directory $models --revised --out "$dest/revised.jsonl"
& $py -B -I -X utf8 "$s/compare_run.py" --directory $models --revised --size 109 --methods fill --out "$dest/dense.jsonl"
uv @uvargs "$s/delivery.py" --directory $models --e5 $e5 --out "$dest/reader.jsonl"
```

最后一条去掉 `--out` 及输出名后会在全新合成库打开可交互实验阅读器，每个进程最多 22 次。该模式曾出现读错意图和无依据解释，不能作为默认入口，不接个人库。
