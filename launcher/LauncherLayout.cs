using System;
using System.Drawing;
using System.Windows.Forms;

namespace ChmLauncher
{
    internal sealed partial class Launcher
    {
        private void CreateHome()
        {
            Text = Brand.Name;
            StartPosition = FormStartPosition.CenterScreen;
            Brand.StyleWindow(this);
            MinimumSize = new Size(912, 590);
            ClientSize = new Size(980, 575);

            var window = Grid(2, 1);
            window.ColumnStyles[0].Width = 39;
            window.ColumnStyles[1].Width = 61;
            window.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            Controls.Add(window);
            window.Controls.Add(CreateCampaign(), 0, 0);

            var right = new Panel {
                Dock = DockStyle.Fill, Margin = Padding.Empty, Padding = new Padding(32, 25, 32, 16)
            };
            window.Controls.Add(right, 1, 0);
            var content = Grid(1, 12);
            foreach (int height in new[] { 50, 83, 65, 38, 25, 17, 30, 45, 58, 35 })
                content.RowStyles.Add(new RowStyle(SizeType.Absolute, height));
            content.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            content.RowStyles.Add(new RowStyle(SizeType.Absolute, 55));
            right.Controls.Add(content);
            var heading = Grid(3, 1);
            heading.ColumnStyles[0] = new ColumnStyle(SizeType.Absolute, 166);
            heading.ColumnStyles[1] = new ColumnStyle(SizeType.Percent, 100);
            heading.ColumnStyles[2] = new ColumnStyle(SizeType.Absolute, 122);
            heading.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            heading.Controls.Add(Brand.Caption("联机启动", 23, Brand.Text, true), 0, 0);
            var update = new Panel { Dock = DockStyle.Fill, Margin = new Padding(0, 7, 8, 7) };
            launcherVersion.Dock = DockStyle.Fill;
            launcherVersion.TextAlign = ContentAlignment.MiddleRight;
            Brand.StyleButton(restartUpdate, foreground: Brand.Gold);
            restartUpdate.Dock = DockStyle.Right;
            restartUpdate.Width = 150;
            update.Controls.Add(launcherVersion);
            update.Controls.Add(restartUpdate);
            heading.Controls.Add(update, 1, 0);
            Brand.StyleButton(encyclopedia, foreground: Brand.Aqua);
            encyclopedia.Dock = DockStyle.Fill;
            encyclopedia.Margin = new Padding(0, 7, 0, 7);
            heading.Controls.Add(encyclopedia, 2, 0);
            content.Controls.Add(heading, 0, 0);
            content.Controls.Add(CreateVersions(), 0, 1);
            content.Controls.Add(CreatePlayActions(), 0, 2);
            content.Controls.Add(CreateVersionActions(), 0, 3);
            content.Controls.Add(Brand.Caption("联机玩家须使用相同版本。", 9, Brand.Muted), 0, 4);
            content.Controls.Add(new Panel {
                Height = 1, Dock = DockStyle.Top, Margin = new Padding(0, 9, 0, 0), BackColor = Brand.Line
            }, 0, 5);
            content.Controls.Add(Brand.Caption("管理与支持", 13, Brand.Text, true), 0, 6);
            content.Controls.Add(CreateTools(), 0, 7);
            content.Controls.Add(CreateDirectory(), 0, 8);
            content.Controls.Add(CreateReportActions(), 0, 9);
            content.Controls.Add(CreateStatus(), 0, 11);
            AcceptButton = play;
        }

        private static Control CreateCampaign()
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
            mark.Controls.Add(Brand.Caption("文明海斗", 31, Brand.Text, true), 0, 1);
            var english = Brand.Caption("HEXTECH MAYHEM", 11, Brand.Gold, true);
            english.Font = new Font("Segoe UI Semibold", 11, FontStyle.Regular);
            mark.Controls.Add(english, 0, 2);
            mark.Controls.Add(Brand.Caption("文明 V 联机模组", 10, Brand.Muted), 0, 3);
            mark.BackColor = Color.Transparent;
            panel.Controls.Add(mark);
            return panel;
        }

        private Control CreateVersions()
        {
            var card = Grid(3, 1);
            card.BackColor = Brand.Panel;
            card.ColumnStyles[0].SizeType = SizeType.Percent;
            card.ColumnStyles[0].Width = 50;
            card.ColumnStyles[1].SizeType = SizeType.Absolute;
            card.ColumnStyles[1].Width = 1;
            card.ColumnStyles[2].SizeType = SizeType.Percent;
            card.ColumnStyles[2].Width = 50;
            card.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            card.Margin = new Padding(0, 5, 0, 2);
            card.Controls.Add(VersionCell("本机已装", installedVersion, Brand.Text), 0, 0);
            card.Controls.Add(new Panel {
                Dock = DockStyle.Fill, BackColor = Brand.Line, Margin = new Padding(0, 14, 0, 14)
            }, 1, 0);
            card.Controls.Add(VersionCell("最新发布", publishedVersion, Brand.Aqua), 2, 0);
            return card;
        }

