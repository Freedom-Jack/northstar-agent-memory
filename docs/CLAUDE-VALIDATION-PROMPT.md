# Northstar 06 · Claude Code 接单

安装 [work-orders](https://github.com/Freedom-Jack/agent-work-orders) 后，在 Northstar 克隆中执行下面的命令即可接单。

```text
/work-orders pickup
```

工单从现有的 `codex/claude-validation-06` 分支历史中自动提取两个版本，按完整提交号校验。不要直接使用当前分支顶端或 `master` 代替它们。

| 用途 | 固定提交 | 工作目录 |
| --- | --- | --- |
| 06 候选和验证脚本 | [`d3e9ddc3cda5716561567f416d1ef3afeb1c24ac`](https://github.com/Freedom-Jack/northstar-agent-memory/commit/d3e9ddc3cda5716561567f416d1ef3afeb1c24ac) | `candidate/` |
| 05 对照源码 | [`5ed760ad02f2912eed04c2016b8ff5dad156a500`](https://github.com/Freedom-Jack/northstar-agent-memory/commit/5ed760ad02f2912eed04c2016b8ff5dad156a500) | `baseline/src/` |

按工单内的检查清单和[离线验证计划](CLAUDE-VALIDATION.md)连续完成可独立推进的工作。复用有效检查点。只使用隔离合成数据，保留首次失败和覆盖分母。产品修复、架构判断和最终验收交回开发端。

完成后自动将脱敏报告和工单允许的附件回传到 `work-orders` 分支，核对远端提交。原始日志、个人资料和未获准的文件留在本地。开发端用 `$work-orders review` 复核。已验收工单从当前目录移除，证据仍可从 Git 历史查阅。
