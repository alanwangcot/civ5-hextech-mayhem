using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows.Forms;

[assembly: AssemblyTitle(ChmLauncher.Brand.Name)]
[assembly: AssemblyProduct(ChmLauncher.Brand.Name)]
[assembly: AssemblyDescription("文明 V 海克斯大乱斗联机模组启动器")]
[assembly: AssemblyFileVersion(ChmLauncher.Brand.Version + ".0")]
[assembly: AssemblyInformationalVersion(ChmLauncher.Brand.Version)]
[assembly: AssemblyVersion(ChmLauncher.Brand.Version + ".0")]

namespace ChmLauncher
{
    internal static class Brand
    {
#if CHM_DEV
        // The dev edition installs builds of the dev branch from its own routes on the same server.
        public const string Edition = "开发版";
        public const string Route = "/chm-dev";
#else
        public const string Edition = "";
        public const string Route = "/chm";
#endif
        public const string Name = "文明海斗启动器" + Edition;
        public const string Version = "0.4.28";

        // Keep the signed build ID for downloads, multiplayer checks and rollback.
        public static string DisplayBuild(string build)
        {
            if (build == "0.1.0-alpha74") return "Beta 1.0.15";
            if (build == "0.1.0-alpha73") return "Beta 1.0.14";
            if (build == "0.1.0-alpha72") return "Beta 1.0.13";
            if (build == "0.1.0-alpha71") return "Beta 1.0.12";
            if (build == "0.1.0-alpha70") return "Beta 1.0.11";
            if (build == "0.1.0-alpha69") return "Beta 1.0.10";
            if (build == "0.1.0-alpha68") return "Beta 1.0.9";
            if (build == "0.1.0-alpha67") return "Beta 1.0.8";
            if (build == "0.1.0-alpha66") return "Beta 1.0.7";
            if (build == "0.1.0-alpha65") return "Beta 1.0.6";
            if (build == "0.1.0-alpha64") return "Beta 1.0.5";
            if (build == "0.1.0-alpha63") return "Beta 1.0.4";
            if (build == "0.1.0-alpha62") return "Beta 1.0.3";
            if (build == "0.1.0-alpha61") return "Beta 1.0.2";
            if (build == "0.1.0-alpha60") return "Beta 1.0.1";
            return build == "0.1.0-alpha59" ? "Beta 1.0" : build;
        }

        public const string Repository = "https://github.com/alanwangcot/civ5-hextech-mayhem";
        public static readonly Color Background = Color.FromArgb(13, 23, 33);
        public static readonly Color Panel = Color.FromArgb(20, 34, 46);
        public static readonly Color Line = Color.FromArgb(54, 74, 85);
        public static readonly Color Text = Color.FromArgb(243, 238, 223);
        public static readonly Color Muted = Color.FromArgb(166, 184, 191);
        public static readonly Color Disabled = Color.FromArgb(126, 147, 157);
        public static readonly Color Gold = Color.FromArgb(235, 197, 130);
        public static readonly Color Aqua = Color.FromArgb(149, 218, 216);
        public static readonly Color Rose = Color.FromArgb(237, 173, 163);
        public static readonly Icon WindowIcon = LoadIcon();

        public static Font Type(float points, bool bold = false)
        {
            return new Font("Microsoft YaHei UI", points, bold ? FontStyle.Bold : FontStyle.Regular);
        }

        public static Label Caption(string text, float points, Color color, bool bold = false)
        {
            return new Label {
                Text = text, Font = Type(points, bold), ForeColor = color, BackColor = Color.Transparent,
                UseMnemonic = false, TextAlign = ContentAlignment.MiddleLeft, Dock = DockStyle.Fill,
                Margin = Padding.Empty
            };
        }

        public static void StyleWindow(Form window)
        {
            window.Icon = WindowIcon;
            window.BackColor = Background;
            window.ForeColor = Text;
            window.Font = Type(10);
            window.AutoScaleDimensions = new SizeF(96, 96);
            window.AutoScaleMode = AutoScaleMode.Dpi;
            window.HandleCreated += delegate {
                int dark = 1;
                DwmSetWindowAttribute(window.Handle, 20, ref dark, sizeof(int));
            };
        }

        public static void StyleButton(Button button, bool primary = false, Color? foreground = null)
        {
            button.AutoSize = false;
            button.FlatStyle = FlatStyle.Flat;
            button.UseVisualStyleBackColor = false;
            button.Cursor = Cursors.Hand;
            button.BackColor = primary ? Gold : Panel;
            button.ForeColor = foreground ?? (primary ? Background : Text);
            button.Font = Type(primary ? 12 : 9.5F, primary);
            button.FlatAppearance.BorderColor = primary ? Gold : Line;
            button.FlatAppearance.MouseOverBackColor = primary
                ? Color.FromArgb(255, 221, 164) : Color.FromArgb(31, 53, 66);
            button.FlatAppearance.MouseDownBackColor = primary
                ? Color.FromArgb(212, 171, 108) : Color.FromArgb(38, 63, 75);
        }

        public static void StyleToggle(CheckBox toggle)
        {
            toggle.ForeColor = Muted;
            toggle.Font = Type(9.5F);
            toggle.BackColor = Color.Transparent;
            toggle.Margin = Padding.Empty;
            toggle.TextAlign = ContentAlignment.MiddleLeft;
            toggle.Cursor = Cursors.Hand;
        }

        private static Icon LoadIcon()
        {
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("hextech.ico"))
                return new Icon(stream, 48, 48);
        }

        [DllImport("dwmapi.dll")]
        private static extern int DwmSetWindowAttribute(IntPtr window, int attribute, ref int value, int length);
    }

    internal sealed class LauncherButton : Button
    {
        protected override void OnPaint(PaintEventArgs e)
        {
            if (Enabled)
            {
                base.OnPaint(e);
                return;
            }
            e.Graphics.Clear(Brand.Panel);
            using (var border = new Pen(Brand.Line))
                e.Graphics.DrawRectangle(border, 0, 0, ClientSize.Width - 1, ClientSize.Height - 1);
            TextRenderer.DrawText(e.Graphics, Text, Font, ClientRectangle, Brand.Disabled,
                TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis);
        }
    }

    internal sealed class CampaignArt : Panel
    {
        private readonly Image picture;

        public CampaignArt()
        {
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("campaign.jpg"))
            using (var decoded = Image.FromStream(stream))
                picture = new Bitmap(decoded);
            BackColor = Brand.Background;
            DoubleBuffered = true;
        }

        protected override void OnPaintBackground(PaintEventArgs e)
        {
            if (Width == 0 || Height == 0)
                return;
            float scale = Math.Max(Width / (float)picture.Width, Height / (float)picture.Height);
            float width = picture.Width * scale;
            float height = picture.Height * scale;
            float x = (Width - width) / 2;
            float y = (Height - height) / 2;
            e.Graphics.InterpolationMode = InterpolationMode.HighQualityBicubic;
            e.Graphics.DrawImage(picture, new RectangleF(x, y, width, height));
            using (var fade = new LinearGradientBrush(ClientRectangle,
                Color.FromArgb(120, 5, 15, 24), Color.FromArgb(0, 5, 15, 24), LinearGradientMode.Vertical))
            using (var border = new SolidBrush(Color.FromArgb(174, 136, 75)))
            {
                e.Graphics.FillRectangle(fade, ClientRectangle);
                e.Graphics.FillRectangle(border, Width - 1, 0, 1, Height);
            }
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
                picture.Dispose();
            base.Dispose(disposing);
        }
    }
}
