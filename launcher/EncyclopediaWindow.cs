using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace ChmLauncher
{
    internal sealed class EncyclopediaWindow : Form
    {
        private static readonly Color[] TierColor = {
            Color.FromArgb(184, 208, 215), Brand.Gold, Color.FromArgb(196, 174, 246)
        };
        private readonly EncyclopediaCatalog catalog;
        private readonly TextBox query = new TextBox();
        private readonly ComboBox tier = Filter("品级");
        private readonly ComboBox category = Filter("效果分类");
        private readonly ComboBox round = Filter("抽取轮次");
        private readonly ComboBox rules = Filter("抽取条件");
        private readonly ComboBox speed = Filter("游戏速度");
        private EncyclopediaCatalog.Category[] categories;
        private readonly ListBox results = new ListBox { DrawMode = DrawMode.OwnerDrawFixed, IntegralHeight = false };
        private readonly Label count = Brand.Caption("", 9.5F, Brand.Muted);
        private readonly Label tag = Brand.Caption("", 11, Brand.Aqua, true);
        private readonly Label cardTitle = Brand.Caption("", 23, Brand.Text, true);
        private readonly Label english = Brand.Caption("", 11, Brand.Muted);
        private readonly Label availability = Brand.Caption("", 10, Brand.Muted);
        private readonly Label effectHeading = Brand.Caption("", 10, Brand.Gold, true);
        private TableLayoutPanel details;
        private readonly Panel art = new Panel { Dock = DockStyle.Fill, Margin = Padding.Empty };
        private readonly RichTextBox effect = new RichTextBox {
            ReadOnly = true, BorderStyle = BorderStyle.None, DetectUrls = false
        };

        public EncyclopediaWindow(EncyclopediaCatalog catalog)
        {
            this.catalog = catalog;
            Text = Locale.Text("海克斯百科 · 文明海斗");
            StartPosition = FormStartPosition.CenterParent;
            Brand.StyleWindow(this);
            ClientSize = new Size(1040, 660);
            MinimumSize = new Size(820, 520);
            KeyPreview = true;
            KeyDown += delegate(object sender, KeyEventArgs args) {
                if (args.KeyCode == Keys.Escape)
                    Close();
            };

            var layout = Table(1, 5);
            layout.Padding = new Padding(26, 18, 26, 20);
            foreach (int height in new[] { 53, 48, 43, 28 })
                layout.RowStyles.Add(new RowStyle(SizeType.Absolute, height));
            layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            Controls.Add(layout);

            var heading = Table(2, 1);
            heading.ColumnStyles[0].Width = 55;
            heading.ColumnStyles[1].Width = 45;
            heading.Controls.Add(Brand.Caption(Locale.Text("海克斯百科"), 26, Brand.Text, true), 0, 0);
            var build = Brand.Caption(Locale.Text("卡文版本 {0}", Brand.DisplayBuild(catalog.buildId)), 10, Brand.Muted);
            build.TextAlign = ContentAlignment.MiddleRight;
            heading.Controls.Add(build, 1, 0);
            layout.Controls.Add(heading, 0, 0);
            layout.Controls.Add(SearchBar(), 0, 1);
            layout.Controls.Add(Filters(), 0, 2);
            layout.Controls.Add(count, 0, 3);

            var columns = Table(2, 1);
            columns.ColumnStyles[0].Width = 39;
            columns.ColumnStyles[1].Width = 61;
            layout.Controls.Add(columns, 0, 4);
            results.Dock = DockStyle.Fill;
            results.Margin = new Padding(0, 0, 12, 0);
            results.BorderStyle = BorderStyle.None;
            results.BackColor = Brand.Panel;
            results.ForeColor = Brand.Text;
            results.Font = Brand.Type(11);
            results.AccessibleName = Locale.Text("海克斯搜索结果");
            results.ItemHeight = results.Font.Height + 27;
            results.DrawItem += DrawResult;
            results.SelectedIndexChanged += delegate { ShowCard((EncyclopediaCatalog.Card)results.SelectedItem); };
            columns.Controls.Add(results, 0, 0);
            columns.Controls.Add(Details(), 1, 0);
            query.TextChanged += delegate { UpdateResults(); };
            foreach (var filter in new[] { tier, category, round, rules })
                filter.SelectedIndexChanged += delegate { UpdateResults(); };
            speed.SelectedIndexChanged += delegate {
                LabelRounds();
                ShowCard((EncyclopediaCatalog.Card)results.SelectedItem);
            };
            UpdateResults();
            Shown += delegate { query.Focus(); };
        }

        private Control SearchBar()
        {
            var row = Table(2, 1);
            row.ColumnStyles[0].Width = 88;
            row.ColumnStyles[1].Width = 12;
            var field = new Panel {
                Dock = DockStyle.Fill, BackColor = Brand.Panel,
                Margin = new Padding(0, 4, 9, 4), Padding = new Padding(13, 9, 10, 6)
            };
            query.Dock = DockStyle.Top;
            query.BorderStyle = BorderStyle.None;
            query.BackColor = Brand.Panel;
            query.ForeColor = Brand.Text;
            query.Font = Brand.Type(12);
            query.AccessibleName = Locale.Text("搜索海克斯名称、编号或效果");
            query.HandleCreated += delegate {
                SendMessage(query.Handle, 0x1501, new IntPtr(1), Locale.Text("搜索海克斯名称、编号或效果"));
            };
            query.KeyDown += delegate(object sender, KeyEventArgs args) {
                if (args.KeyCode == Keys.Down && results.Items.Count > 0)
                {
                    results.Focus();
                    args.SuppressKeyPress = true;
                }
            };
            field.Controls.Add(query);
            row.Controls.Add(field, 0, 0);

            var clear = new LauncherButton { Text = Locale.Text("重置条件"), Dock = DockStyle.Fill, Margin = new Padding(3, 4, 0, 4) };
            Brand.StyleButton(clear, foreground: Brand.Aqua);
            clear.Click += delegate {
                foreach (var filter in new[] { tier, category, round, rules })
                    filter.SelectedIndex = 0;
                query.Clear();
                query.Focus();
            };
            row.Controls.Add(clear, 1, 0);
            return row;
        }

        private static ComboBox Filter(string label)
        {
            return new ComboBox {
                DropDownStyle = ComboBoxStyle.DropDownList, Font = Brand.Type(10), BackColor = Brand.Panel,
                ForeColor = Brand.Text, FlatStyle = FlatStyle.Flat, AccessibleName = Locale.Text(label),
                Anchor = AnchorStyles.Left | AnchorStyles.Right, Margin = new Padding(0, 0, 9, 0)
            };
        }

        private Control Filters()
        {
            var filters = Table(5, 1);
            tier.Items.Add(Locale.Text("全部品级"));
            tier.Items.AddRange(EncyclopediaCatalog.Tiers.Select(name => Locale.Text(name)).ToArray());
            categories = new[] { EncyclopediaCatalog.Category.Any }.Concat(catalog.cards
                .Select(card => card.EffectCategory).Distinct().OrderBy(value => value)).ToArray();
            category.Items.AddRange(categories.Select(EncyclopediaCatalog.CategoryLabel).ToArray());
            round.Items.Add(Locale.Text("全部抽取轮次"));
            int lastRound = catalog.cards.Max(card => card.EligibleRounds.Last());
            for (int number = 1; number <= lastRound; number++)
                round.Items.Add(String.Empty);
            speed.Items.AddRange(EncyclopediaCatalog.SpeedNames.Select(name => Locale.Text(name)).ToArray());
            speed.Enabled = catalog.HasSpeeds;
            rules.Items.AddRange(new[] {
                Locale.Text("不限抽取条件"), Locale.Text("无其他抽取条件"), Locale.Text("须启用蛮族"), Locale.Text("须启用城邦"), Locale.Text("须允许核武器")
            });
            var controls = new[] { tier, category, round, rules, speed };
            for (int index = 0; index < controls.Length; index++)
            {
                controls[index].SelectedIndex = 0;
                filters.Controls.Add(controls[index], index, 0);
            }
            speed.Margin = Padding.Empty;
            LabelRounds();
            return filters;
        }

        private int SpeedPercent { get { return EncyclopediaCatalog.SpeedPercents[Math.Max(0, speed.SelectedIndex)]; } }

        // Each round names the turn it opens on at the chosen speed.
        private void LabelRounds()
        {
            for (int number = 1; number < round.Items.Count; number++)
            {
                string label = catalog.HasSpeeds && number <= catalog.roundTurns.Length
                    ? Locale.Text("第 {0} 轮 · 第 {1} 回合", number,
                        EncyclopediaCatalog.AtSpeed(catalog.roundTurns[number - 1], SpeedPercent))
                    : Locale.Text("第 {0} 轮", number);
                if (!label.Equals(round.Items[number]))
                    round.Items[number] = label;
            }
        }

        private Control Details()
        {
            var panel = details = Table(1, 4);
            panel.BackColor = Brand.Panel;
            panel.Padding = new Padding(22, 15, 22, 17);
            foreach (int height in new[] { 106, 50, 30 })
                panel.RowStyles.Add(new RowStyle(SizeType.Absolute, height));
            panel.RowStyles.Add(new RowStyle(SizeType.Percent, 100));

            var header = Table(2, 1);
            header.ColumnStyles[1].SizeType = SizeType.Absolute;
            header.ColumnStyles[1].Width = 112;
            var identity = Table(1, 3);
            identity.RowStyles.Add(new RowStyle(SizeType.Absolute, 26));
            identity.RowStyles.Add(new RowStyle(SizeType.Absolute, 52));
            identity.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            cardTitle.AutoEllipsis = true;
            identity.Controls.Add(tag, 0, 0);
            identity.Controls.Add(cardTitle, 0, 1);
            identity.Controls.Add(english, 0, 2);
            header.Controls.Add(identity, 0, 0);
            art.Paint += delegate(object sender, PaintEventArgs args) {
                int size = Math.Min(art.ClientSize.Width, art.ClientSize.Height) - 6;
                if (size > 0)
                    catalog.DrawIcon(args.Graphics, (EncyclopediaCatalog.Card)results.SelectedItem,
                        new Rectangle(art.ClientSize.Width - size, 0, size, size));
            };
            header.Controls.Add(art, 1, 0);
            panel.Controls.Add(header, 0, 0);
            availability.SizeChanged += delegate { FitAvailability(); };
            panel.Controls.Add(availability, 0, 1);
            panel.Controls.Add(effectHeading, 0, 2);
            effect.Dock = DockStyle.Fill;
            effect.Margin = Padding.Empty;
            effect.Font = Brand.Type(12);
            effect.BackColor = Brand.Panel;
            effect.ForeColor = Brand.Text;
            effect.AccessibleName = Locale.Text("海克斯效果");
            panel.Controls.Add(effect, 0, 3);
            return panel;
        }

        private void UpdateResults()
        {
            var selected = (EncyclopediaCatalog.Card)results.SelectedItem;
            var matches = catalog.Find(query.Text, tier.SelectedIndex - 1,
                categories[category.SelectedIndex],
                round.SelectedIndex, (EncyclopediaCatalog.Rules)rules.SelectedIndex);
            count.Text = matches.Length == catalog.cards.Length ? Locale.Text("{0} 张海克斯", matches.Length) :
                Locale.Text("{0} / {1} 张海克斯", matches.Length, catalog.cards.Length);
            results.BeginUpdate();
            try
            {
                results.Items.Clear();
                results.Items.AddRange(matches);
                if (matches.Length > 0)
                    results.SelectedIndex = Math.Max(0, Array.IndexOf(matches, selected));
                else
                    ShowCard(null);
            }
            finally
            {
                results.EndUpdate();
            }
        }

        private void DrawResult(object sender, DrawItemEventArgs e)
        {
            if (e.Index < 0)
                return;
            var card = (EncyclopediaCatalog.Card)results.Items[e.Index];
            bool active = (e.State & DrawItemState.Selected) != 0;
            using (var fill = new SolidBrush(active ? Color.FromArgb(31, 58, 72) : Brand.Panel))
                e.Graphics.FillRectangle(fill, e.Bounds);

            var flags = TextFormatFlags.SingleLine | TextFormatFlags.VerticalCenter |
                TextFormatFlags.EndEllipsis | TextFormatFlags.NoPrefix;
            int codeWidth = TextRenderer.MeasureText("P000", results.Font).Width + 15;
            int tierWidth = TextRenderer.MeasureText(card.TierLabel, results.Font).Width + 15;
            int textX = e.Bounds.X + 10;
            int size = e.Bounds.Height - 9;
            if (catalog.DrawIcon(e.Graphics, card, new Rectangle(textX, e.Bounds.Y + 4, size, size)))
                textX += size + 8;
            TextRenderer.DrawText(e.Graphics, card.code, results.Font,
                new Rectangle(textX, e.Bounds.Y, codeWidth, e.Bounds.Height), TierColor[card.tier], flags);
            TextRenderer.DrawText(e.Graphics, card.NameLabel, results.Font,
                new Rectangle(textX + codeWidth, e.Bounds.Y,
                    Math.Max(0, e.Bounds.Right - textX - codeWidth - tierWidth - 10), e.Bounds.Height), Brand.Text, flags);
            TextRenderer.DrawText(e.Graphics, card.TierLabel, results.Font,
                new Rectangle(e.Bounds.Right - tierWidth, e.Bounds.Y, tierWidth, e.Bounds.Height),
                TierColor[card.tier], flags);
            if ((e.State & DrawItemState.Focus) != 0)
                e.DrawFocusRectangle();
        }

        private void ShowCard(EncyclopediaCatalog.Card card)
        {
            art.Invalidate();
            if (card == null)
            {
                tag.Text = english.Text = availability.Text = effectHeading.Text = String.Empty;
                cardTitle.Text = Locale.Text("没有找到匹配的海克斯");
                effect.Text = Locale.Text("可以尝试较短的关键词，或调整筛选条件。");
                return;
            }
            tag.Text = card.code + "   ·   " + card.TierLabel + "   ·   " +
                EncyclopediaCatalog.CategoryLabel(card.EffectCategory);
            tag.ForeColor = TierColor[card.tier];
            cardTitle.Text = card.NameLabel;
            english.Text = Locale.Language == Locale.English ? String.Empty : card.english;
            var requirements = new List<string>();
            if (card.barbarians) requirements.Add(Locale.Text("须启用蛮族"));
            if (card.cityStates) requirements.Add(Locale.Text("须启用城邦"));
            if (card.nukes) requirements.Add(Locale.Text("须允许核武器"));
            requirements.AddRange(card.limits.Select(limit => limit.DisplayText));
            availability.Text = Locale.Text("{0}可能抽取", RoundLabel(card.EligibleRounds)) +
                String.Concat(requirements.Select(requirement => "\r\n" + requirement));
            FitAvailability();
            // A chosen draft round shows only the values dealt in that round.
            var shown = round.SelectedIndex > 0 ?
                card.effects.Where(group => group.rounds.Contains(round.SelectedIndex)).ToArray() : card.effects;
            string speedName = Locale.Text(EncyclopediaCatalog.SpeedNames[Math.Max(0, speed.SelectedIndex)]);
            effectHeading.Text = Locale.Text("卡牌效果 · {0}", round.SelectedIndex > 0
                ? Locale.Text("第 {0} 轮", round.SelectedIndex) + " · " + speedName : speedName);
            effect.Text = String.Join("\r\n\r\n", shown.Select(group => shown.Length == 1
                ? group.Display(SpeedPercent) : RoundLabel(group.rounds) + "\r\n" + group.Display(SpeedPercent)));
        }

        private void FitAvailability()
        {
            // Long civilization and city conditions wrap, so the row grows with them.
            if (details == null || availability.Width <= 8)
                return;
            int height = TextRenderer.MeasureText(availability.Text, availability.Font,
                new Size(availability.Width - 8, Int32.MaxValue), TextFormatFlags.WordBreak | TextFormatFlags.NoPrefix).Height;
            details.RowStyles[1].Height = Math.Max(50, height + 8);
        }

        private static string RoundLabel(IEnumerable<int> rounds)
        {
            var sorted = rounds.OrderBy(number => number).ToArray();
            int first = sorted[0], last = sorted[sorted.Length - 1];
            string value = sorted.Length > 1 && last - first + 1 == sorted.Length ?
                first + "–" + last : String.Join(Locale.Language == Locale.English ? ", " : "、", sorted);
            return Locale.Text(sorted.Length == 1 ? "第 {0} 轮" : "第 {0} 各轮", value);
        }

        private static TableLayoutPanel Table(int columns, int rows)
        {
            var table = new TableLayoutPanel {
                Dock = DockStyle.Fill, ColumnCount = columns, RowCount = rows, Margin = Padding.Empty
            };
            for (int i = 0; i < columns; i++)
                table.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100F / columns));
            if (rows == 1)
                table.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            return table;
        }

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern IntPtr SendMessage(IntPtr window, int message, IntPtr parameter, string text);
    }
}
