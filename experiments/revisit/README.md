# 改过主意，再回来时怎么做

Windows 本地试用，2026-12-12。使用这个项目已有的 Python 虚拟环境和本机浏览器。先进入项目根目录，运行一条命令。

```powershell
.\.venv\Scripts\python.exe -B -I -X utf8 experiments/revisit/demo.py
```

程序新建临时项目和加密库，按 [三段故事](stories.json) 中的自然发言，调用本地记事和两种选定会话的导入器。试用不读评分表、不要求账号、不改宿主信任和个人配置。默认打开新的本地读者页面。也可加 `--no-browser`，只在本机打开终端打印的地址。地址带本次访问凭据，请不要转发。浏览器可能在本机保留访问历史。

## 自己走一遍

1. 在“决定与变化”看修伞摊。今天用刻号铝牌。“当时的记录”是号码遇雨洇掉的观察。“之前的决定”保留纸签便宜、丢了好补的原话。“查看之前的原话”可继续到“查看导致变更的原文”。
2. 查找“天文台开放夜周末机动票现在怎么办？为什么变了？”，再把“周末”换成“平日”。周末排队者直接进场，平日仍留两张。核对两个不同导出的来源，再用“对照经历”看两端依据。没有证据表明排队与空座之间存在某种因果关系，系统只附上相邻实测记录。
3. 合唱团撤回伴奏时没说哪一场。看“尚未确定”和两项可能相关的旧决定。这里不能推断已经选定别的伴奏。
4. 在修伞摊现行项打开“查看依据”，将文字更正为“修伞摊现在用刻号铜牌。”。回到终端输入 `r` 并回车，在新地址重开同一临时库。输入 `h` 会另起只读 stdio MCP 进程，打印新会话收到的交接。核对更正后的文字及版本。旧观察不会自动替更正作解释。回到更正过的条目，查看版本变化并撤销更正，再按 `h` 核对恢复后的铝牌与观察。
5. 输入 `q` 并回车，退出并清理临时目录。可关闭页面。重新运行第一条命令即得全新示例。只关闭标签页不会停止终端服务。异常断电或强行杀进程可能留下临时目录。

## 复验

下列命令从项目根目录运行。输出目录须未存在。独立 3B 是对照用的既有解包源码，`$old` 指向其 `src`。校验的运行时是 `bdedcd845d19da8d205f163c30a92257fc0dfbacbd82a38b5b9e4ea075dd03d4`。日常试用不需要旧包、Node 或 Playwright。

```powershell
$py = (Resolve-Path -LiteralPath '.venv/Scripts/python.exe').Path
$old = (Resolve-Path -LiteralPath '.local/B-4c77720d/run-2jlp6fs4/candidate/src').Path
& $py -B -I -X utf8 experiments/revisit/measure.py .local/revisit-before --src $old
& $py -B -I -X utf8 experiments/revisit/measure.py .local/revisit-after
& $py -B -I -X utf8 experiments/revisit/conditions.py .local/revisit-before .local/revisit-after
& $py -B -I -X utf8 experiments/revisit/upgrade.py $old .local/revisit-upgrade
& $py -B -I -X utf8 experiments/revisit/upgrade_check.py .local/revisit-upgrade
```

[原判据](PROTOCOL.md)与[量测程序](measure.py)保留。每题一次真实 MCP 进程，检查交接、检索、续接、推送、对照和请求关闭。事后补充的 [首条核对](conditions.py) 只重读同一批收包，要求命中题目首个指定选择。平日和周末双向测试另在 [产品测试](../../tests/product/test_revisit.py)。升级程序用受控 Windows 测试临时库，分别以旧版、当前版和旧版重启，新建独立目录保留记录。它记录观察值，不能把程序退出码当作所有断言通过。

有现成的 Playwright Core 与 Chromium 时可运行以下浏览器核对。若模块在其他目录，先将环境变量 `PLAYWRIGHT_CORE` 设为该本地包路径。脚本连接 `demo.py` 启动的普通读者，日志与截图在新输出目录中。

```powershell
node experiments/revisit/reader.cjs .local/revisit-reader $py
```

本次[选定回归](regression.txt)用已有 pytest 和受控 Windows 标准临时目录。每次使用新的随机子目录，测试用的是当前源码。全仓验证留到集成阶段。

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
$cases = Get-Content -LiteralPath experiments/revisit/regression.txt
$tmp = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) ('Temp/northstar-revisit-' + [guid]::NewGuid().ToString('N'))
& $py -B -I -X utf8 -c "import sys,pathlib;sys.path.insert(0,str(pathlib.Path('src').resolve()));import pytest;sys.exit(pytest.main(sys.argv[1:]))" -p no:cacheprovider --basetemp $tmp -q --disable-warnings --tb=short -rs @cases
```

## 冻结、恢复和回退

在项目根目录，打包脚本对照既有 3B 归档，清点 Git 跟踪与未忽略的未跟踪成果，保留旧包的历史截图。除 PNG 外按 LF 校验。归档不含虚拟环境、个人配置、密钥和试用库。以下命令的目标目录须未存在。

```powershell
& $py -B -I -X utf8 experiments/revisit/snapshot.py build .local/Northstar-3B-delivery/Northstar-3B.zip .local/revisit-package
```

从已交付版本恢复时，先用回执中的 SHA-256 核对归档和恢复脚本，使用回执中归档摘要作为 `$expected`。恢复会逐项校验和回读，不覆盖旧目录。通过现有解释器运行恢复目录里的试用脚本即可验证。

```powershell
$bundle = '.local/B-4c77720d/01-delivery'
Get-FileHash -Algorithm SHA256 -LiteralPath "$bundle/snapshot.py","$bundle/Northstar-Revisit-01.zip"
& $py -B -I -X utf8 "$bundle/snapshot.py" restore "$bundle/Northstar-Revisit-01.zip" $expected .local/revisit-restored
& $py -B -I -X utf8 .local/revisit-restored/experiments/revisit/demo.py
```

试用回退只需 `q` 后切回保留的 3B 源码，在另一个全新合成库运行。不用旧库覆盖有新更正、撤权或遗忘的库。自动维护和隔离恢复的实测范围见[工程记录](../../research/revisit.md)。
