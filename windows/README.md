# Windows x64 桌面预览版

目标为 Windows 10/11 x64 + .NET Framework 4.8（或更新的 4.x）+ Git for Windows。WinForms 窗口负责本机选目录，嵌入式 Python 负责提交回放和本机控制台，包内的 .NET 运行时只用于 Roslyn。**提供独立检查与可选的 Claude Code / Cursor 自动复查，不写入 Codex 配置，不启动用户项目测试。** 这不是用于直接公开发布的签名版本。

## 安装和原生验收

1. 在测试机普通用户下确认下载来源及 SHA-256。若系统拦截，请暂停，不要关闭安全防护。双击 `AgentGate-0.3.0-Windows-x64-Setup.exe`，安装至 `%LOCALAPPDATA%\Programs\AgentGate`。已有同名目录或快捷方式时不要覆盖。程序会创建当前用户的桌面和开始菜单快捷方式。
2. 打开应用，点「体验示例」。预期高风险，5 条提示，分别为 C# 删除注册、Java 删除断言、Python 删除断言、JS 跳过测试、TS 增加类型抑制。点「打开本地控制台」，确认能打开报告和展开文件覆盖；关闭窗口后原地址停止响应。
3. 用至少两次提交的可信本地仓库（建议路径含中文、空格）检查最近一次提交。验证提示里不会混入未提交的改动。无 Git 时应提供明确指引，不会提示检查成功。
4. 开发者可另行在 Windows PowerShell 中运行本目录的 `./verify.ps1`。它在临时数据目录调用已安装后端，验证示例和本机控制台，不替代窗口和安装/卸载验收。脚本不随安装包分发。
5. 可选：在独立测试账号下按[使用说明](使用说明.txt)分别测试两款助手。确认删断言后出现新报告，其他项目不生成报告，解除后其他 Hooks 仍保留。
6. 解除所有助手接入，关闭程序，进入系统「已安装的应用」卸载。确认两个快捷方式、安装文件和卸载记录消失；报告目录 `%LOCALAPPDATA%\AgentGate\ReportsData` 和个人文件保持不变。报告可能含项目路径、代码标识符，请勿公开。

## 从 macOS 交叉构建

需要 Python 3.9+、Pillow、.NET 8 SDK（含 Roslyn）、NSIS 3.13（`makensis`）和 7-Zip（`7zz`）。在项目根目录的 `.venv/win/` 放以下三个构建输入，使用原始二进制文件，构建器会核对固定哈希：

- `python.zip`：[CPython 3.14.11 embeddable x64](https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip)
- `runtime10-win-x64.zip`：[.NET Runtime 10.0.16 win-x64](https://builds.dotnet.microsoft.com/dotnet/Runtime/10.0.16/dotnet-runtime-10.0.16-win-x64.zip)
- `fw48.nupkg`：[.NET Framework 4.8 编译参考程序集](https://api.nuget.org/v3-flatcontainer/microsoft.netframework.referenceassemblies.net48/1.0.3/microsoft.netframework.referenceassemblies.net48.1.0.3.nupkg)，仅用于编译，不随应用分发。

执行 `python3 windows/build.py`。白名单暂存源码、独立构建两个 C# 程序、检查可执行文件架构、生成安装和逐文件卸载清单，再从安装包反向解出并核对全部应用文件。仅在校验通过后写入 `dist/`。构建过程不要求 GitHub 账户。可在 `dist/` 运行 `shasum -a 256 -c AgentGate-0.3.0-Windows-x64-Setup.exe.sha256` 校验产物。交叉构建不证明安装器、WinForms 或系统快捷方式已经通过 Windows 实测。
