// NfoForge.exe of the portable web UI release: runs the Python beside it on `nfoforge serve --tray`, or on the
// arguments given. Built by scripts/build_portable.py with the csc.exe that is part of Windows.
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Windows.Forms;

static class Launcher
{
    [STAThread]
    static int Main(string[] args)
    {
        string root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        string python = Path.Combine(root, "runtime", "pythonw.exe");
        if (!File.Exists(python))
        {
            return Fail("Python wasn't found at " + python + ".\nExtract the whole folder again.");
        }
        string[] command = args.Length > 0 ? args : new[] { "serve", "--tray" };
        var info = new ProcessStartInfo(python)
        {
            Arguments = "-I -m nfoforge.cli " + string.Join(" ", command.Select(Quote)),
            WorkingDirectory = root,
            UseShellExecute = false,
        };
        try
        {
            Process.Start(info);
            return 0;
        }
        catch (Exception e)
        {
            return Fail("NfoForge didn't start: " + e.Message);
        }
    }

    static int Fail(string text)
    {
        MessageBox.Show(text, "NfoForge", MessageBoxButtons.OK, MessageBoxIcon.Error);
        return 1;
    }

    // as the C runtime reads it: backslashes count only in front of a quote
    static string Quote(string arg)
    {
        if (arg.Length > 0 && arg.IndexOfAny(new[] { ' ', '\t', '"' }) < 0) return arg;
        var quoted = new System.Text.StringBuilder("\"");
        int slashes = 0;
        foreach (char c in arg)
        {
            if (c == '\\') { slashes++; continue; }
            quoted.Append('\\', c == '"' ? slashes * 2 + 1 : slashes);
            quoted.Append(c);
            slashes = 0;
        }
        return quoted.Append('\\', slashes * 2).Append('"').ToString();
    }
}
