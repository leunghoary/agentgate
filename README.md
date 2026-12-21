# AgentGate · 测试都过了，AI 改对地方了吗？

**免费桌面预览版 · C# / Python / Java / JavaScript / TypeScript**

[下载 macOS 版（Apple Silicon）](https://github.com/leunghoary/agentgate/releases/download/v0.3.0/AgentGate-0.3.0-macOS-arm64.dmg) · [下载 Windows 版（x64）](https://github.com/leunghoary/agentgate/releases/download/v0.3.0/AgentGate-0.3.0-Windows-x64-Setup.exe) · [版本说明与 SHA-256](https://github.com/leunghoary/agentgate/releases/tag/v0.3.0)

**本地静态复查，不需要模型密钥。** 下载后选择可信 Git 仓库，点「检查最近一次提交」，再打开本地控制台看风险和覆盖范围。无需下载源码，也不必接入编程助手。Windows 用户还可以直接点「体验示例」。

这是供开发者试用的 0.3.0 预览版，界面为中文。macOS 为临时签名、未公证；Windows 未签名、尚未完成真机验收。若系统阻止打开，请不要关闭安全防护；可先用下方离线演示。两端都需要 Git。

![虚构的五语言 Git 仓库：删除事务注解、断言减少和跳过测试](desktop-preview.png)

**Free local review for AI-assisted changes.** Check a trusted Git commit without an API key. Optional Claude Code and Cursor hooks are experimental; Codex integration is available on macOS. Chinese UI. Apple Silicon macOS 14+ (ad-hoc signed, not notarized) or Windows 10/11 x64 with .NET Framework 4.8 (unsigned, not tested on a Windows machine). [Preview notes and checksums](https://github.com/leunghoary/agentgate/releases/tag/v0.3.0).

## AI 修改后，哪些地方还需要人看？

让 AI 优化订单查询，8 项测试全绿。准备合并时，你注意到它还删掉了 `Program.cs` 里的服务注册。只测了订单查询，其他依赖这个服务的模块还能正常启动吗？

[下载源码与离线演示](https://github.com/leunghoary/agentgate/archive/refs/heads/main.zip) · [开始使用](#quickstart) · [反馈使用场景](https://github.com/leunghoary/agentgate/issues)

![AgentGate 的虚构示例：8 项测试通过，服务注册却被删除](preview.png)

## 30 秒体验：无需安装的虚构示例

1. 解压下载的 ZIP，双击 `index.html`，点 **体验交互演示**。无需安装软件、登录或提供模型密钥。
2. 在风险详情里，核对任务范围和 `Program.cs` 第 48 行。这里为什么会同时出现「高风险」和「超出范围」？
3. 点 **模拟修复并复查**，对照修复前后的风险。关掉详情，试试在控制台筛选其他示例。

## 评审代码时，值得多看一眼的地方

- **公共配置**：一次局部优化，是否顺手改了全局服务注册？
- **测试质量**：测试变绿，是因为修好了代码，还是断言被删、用例被跳过了？
- **检查完整性**：没有发现问题，和有文件没能检查，是两种不同的结果。

上面的演示和截图均使用虚构数据，网页不会读取你的仓库。要检查真实代码，请在本机使用下方的源码版。AgentGate 用 Git、Python 和 Roslyn 做静态比较，无需模型密钥。可以独立运行，也可以按需接入 Codex。

## 哪些改动会被检查？

自动识别本次差异中的文件，不扫描整个项目，也不会为静态检查运行项目代码。可混用多种语言：

- C#：Roslyn 语法树，检查全局注册与测试变更；`.csproj`、`.props`、`.targets` 检查依赖或构建范围。
- Python（`.py`）：AST 语法树，检查删除或替换断言、测试函数消失、跳过用例、恒真断言、空的宽泛异常处理。超过 512 Ki 字符、语法不兼容或超出分析限制将提示未完成。
- Java：词法规则检查 JUnit 常见断言和测试标记减少、`@Disabled` / `@Ignore` 新增、`@Transactional` 减少。
- JavaScript / TypeScript（含 JSX、TSX、MJS、CJS、MTS、CTS）：词法规则检查 `expect` 和测试数量减少、`skip`、`only`、类型抑制指令等。Java 和 JS/TS 按文件统计标记，不能解析符号或证明语法正确；同数量替换、别名和模板插值可能漏报，复杂 JSX 或正则可能误报。删除项的行号参考旧版。
- 常见依赖清单：比较 `pom.xml`、`package.json` 的部分依赖字段和 `requirements.txt` 的非注释行，不解析实际安装版本。

控制台的静态覆盖按文件去重，报告 JSON 的 `coverage.files` 区分已检查、仅路径和未完成。不支持的代码或配置会提示检查不完整；常见文档和图片只查路径，不拖累其他文件。自动采集测试证据仍仅支持 .NET；其他语言需另行运行对应测试。静态检查不是执行测试。

### Windows x64 桌面预览版

Windows 10/11 x64，需 .NET Framework 4.8 或更高的 4.x 和 Git for Windows。双击安装后，先点「体验示例」，再选择可信 Git 仓库检查最近一次提交。Windows 版目前不接入 Codex，无需另装 Python、JDK、Node.js 或 .NET SDK。安装包未签名，需 Windows 实机验收。[Windows 使用和验收说明](windows/README.md)。

### macOS 桌面预览版

Apple Silicon、macOS 14+，需可用的 Git。应用内置静态检查运行库，不需要安装 JDK、Node.js、Python 或 .NET SDK。打开应用，选择可信 Git 仓库根目录，点「检查最近一次提交」，无需接入 Codex。仅临时签名，未公证。详见 [本机使用说明](macos/使用说明.txt)。

## 桌面版可选：Claude Code / Cursor 自动复查

1. 先安装、启动所用助手，选择一个**可信的单仓库**。macOS 在「自动复查」下拉框选择助手，Windows 点击助手名称。确认后才会修改配置。
2. 重启助手，审阅命令并按助手提示允许 Hooks。首次请在虚构仓库中试用，例如删除一个 Python 测试中的断言。提交提示时记录基线，结束时检查差异；有变化才生成报告。在「打开本地控制台 → 检查记录」查看结果。只登记成功不代表助手已执行命令。
3. 切换仓库、移动应用或卸载前，请在同一入口解除接入。保留原有其他命令、报告和备份。若配置已被手动修改，先核对原始备份，不要直接覆盖。

- Claude Code：用户目录 `.claude/settings.json` 中的 `UserPromptSubmit` 和 `Stop`。Cursor：`.cursor/hooks.json` 中的 `beforeSubmitPrompt` 和 `stop`。用户级命令可能被其他项目唤起，但只为选定仓库建立基线。每个助手限一个仓库，使用默认配置；请勿在同一工作区并行修改。
- 不保存提示词，不发送文件名或代码给这两款助手，不阻止提交。报告含路径和标识符，配置备份可能含私密信息，保存在 `~/.agentgate-desktop/` 或 `%LOCALAPPDATA%\AgentGate\ReportsData` 下，请勿公开。助手本身不一定离线。
- **实验性支持**：用模拟事件验证过，尚未与两款真实客户端联调。不核对需求范围或执行测试；助手禁用 Hooks、事件格式不同、中断、超时、切换工作树或多根工作区都可能漏检。没有报告不代表没有风险。Codex 接入方式另见下文。

## Quickstart

以下是开发者的源码版使用方式，已下载安装包的用户可跳过。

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
