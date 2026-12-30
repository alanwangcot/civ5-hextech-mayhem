// Copyright (c) 2026 Alan Wang
// The private player build uses the launcher’s window, language and Steam checks.
// It never reads a release feed or updates an installed game.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace ChmLauncher
{
    internal sealed partial class Launcher
    {
        [STAThread]
        private static int Main(string[] args)
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Settings.LoadHelperLanguage();
            using (var single = new Mutex(false, @"Local\CHM.PrivateServerPlay"))
            {
                if (!Program.EnterLauncherMutex(single, 0))
                {
                    MessageBox.Show(Locale.Text("启动器已经打开。"), Locale.Text(Brand.Name));
                    return 1;
                }
                try { Application.Run(new Launcher(args.Length == 1 ? args[0] : null)); }
                finally { single.ReleaseMutex(); }
            }
            return 0;
        }

        private Launcher(string invitation)
        {
            StartPosition = FormStartPosition.CenterScreen;
            Brand.StyleWindow(this);
            Text = Locale.Text(Brand.Name);
            MaximizeBox = false;
            FormBorderStyle = FormBorderStyle.FixedSingle;
            ClientSize = new Size(808, 350);
            var window = Grid(2, 1);
            window.ColumnStyles[0].Width = 40;
            window.ColumnStyles[1].Width = 60;
            window.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            Controls.Add(window);
            window.Controls.Add(CreateCampaign(), 0, 0);
            foreach (var entry in homeLabels) entry.Key.Text = Locale.Text(entry.Value);
            if (Locale.Language == Locale.English) wordmark.Font = englishWordmark;
            var body = Grid(1, 6);
            body.Padding = new Padding(31, 20, 31, 18);
            foreach (int height in new[] { 27, 55, 64, 62, 56 })
                body.RowStyles.Add(new RowStyle(SizeType.Absolute, height));
            body.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            window.Controls.Add(body, 1, 0);
            body.Controls.Add(Brand.Caption(Locale.CardText("私人測試", "PRIVATE PLAYTEST"), 9, Brand.Aqua, true), 0, 0);
            body.Controls.Add(Brand.Caption(Locale.CardText("加入伺服器對局", "Join a server game"), 21, Brand.Text, true), 0, 1);
            body.Controls.Add(Brand.Caption(Locale.CardText(
                "選擇你的邀請檔案啟動《文明 5》。進入多人模式，選擇「加入文明海斗伺服器」。",
                "Open your invitation to start Civ V. In the game, choose Multiplayer and then Join CHM Server."),
                10, Brand.Text), 0, 2);
            Brand.StyleButton(play, true);
            play.Dock = DockStyle.Fill;
            play.Margin = new Padding(0, 8, 0, 6);
            play.Text = Locale.CardText("開啟邀請檔案", "Open invitation");
            body.Controls.Add(play, 0, 3);
            status.Dock = DockStyle.Fill;
            status.ForeColor = Brand.Aqua;
            status.TextAlign = ContentAlignment.MiddleLeft;
            status.UseMnemonic = false;
            body.Controls.Add(status, 0, 4);
            body.Controls.Add(Brand.Caption(Locale.CardText(
                "邀請檔案可讓你重新加入同一席位。請妥善保管。",
                "Keep your .chmjoin file private. It lets you return to your seat."), 9, Brand.Muted), 0, 5);
            AcceptButton = play;
            play.Click += async delegate {
                using (var open = new OpenFileDialog { Filter = "CHM (*.chmjoin)|*.chmjoin", RestoreDirectory = true })
                    if (open.ShowDialog(this) == DialogResult.OK) await PlayInvitation(open.FileName);
            };
            if (invitation != null) Shown += async delegate { await PlayInvitation(invitation); };
            FormClosing += delegate(object sender, FormClosingEventArgs args) {
                if (!busy || args.CloseReason != CloseReason.UserClosing) return;
                args.Cancel = true;
                WindowState = FormWindowState.Minimized;
            };
            Disposed += delegate {
                englishWordmark.Dispose();
                chineseWordmark.Dispose();
                tips.Dispose();
            };
        }

        private async Task PlayInvitation(string path)
        {
            busy = true;
            play.Enabled = false;
            status.ForeColor = Brand.Aqua;
            status.Text = Locale.CardText("正在連接伺服器…", "Connecting to the server…");
            MatchInvitation invite = null;
            try
            {
                string root = AppDomain.CurrentDomain.BaseDirectory;
                string gameRoot = Path.Combine(root, "game");
                if (!File.Exists(Path.Combine(gameRoot, "Assets", "DLC", "HextechMayhem", "FrontEnd", "CHMJoinFile.lua")))
                    throw new JoinFailure(Locale.CardText(
                        "找不到測試版遊戲資料夾。", "The private game folder is missing."));
                using (var running = Steam.GameProcess(gameRoot))
                    if (running != null) throw new JoinFailure(Locale.CardText("請先退出《文明 5》，再開啟邀請檔案。",
                        "Exit Civ V before opening your invitation."));
                // This copy starts outside Steam, but still needs its license check.
                if (Process.GetProcessesByName("steam").Length == 0)
                    throw new JoinFailure(Locale.CardText("請先啟動並登入 Steam，再開啟邀請檔案。",
                        "Start Steam and sign in before opening your invitation."));
                invite = MatchInvitation.Read(File.ReadAllText(path));
                using (var session = await Task.Run(() => new AssignedGame(gameRoot, null, invite, "CHM-Network.exe")))
                using (var game = session.StartGame(Path.Combine(root, "profile")))
                {
                    session.Bind(game);
                    status.Text = Locale.CardText("已連接。請在遊戲中加入對局。", "Connected. Join from the Multiplayer menu in Civ V.");
                    WindowState = FormWindowState.Minimized;
                    var events = Task.Run(() => { while (session.ReadEvent() != null && !session.Finished) {} });
                    var closed = Task.Run((Action)game.WaitForExit);
                    await Task.WhenAny(events, closed);
                    if (session.Finished) status.Text = AssignedGame.FinishedMessage;
                    else if (!game.HasExited)
                    {
                        // The game belongs to the player. Do not kill it on network loss.
                        status.ForeColor = Brand.Gold;
                        status.Text = events.Status == TaskStatus.RanToCompletion && session.ExitCode == 0
                            ? Locale.CardText("已離開對局。請退出《文明 5》，再開啟原邀請檔案。",
                                "You left the match. Exit Civ V and reopen your invitation to rejoin.")
                            : Locale.CardText("連線中斷。請退出遊戲，再開啟原邀請檔案。",
                                "Connection lost. Exit Civ V and reopen the same invitation.");
                        WindowState = FormWindowState.Normal;
                    }
                    await closed;
                    await Task.Run((Action)session.Stop);
                    await events;
                    if (session.ExitCode != 0) throw new JoinFailure(Locale.CardText(
                        "連線中斷。請使用原邀請檔案重新加入。", "Connection lost. Reopen your invitation to rejoin."));
                    status.Text = session.Finished ? AssignedGame.FinishedMessage : Locale.CardText("已退出遊戲。", "Game closed.");
                }
            }
            catch (Exception error)
            {
                status.ForeColor = Brand.Gold;
                var failure = error as JoinFailure;
                if (failure != null) status.Text = failure.Message;
                else if (invite == null) status.Text = Locale.CardText("無法開啟邀請檔案。請選擇有效的 .chmjoin 檔案。",
                    "Could not open this invitation. Choose a valid .chmjoin file.");
                else status.Text = Locale.CardText("無法啟動對局。請檢查測試版遊戲資料夾。",
                    "Could not start the match. Check the private game folder.");
            }
            finally
            {
                busy = false;
                play.Enabled = true;
                WindowState = FormWindowState.Normal;
            }
        }
    }
}
