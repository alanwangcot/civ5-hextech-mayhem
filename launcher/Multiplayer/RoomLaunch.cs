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
        private Task match;  // Ends after Civ V and the connection helper have closed.
        private bool running;  // Civ V is open, whoever started it.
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
        // It closes by itself once Civ V has exited.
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
                Locale.Text("对局通过启动器连接，所以它会留在后台。退出文明 5 后，启动器会自动关闭。"), ToolTipIcon.Info);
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
            if (MatchBuild.IsBuild(code))
            {
                OfferMatch(code);
                return;
            }
            // Exchange and check the new invitation before handing it to an open game.
            await Run(() => StartRoom(code));
        }

        // Civ V loads its game core only when it starts. Of the versions it can have, only a match build has rooms.
        private bool WrongGame { get { return room == null ? MatchBuild.Installed(dlc.Root) == null : room.WrongBuild; } }

        // The player can also start or close Civ V without the launcher.
        private void LookForGame()
        {
            var timer = new Timer { Interval = 2000 };
            bool looking = false;
            timer.Tick += async delegate {
                if (looking || dlc == null) return;
                looking = true;
                string root = dlc.Root;
                bool open = await Task.Run(() => { using (var game = Steam.GameProcess(root)) return game != null; });
                looking = false;
                // The mod folders are changing. The next look is soon enough.
                if (IsDisposed || busy && !waiting || restoring) return;
                if (open == running && (!open || WrongGame == state.restart)) return;
                running = open;
                RefreshControls();
            };
            Disposed += delegate { timer.Dispose(); };
            timer.Start();
        }

        /// <summary>Show the open game. False when none is open, or when the website has to hand over a code first.</summary>
        /// <param name="code">The player's room, if it can be entered now.</param>
        private bool ReturnToGame(string code)
        {
            if (busy || dlc == null || code != null && (room == null || !room.Follows(code))) return false;
            if (code != null && room.WrongBuild)
            {
                StartAgain(room.Again());
                return true;
            }
            using (var game = Steam.GameProcess(dlc.Root))
            {
                if (game == null) return false;
                Steam.Show(game);
                return true;
            }
        }

        private async void StartAgain(RoomPlay next) { await Run(() => EnterRoom(next)); }

        // The player may have an unsaved game of their own, so ask first.
        private async Task<bool> CloseGame()
        {
            ShowAgain();
            if (MessageBox.Show(this, Locale.Text("这场对局需要另一个版本，所以文明 5 必须重新启动。没有存档的进度会丢失。"),
                Locale.Text("重启并进入"), MessageBoxButtons.OKCancel, MessageBoxIcon.Warning) != DialogResult.OK)
            {
                SetStatus("文明 5 没有关闭。准备好后，请重新打开房间。");
                return false;
            }
            SetStatus("正在关闭文明 5…");
            if (!await Task.Run(() => Steam.Close(dlc.Root)))
                throw new InvalidOperationException(Locale.Text("启动器无法关闭文明 5。请自己退出游戏，再点击“启动游戏”。"));
            running = false;
            // Wait until the previous match lets go of its game and room files.
            if (match != null) await match;
            while (playing) await Task.Delay(200);
            await Task.Run(() => MatchBuild.WaitUntilFree(dlc.Root));
            return true;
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
            await EnterRoom(next);
        }

        private async Task EnterRoom(RoomPlay next)
        {
            string build = await WaitForMatch(next);
            var game = Steam.GameProcess(dlc.Root);
            if (game != null && room != null)
            {
                // Let the existing connection thread follow the new room, even when launched from history.
                // A pending request for a different build remains available if the player declines the restart.
                room.SwitchTo(next);
                if (!room.WrongBuild)
                {
                    using (game) Steam.Show(game);
                    SetStatus("已在游戏中打开新的房间。");
                    return;
                }
            }
            if (game != null && (room != null || MatchBuild.Installed(dlc.Root) != build))
            {
                game.Dispose();
                game = null;
                if (!await CloseGame()) return;
            }
            if (game != null)
            {
                try
                {
#if CHM_DEV
                    // The developer launcher already installed or verified its temporary game.
                    if (!playing) await VerifyForLaunch(build);
#else
                    // A local launch (even by this launcher) can be entirely offline. Verify its files
                    // before the first room. Subsequent rooms in this process use the fast path above.
                    await VerifyForLaunch(build);
#endif
                    Steam.Show(game);
                }
                catch { game.Dispose(); throw; }
            }
            else
            {
                await StartMatch(build);
                game = Steam.GameProcess(dlc.Root);
            }
            if (game == null)
            {
                await GiveModsBack();
                return;
            }
            room = next;
            running = true;
            match = PlayRoom(game, build);
        }

        private async Task PlayRoom(System.Diagnostics.Process game, string build)
        {
            string failure = null;
            using (game)
                try { await Task.Run(() => room.Play(game, build)); }
                catch (Exception error) { failure = WindowsAccess.Describe("读写对局文件", error); }
            room = null;
            running = false;
            if (dlc.ChangePending) SetStatus("正在恢复你原来的 Mod…");
            try
            {
                await GiveModsBack();
                if (failure == null) SetStatus(MatchBuild.Installed(dlc.Root) == null ?
                    "游戏已退出，你原来的 Mod 已恢复。" : "游戏已退出。已安装的模组会保留。");
                else Fail(new InvalidOperationException(failure));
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
