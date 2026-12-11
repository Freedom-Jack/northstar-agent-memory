# Northstar

Northstar 是个人本地记忆与专注工具。它从授权会话保留带来源的原话，整理项目目标、决定、理由和未决问题。新对话可以按任务取用这些材料，人可以在知识地图查看它们何时形成、如何变化，并回到原文或工作产物。

**源码版本 0.2.3，2026-12-11。** Windows、macOS 和 Linux 使用同一套来源、版本和权限规则，各机器独立存放个人资料。Windows 上已登录的 Codex 可以取用前一会话的依据，Linux 单用户服务可在后台整理，并通过 SSH 阅读知识地图。macOS 使用 FileVault 或已解锁的加密 APFS 卷。各平台的运行记录和宿主限制见[逐项验收](docs/ACCEPTANCE.md)和[对应提交的 CI 结果](https://github.com/Freedom-Jack/northstar-agent-memory/actions/workflows/desktop.yml)。[原始产品目标](docs/GOAL.md) · [早期设计](docs/design/revision-2026-10-23/DESIGN.md)

## 从这里开始

首次从 Git 克隆的用户可以直接从源码运行。仓库不含个人记忆、宿主配置或本地构建包。如果已有发行包，解压后运行 `uv run --no-project --python 3.14 verify_release.py --install`。它先核对包内文件，创建干净环境执行合成旅程，再安装用户级命令。保留生成的 `northstar-install-evidence.json` 可供比对。

下面是 Windows 上从源码启动的命令。在 Linux 上将保险库登记命令换成 `uv run northstar capture enroll --vault --create-key`。无桌面服务器可以通过 SSH 阅读知识地图。Mac 使用 FileVault 启动盘或已解锁的加密 APFS 卷。[安装与使用](docs/LOCAL-EDITION.md) · [Linux 服务](docs/HEADLESS.md)

```powershell
uv sync --locked --python 3.14
uv run northstar capture enroll --vault
uv run northstar desk init .
uv run northstar desk start
uv run northstar desk map --project .
```

地图最初为空。可以用 `uv run northstar desk remember --project . "我们决定保留原始潮位读数，因为要重新校准。"` 试一次。日常使用通过项目连接器采集，或从聊天导出文件中选择特定会话。一条决定可以有新版本，显式撤回或纠正会改变下次读取的内容。候选工作联系由本人确认后进入正式地图。

- [安装、授权范围、模型、停止和恢复](docs/LOCAL-EDITION.md)
- [四个宿主的安装、实际可用入口和权限](docs/connector-guide.md)
- [逐项验收与运行证据](docs/ACCEPTANCE.md)
- [设计选择、反例和替代方案](decisions/0002-personal-delivery.md)
- [可恢复的执行状态](docs/DELIVERY-STATE.md) · [当前路线图](ROADMAP.md)

## 数据与开发

个人聊天和原始产物保存在专属数据目录中。Windows 默认为 `%LOCALAPPDATA%\Northstar\data`，macOS 默认为 `~/Library/Application Support/Northstar`，Linux 默认为 `~/.local/share/northstar` 并支持 XDG。模型维护通过每个项目选定的已有计划运行。更换项目、选择来源和本次关闭读取都通过本地授权层生效。删除 Northstar 中的记录后，原始宿主聊天、已交付的上下文和独立备份各自保留。

`src/northstar_agent_memory/` 包含本地存储、维护、检索、宿主适配器和阅读器。`research/` 记录一手材料及局限。`experiments/` 记录公开合成实验和复现入口。运行 `uv run --locked pytest -q` 执行隔离回归。运行有账号的宿主验证见连接器指南。私人资料包、真实聊天、运行凭据和个人数据目录不进入 Git。
