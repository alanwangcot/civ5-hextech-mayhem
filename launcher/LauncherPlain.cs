using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Windows.Forms;

namespace ChmLauncher
{
    // The small native window. Players see it when Microsoft's WebView2 is missing or broken.
    // Updating, launching and reporting a problem work here too, and so do links from the website.
    internal sealed partial class Launcher
    {
        private const string WebViewInstaller = "https://go.microsoft.com/fwlink/p/?LinkId=2124703";
        private readonly Label status = new Label();
        private readonly ToolTip tips = new ToolTip();
        private readonly Button play = new LauncherButton();
        private readonly Dictionary<Label, string> homeLabels = new Dictionary<Label, string>();
        private Label wordmark;
        private readonly Font englishWordmark = Brand.Type(21, true);
        private Font chineseWordmark;
        private bool askingReport;

        /// <param name="problem">What went wrong with WebView2, or null when it is not installed.</param>
        private void CreatePlain(string problem = null)
        {
            MinimumSize = new Size(912, 560);
            ClientSize = new Size(940, 560);
            var window = Grid(2, 1);
            window.ColumnStyles[0].Width = 36;
            window.ColumnStyles[1].Width = 64;
            window.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            Controls.Add(window);
            window.Controls.Add(CreateCampaign(), 0, 0);
            var body = Grid(1, 10);
            body.Padding = new Padding(30, 22, 30, 18);
            foreach (int height in new[] { 43, 64, 46, 8, 38, 56, 44, 44, 44 })
                body.RowStyles.Add(new RowStyle(SizeType.Absolute, height));
            body.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            window.Controls.Add(body, 1, 0);

            body.Controls.Add(HomeCaption("需要 WebView2", 20, Brand.Text, true), 0, 0);
            body.Controls.Add(HomeCaption(problem == null
                ? "启动器的完整界面使用微软的 WebView2。请安装它，然后重新打开启动器。下面的功能现在就能使用。"
                : "WebView2 无法运行，所以启动器显示不了完整界面。请重新安装它，然后重新打开启动器。下面的功能现在就能使用。",
                10, Brand.Text), 0, 1);
            var buttons = new Dictionary<Button, string>();
            var labels = new Dictionary<Button, string>();
            Func<string, string, Button> add = (command, label) => {
                var made = new LauncherButton { Dock = DockStyle.Fill, Margin = new Padding(0, 4, 8, 4) };
                Brand.StyleButton(made, foreground: label == null ? (Color?)null : Brand.Text);
                buttons.Add(made, command);
                labels.Add(made, label);
                made.Click += delegate { Command(command); };
                return made;
            };
            Func<Button[], Control> row = made => {
                var line = Grid(made.Length, 1);
                line.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
                for (int i = 0; i < made.Length; i++)
                    line.Controls.Add(made[i], i, 0);
                return line;
            };
            var install = new LauncherButton { Dock = DockStyle.Fill, Margin = new Padding(0, 4, 8, 4) };
            var reopen = new LauncherButton { Dock = DockStyle.Fill, Margin = new Padding(0, 4, 8, 4) };
            Brand.StyleButton(install, foreground: Brand.Aqua);
            Brand.StyleButton(reopen, foreground: Brand.Aqua);
            install.Click += delegate { Browse(WebViewInstaller, "无法打开下载页面。{0}"); };
            reopen.Click += delegate {
                if (busy) return;
                Process.Start(Application.ExecutablePath, LauncherUpdate.RestartArgument).Dispose();
                Close();
            };
            tips.SetToolTip(install, problem);
            body.Controls.Add(row(new[] { install, reopen, add("website", "打开对战网站") }), 0, 2);
            var versions = Brand.Caption("", 9.5F, Brand.Muted);
            body.Controls.Add(versions, 0, 4);

            Brand.StyleButton(play, true);
            play.Dock = DockStyle.Fill;
            play.Margin = new Padding(0, 6, 8, 6);
            play.Click += delegate { Command("play"); };
            buttons.Add(play, "play");
            var actions = Grid(2, 1);
            actions.ColumnStyles[0].Width = 62;
            actions.ColumnStyles[1].Width = 38;
            actions.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            actions.Controls.Add(play, 0, 0);
#if CHM_ROOMS && !CHM_DEV
            var update = add("update", "安装或更新");
#else
            var update = add("update", "仅更新模组");
#endif
            update.Margin = new Padding(0, 6, 8, 6);
            actions.Controls.Add(update, 1, 0);
            body.Controls.Add(actions, 0, 5);
            var restart = add("restart", null);
            var retry = add("retry", "重试发送报告");
            body.Controls.Add(row(new[] { add("check", "检查更新"), add("report", "报告问题"), add("folder", "更改游戏目录") }), 0, 6);
            var hangs = new CheckBox { Dock = DockStyle.Fill, ForeColor = Brand.Text, AutoCheck = false };
            hangs.Click += delegate { Command("hangs", null, !state.hangs); };
            var options = row(new[] { restart, retry });
            var settingsRow = Grid(2, 1);
            settingsRow.ColumnStyles[0].Width = 62;
            settingsRow.ColumnStyles[1].Width = 38;
            settingsRow.Controls.Add(options, 0, 0);
            settingsRow.Controls.Add(hangs, 1, 0);
            body.Controls.Add(settingsRow, 0, 7);
            status.Dock = DockStyle.Fill;
            status.TextAlign = ContentAlignment.MiddleLeft;
            status.AutoEllipsis = true;
            status.UseMnemonic = false;
#if CHM_ROOMS
            body.Controls.Add(row(new[] { add("mod-stock", "原版界面 ZIP"), add("mod-eui", "EUI ZIP"), add("mod-restore", "恢复原来的 Mod") }), 0, 8);
#endif
            body.Controls.Add(status, 0, 9);
            AcceptButton = play;

            show = delegate {
                Text = Locale.Text(Brand.Name);
                foreach (var label in homeLabels)
                    label.Key.Text = Locale.Text(label.Value);
                wordmark.Font = Locale.Language == Locale.English ? englishWordmark : chineseWordmark;
                foreach (var entry in labels)
                    if (entry.Value != null) entry.Key.Text = Locale.Text(entry.Value);
                foreach (var entry in buttons)
                    entry.Key.Enabled = state.can.Contains(entry.Value);
                install.Text = Locale.Text("安装 WebView2");
                reopen.Text = Locale.Text("重新打开启动器");
                play.Text = state.play;
                restart.Visible = state.update != null;
                restart.Text = Locale.Text("重启更新 {0}", state.update);
                retry.Visible = state.retry;
                hangs.Enabled = state.can.Contains("hangs");
                hangs.Text = Locale.Text("自动发送卡死转储");
                hangs.Checked = state.hangs;
                versions.Text = Locale.Text("本机已装") + "  " + (state.installed ?? Locale.Text("未安装")) + "      " +
                    Locale.Text("最新发布") + "  " + (state.latest ?? "—");
                tips.SetToolTip(versions, state.installedId + Environment.NewLine + state.latestId);
                status.Text = state.status;
                status.ForeColor = state.problem ? Brand.Rose : Brand.Text;
                tips.SetToolTip(status, state.status);
                if (state.report != null && !busy && !askingReport)
                {
                    askingReport = true;
                    BeginInvoke((Action)AskReport);
                }
            };
        }

