# 个人本地版的安装与使用

## 安装和第一次打开

在 Windows 上登记项目后运行 `northstar desk launcher --project .`，即可从开始菜单搜索 **Northstar 知识地图**。使用发行包时，从解压目录运行 `uv run --no-project --python 3.14 verify_release.py --install`。它核对摘要、从 wheel 安装并在临时项目验证，最后安装当前用户的命令。Windows 和 Ubuntu 的运行记录在验收矩阵中。macOS 的运行结果应以对应构建的原生回执为准。

从这个 checkout 运行 `uv sync --locked --python 3.14`。可以用 `uv run northstar` 运行下面的每一个命令。安装已构建的 wheel 时使用 `uv tool install --python 3.14 dist/northstar_agent_memory-0.2.3-py3-none-any.whl`，再启动同一安装下的 `northstar`。连接器配置内保存安装时 Python 的绝对路径，移动或更换安装后重新执行相同的项目连接器安装命令。

首次使用时先设置数据保护，再在授权的项目目录内运行 `northstar desk init .`，记下返回的 project ID。有关联的 Git worktree 共用项目身份，同名目录及不同机器各自登记。

- Windows 新用户执行 `northstar capture enroll --vault`，由当前账户 DPAPI 保护 SQLCipher 密钥。已有 BitLocker 或 EFS 卷也可由 `northstar doctor` 核验。
- Linux 新用户执行 `northstar capture enroll --vault --create-key`。将外部凭据和数据备份分别妥善保存。无桌面机器可运行 `northstar desk map --project . --no-browser`。服务进程和 SSH 阅读的具体用法见 [Linux 部署](HEADLESS.md)和[密钥恢复](linux-storage.md)。
- macOS 使用启用了 FileVault 的启动盘或已解锁的加密 APFS 卷，运行 `northstar doctor` 核验实际路径。

已有聊天的库应在原保护条件下先备份。保险库支持空配置和只有登记信息的配置；发现旧聊天会拒绝就地转换。

登记新项目默认只使用本机规则。授权已有 Codex 计划后台整理当前项目时，运行下列命令。`--model anthropic` 对应已登录的 Claude Code，`--model local` 切回本机。选定模型会接收这个项目及允许来源中的待处理文本。每日限额以 UTC 日期计数，维护和焦点判断共享配额。宿主自己的用量和限制另外计算。

```powershell
northstar desk init . --model openai --daily-calls 24
northstar desk start
northstar desk status
northstar desk map --project .
```

地图在系统浏览器中，从本机环回地址访问。关闭窗口即可退出阅读，命令行服务器可用 Ctrl+C 退出。启动地图的链接包含临时访问凭据。在地图里点主题或检索决定，再点“查看依据”进入原文。可以更正、撤回、撤销更改，或把主题改成 `研究 / 现场方法` 这样的层级。手动添加首条本地资料可用 `northstar desk remember --project . "我们决定保留原始读数。"`。

## 连接到实际会话

按[四个宿主指南](connector-guide.md)在目标 workspace 安装。Codex 已登录时，即使尚未完成交互钩子的信任操作，也可从仓库内运行一次独立的已连接会话。

```powershell
$id = (northstar desk init . | ConvertFrom-Json).project
'接着上次的工作，指出当前决定和它的依据。' | northstar connect run --workspace . --project $id --session codex-northstar
```

脚本调用请用 UTF-8 标准输入。Codex 显式入口每次开启新线程。原生应用自带的记忆设置由各自宿主管理。Chat 导出支持先列出会话，再明确选择单个 ID 导入。对任何宿主，一次协议握手只证明连接，真实调用、捕获和模型使用的证据见[验收矩阵](ACCEPTANCE.md)。

## 控制、维护和纠正

