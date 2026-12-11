# 同一份个人记忆在桌面和无桌面系统中运行

2026-12-11，已采用。补充[个人版设计裁决](0002-personal-delivery.md)。用户明确要求 Windows、macOS 和 Linux 都能使用，并为以后的云端产品保留空间。

各平台共享来源、来源选择、维护、版本、检索、focus、MCP 和备份格式的业务逻辑。每个个人配置有一个权威写入位置。安装目录、设备标识、凭据保护、进程管理和系统启动入口使用宿主适配。Linux 的 CLI、前台 worker 和环回阅读器可在没有桌面的机器运行。部署单用户服务时可以通过 SSH 转发阅读器，保留本机 token 和已有访问控制。未来共享服务需要单独设计租户身份、账号撤销、隔离、同步冲突和运维。没有把一组文件同时挂给多个机器写的模式作为同步方案。

### 比较过的方案

- 直接复用 macOS 路径和磁盘检查时，Linux 会在 `~/Library` 建库，旧检测还会在没有保护证明时返回成功。这两个行为在 Linux 验收中都要拒绝。采用 XDG 目录，旧路径继续使用同一份数据，两个不同的现存库交由用户显式协调。
- 强制每台 Linux 主机配置 LUKS 会让没有磁盘管理权限的个人用户无法安装。保留对直接 LUKS 挂载的识别，普通用户可通过随机配置密钥、独立凭据和 SQLCipher 运行。数据库之外的快照也须加密。备份和独立凭据都遗失时无法恢复。用户的系统账户可同时读取活动库与凭据，完整系统被接管时需要宿主本身提供防护。
- 把本地版本拆为三个桌面应用会增加三个迁移和权限实现。保留一个 wheel，由锁文件选取目标系统的依赖。验证器从该 wheel 进行实际的干净安装。Windows 和 Linux 的回执能分别检验所用系统，Mac 要保留自己的验收行。
- 服务器暂用单用户普通账户、独立存储、受限的本地入口和已有进程监督器。当前没有多租户访问、对外开放的远程 API、商业服务或在线同步部署回执。

### 根据与可复核结果

- freedesktop.org 的 XDG 0.8（2021-05-08）规定数据、配置、缓存和运行状态目录以及遇到相对路径的处理方式。核读具体环境变量和缺省路径。[XDG 规范](https://specifications.freedesktop.org/basedir/latest/)
- Zetetic 描述 SQLCipher 的分页加密、认证和原始密钥接口。PyPI 的 sqlcipher3 0.6.5（2026-11-05）列有独立二进制 wheel。二者都不能保证 Northstar 备份中的辅助文件处理正确，实际旅程另行检查数据库头、原文标记、错误凭据和恢复。[SQLCipher 设计](https://www.zetetic.net/sqlcipher/design/) · [绑定与发行文件](https://pypi.org/project/sqlcipher3/0.6.5/)
- Microsoft 文档允许从 tar 导入专用 WSL 发行版。本轮在本机核验 Canonical 的签名和镜像摘要，以 Ubuntu 24.04.5 / WSL2 x86-64、普通用户、CPython 3.14.7 运行测试。该环境覆盖真实 Linux 进程、权限、文件锁、驱动和网络环回。桌面会话、真实 LUKS 设备、外部云服务与 macOS 需各有回执。[WSL 导入](https://learn.microsoft.com/windows/wsl/use-custom-distro) · [Canonical 镜像和签名](https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/) · [验收矩阵](../docs/ACCEPTANCE.md)

外部文档访问于 2026-12-11，SQLCipher 设计页和 WSL 导入页的版本取本次访问内容。

2026-12-11 补充裁决。macOS 打开个人数据库、写入备份或向新目录恢复时，须核对实际目标卷。启动卷须确认 FileVault 已启用，其他 APFS 卷须确认已加密、已解锁且加密转换已结束。仅有磁盘映像外层加密不足以通过卷检查。为便于抢救旧离线备份，仍可在原处只读核对归档校验和，恢复前再检查目标卷。Windows 上七组相关测试共 370 项通过、2 项跳过，其中 macOS 用例使用模拟卷状态检验放行、拒绝和恢复。原生 Mac 验收回执仍待取得。[Apple 的 FileVault 说明](https://support.apple.com/guide/security/volume-encryption-with-filevault-sec4c6dc1b6e/1/web/1) · [Apple 磁盘映像指南](https://support.apple.com/en-gb/guide/disk-utility/dskutl11888/mac) · [策略测试](../tests/core/test_macos_protection.py) · [原生验收程序](../experiments/desktop-delivery/macos_journey.py)