        private void AskReport()
        {
            using (var dialog = new ReportDialog(report))
            {
                dialog.Export = delegate {
                    SaveReport(dialog.Steps, dialog.IncludeDump);
                    return report == null;
                };
                bool send = dialog.ShowDialog(this) == DialogResult.OK;
                askingReport = false;
                if (send)
                    Command("report-send", dialog.Steps, dialog.IncludeDump);
                else if (report != null)
                    CloseReport();
            }
        }

        private Control CreateCampaign()
        {
            var panel = new CampaignArt { Dock = DockStyle.Fill, Margin = Padding.Empty, Padding = new Padding(30) };
            var mark = Grid(1, 4);
            mark.AutoSize = true;
            mark.AutoSizeMode = AutoSizeMode.GrowAndShrink;
            mark.Dock = DockStyle.Top;
            foreach (int height in new[] { 57, 63, 25, 26 })
                mark.RowStyles.Add(new RowStyle(SizeType.Absolute, height));
            var emblem = new PictureBox {
                Image = Brand.WindowIcon.ToBitmap(), SizeMode = PictureBoxSizeMode.Zoom, BackColor = Color.Transparent,
                Anchor = AnchorStyles.Left | AnchorStyles.Top, Size = new Size(54, 54), Margin = Padding.Empty,
                AccessibleName = "海斗水晶徽记"
            };
            mark.Controls.Add(emblem, 0, 0);
            wordmark = HomeCaption("文明海斗", 31, Brand.Text, true);
            chineseWordmark = wordmark.Font;
            mark.Controls.Add(wordmark, 0, 1);
            mark.Controls.Add(HomeCaption("文明 V 联机模组", 10, Brand.Muted), 0, 2);
            mark.BackColor = Color.Transparent;
            panel.Controls.Add(mark);
            return panel;
        }

