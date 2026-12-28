// A single, movable entry point for the exact portable ZIP tested in CI.
// Build with build_windows_single.ps1 and the Windows .NET Framework compiler.
using System;
using System.Diagnostics;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Security.Cryptography;
using System.Windows.Forms;

[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]
[assembly: AssemblyTitle("BUPT-SipPhone")]
[assembly: AssemblyProduct("BUPT-SipPhone")]
[assembly: AssemblyDescription("BUPT-SipPhone Windows x64 单文件启动程序")]

static class WindowsSingle
{
    const string Folder = "BUPT-SipPhone-win64";
    const string Client = "BUPT-SipPhone.exe";

    static readonly Dictionary<string, string> Hashes = new Dictionary<string, string>();

    static string Digest(Stream s)
    {
        using (var sha = new SHA256CryptoServiceProvider())
            return BitConverter.ToString(sha.ComputeHash(s)).Replace("-", "").ToLowerInvariant();
    }

    // Reuse a sibling deployment only when it is the complete, matching build.
    // This keeps the SIP process at the same path as an existing Windows installation.
    static bool Matches(ZipArchive zip, string parent)
    {
        string folder = Path.Combine(parent, Folder);
        if (!Directory.Exists(folder) || !File.Exists(Path.Combine(folder, Client))) return false;
        if (zip.Entries.Count != Hashes.Count || Directory.GetFiles(folder, "*", SearchOption.AllDirectories).Length != zip.Entries.Count) return false;
        foreach (ZipArchiveEntry item in zip.Entries)
        {
            string path = Path.Combine(parent, item.FullName);
            if (!File.Exists(path) || new FileInfo(path).Length != item.Length) return false;
            string expected;
            if (!Hashes.TryGetValue(item.FullName, out expected)) return false;
            using (var file = File.OpenRead(path))
                if (Digest(file) != expected) return false;
        }
        return true;
    }

    static string Deployment(ZipArchive zip, string digest)
    {
        string sibling = AppDomain.CurrentDomain.BaseDirectory;
        if (Matches(zip, sibling)) return sibling;
        string packages = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                       "BUPT-SipPhone", "Packages");
        string installed = Path.Combine(packages, digest);
        if (Matches(zip, installed)) return installed;
        if (Directory.Exists(installed))
            throw new IOException("本机组件不完整。请关闭程序，移走以下目录后重试。\n" + installed);

        // Publish only complete extractions. Two simultaneous launches can race.
        string temp = Path.Combine(packages, ".staging-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(temp);
        try
        {
            // Extract once. The embedded catalog checks each installed file without a
            // second inflation of the whole archive, including on subsequent launches.
            zip.ExtractToDirectory(temp);
            if (!Matches(zip, temp)) throw new InvalidDataException("内置组件校验失败，请重新获取单文件版。");
            try { Directory.Move(temp, installed); }
            catch (IOException) { if (!Matches(zip, installed)) throw; }
            return installed;
        }
        finally
        {
            if (Directory.Exists(temp)) Directory.Delete(temp, true);
        }
    }

    [STAThread]
    static int Main()
    {
        try
        {
            string parent;
            Assembly launcher = Assembly.GetExecutingAssembly();
            string digest;
            using (var catalog = new StreamReader(launcher.GetManifestResourceStream("desktop.files")))
            {
                digest = catalog.ReadLine();
                string row;
                while ((row = catalog.ReadLine()) != null)
                    Hashes.Add(Folder + "/" + row.Substring(65), row.Substring(0, 64));
            }
            using (Stream payload = launcher.GetManifestResourceStream("desktop.zip"))
            {

                using (var zip = new ZipArchive(payload, ZipArchiveMode.Read))
                    parent = Deployment(zip, digest);
            }
            // Preserve quoting of paths and other arguments supplied to the portable client.
            string line = Environment.CommandLine.TrimStart();
            int split = line.StartsWith("\"") ? line.IndexOf('"', 1) : line.IndexOfAny(new [] { ' ', '\t' });
            string arguments = split < 0 ? "" : line.Substring(split + 1).TrimStart();
            string work = Path.Combine(parent, Folder);
            var start = new ProcessStartInfo(Path.Combine(work, Client), arguments);
            start.WorkingDirectory = work;
            start.UseShellExecute = false;
            using (Process client = Process.Start(start))
            {
                if (arguments.Length == 0) return 0;
                client.WaitForExit();
                return client.ExitCode;
            }
        }
        catch (Exception ex)
        {
            MessageBox.Show("无法打开 BUPT-SipPhone。\n" + ex.Message, "BUPT-SipPhone",
                            MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
