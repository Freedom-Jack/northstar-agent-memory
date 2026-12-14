# Northstar 07 · Claude Code 接单

在 Northstar 项目中使用 `/work-orders pickup` 接收 [07 工单](https://github.com/Freedom-Jack/northstar-agent-memory/blob/work-orders/orders/northstar-07/ORDER.md)。工单会指定 07 候选及 06 对照的提交号。验证分支沿用原名，名称中的 06 不指定本次候选。读取[增量计划](CLAUDE-VALIDATION.md)，按工单限定范围执行并回传。已完成项目不重复接单。

[06 结果与限制](https://github.com/Freedom-Jack/northstar-agent-memory/blob/ab97b78f117a3787ad19a33ce6345c450cf49cc6/orders/northstar-06/RESULT.md)
