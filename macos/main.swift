import AppKit

// A local-only UI. The CLI owns repository checks, configuration and reports.
private struct Reply: Decodable, Sendable {
    let ok: Bool
    let message: String?
    let git, codex, installed, conflict: Bool?
    let repo, result, commit, url, coverage: String?
    let findings: [String]?
}

private final class Canvas: NSView {
    override var isFlipped: Bool { true }
}

@MainActor
private final class Wizard: NSObject, NSApplicationDelegate {
    private let window = NSWindow(contentRect: NSMakeRect(0, 0, 746, 610),
                                  styleMask: [.titled, .closable, .miniaturizable],
                                  backing: .buffered, defer: false)
    private let canvas = Canvas()
    private let environment = NSTextField(labelWithString: "正在检查环境…")
    private let path = NSTextField(labelWithString: "请选择一个可信的本地 Git 仓库")
    private let result = NSTextField(labelWithString: "等待检查")
    private let details = NSTextView()
    private let integration = NSTextField(wrappingLabelWithString: "正在检查 Codex 接入状态…")
    private let choose = NSButton(), check = NSButton(), dashboard = NSButton(), connect = NSButton()
    private let refresh = NSButton(), spinner = NSProgressIndicator()
    private let assistants = NSPopUpButton()
    private var tool: String { ["codex", "claude", "cursor"][assistants.indexOfSelectedItem] }
    private var selected = ""
    private var state: Reply?
    private var running: Process?
    private var console: Process?
    private var consoleURL: URL?
    private var changingConfig = false
    private var deferredQuit = false
    private var transient: Bool {
        let location = Bundle.main.bundleURL.resolvingSymlinksInPath().path
        return location.hasPrefix("/Volumes/") || location.contains("/AppTranslocation/")
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let menu = NSMenu(), app = NSMenu(), edit = NSMenu(title: "编辑")
        menu.addItem(withTitle: "AgentGate", action: nil, keyEquivalent: "").submenu = app
        app.addItem(withTitle: "退出 AgentGate", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        menu.addItem(withTitle: "编辑", action: nil, keyEquivalent: "").submenu = edit
        edit.addItem(withTitle: "复制", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "全选", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        NSApp.mainMenu = menu
        window.title = "AgentGate"
        window.isReleasedWhenClosed = false
        window.contentView = canvas
        layout()
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        reload()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if changingConfig {
            deferredQuit = true
            return .terminateLater
        }
        return .terminateNow
    }

    func applicationWillTerminate(_ notification: Notification) {
        for process in [running, console].compactMap({ $0 }) where process.isRunning { process.terminate() }
    }

    private func place(_ view: NSView, _ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat) {
        view.frame = NSMakeRect(x, y, w, h)
        canvas.addSubview(view)
    }

    private func card(_ y: CGFloat, _ height: CGFloat) {
        let box = NSBox()
        box.boxType = .custom
        box.borderColor = .separatorColor
        box.borderWidth = 1
        box.cornerRadius = 14
        box.fillColor = .controlBackgroundColor
        place(box, 24, y, 698, height)
    }

    private func label(_ title: String, _ x: CGFloat, _ y: CGFloat, _ w: CGFloat,
                       size: CGFloat = 15, weight: NSFont.Weight = .semibold, color: NSColor = .labelColor) {
        let field = NSTextField(labelWithString: title)
        field.font = .systemFont(ofSize: size, weight: weight)
        field.textColor = color
        place(field, x, y, w, 28)
    }

    private func button(_ item: NSButton, _ title: String, _ selector: Selector,
                        _ x: CGFloat, _ y: CGFloat, _ w: CGFloat) {
        item.title = title
        item.target = self
        item.action = selector
        item.bezelStyle = .rounded
        item.controlSize = .large
        place(item, x, y, w, 38)
    }

    private func layout() {
        let badge = NSImageView()
        badge.image = NSImage(systemSymbolName: "checkmark.shield.fill", accessibilityDescription: nil)
        badge.symbolConfiguration = .init(pointSize: 36, weight: .medium)
        badge.contentTintColor = .systemTeal
        place(badge, 25, 19, 44, 46)
        label("AgentGate", 78, 16, 202, size: 22, weight: .bold)
        label("本地静态检查 · .NET / Python / Java / JS / TS", 79, 46, 285, size: 12, weight: .regular, color: .secondaryLabelColor)
        environment.alignment = .right
        environment.font = .systemFont(ofSize: 12, weight: .medium)
        place(environment, 300, 31, 339, 22)
        button(refresh, "刷新", #selector(reload), 646, 20, 80)

        card(82, 131)
        label("1    选择项目", 44, 100, 200)
        label("至少两次提交。只比较最近一次提交与其第一父提交，不执行项目代码。", 44, 127, 656,
              size: 13, weight: .regular, color: .secondaryLabelColor)
        path.lineBreakMode = .byTruncatingMiddle
        path.isSelectable = true
        path.font = .systemFont(ofSize: 13, weight: .medium)
        place(path, 44, 169, 372, 24)
        button(choose, "选择文件夹…", #selector(pick), 419, 157, 123)
        button(check, "检查最近一次提交", #selector(replay), 544, 157, 163)
        check.keyEquivalent = "\r"

        card(227, 218)
        label("2    检查报告", 44, 249, 128)
        result.font = .systemFont(ofSize: 13, weight: .semibold)
        result.lineBreakMode = .byTruncatingTail
        place(result, 176, 251, 344, 22)
        spinner.style = .spinning
        spinner.controlSize = .small
        spinner.isDisplayedWhenStopped = false
        place(spinner, 525, 250, 18, 18)
        button(dashboard, "打开本地控制台", #selector(openDashboard), 550, 238, 157)
        let scroll = NSScrollView()
        scroll.hasVerticalScroller = true
        scroll.autohidesScrollers = true
        scroll.drawsBackground = false
        place(scroll, 42, 286, 664, 143)
        details.frame = NSRect(origin: .zero, size: scroll.contentSize)
        details.minSize = NSMakeSize(0, scroll.contentSize.height)
        details.maxSize = NSMakeSize(.greatestFiniteMagnitude, .greatestFiniteMagnitude)
        details.isVerticallyResizable = true
        details.isHorizontallyResizable = false
        details.autoresizingMask = [.width]
        details.textContainer?.widthTracksTextView = true
        details.textContainer?.lineFragmentPadding = 2
        details.isEditable = false
        details.isRichText = false
        details.drawsBackground = false
        details.font = .systemFont(ofSize: 14)
        details.textColor = .secondaryLabelColor
        scroll.documentView = details
        resetReport()

        card(459, 110)
        label("3    自动复查（可选）", 44, 474, 187)
        assistants.addItems(withTitles: ["Codex", "Claude Code", "Cursor"])
        assistants.target = self
        assistants.action = #selector(reload)
        place(assistants, 235, 470, 166, 30)
        integration.font = .systemFont(ofSize: 13)
        integration.maximumNumberOfLines = 3
        integration.lineBreakMode = .byTruncatingTail
        place(integration, 44, 503, 500, 60)
        button(connect, "接入 Codex", #selector(confirm), 550, 493, 157)
        label("报告保存在本机。请勿分享控制台地址，退出应用后控制台将关闭。", 27, 581, 696,
              size: 12, weight: .regular, color: .secondaryLabelColor)
    }

    private func resetReport() {
        result.stringValue = "等待检查"
        result.textColor = .secondaryLabelColor
        details.textColor = .secondaryLabelColor
        details.string = "选择项目后，点击「检查最近一次提交」。\n\n这里会显示各语言检查了哪些文件、发现了哪些风险。仅检查路径的文件没有分析代码内容。未提交的修改不在本次检查范围内，也不会运行测试。"
    }

    private func updateControls() {
        let ready = running == nil
        let installed = state?.installed == true
        let hasGit = state?.git == true
        assistants.isEnabled = ready
        refresh.isEnabled = ready
        choose.isEnabled = ready
        check.isEnabled = ready && hasGit && !selected.isEmpty
        dashboard.isEnabled = ready
        connect.title = installed ? "解除接入…" : "接入 \(assistants.titleOfSelectedItem ?? "")…"
        connect.isEnabled = ready && state?.ok == true && state?.conflict == false && !transient &&
            (installed || (state?.codex == true && hasGit && !selected.isEmpty))
        if ready { spinner.stopAnimation(nil) } else { spinner.startAnimation(nil) }
    }

    private func showPath(_ value: String) {
        selected = value
        path.stringValue = value
        path.toolTip = value
        resetReport()
        updateControls()
    }

    @objc private func pick() {
        let panel = NSOpenPanel()
        panel.title = "选择可信的 Git 仓库"
        panel.message = "请选择项目根目录。仅检查本地提交，不会修改项目文件。"
        panel.prompt = "选择项目"
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = false
        panel.canCreateDirectories = false
        panel.beginSheetModal(for: window) { [weak self] response in
            if response == .OK, let url = panel.url { self?.showPath(url.path) }
        }
    }

    @objc private func reload() {
        let tool = self.tool
        run(["status"]) { [weak self] reply in
            guard let self = self else { return }
            self.state = reply
            let git = reply.git == true, codex = reply.codex == true
            self.environment.stringValue = "Git \(git ? "可用" : "未检测到")     ·     Codex \(codex ? "已检测到" : "未检测到")"
            self.environment.textColor = git ? .secondaryLabelColor : .systemOrange
            self.integration.textColor = .secondaryLabelColor
            if tool != "codex" {
                self.state = nil
                self.run(["assistant", tool, "status"]) { info in
                    self.state = Reply(ok: info.ok, message: info.message, git: git, codex: true,
                                       installed: info.installed, conflict: !info.ok, repo: info.repo,
                                       result: nil, commit: nil, url: nil, coverage: nil, findings: nil)
                    let hint = info.installed == true ? "已接入 \(info.repo ?? "")\n\(info.message ?? "")" :
                        "选择仓库后接入。提交提示时记录基线，结束时自动复查。仅适用于默认配置和单仓库。"
                    self.integration.stringValue = !info.ok ? (info.message ?? "配置异常") :
                        self.transient ? "请先将应用移至应用程序文件夹。" : hint
                    self.integration.toolTip = self.integration.stringValue
                    self.updateControls()
                }
                return
            }
            var text = reply.message ?? ""
            if !reply.ok || reply.conflict == true {
                self.integration.textColor = .systemOrange
                if text.isEmpty { text = "检测到其他接入，已保留原配置。仍可独立检查。" }
            } else if !git && reply.installed != true {
                text = "未找到可用的 Git。请安装 Git 或 Xcode 命令行工具后，点右上角「刷新」。"
            } else if self.transient {
                text = "请将 AgentGate 拖入「应用程序」并从那里打开，再接入 Codex。现在可以独立检查。"
            } else if reply.installed == true, let repo = reply.repo, !repo.isEmpty {
                if self.selected.isEmpty { self.showPath(repo) }
                text = "已接入 \(repo)\n" + text + " 切换项目需先解除原接入。"
            } else if !codex {
                text = "未检测到 Codex，仍可独立检查。安装并启动 Codex 后，点右上角「刷新」。"
            } else {
                text = "选择项目并确认后，Codex 会收到任务登记提示与检查摘要。可随时解除接入。"
            }
            self.integration.stringValue = text
            self.integration.toolTip = text
            self.updateControls()
        }
    }

    @objc private func replay() {
        result.stringValue = "正在读取提交…"
        result.textColor = .secondaryLabelColor
        details.string = "正在比较文件变化，请稍候。"
        run(["replay", "--repo", selected]) { [weak self] reply in
            guard let self = self else { return }
            let (title, color): (String, NSColor)
            switch reply.result {
            case "HIGH_RISK": (title, color) = ("高风险", .systemRed)
            case "REVIEW": (title, color) = ("需要复核", .systemOrange)
            case "NO_FINDINGS": (title, color) = ("未命中规则", .systemGreen)
            case "INCOMPLETE": (title, color) = ("检查不完整", .systemOrange)
            default: (title, color) = ("检查未完成", .systemRed)
            }
            self.result.stringValue = title + (reply.commit.map { "   ·   " + String($0.prefix(10)) } ?? "")
            self.result.textColor = color
            self.details.textColor = .labelColor
            let coverage = reply.coverage.map { "静态检查覆盖：" + $0 + "\n" } ?? ""
            self.details.string = coverage + ([reply.message ?? ""] + (reply.findings ?? [])).joined(separator: "\n\n")
            self.details.scrollToBeginningOfDocument(nil)
        }
    }

    @objc private func confirm() {
        guard connect.isEnabled else { return }
        let removing = state?.installed == true
        let dialog = NSAlert()
        dialog.messageText = removing ? "解除 AgentGate 接入？" : "允许 AgentGate 接入 Codex？"
        dialog.informativeText = removing
            ? "将移除本副本登记的 Hooks、Skill 及命令链接，保留其他配置、本地报告与备份。\n\n当前项目\n\(state?.repo ?? "")"
            : "接入项目及其关联工作树\n\(selected)\n\n将修改 Codex 的 hooks.json，登记 4 个 Hooks，并链接 Skill 和命令。检查摘要会传给 Codex，可能包含本机路径和文件名。\n\n请保持应用位置不变。接入后重启 Codex，审核命令后再信任 Hooks。"
        let tool = self.tool
        if tool != "codex" {
            let name = assistants.titleOfSelectedItem ?? ""
            dialog.messageText = removing ? "解除 \(name) 接入？" : "允许 AgentGate 接入 \(name)？"
            dialog.informativeText = removing ? "仅移除本应用登记的两条 Hooks。保留报告和本地备份。\n\n\(state?.repo ?? "")" :
                "只复查以下仓库：\n\(selected)\n\n将备份并更新助手的用户级配置。两个 Hooks 会在各项目触发，只为选定仓库记录指纹和报告。不保存提示词，不运行测试。备份可能含敏感配置。卸载或移动应用前请先解除。"
        }
        dialog.addButton(withTitle: removing ? "解除接入" : "确认接入")
        dialog.addButton(withTitle: "取消")
        dialog.beginSheetModal(for: window) { [weak self] response in
            guard response == .alertFirstButtonReturn, let self = self else { return }
            self.changingConfig = true
            let args = tool == "codex" ? (removing ? ["uninstall"] : ["install", "--repo", self.selected]) :
                (["assistant", tool] + (removing ? ["disconnect"] : ["connect", self.selected]))
            self.run(args) { reply in
                self.changingConfig = false
                if self.deferredQuit { NSApp.reply(toApplicationShouldTerminate: true); return }
                self.reload()
                let info = NSAlert()
                info.messageText = reply.ok ? (removing ? "已解除接入" : "已登记接入") : "操作未完成"
                info.informativeText = reply.message ?? "请刷新并确认接入状态。"
                info.beginSheetModal(for: self.window)
            }
        }
    }

    @objc private func openDashboard() {
        if console?.isRunning == true, let url = consoleURL {
            openLocal(url)
            return
        }
        run(["console"]) { [weak self] reply in
            guard let self = self else { return }
            if let url = self.consoleURL { self.openLocal(url) }
            else { self.showError(reply.message ?? "请重试打开控制台。") }
        }
    }

    private func openLocal(_ url: URL) {
        if !NSWorkspace.shared.open(url) { showError("无法打开默认浏览器，请检查浏览器设置。") }
    }

    private func showError(_ reason: String) {
        let dialog = NSAlert()
        dialog.messageText = "无法打开本地控制台"
        dialog.informativeText = reason
        dialog.beginSheetModal(for: window)
    }

    private func run(_ args: [String], done: @escaping @MainActor (Reply) -> Void) {
        guard running == nil else { return }
        let process = Process(), pipe = Pipe()
        let isConsole = args.first == "console"
        if isConsole { consoleURL = nil; console = nil }
        process.executableURL = Bundle.main.resourceURL?.appendingPathComponent("agentgate")
        process.arguments = ["desktop"] + args
        process.standardInput = FileHandle.nullDevice
        process.standardError = FileHandle.nullDevice
        process.standardOutput = pipe
        running = process
        updateControls()
        do { try process.run() } catch {
            finish(process, nil, done)
            return
        }
        // Consume the pipe before waiting for exit, including reports larger than the pipe buffer.
        let handle = pipe.fileHandleForReading
        DispatchQueue.global(qos: .userInitiated).async {
            var data = Data()
            if isConsole {
                while data.count < 16384, let chunk = try? handle.read(upToCount: 1) {
                    if chunk.isEmpty || chunk.first == 10 { break }
                    data.append(chunk)
                }
            } else {
                data = (try? handle.readToEnd()) ?? Data()
                process.waitUntilExit()
            }
            let reply = try? JSONDecoder().decode(Reply.self, from: data)
            DispatchQueue.main.async { self.finish(process, reply, done) }
        }
        if isConsole {
            DispatchQueue.main.asyncAfter(deadline: .now() + 10) { [weak self] in
                if self?.running === process, process.isRunning { process.terminate() }
            }
        }
    }

    private func finish(_ process: Process, _ reply: Reply?, _ done: @MainActor (Reply) -> Void) {
        guard running === process else { return }
        running = nil
        if process.arguments?.prefix(2) == ["desktop", "console"] {
            if let response = reply, response.ok, let address = response.url, let url = URL(string: address),
               url.scheme == "http", url.host == "127.0.0.1", url.port != nil, process.isRunning {
                consoleURL = url
                console = process
            } else if process.isRunning { process.terminate() }
        }
        updateControls()
        done(reply ?? Reply(ok: false, message: "无法读取内置工具的结果。请重新打开应用或检查安装包。",
                            git: nil, codex: nil, installed: nil, conflict: nil, repo: nil, result: nil,
                            commit: nil, url: nil, coverage: nil, findings: nil))
    }
}

MainActor.assumeIsolated {
    let application = NSApplication.shared
    let wizard = Wizard()
    application.setActivationPolicy(.regular)
    application.delegate = wizard
    withExtendedLifetime(wizard) { application.run() }
}
