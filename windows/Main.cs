using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace AgentGate
{
    // The desktop client only speaks the local bridge's one-line JSON protocol.
    internal sealed class Reply
    {
        public bool ok { get; set; }
        public bool installed { get; set; }
        public string repo { get; set; }
        public bool git { get; set; }
        public string message { get; set; }
        public string result { get; set; }
        public string coverage { get; set; }
        public string commit { get; set; }
        public string[] findings { get; set; }
        public string url { get; set; }
    }

    internal sealed class MainForm : Form
    {
        private static readonly Color Ink = Color.FromArgb(28, 36, 65);
        private static readonly Color Muted = Color.FromArgb(82, 97, 123);
        private static readonly Color Accent = Color.FromArgb(78, 66, 213);
        private static readonly Color Green = Color.FromArgb(9, 119, 90);
        private static readonly Color Amber = Color.FromArgb(158, 83, 4);
        private static readonly Color Red = Color.FromArgb(186, 44, 56);
        private const AnchorStyles LeftTop = AnchorStyles.Left | AnchorStyles.Top;
        private const AnchorStyles Wide = LeftTop | AnchorStyles.Right;
        private const AnchorStyles RightTop = AnchorStyles.Right | AnchorStyles.Top;
        private readonly Label environment = new Label(), result = new Label();
        private readonly TextBox repository = new TextBox();
        private readonly RichTextBox report = new RichTextBox();
        private readonly Button refresh = new Button(), demo = new Button(), browse = new Button();
        private readonly Button replay = new Button(), dashboard = new Button();
        private readonly Button claude = new Button(), cursor = new Button();
        private bool changing;
        private readonly float scale;
        private Process running, server;
        private string serverUrl;
        private bool busy, closing, gitReady;

        [STAThread]
        private static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            using (var window = new MainForm()) Application.Run(window);
        }

        private int Px(int units) { return (int)Math.Round(units * scale); }

        private void Place(Control parent, Control child, int x, int y, int width, int height, AnchorStyles anchor)
        {
            child.SetBounds(Px(x), Px(y), Px(width), Px(height));
            parent.Controls.Add(child);
            child.Anchor = anchor;
        }

        private void Caption(Control parent, Label label, string text, int x, int y, int width, int height,
                             float size, bool bold = false, AnchorStyles anchor = Wide)
        {
            label.Text = text;
            label.UseMnemonic = false;
            label.AutoEllipsis = true;
            label.Font = new Font(Font.FontFamily, size, bold ? FontStyle.Bold : FontStyle.Regular);
            label.TextAlign = ContentAlignment.MiddleLeft;
            label.ForeColor = bold ? Ink : Muted;
            Place(parent, label, x, y, width, height, anchor);
        }

        private void ActionButton(Control parent, Button button, string text, int x, int y, int width,
                                  EventHandler click, bool primary = false)
        {
            button.Text = text;
            button.Click += click;
            button.Cursor = Cursors.Hand;
            button.FlatStyle = FlatStyle.Flat;
            button.FlatAppearance.BorderSize = 0;
            button.BackColor = primary ? Accent : Color.FromArgb(235, 237, 255);
            button.ForeColor = primary ? Color.White : Accent;
            Place(parent, button, x, y, width, 36, RightTop);
        }

        private MainForm()
        {
            Icon = System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            Text = "AgentGate  ·  本地代码复查";
            StartPosition = FormStartPosition.CenterScreen;
            AutoScaleMode = AutoScaleMode.None;
            Font = new Font("Microsoft YaHei UI", 10f);
            BackColor = Color.FromArgb(244, 246, 251);
            ForeColor = Ink;
            using (var g = CreateGraphics()) scale = g.DpiX / 96f;
            var screen = Screen.FromControl(this).WorkingArea;
            MinimumSize = new Size(Math.Min(Px(764), screen.Width), Math.Min(Px(540), screen.Height));
            ClientSize = new Size(Math.Min(Px(864), screen.Width - Px(36)), Math.Min(Px(642), screen.Height - Px(62)));
            var canvas = new Panel { Dock = DockStyle.Fill, AutoScroll = true };
            Controls.Add(canvas);
            var content = new Panel { Size = new Size(Px(864), Px(642)), MinimumSize = new Size(Px(742), Px(488)) };
            var logo = new Panel();
            logo.Paint += PaintMark;
            Place(content, logo, 27, 21, 41, 45, LeftTop);
            Caption(content, new Label(), "AgentGate", 80, 13, 230, 34, 17, true, LeftTop);
            Caption(content, new Label(), "本地代码复查   /   C# · Python · Java · JS · TS", 81, 47, 346, 23, 9, false, LeftTop);
            Caption(content, environment, "检测环境中…", 456, 26, 266, 32, 9.5f, false, RightTop);
            environment.TextAlign = ContentAlignment.MiddleRight;
            ActionButton(content, refresh, "重新检测", 740, 24, 100, async (s, e) => await Run("status"));

            var project = new Panel { BackColor = Color.White };
            Place(content, project, 24, 88, 816, 158, Wide);
            Caption(project, new Label(), "01    选择 Git 仓库", 20, 14, 380, 34, 12, true);
            ActionButton(project, demo, "体验示例", 680, 14, 114, async (s, e) => await Run("demo"));
            Caption(project, new Label(), "选择或粘贴可信仓库的根目录。需要至少两次提交，只比较最近一次提交和它的第一父提交。",
                    20, 52, 775, 29, 9.5f);
            var field = new Panel { BackColor = BackColor };
            Place(project, field, 22, 96, 478, 38, Wide);
            repository.AccessibleName = "Git 仓库根目录";
            repository.BackColor = field.BackColor;
            repository.BorderStyle = BorderStyle.None;
            repository.TextChanged += (s, e) => { ResetReport(); UpdateActions(); };
            Place(field, repository, 10, 9, 458, 22, Wide);
            ActionButton(project, browse, "选择文件夹…", 510, 97, 120, ChooseFolder);
            ActionButton(project, replay, "检查最近一次提交", 640, 97, 154, async (s, e) => await Run("replay"), true);
            AcceptButton = replay;

            var output = new Panel { BackColor = Color.White };
            Place(content, output, 24, 262, 816, 277, Wide | AnchorStyles.Bottom);
            Caption(output, new Label(), "02    检查结果", 20, 14, 148, 36, 12, true, LeftTop);
            Caption(output, result, "", 175, 14, 450, 36, 10.5f, true);
            ActionButton(output, dashboard, "打开本地控制台", 642, 14, 152, async (s, e) => await Run("console"));
            report.AccessibleName = "静态检查覆盖与风险详情";
            report.ReadOnly = true;
            report.DetectUrls = false;
            report.BorderStyle = BorderStyle.None;
            report.BackColor = Color.White;
            report.ScrollBars = RichTextBoxScrollBars.Vertical;
            Place(output, report, 24, 68, 768, 188, Wide | AnchorStyles.Bottom);
            Caption(content, new Label(), "03    自动复查（可选） · 点击助手管理接入", 42, 551, 400, 36, 10, true,
                    AnchorStyles.Left | AnchorStyles.Bottom);
            ActionButton(content, claude, "Claude Code…", 536, 551, 146, async (s, e) => await Manage("claude", "Claude Code"));
            ActionButton(content, cursor, "Cursor…", 694, 551, 126, async (s, e) => await Manage("cursor", "Cursor"));
            claude.Anchor = cursor.Anchor = AnchorStyles.Right | AnchorStyles.Bottom;
            Caption(content, new Label(), "报告保存在本机。控制台在默认浏览器中打开，退出应用后关闭服务。请勿分享控制台地址。",
                    24, 595, 816, 35, 9, false, AnchorStyles.Left | AnchorStyles.Right | AnchorStyles.Bottom);
            canvas.Controls.Add(content);
            Action resize = () => content.Size = canvas.ClientSize;
            canvas.Resize += (s, e) => resize();
            resize();
            ResetReport();
            UpdateActions();
            Shown += async (s, e) => await Run("status");
            FormClosing += (s, e) => { if (changing) e.Cancel = true; };
            FormClosed += (s, e) => { closing = true; Stop(running); Stop(server); };
        }

        private void PaintMark(object sender, PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.ScaleTransform(scale, scale);
            using (var brush = new SolidBrush(Accent))
            using (var pen = new Pen(Color.White, 3.5f) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round })
            {
                g.FillPolygon(brush, new[] { new Point(20, 1), new Point(39, 8), new Point(38, 25),
                    new Point(32, 35), new Point(20, 43), new Point(8, 35), new Point(2, 25), new Point(1, 8) });
                g.DrawLines(pen, new[] { new Point(11, 21), new Point(18, 28), new Point(30, 14) });
            }
        }

        private void ChooseFolder(object sender, EventArgs e)
        {
            using (var dialog = new FolderBrowserDialog { Description = "选择可信的 Git 仓库根目录", ShowNewFolderButton = false })
                if (dialog.ShowDialog(this) == DialogResult.OK) repository.Text = dialog.SelectedPath;
        }

        private void UpdateActions()
        {
            claude.Enabled = cursor.Enabled = refresh.Enabled = browse.Enabled = dashboard.Enabled = !busy;
            demo.Enabled = !busy && gitReady;
            repository.ReadOnly = busy;
            replay.Enabled = !busy && gitReady && !string.IsNullOrWhiteSpace(repository.Text);
        }

        private void ShowResult(string title, Color color, string text)
        {
            result.Text = title;
            result.ForeColor = color;
            report.ForeColor = Ink;
            report.Text = text;
            report.Select(0, 0);
            report.ScrollToCaret();
        }

        private void ResetReport()
        {
            ShowResult("等待检查", Muted, "第一次使用？点击右上方的「体验示例」，或选择项目后点击「检查最近一次提交」。\n\n"
                + "这里会列出风险位置和各语言的检查方式。「仅路径」表示没有分析文件内容。\n\n"
                + "静态检查不包含未提交的修改，不运行项目测试。未命中规则不代表业务正确。");
            report.ForeColor = Muted;
        }

        private void ShowReport(Reply reply, bool example)
        {
            string title;
            Color color;
            switch (reply.result)
            {
                case "HIGH_RISK": title = "高风险"; color = Red; break;
                case "REVIEW": title = "需要复核"; color = Amber; break;
                case "NO_FINDINGS": title = "未命中规则"; color = Green; break;
                case "INCOMPLETE": title = "检查不完整"; color = Amber; break;
                default: throw new InvalidDataException();
            }
            var text = new StringBuilder();
            text.AppendLine("静态检查覆盖：" + (reply.coverage ?? "未记录"));
            text.AppendLine(reply.message);
            foreach (var item in reply.findings ?? new string[0]) text.AppendLine().AppendLine(item);
            text.AppendLine().Append("本次未运行测试。仅路径表示未分析文件内容；未命中规则不代表业务正确。");
            ShowResult((example ? "示例  ·  " : "") + title + (string.IsNullOrEmpty(reply.commit) ? "" : "   /   " + reply.commit), color, text.ToString());
        }

        private string RepositoryArgument()
        {
            string path = repository.Text.Trim().Trim('"');
            if (!Regex.IsMatch(path, @"^[a-zA-Z]:[\\/]") || path.IndexOfAny(Path.GetInvalidPathChars()) >= 0 || path.Contains("\""))
            {
                ShowResult("请选择仓库", Amber, "请使用本机磁盘上的完整文件夹路径，例如 D:\\Projects\\Shop。");
                return null;
            }
            // Windows doubles trailing backslashes immediately before a closing quote.
            return " \"" + path + new string('\\', path.Length - path.TrimEnd('\\').Length) + "\"";
        }

        private async Task Manage(string tool, string name)
        {
            if (busy || closing) return;
            busy = true;
            UpdateActions();
            string prefix = "-ISB -X utf8 bridge.py assistant " + tool + " ";
            try
            {
                var state = await Request(prefix + "status", false, 15000);
                if (closing) return;
                if (!state.ok) { MessageBox.Show(this, state.message, name); return; }
                string argument = state.installed ? "" : RepositoryArgument();
                if (argument == null) return;
                string question = state.installed
                    ? "确认解除接入？仅移除本应用登记的两条 Hooks，保留备份和报告。\n\n" + state.repo
                    : "确认接入所选的可信仓库？\n" + repository.Text + "\n\n将备份并更新助手用户级配置。Hooks 在各项目触发，仅为指定仓库记录指纹和报告。不保存提示词，不运行测试。备份可能含敏感配置。卸载前须先解除接入。";
                if (MessageBox.Show(this, question, name + " · 自动复查预览", MessageBoxButtons.YesNo,
                        MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
                changing = true;
                var reply = await Request(prefix + (state.installed ? "disconnect" : "connect" + argument), false, 45000);
                MessageBox.Show(this, reply.message, name);
            }
            catch (Exception) { if (!closing) MessageBox.Show(this, "请核对助手配置、Git 与本机安装路径。", name); }
            finally { busy = changing = false; if (!closing) UpdateActions(); }
        }

        private async Task Run(string operation)
        {
            if (busy || closing) return;
            busy = true;
            UpdateActions();
            bool status = operation == "status", console = operation == "console";
            try
            {
                if (console && server != null && !server.HasExited)
                {
                    OpenBrowser();
                    return;
                }
                string arguments = "-ISB -X utf8 bridge.py " + operation;
                if (operation == "replay")
                {
                    var argument = RepositoryArgument();
                    if (argument == null) return;
                    arguments += argument;
                }
                if (status) environment.Text = "正在检测 Git…";
                else if (!console) ShowResult("正在检查…", Accent, "正在比较文件变化，请稍候。");
                Reply reply = await Request(arguments, console, (status || console) ? 15000 : 120000);
                if (closing) return;
                if (status)
                {
                    gitReady = reply.ok && reply.git;
                    environment.Text = !reply.ok ? "环境检测失败" : gitReady ? "Git 可用" : "未检测到 Git，请安装后重启";
                    environment.ForeColor = gitReady ? Green : Amber;
                    if (!reply.ok) ShowResult("环境检测失败", Red, reply.message ?? "请确认安装文件完整后重试。");
                    else if (!gitReady) ShowResult("需要 Git", Amber, reply.message ?? "请安装 Git for Windows 并重新启动 AgentGate。");
                    else ResetReport();
                }
                else if (!reply.ok)
                {
                    if (console) MessageBox.Show(this, reply.message ?? "控制台启动失败。", Text);
                    else ShowResult("检查未完成", Amber, reply.message ?? "请检查 Git 仓库和文件权限。");
                }
                else if (console) OpenBrowser();
                else ShowReport(reply, operation == "demo");
            }
            catch (Exception ex)
            {
                if (closing) return;
                if (status) { gitReady = false; environment.Text = "环境检测失败"; environment.ForeColor = Red; }
                var hint = ex is TimeoutException ? "操作超时，请稍后重试。" : "请确认安装完整、Git 可用，或重新安装后重试。";
                if (console) MessageBox.Show(this, "无法打开本地控制台。请检查默认浏览器和安装文件。", Text);
                else ShowResult("操作未完成", Red, hint);
            }
            finally
            {
                busy = false;
                if (!closing) UpdateActions();
            }
        }

        private async Task<Reply> Request(string arguments, bool console, int timeout)
        {
            var root = AppDomain.CurrentDomain.BaseDirectory;
            var info = new ProcessStartInfo(Path.Combine(root, "python", "python.exe"), arguments)
            {
                WorkingDirectory = root, UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardOutput = true, StandardOutputEncoding = Encoding.UTF8,
                RedirectStandardError = true, StandardErrorEncoding = Encoding.UTF8
            };
            var process = new Process { StartInfo = info };
            running = process;
            try
            {
                process.Start();
                process.BeginErrorReadLine(); // Drain stderr without displaying source paths or diagnostics.
                var read = process.StandardOutput.ReadLineAsync();
                if (await Task.WhenAny(read, Task.Delay(timeout)) != read) throw new TimeoutException();
                var line = await read;
                if (closing || string.IsNullOrWhiteSpace(line)) throw new InvalidDataException();
                var reply = new JavaScriptSerializer().Deserialize<Reply>(line);
                if (reply == null) throw new InvalidDataException();
                if (console && reply.ok)
                {
                    if (!Regex.IsMatch(reply.url ?? "", @"\Ahttp://127\.0\.0\.1:[1-9][0-9]{0,4}/[A-Za-z0-9_-]+/\z")
                        || !Uri.IsWellFormedUriString(reply.url, UriKind.Absolute)) throw new InvalidDataException();
                    Stop(server);
                    server = process;
                    serverUrl = reply.url;
                    running = null;
                }
                else
                {
                    // Give the short-lived worker time to close the output pipe and exit normally.
                    if (!await Task.Run(() => process.WaitForExit(3000))) throw new TimeoutException();
                    if (reply.ok && process.ExitCode != 0) throw new InvalidDataException();
                }
                return reply;
            }
            finally
            {
                if (running != null) { Stop(running); running = null; }
            }
        }

        private void OpenBrowser()
        {
            using (Process.Start(new ProcessStartInfo(serverUrl) { UseShellExecute = true })) { }
        }

        private static void Stop(Process process)
        {
            if (process == null) return;
            try { if (!process.HasExited) process.Kill(); }
            catch (InvalidOperationException) { }
            catch (System.ComponentModel.Win32Exception) { }
            finally { process.Dispose(); }
        }
    }
}
