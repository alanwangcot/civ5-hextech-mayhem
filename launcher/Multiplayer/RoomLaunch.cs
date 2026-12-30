// Copyright (c) 2026 Alan Wang
// Rooms, drafts and results are on the website. The launcher only installs the
// current mod, starts Civ V and follows the room the player opened there.
using System;
using System.IO;
using System.Net;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace ChmLauncher
{
    internal sealed partial class Launcher
    {
        private RoomPlay room;
        private NotifyIcon tray;
        private bool leaving;  // The player closed the window during a match.

        private async void ReceiveRooms(string code)
        {
            try { RoomLink.Register(Application.ExecutablePath); }
            catch (UnauthorizedAccessException) { SetStatus("无法登记网站链接。请检查 Windows 权限。"); }
            RoomLink.Listen(opened => {
                try
                {
                    BeginInvoke((Action)async delegate {
                        if (opened == null) ShowAgain();
                        else await OpenRoom(opened);
                    });
                }
                catch (InvalidOperationException) {}  // The window has just closed.
            });
            if (code != null) await OpenRoom(code);
        }

        // The match is connected through this launcher, so closing the window only hides it.
        // It closes by itself once Civ V has exited and the player's mods are back.
        private void StayForMatch()
        {
            leaving = true;
            if (tray == null)
            {
                tray = new NotifyIcon { Icon = Icon, Text = Locale.Text(Brand.Name) };
                tray.Click += delegate { ShowAgain(); };
                Disposed += delegate { tray.Dispose(); };
            }
            tray.Visible = true;
            Hide();
            tray.ShowBalloonTip(10000, Locale.Text(Brand.Name),
                Locale.Text("对局通过启动器连接，所以它会留在后台。退出文明 5 后，它会恢复你原来的 Mod，然后自动关闭。"), ToolTipIcon.Info);
        }

        private void ShowAgain()
        {
            leaving = false;
            if (tray != null) tray.Visible = false;
            Show();
            if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
            Activate();
        }

        private async Task OpenRoom(string code)
        {
            queued = busy ? code : null;
            if (busy) return;
            if (room == null)
            {
                await Run(() => StartRoom(code));
                return;
            }
            try
            {
                await Task.Run(() => room.Follow(code));
                SetStatus("已在游戏中打开新的房间。");
            }
            catch (IOException) { SetStatus("请在网站上重新点击“打开游戏”。"); }
            catch (WebException) { SetStatus("无法连接对战网站。"); }
        }

        private async Task StartRoom(string code)
        {
            if (dlc == null)
                throw new InvalidOperationException(Locale.Text("请先在 Steam 安装文明 5 和《美丽新世界》。"));
            SetStatus("正在连接对战网站…");
            var next = new RoomPlay(Updates.Site, GameDiagnostics.Profile, Path.GetFileName(Application.ExecutablePath));
            // The code lasts ten minutes. Use it before a download.
            try { await Task.Run(() => next.Follow(code)); }
            catch (RoomLink.Refused) { throw new InvalidOperationException(Locale.Text("请在网站上重新点击“打开游戏”。")); }
            catch (WebException) { throw new InvalidOperationException(Locale.Text("无法连接对战网站。")); }
            string build = await WaitForMatch(next);
            var game = Steam.GameProcess(dlc.Root);
            if (game == null)
            {
                await StartMatch(build);
                game = Steam.GameProcess(dlc.Root);
            }
            else if (MatchBuild.Installed(dlc.Root) != build)
                throw new InvalidOperationException(Locale.Text("这场对局使用另一个版本。请先退出文明 5，再从网站重新点击“打开游戏”。"));
            if (game == null)
            {
                await GiveModsBack();
                return;
            }
            room = next;
            PlayRoom(game, build);
        }

        private async void PlayRoom(System.Diagnostics.Process game, string build)
        {
            using (game)
                try { await Task.Run(() => room.Play(game, build)); }
                catch (Exception error) { SetStatus("游戏会话已结束。{0}", error.Message); }
            room = null;
            SetStatus("正在恢复你原来的 Mod…");
            try
            {
                await GiveModsBack();
                SetStatus("游戏已退出，你原来的 Mod 已恢复。");
                // A crash report is saved after the game has exited.
                while (playing) await Task.Delay(200);
                if (leaving) Close();
            }
            catch (Exception error)
            {
                SetStatus("暂时无法恢复你原来的 Mod。重新打开启动器会再试一次。{0}", error.Message);
                if (leaving) ShowAgain();
            }
        }
    }
}