- `northstar desk ask --project . "当时为什么选择这个方案？"` 返回带来源的材料。`northstar desk read --project . handoff` 查看当前目标、约束和未决项。
- `northstar desk control --project . capture off` 暂停新捕获。将 `update` 置为 `off` 暂停整理，改回 `on` 后后台继续。将 `read` 置为 `off` 停止该项目的全部交付。只暂停某个已绑定 reader 可加 `--session SESSION --session-only`。
- `northstar desk sources --project . --allow SOURCE_ID` 只读并整理指定来源。空的 `--allow` 关闭全部来源。`--all` 恢复整个项目。`northstar desk grant --project . OTHER_PROJECT_ID on` 允许显式跨项目拉取，普通自动注入仍只在一个项目内。
- 同一项目可同时给本人和工作聊天不同权限。`northstar desk sources --project . --reader work-chat --allow SOURCE_ID` 进一步限制名为 work-chat 的绑定。`--reader work-chat --all` 移除这个绑定的额外限制。项目总限制仍有效。更换绑定、恢复或拉取其他项目都需通过相应项目权限。
- 新的自然语言纠正在正常采集后进入维护。也可在地图点“更正”，或运行 `northstar desk correct --project . ITEM_ID replace "新的表述" --version 1`。版本冲突时刷新。助手建议默认保留作者归属，主动采纳可使用 `adopt`。关系候选由本人接受后才展示。
- 选择历史日期后，地图显示截至那一天已确认的联系。仍需同时有权查看两端的原文。要确认候选或更正记录，先返回当前视图。升级前的库只保存关系最后一次状态，早于那条记录的日期可能没有可展示的联系。
- 项目维护结果、待处理数量、重试类型和近期模型用量可在 `desk status` 查询。手动诊断一批用 `desk maintain --project .`。正常宿主捕获会唤起维护。断开连接或暂停工作用 `desk stop`。机器重启后可用 `desk start`，或由支持的捕获入口在新资料到达时唤起进程。
- 注意到回复实际偏离目标时，Northstar 在宿主回复之后给出理由和来源。本人可在本地使用 `desk accept-focus --project . --session SESSION NOTICE` 查看续接资料。要实际开启新 Codex 线程，加入 `--restart-codex --request "继续整理本周的现场计划"`。已准备的资料作为历史依据传递，新请求保留本人的原话。

## 备份、升级与卸载

选择版本控制之外的新目录。备份期间会短暂锁住数据库写入。命令拒绝覆盖现有备份和还原目录。

```powershell
northstar desk stop
northstar desk backup D:\NorthstarBackups\before-upgrade
northstar desk verify D:\NorthstarBackups\before-upgrade
northstar desk restore D:\NorthstarBackups\before-upgrade D:\NorthstarRestore\data
```

以 `NORTHSTAR_HOME=D:\NorthstarRestore` 启动单独进程，检查地图、来源和最新更正后再决定使用哪份数据。未改变默认配置时，原库仍在原位置。加密保险库快照含包裹后的密钥，加密数据库、辅助文件和清单使用同一账户保护。还原到另一台设备或丢失当前 DPAPI 身份后的恢复没有保证。卷级保护的快照和还原目标也必须在受保护卷。Mac 设置 `NORTHSTAR_HOME` 后同样使用其下的 `data` 子目录。

升级可在副本安装同一锁文件的新版本，运行 `doctor`、`desk rebuild` 检查索引和权威库完整性，再打开项目。如果旧版使用按名称生成的 scope，先用 `desk legacy` 列出未绑定来源，核实后逐个执行 `desk bind-source --project . SOURCE_ID`。同名目录不会自动领走旧聊天。升级验收须比较旧数据副本的原话、归属和更正。

要忘记一条来源，停止后台维护，然后用 `desk forget-source --project . SOURCE_ID --confirm SOURCE_ID`。它移除本地原文、依赖的笔记及当前索引，保留防止重导入的标识。旧版 append-only 事件若含该来源，命令会解释整库删除的要求。忘记操作的范围不含原宿主、已有备份或已送入会话的上下文。要完全删除活动配置，先移除宿主连接、停止维护并确认专用目录，再运行 `desk erase --confirm ERASE-NORTHSTAR`。已有备份由本人另行管理。

卸载连接器时，按指南使用与安装一致的 `connect uninstall` 参数。通过 uv tool 安装的程序可运行 `uv tool uninstall northstar-agent-memory`。移除程序、停止读取和删除个人数据是三个独立操作。
