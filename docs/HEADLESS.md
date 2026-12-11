# Linux 单用户部署

Northstar 的 CLI、SQLite 数据和后台维护可以在没有图形桌面的 Linux 用户账户运行。以下路径适用于个人 Linux 工作站、WSL2 或本人控制的单用户服务器。执行命令的账户需要能读写自己的持久配置、已登记项目和备份目标。CLI 宿主装在别的机器时，那台机器的工作目录和登录状态都需要单独处理。

## 安装和保护数据

使用发行包时，先运行 `uv run --no-project --python 3.14 verify_release.py --install`。源码安装使用 `uv sync --locked --python 3.14`，后续可用 `uv run northstar`。在一份新的空配置中运行下列命令。示例选择应用级加密，并通过当前账户创建恢复密钥。也可根据磁盘实际情况选用已验证的直接挂载 LUKS 文件系统。

```sh
northstar capture enroll --vault --create-key
northstar doctor
northstar desk init "$PWD" --model local
northstar desk status
```

SQLCipher 保护数据库。Linux 保险库的外部密钥默认位于 XDG 配置目录中的 `northstar/vault.key`。持久化数据和密钥分别保存。使用已有的密钥挂载时，给登录 shell、工作进程和发起读取的 CLI 配置同一个绝对 `NORTHSTAR_VAULT_KEY_FILE` 路径，并按恢复流程保留独立副本。应用读取一个 32 字节、权限为 `0400` 的文件。安装命令、服务文件和证据中只需出现路径。容器文件系统、云磁盘或普通目录本身不能证明已有 Northstar 所要求的卷级保护。容器需要给实际运行账户配置持久数据卷和独立密钥挂载。

## 无桌面的订阅模型

默认的 `--model local` 可以离线维护。要把项目授权给订阅模型，在运行工作进程的同一台主机、同一账户下安装相应 CLI 并登录。可在数据目录下的 `settings.toml` 中设置 `[harness]` 的 `codex_binary` 或 `claude_binary` 绝对路径，避免登录 shell 和用户服务的 PATH 不同。运行 `northstar doctor` 检查 Northstar 找到的程序。

| 项目设置 | 登录和检查 |
| --- | --- |
| `northstar desk init "$PWD" --model openai --daily-calls 24` | 有浏览器的主机使用 `codex login`。无桌面主机可运行 `codex login --device-auth`，在自己的浏览器完成配对。个人或组织安全设置必须允许设备代码登录。`codex login status` 应识别 ChatGPT 登录。 [OpenAI 登录和设备授权](https://learn.chatgpt.com/docs/auth) |
| `northstar desk init "$PWD" --model anthropic --daily-calls 24` | 使用 `claude auth login` 选择 claude.ai 账户。`claude auth status` 可核对实际登录方式。无人值守环境支持由账户所有者使用 `claude setup-token` 生成订阅 OAuth 凭据，并通过部署平台的秘密管理配置 `CLAUDE_CODE_OAUTH_TOKEN`。 [Anthropic 登录和凭据说明](https://code.claude.com/docs/en/authentication) |

项目维护、查询辅助及焦点检查在发送项目内容前检查选定 CLI 的实际登录状态。无法确认订阅时，模型请求会报告认证不可用。每日调用数按 UTC 计数。登录、额度和模型可用性以该 Linux 账户为准。系统不会导入其他操作系统上的个人登录文件。令牌和 `auth status` 的私有输出应留在账户持有人处。

## 运行工作进程

`northstar desk worker` 在前台执行同一个持久队列。适用于容器入口或已有进程监督器。使用 systemd 用户管理器时，将附带的用户单元放在用户配置目录。模板中的 `%h/.local/bin/northstar` 对应 uv 工具安装。若使用其他路径，请在 `ExecStart` 中填写该安装的真实绝对路径。需要自定义保险库或项目路径时，通过 `systemctl --user edit northstar-worker` 配置与交互 CLI 一致的环境。模板不含凭据。

```sh
install -Dm644 deploy/systemd/northstar-worker.service ~/.config/systemd/user/northstar-worker.service
systemctl --user daemon-reload
systemctl --user enable --now northstar-worker.service
systemctl --user status northstar-worker.service
northstar desk status
```

用 `systemctl --user stop northstar-worker.service` 停止托管进程。需要退出登录后持续运行时，还需由系统管理员确认用户服务管理器的生命周期。无 systemd 的 Linux 或容器可以让现有监督器直接运行前台命令。维护锁属于对应数据配置，多次启动共用同一把锁。[用户单元](../deploy/systemd/northstar-worker.service) · [systemd 服务语义](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html)

## 从个人电脑查看知识地图

在远端交互终端运行 `northstar desk map --project "$PWD" --no-browser`。它打印一次本地环回 URL，端口由系统分配，URL 片段包含当前读者的秘密。在本机另开终端建立 SSH 转发，将下面两处 `PORT` 都换为显示的远端端口，再在本机浏览器打开同一个 URL。读者验证 Host 和 Origin，因此两端使用相同的环回地址与端口。如果本机端口被占用，可退出远端读者后重新启动获取新端口。

```sh
ssh -N -L 127.0.0.1:PORT:127.0.0.1:PORT account@host
```

运行 stdio MCP 的 Codex 或 Claude Code 需要在同一环境访问受授权项目并启动相应的 Northstar 可执行文件。远端个人部署需要实际部署、认证宿主和端到端回执才能计为云端宿主验证。此运行方式使用一个账户的私人数据、设备密钥和宿主权限。共享多用户服务还需要独立的身份、租户隔离与网络认证设计。
