// NfoForge.exe of the portable web UI release: runs the Python beside it on `nfoforge serve --tray`, or on the
// arguments given. When NfoForge has put a new release in `update` (nfoforge/server/updates.py), swaps the folders
// first: here nothing of NfoForge is running. Built by scripts/build_portable.py with the csc.exe that is part of
// Windows, so in C# 5.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading;
using System.Windows.Forms;

static class Launcher
{
    // how long NfoForge may take to end
    const int WaitSeconds = 45;

    [STAThread]
    static int Main(string[] args)
    {
        string root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        string update = Path.Combine(root, "update");
        if (Pending(update))
        {
            bool mine;
            // a second start waits for the first, and then finds nothing left to do
            using (var one = new Mutex(false, "Local\\NfoForge-update-" + (uint)root.ToLowerInvariant().GetHashCode()))
            {
                try { mine = one.WaitOne(TimeSpan.FromSeconds(WaitSeconds * 2)); }
                catch (AbandonedMutexException) { mine = true; }
                if (!mine) return Fail("NfoForge is still being updated. Start it again in a minute.");
                try
                {
                    if (Pending(update)) Swap(root, update);
                }
                catch (Exception e)
                {
                    return Fail("The update could not be undone: " + e.Message + "\n\nThe earlier files are in " +
                        Path.Combine(update, "old") + ".");
                }
                finally { one.ReleaseMutex(); }
            }
        }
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

    static bool Pending(string update)
    {
        return File.Exists(Path.Combine(update, "ready")) || File.Exists(Path.Combine(update, "undoing"));
    }

    // Everything in update\new takes the place of what has its name, which goes to update\old. All of it or nothing:
    // when one part cannot be moved, those before it go back. Cut short, the next start carries on where it was.
    static void Swap(string root, string update)
    {
        string ready = Path.Combine(update, "ready"), undoing = Path.Combine(update, "undoing");
        string fresh = Path.Combine(update, "new"), old = Path.Combine(update, "old");
        if (File.Exists(ready))
        {
            try
            {
                foreach (string name in Parts(fresh))
                {
                    string target = Path.Combine(root, name), kept = Path.Combine(old, name);
                    Directory.CreateDirectory(Path.GetDirectoryName(target));
                    Directory.CreateDirectory(Path.GetDirectoryName(kept));
                    if (Exists(target)) Patiently(() => Move(target, kept));
                    Patiently(() => Move(Path.Combine(fresh, name), target));
                }
                File.Delete(ready);
                return;
            }
            catch (Exception e)
            {
                File.Move(ready, undoing);
                File.WriteAllText(undoing, e.Message);
            }
        }
        giveUp = DateTime.UtcNow.AddSeconds(WaitSeconds);
        foreach (string name in Directory.Exists(old) ? Parts(old).Reverse() : new string[0])
        {
            string target = Path.Combine(root, name);
            if (Exists(target)) Patiently(() => Move(target, Path.Combine(update, "failed-" + Guid.NewGuid())));
            Patiently(() => Move(Path.Combine(old, name), target));
        }
        File.WriteAllText(Path.Combine(update, "failed.txt"),
            "The update was not installed, because a file was in use or could not be moved: " + File.ReadAllText(undoing));
        File.Delete(undoing);
    }

    // `runtime` first: it is what a NfoForge still running has open. This program last. Each tool on its own, so that
    // others put in `tools` stay.
    static IEnumerable<string> Parts(string fresh)
    {
        return new DirectoryInfo(fresh).GetFileSystemInfos()
            .SelectMany(i => i.Name == "tools"
                ? new DirectoryInfo(i.FullName).GetFileSystemInfos().Select(t => "tools\\" + t.Name)
                : new[] { i.Name })
            .OrderBy(n => n == "runtime" ? 0 : n == "NfoForge.exe" ? 2 : 1)
            .ToList();
    }

    static bool Exists(string path)
    {
        return File.Exists(path) || Directory.Exists(path);
    }

    static void Move(string from, string to)
    {
        if (Directory.Exists(from)) Directory.Move(from, to);
        else File.Move(from, to);
    }

    static DateTime giveUp = DateTime.UtcNow.AddSeconds(WaitSeconds);

    // while NfoForge ends, or a virus scanner looks at what is new
    static void Patiently(Action move)
    {
        while (true)
        {
            try { move(); return; }
            catch (Exception e)
            {
                if (!(e is IOException || e is UnauthorizedAccessException) || DateTime.UtcNow > giveUp) throw;
            }
            Thread.Sleep(250);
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