        private Label HomeCaption(string key, float size, Color color, bool bold = false)
        {
            var label = Brand.Caption("", size, color, bold);
            homeLabels.Add(label, key);
            return label;
        }

        private static TableLayoutPanel Grid(int columns, int rows)
        {
            var grid = new TableLayoutPanel {
                Dock = DockStyle.Fill, ColumnCount = columns, RowCount = rows, Margin = Padding.Empty
            };
            for (int i = 0; i < columns; i++)
                grid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100F / columns));
            return grid;
        }
    }

    internal sealed class ReportDialog : Form
    {
        private readonly CheckBox includeDump = new CheckBox {
            Text = Locale.Text("附带崩溃转储（可能含有游戏运行时的内存数据）"), AutoSize = true
        };
        public bool IncludeDump { get { return includeDump.Checked; } }
        private readonly TextBox steps = new TextBox {
            Multiline = true, MaxLength = 4000, Dock = DockStyle.Fill, ScrollBars = ScrollBars.Vertical
        };
        public string Steps { get { return steps.Text; } }
        /// <summary>Save the report to a file of the player's choice. True closes this window.</summary>
        public Func<bool> Export;

        public ReportDialog(BugReport report)
        {
            Text = Locale.Text("报告问题");
            StartPosition = FormStartPosition.CenterParent;
            Brand.StyleWindow(this);
            MinimumSize = new Size(565, 470);
            ClientSize = new Size(605, 500);
            var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 6,
                Padding = new Padding(22, 18, 22, 16) };
            layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            layout.RowStyles.Add(new RowStyle(SizeType.Percent, 75));
            layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            layout.RowStyles.Add(new RowStyle(SizeType.Percent, 25));
            layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            layout.Controls.Add(new Label { Text = report.Summary, AutoSize = true, MaximumSize = new Size(505, 0),
                ForeColor = Brand.Muted, Margin = new Padding(3, 2, 3, 12) }, 0, 0);
            includeDump.Checked = report.HasDump;
            includeDump.Visible = report.HasDump;
            includeDump.ForeColor = Brand.Text;
            layout.Controls.Add(includeDump, 0, 1);
            var preview = new TextBox { Text = report.Preview, Dock = DockStyle.Fill, Multiline = true,
                ReadOnly = true, ScrollBars = ScrollBars.Both, WordWrap = false, BorderStyle = BorderStyle.FixedSingle,
                BackColor = Brand.Panel, ForeColor = Brand.Text };
            layout.Controls.Add(preview, 0, 2);
            layout.Controls.Add(new Label { Text = Locale.Text("补充复现步骤（可选）"), AutoSize = true,
                ForeColor = Brand.Muted, Margin = new Padding(3, 12, 3, 4) }, 0, 3);
            steps.BackColor = Brand.Panel;
            steps.ForeColor = Brand.Text;
            steps.BorderStyle = BorderStyle.FixedSingle;
            layout.Controls.Add(steps, 0, 4);
            var buttons = new FlowLayoutPanel { AutoSize = true, FlowDirection = FlowDirection.RightToLeft,
                Dock = DockStyle.Fill, WrapContents = false, Margin = new Padding(0, 10, 0, 0) };
            var send = new Button { Text = Locale.Text("发送给维护者"), AutoSize = true, DialogResult = DialogResult.OK };
            var cancel = new Button { Text = Locale.Text("取消"), AutoSize = true, DialogResult = DialogResult.Cancel };
            var export = new Button { Text = Locale.Text("导出 ZIP"), AutoSize = true };
            Brand.StyleButton(send, true);
            Brand.StyleButton(cancel);
            Brand.StyleButton(export);
            send.Size = new Size(144, 40);
            cancel.Size = new Size(76, 40);
            export.Size = new Size(96, 40);
            export.Click += delegate {
                if (Export())
                    DialogResult = DialogResult.Cancel;
            };
            buttons.Controls.AddRange(new Control[] { send, export, cancel });
            layout.Controls.Add(buttons, 0, 5);
            Controls.Add(layout);
            CancelButton = cancel;
        }
    }
}
