---
name: agentgate
description: 在已明确接入 AgentGate 的 Git 仓库或关联 worktree 中，为编码任务登记范围、核对多语言静态变更及 .NET 测试证据。只读任务、未接入的仓库不启用。
---

# AgentGate

收到当前工作区的 AgentGate Hook 提示后再使用。命令示例中，`AG_SESSION` 指提示中的会话号，`REPO` 指当前 Git 工作树的根目录。替换示例路径和任务名，不要把个人信息或凭据写入任务。命令不在 PATH 时可用 `~/.local/bin/agentgate`。

1. 确认任务和允许的文件范围。首次写入前执行 `agentgate start --session "$AG_SESSION" --repo "$REPO" --title "调整示例查询" --paths 'src/Orders/**' 'tests/Orders/**'`。同一任务沿用原基线，不重复登记。
2. 如需扩大范围，先跟用户确认，再用 `agentgate extend --session "$AG_SESSION" --repo "$REPO" --paths '新增路径' --reason '扩展理由'`。不得为消除告警扩大范围。
3. 仅 .NET 支持自动采集测试证据，其他语言请按项目说明单独验证并报告，不要把 .NET 测试当作其他语言的证据。在用户授权并确认测试环境安全后，可执行 `agentgate test --session "$AG_SESSION" --repo "$REPO" -- dotnet test tests/Orders/Orders.Tests.csproj --no-restore`。代码再变时，需重新验证。未执行或失败请如实说明。
4. 提交和交付前执行 `agentgate check --session "$AG_SESSION" --repo "$REPO"`。报告范围、各语言覆盖、仅路径和未分析文件、风险位置、测试结果与遗漏；不要公开报告。高风险改动需人工核对影响并回归，未命中规则不代表业务正确。
5. 确认任务结束后执行 `agentgate finish --session "$AG_SESSION" --repo "$REPO"`；需要继续修改时保留任务。
