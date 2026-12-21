# AgentGate · 测试都过了，AI 改对地方了吗？

**面向 .NET 团队的 AI 代码复查工具 · 社区源码预览版**

让 AI 优化订单查询，8 项测试全绿。准备合并时，你注意到它还删掉了 `Program.cs` 里的服务注册。只测了订单查询，其他依赖这个服务的模块还能正常启动吗？

[下载源码与离线演示](https://github.com/leunghoary/agentgate/archive/refs/heads/main.zip) · [开始使用](#quickstart) · [反馈使用场景](https://github.com/leunghoary/agentgate/issues)

![AgentGate 的虚构示例：8 项测试通过，服务注册却被删除](preview.png)

## 30 秒体验

1. 解压下载的 ZIP，双击 `index.html`，点 **体验交互演示**。无需安装软件、登录或提供模型密钥。
2. 在风险详情里，核对任务范围和 `Program.cs` 第 48 行。这里为什么会同时出现「高风险」和「超出范围」？
3. 点 **模拟修复并复查**，对照修复前后的风险。关掉详情，试试在控制台筛选其他示例。

## 评审代码时，值得多看一眼的地方

- **公共配置**：一次局部优化，是否顺手改了全局服务注册？
- **测试质量**：测试变绿，是因为修好了代码，还是断言被删、用例被跳过了？
- **检查完整性**：没有发现问题，和有文件没能检查，是两种不同的结果。

上面的演示和截图均使用虚构数据，网页不会读取你的仓库。要检查真实代码，请在本机使用下方的源码版。AgentGate 用 Git、Python 和 Roslyn 做静态比较，无需模型密钥。可以独立运行，也可以按需接入 Codex。

## Quickstart

已在 macOS 验证。请先准备 Git、Python 3.9+ 和 .NET 8 SDK（含运行时），使用可信的普通 Git 工作区。把 AgentGate 源码放在待检查仓库**之外**，不要把它复制到业务项目中。以下命令从 AgentGate 源码目录运行。

### 1. 不改 Codex，先检查一笔提交

```sh
sh setup.sh
REPO="/path/to/your/repo"  # 换成你本机的 Git 仓库路径
./agentgate replay --repo "$REPO" --commit HEAD
./agentgate console
```

`setup.sh` 只准备本地 Python 环境和分析器。回放比较所选提交和第一父提交，不能用于首次提交，不检查未提交改动，也不执行项目测试。控制台中点一条记录即可查看风险，终端按 Ctrl+C 关闭。回放的退出码表示检查是否完整，风险请看报告中的 `result`。

### 2. 可选：连接 Codex

先审阅 [接入脚本](src/agentgate/integration.py) 和 [任务说明](SKILL.md)，再执行：

```sh
./agentgate install --repo "$REPO"
./agentgate doctor
```

安装会在当前用户的 Codex 配置目录增量登记四个 Hooks，并链接 Skill 和 `~/.local/bin/agentgate`。已有普通 `hooks.json` 会在首次修改时备份。安装后请保留源码目录，不要随意移动。`doctor` 只核对配置，不保证 Hooks 获准执行。

一次只接入一个 Git 仓库。请直接在该仓库或关联 worktree 中开启会话，不要从父目录派发。Hook 会核对 Git 仓库身份，其他仓库不触发任务检查。可用这样的请求开始：

> 请用 AgentGate 在首次修改前登记任务，仅调整 src/Orders 下的查询逻辑；在交付前检查改动，说明风险和未验证项。

需要显式登记基线，Hook 只做提示和复查，不会自动撤销代码、运行测试或拦截提交。`test` 命令会实际运行项目的构建或测试，仅在信任项目、已确认测试环境时使用。

```sh
# 取消接入，保留本地报告和备份
./agentgate uninstall
```

### 3. 读懂结果

`check` 返回 `0 NO_FINDINGS`（规则未命中）、`1 REVIEW`（需复核）、`2 HIGH_RISK`（优先确认影响）或 `3`（检查不完整或失败）。还要查看 `complete` 字段，高风险与检查遗漏可能同时存在。工具无法证明业务正确，也不判断代码是否确实由 AI 生成。

### 数据与隐私

- 报告、任务和仓库绑定默认位于 `~/.agentgate-community/`。报告可能包含项目路径、提交号、任务标题、文件名与代码标识符，不要公开。控制台只在本机监听，请勿分享本机地址。
- AgentGate 没有上传报告的接口。启用 Hooks 后，检查摘要会返回给 Codex；这不代表 Codex、Git 或项目测试本身离线。对数据有严格限制时，先用独立回放。
- 示例规则见 [rules.yaml](rules.yaml)。企业内部路径、规则和报告请放在自己的环境，不要提交到本仓库。

### 运行测试

构建后执行 `.venv/bin/python -I -m unittest discover -s tests -v`。测试使用临时 Git 仓库和模拟 Hook 事件。可选的离线 xUnit 测试需要本地已缓存 [测试所列的依赖](tests/test_worktrees.py)，并设置 `AGENTGATE_TEST_XUNIT=1`。

## 你最希望在合并前发现哪种问题？

欢迎在 [GitHub Issues](https://github.com/leunghoary/agentgate/issues) 用虚构例子描述「原本只想改什么、额外改了什么、希望工具如何提醒」。也可以提出团队规则、CI 接入或私有部署方面的需求。

**Issues 对所有人公开。** 请勿粘贴真实代码、日志、报告、仓库地址、账号信息或联系方式。