        private static Control VersionCell(string title, Label value, Color color)
        {
            var cell = Grid(1, 2);
            cell.Padding = new Padding(15, 12, 10, 8);
            cell.RowStyles.Add(new RowStyle(SizeType.Absolute, 19));
            cell.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            value.Font = new Font("Consolas", 15, FontStyle.Bold);
            value.ForeColor = color;
            value.AutoEllipsis = true;
            value.Dock = DockStyle.Fill;
            value.TextAlign = ContentAlignment.MiddleLeft;
            value.Margin = Padding.Empty;
            cell.Controls.Add(Brand.Caption(title, 9, Brand.Muted), 0, 0);
            cell.Controls.Add(value, 0, 1);
            return cell;
        }

        private Control CreatePlayActions()
        {
            var actions = Grid(2, 1);
            actions.ColumnStyles[0].Width = 57;
            actions.ColumnStyles[1].Width = 43;
            actions.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            Brand.StyleButton(play, true);
            Brand.StyleButton(current);
            play.Dock = current.Dock = DockStyle.Fill;
            play.Margin = new Padding(0, 11, 5, 4);
            current.Margin = new Padding(5, 11, 0, 4);
            actions.Controls.Add(play, 0, 0);
            actions.Controls.Add(current, 1, 0);
            return actions;
        }

        private Control CreateVersionActions()
        {
            var options = Grid(2, 1);
            options.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            Brand.StyleToggle(pin);
            pin.Anchor = AnchorStyles.Left;
            Brand.StyleButton(copy, foreground: Brand.Aqua);
            copy.Anchor = AnchorStyles.Right;
            copy.Size = new Size(104, 28);
            copy.Margin = Padding.Empty;
            options.Controls.Add(pin, 0, 0);
            options.Controls.Add(copy, 1, 0);
            return options;
        }

        private Control CreateTools()
        {
            var tools = Grid(3, 1);
            tools.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            Brand.StyleButton(report);
            Brand.StyleButton(restore);
            Brand.StyleButton(remove, foreground: Brand.Rose);
            report.Dock = restore.Dock = remove.Dock = DockStyle.Fill;
            report.Margin = new Padding(0, 3, 6, 5);
            restore.Margin = new Padding(3, 3, 3, 5);
            remove.Margin = new Padding(6, 3, 0, 5);
            tools.Controls.Add(report, 0, 0);
            tools.Controls.Add(restore, 1, 0);
            tools.Controls.Add(remove, 2, 0);
            return tools;
        }

        private Control CreateDirectory()
        {
            var path = Grid(2, 2);
            path.ColumnStyles[1].SizeType = SizeType.Absolute;
            path.ColumnStyles[1].Width = 76;
            path.RowStyles.Add(new RowStyle(SizeType.Absolute, 25));
            path.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            path.Controls.Add(Brand.Caption("Steam 游戏目录", 9, Brand.Muted, true), 0, 0);
            game.Font = Brand.Type(9);
            game.ForeColor = Brand.Text;
            game.AutoEllipsis = true;
            game.TextAlign = ContentAlignment.MiddleLeft;
            game.Dock = DockStyle.Fill;
            game.Margin = new Padding(0, 0, 8, 0);
            game.UseMnemonic = false;
            Brand.StyleButton(locate, foreground: Brand.Aqua);
            locate.AccessibleName = "选择 Steam 游戏目录";
            locate.Dock = DockStyle.Fill;
            locate.Margin = new Padding(2, 2, 0, 3);
            path.Controls.Add(game, 0, 1);
            path.Controls.Add(locate, 1, 1);
            return path;
        }

        private Control CreateReportActions()
        {
            var tools = Grid(2, 1);
            tools.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            Brand.StyleToggle(automatic);
            automatic.Anchor = AnchorStyles.Left;
            Brand.StyleButton(retry, foreground: Brand.Aqua);
            retry.Anchor = AnchorStyles.Right;
            retry.Size = new Size(122, 28);
            retry.Margin = Padding.Empty;
            tools.Controls.Add(automatic, 0, 0);
            tools.Controls.Add(retry, 1, 0);
            return tools;
        }

        private Control CreateStatus()
        {
            var block = new Panel {
                Dock = DockStyle.Fill, Margin = new Padding(0, 4, 0, 0),
                Padding = new Padding(12, 4, 8, 4), BackColor = Brand.Panel
            };
            var strip = new Panel { Width = 2, Dock = DockStyle.Left, BackColor = Brand.Gold };
            status.Dock = DockStyle.Fill;
            status.TextAlign = ContentAlignment.MiddleLeft;
            status.Font = Brand.Type(9.5F);
            status.ForeColor = Brand.Text;
            status.AutoEllipsis = true;
            status.Padding = new Padding(6, 0, 0, 0);
            status.UseMnemonic = false;
            status.Text = "正在读取 Steam 游戏与发布版本…";
            status.TextChanged += delegate { tips.SetToolTip(status, status.Text); };
            block.Controls.Add(status);
            block.Controls.Add(strip);
            return block;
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
}
