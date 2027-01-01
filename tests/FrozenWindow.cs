// Copyright (c) 2027 Alan Wang
// Compile as an x86 Windows program. Only this test's own off-screen window hangs.
using System;
using System.Drawing;
using System.Threading;
using System.Windows.Forms;

internal class FrozenWindow : Form
{
    protected override bool ShowWithoutActivation { get { return true; } }

    [STAThread]
    private static void Main()
    {
        var window = new FrozenWindow {
            StartPosition = FormStartPosition.Manual, Location = new Point(-20000, -20000),
            Opacity = 0.01, Text = "CHM hang test"
        };
        window.Shown += delegate {
            window.BeginInvoke((Action)delegate {
                window.Hide();
                window.Show();
                Thread.Sleep(52000);
                window.Close();
            });
        };
        Application.Run(window);
    }
}
