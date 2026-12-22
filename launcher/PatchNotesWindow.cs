using System;
using System.Drawing;
using System.Windows.Forms;

namespace ChmLauncher
{
    internal sealed class PatchNotesWindow : Form
    {
        private readonly ListBox versions = new ListBox {
            Dock = DockStyle.Fill, BackColor = Brand.Panel, ForeColor = Brand.Text,
            BorderStyle = BorderStyle.None, IntegralHeight = false, DrawMode = DrawMode.OwnerDrawFixed,
            Margin = new Padding(0, 0, 22, 0), Font = Brand.Type(11, true)
        };
        private readonly Label title = Brand.Caption("", 17, Brand.Text, true);
        private readonly Label metadata = Brand.Caption("", 10, Brand.Aqua);
        private readonly RichTextBox body = new RichTextBox {
            Dock = DockStyle.Fill, BackColor = Brand.Background, ForeColor = Brand.Text,
            BorderStyle = BorderStyle.None, ReadOnly = true, DetectUrls = false, Font = Brand.Type(11),
            ScrollBars = RichTextBoxScrollBars.Vertical, Margin = new Padding(0, 12, 0, 0)
        };
        private readonly Font heading = Brand.Type(12, true);
        private readonly Font gap = Brand.Type(4);
        private readonly string installed;

        public PatchNotesWindow(Dlc dlc)
        {
            installed = dlc == null ? null : dlc.Current;
            var history = PatchNotes.Open(installed, dlc == null ? null : dlc.PatchNotesFile);
            string caption = Locale.Text("更新记录");
            Text = caption + " · " + Locale.Text(Brand.Name);
            StartPosition = FormStartPosition.CenterParent;
            Brand.StyleWindow(this);
            ClientSize = new Size(940, 600);
            MinimumSize = new Size(780, 490);
            KeyPreview = true;
            KeyDown += delegate(object sender, KeyEventArgs args) {
                if (args.KeyCode == Keys.Escape)
                    Close();
            };

            var layout = new TableLayoutPanel {
                Dock = DockStyle.Fill, Margin = Padding.Empty, Padding = new Padding(26, 15, 26, 22),
                ColumnCount = 2, RowCount = 4
            };
            layout.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 236));
            layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            foreach (int height in new[] { 68, 36, 26 })
                layout.RowStyles.Add(new RowStyle(SizeType.Absolute, height));
            layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            layout.Controls.Add(Brand.Caption(caption, 23, Brand.Text, true), 0, 0);
            var channel = Brand.Caption(Locale.Text(Brand.Edition.Length == 0 ? "正式版" : "开发版"), 10, Brand.Muted);
            channel.TextAlign = ContentAlignment.MiddleRight;
            layout.Controls.Add(channel, 1, 0);
            layout.Controls.Add(versions, 0, 1);
            layout.SetRowSpan(versions, 3);
            layout.Controls.Add(title, 1, 1);
            layout.Controls.Add(metadata, 1, 2);
            layout.Controls.Add(body, 1, 3);
            Controls.Add(layout);

            versions.AccessibleName = Locale.Text("模组版本");
            body.AccessibleName = caption;
            versions.ItemHeight = versions.Font.Height + metadata.Font.Height + 24;
            versions.DrawItem += DrawVersion;
            versions.Items.AddRange(history.entries);
            versions.SelectedIndexChanged += delegate { ShowEntry((PatchNotes.Entry)versions.SelectedItem); };
            versions.SelectedIndex = 0;
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                heading.Dispose();
                gap.Dispose();
            }
            base.Dispose(disposing);
        }

        private void DrawVersion(object sender, DrawItemEventArgs e)
        {
            if (e.Index < 0)
                return;
            var entry = (PatchNotes.Entry)versions.Items[e.Index];
            bool selected = (e.State & DrawItemState.Selected) != 0;
            using (var brush = new SolidBrush(selected ? Color.FromArgb(31, 58, 72) : Brand.Panel))
                e.Graphics.FillRectangle(brush, e.Bounds);
            if (selected)
                using (var accent = new SolidBrush(Brand.Gold))
                    e.Graphics.FillRectangle(accent, e.Bounds.Left, e.Bounds.Top, 3, e.Bounds.Height);

            var flags = TextFormatFlags.SingleLine | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix;
            var line = Rectangle.Inflate(e.Bounds, -13, -8);
            line.Height = versions.Font.Height + 3;
            TextRenderer.DrawText(e.Graphics, entry.ToString(), versions.Font, line,
                selected ? Brand.Gold : Brand.Text, flags);
            line.Y += line.Height;
            TextRenderer.DrawText(e.Graphics, entry.date, metadata.Font, line, Brand.Muted, flags);
        }

        private void ShowEntry(PatchNotes.Entry entry)
        {
            if (entry == null)
                return;
            title.Text = Locale.CardText(entry.title[0], entry.title[1]);
            metadata.Text = entry + "   ·   " + entry.date +
                (entry.id == installed ? "   ·   " + Locale.Text("已安装") : "");
            body.Clear();
            int indent = body.Font.Height * 3 / 4;
            foreach (var section in entry.sections)
            {
                body.SelectionColor = Brand.Gold;
                body.SelectionFont = heading;
                body.AppendText(Locale.CardText(section.heading[0], section.heading[1]) + "\n");
                foreach (var item in section.items)
                {
                    body.SelectionColor = Brand.Text;
                    body.SelectionFont = body.Font;
                    body.SelectionHangingIndent = indent;
                    body.AppendText("•  " + Locale.CardText(item[0], item[1]) + "\n");
                    body.SelectionHangingIndent = 0;
                    body.SelectionFont = gap;
                    body.AppendText("\n");
                }
            }
            body.Select(0, 0);
            body.ScrollToCaret();
        }
    }
}
