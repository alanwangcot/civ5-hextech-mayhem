using System;
using System.Drawing;
using System.Linq;
using System.Windows.Forms;

namespace ChmLauncher
{
    internal sealed partial class EncyclopediaWindow
    {
        private Form TierOddsDialog()
        {
            var dialog = new Form {
                Text = Locale.Text("品级概率"), StartPosition = FormStartPosition.CenterParent,
                MinimizeBox = false, MaximizeBox = false, FormBorderStyle = FormBorderStyle.FixedDialog,
                ShowInTaskbar = false
            };
            Brand.StyleWindow(dialog);
            dialog.ClientSize = new Size(704, 544);
            var layout = Table(1, 5);
            layout.Padding = new Padding(24, 12, 24, 16);
            foreach (int height in new[] { 52, 38 })
                layout.RowStyles.Add(new RowStyle(SizeType.Absolute, height));
            layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 40));
            layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 36));
            dialog.Controls.Add(layout);

            var header = Table(2, 1);
            header.ColumnStyles[1].SizeType = SizeType.Absolute;
            header.ColumnStyles[1].Width = 175;
            header.Controls.Add(Brand.Caption(Locale.Text("各轮品级概率"), 17, Brand.Text, true), 0, 0);
            var selector = Filter("游戏速度");
            selector.Margin = Padding.Empty;
            selector.Items.AddRange(EncyclopediaCatalog.SpeedNames.Select(name => Locale.Text(name)).ToArray());
            header.Controls.Add(selector, 1, 0);
            layout.Controls.Add(header, 0, 0);
            var note = Brand.Caption(Locale.Text("所有玩家每轮品级相同，前三轮至少有一轮为棱彩。"), 10, Brand.Aqua);
            note.BackColor = Brand.Panel;
            note.Padding = new Padding(10, 0, 0, 0);
            layout.Controls.Add(note, 0, 1);

            var grid = Table(6, catalog.roundTurns.Length + 1);
            layout.Controls.Add(grid, 0, 2);
            int[] widths = { 11, 10, 32, 14, 14, 19 };
            for (int i = 0; i < widths.Length; i++)
                grid.ColumnStyles[i].Width = widths[i];
            var turns = new Label[catalog.roundTurns.Length];
            for (int r = 0; r <= turns.Length; r++)
            {
                grid.RowStyles.Add(new RowStyle(SizeType.Percent, 1));
                bool title = r == 0, active = !title && r == round.SelectedIndex;
                var background = active ? Brand.Line : r % 2 == 0 ? Brand.Background : Brand.Panel;
                var values = title ? null : catalog.tierOdds[r - 1];
                for (int col = 0; col < widths.Length; col++)
                {
                    if (col == 2)
                    {
                        if (!title)
                        {
                            var strip = new BufferedPanel { Dock = DockStyle.Fill, Margin = Padding.Empty, BackColor = background };
                            strip.Paint += delegate(object sender, PaintEventArgs args) {
                                int left = 0, height = Math.Max(6, strip.Height / 4);
                                double sum = 0;
                                for (int t = 0; t < 3; t++)
                                {
                                    sum += values[t];
                                    int right = (int)Math.Round(strip.Width * sum / 100);
                                    using (var brush = new SolidBrush(TierColor[t]))
                                        args.Graphics.FillRectangle(brush, left, (strip.Height - height) / 2, right - left, height);
                                    left = right;
                                }
                            };
                            grid.Controls.Add(strip, col, r);
                        }
                        continue;
                    }
                    string text;
                    if (col == 0) text = title ? Locale.Text("轮次") : "R" + r;
                    else if (col == 1) text = title ? Locale.Text("回合") : "";
                    else text = title ? Locale.Text(EncyclopediaCatalog.Tiers[col - 3]) : values[col - 3].ToString("0.0") + "%";
                    var cell = Brand.Caption(text, title ? 9 : 10, col < 3 ? Brand.Text : TierColor[col - 3], title || active);
                    cell.TextAlign = col < 3 ? ContentAlignment.MiddleLeft : ContentAlignment.MiddleRight;
                    cell.Padding = new Padding(8, 0, 8, 0);
                    cell.BackColor = background;
                    grid.Controls.Add(cell, col, r);
                    if (col == 1 && !title) turns[r - 1] = cell;
                }
            }
            selector.SelectedIndexChanged += delegate {
                int percent = EncyclopediaCatalog.SpeedPercents[selector.SelectedIndex];
                for (int i = 0; i < turns.Length; i++)
                    turns[i].Text = EncyclopediaCatalog.AtSpeed(catalog.roundTurns[i], percent).ToString();
            };
            selector.SelectedIndex = speed.SelectedIndex;
            dialog.FormClosed += delegate { speed.SelectedIndex = selector.SelectedIndex; };
            var mix = catalog.scheduleMix;
            var foot = Brand.Caption(Locale.Text("混合 {0}%     ·     全棱彩 {1}%     ·     第 3 轮棱彩，其余白银 {2}%",
                mix[0], mix[1], mix[2]), 9.5F, Brand.Muted);
            layout.Controls.Add(foot, 0, 3);
            var close = new LauncherButton { Text = Locale.Text("关闭"), Width = 112,
                Anchor = AnchorStyles.Right | AnchorStyles.Top | AnchorStyles.Bottom, DialogResult = DialogResult.Cancel };
            Brand.StyleButton(close);
            dialog.CancelButton = close;
            layout.Controls.Add(close, 0, 4);
            return dialog;
        }
    }
}
