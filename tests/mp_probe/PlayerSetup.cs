// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace ChmLauncher
{
    internal sealed class PlayerSetup : Form
    {
        private readonly TextBox game = new TextBox(), home = new TextBox();
        private readonly Button action = new LauncherButton();
        private readonly Label status = Brand.Caption("", 10, Brand.Aqua);
        private bool busy;

        private static string T(string chinese, string english) { return Locale.CardText(chinese, english); }

        [STAThread]
        private static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            if (CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "zh" && Locale.Language == Locale.English)
                Locale.Select(Locale.Traditional);
            Application.Run(new PlayerSetup());
        }

        private PlayerSetup()
        {
            Brand.StyleWindow(this);
            Text = T("文明海斗私人測試", "CHM private playtest");
            StartPosition = FormStartPosition.CenterScreen;
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            ClientSize = new Size(680, 414);
            var body = new TableLayoutPanel { Dock = DockStyle.Fill, Padding = new Padding(26, 14, 26, 20),
                ColumnCount = 2, RowCount = 8 };
            body.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            body.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 108));
            foreach (int height in new[] { 50, 54, 31, 42, 31, 42, 74, 56 })
                body.RowStyles.Add(new RowStyle(SizeType.Absolute, height));
            Controls.Add(body);
            body.Controls.Add(Brand.Caption(T("設定私人對局", "Set up your private player"), 19, Brand.Text, true), 0, 0);
            body.Controls.Add(Brand.Caption(T(
                "先用 DirectX 11 啟動一次《文明 5》並退出。首次安裝需要約 9 GiB 空間，請選擇 Steam 及安裝包以外的空資料夾。",
                "Start Civ V in DirectX 11 once, then close it. For a new player, choose an empty folder outside Steam and this kit with about 9 GiB free."), 10, Brand.Muted), 0, 1);
            AddFolder(body, 2, game, T("《文明 5》安裝資料夾（唯讀）", "Civilization V folder (read only)"));
            AddFolder(body, 4, home, T("私人對局資料夾", "Private player folder"));
            body.Controls.Add(status, 0, 6);
            Brand.StyleButton(action, true);
            action.Dock = DockStyle.Fill;
            body.Controls.Add(action, 0, 7);
            foreach (int row in new[] { 0, 1, 6, 7 }) body.SetColumnSpan(body.GetControlFromPosition(0, row), 2);
            AcceptButton = action;
            home.TextChanged += delegate {
                bool refresh = Existing(home.Text);
                action.Text = refresh ? T("更新玩家程式", "Refresh player") : T("安裝玩家程式", "Install player");
                status.Text = refresh ? T("保留現有遊戲與設定，僅更新啟動器與模組。",
                    "Refresh keeps your game and profile and updates the launcher and mod.")
                    : T("如需更新，請選擇含有 CHM-Play.exe 的資料夾。",
                        "To update, choose the existing player folder containing CHM-Play.exe.");
            };
            home.Text = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "CHM-Private-Player");
            try { game.Text = Steam.GameDirectories().FirstOrDefault(); }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
            bool ready = false;
            action.Click += async delegate {
                if (ready)
                {
                    if (Directory.Exists(home.Text)) Process.Start(home.Text);
                    return;
                }
                if (String.IsNullOrWhiteSpace(game.Text) || String.IsNullOrWhiteSpace(home.Text))
                {
                    status.Text = T("請選擇遊戲與玩家資料夾。", "Choose both the game and player folders.");
                    return;
                }
                var source = game.Text.Trim().Trim('"');
                var target = home.Text.Trim().Trim('"');
                busy = true;
                body.Enabled = false;
                status.Text = T("正在準備遊戲，可能需要幾分鐘。", "Preparing the game. This can take several minutes.");
                string error;
                try { error = await Task.Run(() => Install(source, target)); }
                catch (Exception e) { error = e.Message; }
                busy = false;
                body.Enabled = true;
                if (error != null)
                {
                    status.Text = T("安裝未完成。請修正後再試。", "Setup did not finish. Check the problem and try again.");
                    MessageBox.Show(this, error, Text, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    return;
                }
                ready = true;
                home.Text = target;
                foreach (Control control in body.Controls)
                    if (control is TextBox || control is Button && control != action) control.Enabled = false;
                status.Text = T("已完成。開啟 CHM-Play.exe 並選擇邀請檔案。",
                    "Ready. Open CHM-Play.exe and choose your invitation.");
                action.Text = T("開啟玩家資料夾", "Open player folder");
            };
            FormClosing += delegate(object sender, FormClosingEventArgs e) {
                if (busy && e.CloseReason == CloseReason.UserClosing) e.Cancel = true;
            };
        }

        private void AddFolder(TableLayoutPanel body, int row, TextBox field, string caption)
        {
            body.Controls.Add(Brand.Caption(caption, 10, Brand.Text, true), 0, row);
            field.Anchor = AnchorStyles.Left | AnchorStyles.Right;
            field.Margin = new Padding(0, 0, 12, 0);
            body.Controls.Add(field, 0, row + 1);
            var choose = new Button { Dock = DockStyle.Fill, Text = T("瀏覽…", "Browse…") };
            Brand.StyleButton(choose);
            body.Controls.Add(choose, 1, row + 1);
            choose.Click += delegate {
                using (var pick = new FolderBrowserDialog { Description = caption, SelectedPath = field.Text,
                    ShowNewFolderButton = field == home })
                    if (pick.ShowDialog(this) == DialogResult.OK) field.Text = pick.SelectedPath;
            };
        }

        private static bool Existing(string path)
        {
            return File.Exists(path.Trim().Trim('"') + @"\CHM-Play.exe");
        }

        // Leave all destination checks, game copying and refresh rules to setup.py.
        private static string Install(string source, string target)
        {
            string folder = Path.GetDirectoryName(typeof(PlayerSetup).Assembly.Location);
            if (!File.Exists(Path.Combine(folder, "setup.py")) ||
                !File.Exists(Path.Combine(folder, "Player", "CHM-Play.exe")))
                return T("請先完整解壓縮私人測試包。", "Extract the entire private kit before running setup.");
            if (!Path.IsPathRooted(source) || !Path.IsPathRooted(target))
                return T("請選擇兩個完整路徑。", "Browse to both folders or enter their full paths.");
            string python = Path.Combine(folder, "Runtime", "python.exe");
            string incomplete = T("請在 64 位元 Windows 上將整個安裝包重新解壓縮至新資料夾。",
                "On 64-bit Windows, extract the entire kit again into a new folder.");
            if (!Environment.Is64BitOperatingSystem || !File.Exists(python)) return incomplete;
            var info = new ProcessStartInfo(python, "-I -B -X utf8 -c \"import numpy\"") {
                WorkingDirectory = folder, CreateNoWindow = true, UseShellExecute = false,
                RedirectStandardError = true, StandardErrorEncoding = Encoding.UTF8
            };
            try { if (Run(info) != null) return incomplete; }
            catch (Win32Exception) { return incomplete; }
            // A final dot also keeps a pasted trailing backslash away from the closing quote.
            info.Arguments = "-I -B -X utf8 setup.py --game \"" + Path.Combine(Path.GetFullPath(source), ".") +
                "\" --home \"" + Path.Combine(Path.GetFullPath(target), ".") + "\"" + (Existing(target) ? " --refresh" : "");
            return Run(info);
        }

        private static string Run(ProcessStartInfo info)
        {
            using (var process = Process.Start(info))
            {
                string error = process.StandardError.ReadToEnd();
                process.WaitForExit();
                if (process.ExitCode == 0) return null;
                return String.IsNullOrWhiteSpace(error) ? T("請確認已完整解壓縮並檢查資料夾權限。",
                    "Check that the kit is fully extracted and the player folder is writable.") :
                    error.Trim().Split('\n').Last().Replace("setup.py: error: ", "");
            }
        }
    }
}
