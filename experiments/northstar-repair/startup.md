# 旧式提问捕获的启动与丢记录复测 · 2026-12-12

在原 1 秒保护时限内，保留按需载入核心模块的改动。实测更早完成启动，受控延迟下少丢四条。自然运行没有复现此前的偶发丢失，仍无法确认原事故的唯一原因。

## 先复现，再交替比较

依据[事前约定](startup-protocol.md)，从冻结的第二阶段完整运行代码恢复旧实现。[首次复现](startup-before.json)在修改代码前运行，旧版五次导入中位数 94.204 毫秒。十次自然事件全部写入，整进程中位数 350.0 毫秒。分别注入 0.90 秒和 1.15 秒时均为 0/5 写入，日志均显示在 `start` 超时。

随后在同一台 Windows 11、Python 3.14.7 机器运行[交替对照](startup-after.json)。每轮交换两版执行顺序，进程互不复用。脚本在运行前后核对两版各 33 个相关 Python 文件的摘要，组间仅 `core/__init__.py` 有差异。系统背景负载没有锁定。表中的写入要求恰好一份预期正文和一条正确关联的无正文标记。

| 对照条件 | 冻结版 | 修复版 |
|---|---:|---:|
| 已载入钩子后导入 vault 的中位耗时，各 5 次 | 93.507 ms | 16.352 ms |
| 上一步后已加载的 core 模块数，含包自身 | 16 | 2 |
| 自然运行，完整写入 | 10/10 | 10/10 |
| 自然运行，整进程中位耗时 | 348.9 ms | 285.4 ms |
| 范围判定前增加 0.90 秒，完整写入 | 0/5 | 4/5 |
| 范围判定前增加 1.15 秒，完整写入 | 0/5 | 0/5 |

交替对照中的 40 次进程全部静默返回 0，整进程均用时不到 2 秒。其中 16 次未写入任何正文或标记。冻结版的 10 次和修复版的 5 次超限干预停在 `start`，修复版另一次 0.90 秒干预停在 `stamp`。该阶段覆盖加密标记检查及脱敏器加载，无法进一步定位。测试用延迟消耗了人为指定的预算，不能据此估计自然丢失率。1 秒计时从钩子设定保护开始，整进程计时还包含 Python 启动。

## 判断和复测边界

核心导入中位耗时降低 82.5%，自然写入数保持不变。核心包在首次访问相应名称时才加载写入门、投影器、各存储适配器等模块。43 个公开名称及原有子模块保留，代价是相关初始化和潜在导入错误移到首次使用。可用旧版 `core/__init__.py` 单独还原这一改动，无数据迁移、配置或新权限。

原捕获的隐藏运行、范围、加密、遗忘、脱敏检查和超时均未修改。若在通过检查前超时，仍可能无本地标记可供追踪。在安全检查完成前不能预存原话。本实验只测试合成项目的旧式 `UserPromptSubmit` 子进程和暂存文件。采用合成目录的测试加密条件，禁用后台入库，未操作真实宿主、信任、账号、密钥或模型。未验证完整历史补录、原生宿主投递、其他平台或长期可靠性。

## 复跑

在项目根目录使用已安装项目与测试依赖的 Windows 环境。把 `$oldSrc` 指向已按旧清单恢复的完整运行时 `src` 目录，脚本核对冻结摘要并拒绝覆盖已有结果。选择新的两个输出名。

```powershell
$oldSrc = '<restored-stage2>/src'
.\.venv\Scripts\python.exe -B -X utf8 -I experiments/northstar-repair/startup.py --baseline $oldSrc --reference-only --out reference-repeat.json
.\.venv\Scripts\python.exe -B -X utf8 -I experiments/northstar-repair/startup.py --baseline $oldSrc --out paired-repeat.json
.\.venv\Scripts\python.exe -B -I -X utf8 -m pytest -q -p no:cacheprovider --tb=short tests/core/test_repair_startup.py tests/core/test_contract.py tests/capture/test_hook.py tests/capture/test_scope.py tests/capture/test_spool.py tests/capture/test_secrets.py
```

定向回归耗时 33.49 秒，287 项通过，4 项跳过。Windows 上未覆盖 Unix 间隔计时器、macOS 专用和区分大小写卷的用例。新增测试在独立解释器核对启动加载边界和 1 秒上限，并检查公开对象身份与通配导入。耗时和丢记录计数只在对照实验中评估。
