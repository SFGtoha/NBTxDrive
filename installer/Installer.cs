using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Text;
using System.Threading.Tasks;

static class Installer
{
    static string ReadResource(string name)
    {
        using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream(name))
        using (var reader = new StreamReader(stream))
            return reader.ReadToEnd().Replace("\r\n", "\n");
    }

    static string Quote(string value)
    {
        return "\"" + value.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\"";
    }

    static int Run(string action, string host)
    {
        string script = ReadResource("remote.sh");
        string command = "sh -c '" + script.Replace("'", "'\\''") + "' nbt-xdrive " + action;
        bool upload = action == "check" || action == "install" || action == "install-confirmed";
        var options = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, @"OpenSSH\ssh.exe"));
        options.Arguments = "-o ConnectTimeout=10 -o HostKeyAlgorithms=+ssh-rsa -o StrictHostKeyChecking=ask -T root@" + host + " " + Quote(command);
        options.UseShellExecute = false;
        options.RedirectStandardInput = upload;
        options.RedirectStandardOutput = true;
        using (var ssh = Process.Start(options))
        {
            Task<string> output = ssh.StandardOutput.ReadToEndAsync();
            if (upload)
            {
                using (var payload = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.tar"))
                using (var stdin = ssh.StandardInput.BaseStream)
                    payload.CopyTo(stdin);
            }
            if (!ssh.WaitForExit(90000))
            {
                ssh.Kill();
                throw new IOException("SSH timed out. Check the NBT state before retrying.");
            }
            Console.Write(output.Result);
            if (action == "logs" && ssh.ExitCode == 0)
            {
                string path = Path.GetFullPath("NbtXDrive-" + DateTime.UtcNow.ToString("yyyyMMdd-HHmmss") + ".log");
                File.WriteAllText(path, output.Result, Encoding.UTF8);
                Console.WriteLine("Saved: " + path);
            }
            return ssh.ExitCode;
        }
    }

    static int Main(string[] args)
    {
        if (args.Length == 1 && args[0] == "--self-test")
        {
            using (var payload = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.tar"))
                return payload != null && payload.Length > 0 && ReadResource("remote.sh").Contains("0F1BD0") ? 0 : 1;
        }
        try
        {
            Console.WriteLine("NbtXDrive | check / install / rollback / uninstall / logs");
            Console.Write("Action: ");
            string action = Console.ReadLine();
            if (action != "check" && action != "install" && action != "rollback" && action != "uninstall" && action != "logs")
                return 2;
            Console.Write("NBT IPv4 [169.254.199.99]: ");
            string host = Console.ReadLine();
            if (String.IsNullOrWhiteSpace(host)) host = "169.254.199.99";
            IPAddress address;
            if (!IPAddress.TryParse(host, out address) || address.AddressFamily != AddressFamily.InterNetwork)
                throw new ArgumentException("Enter an IPv4 address.");
            if (action == "uninstall")
            {
                if (Console.IsInputRedirected) return 2;
                Console.Write("Restore xDrive ON before uninstalling. Type UNINSTALL to remove the plugin and its installer backup, or press Enter to cancel: ");
                if (Console.ReadLine() != "UNINSTALL") return 0;
            }
            int result = Run(action, address.ToString());
            if (action != "install" || result != 3 || Console.IsInputRedirected) return result;
            Console.Write("Type I CONFIRM and press Enter to continue, or press Enter to cancel: ");
            if (Console.ReadLine() != "I CONFIRM")
            {
                Console.WriteLine("Cancelled. No plugin was installed.");
                return 0;
            }
            return Run("install-confirmed", address.ToString());
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(error.Message);
            return 1;
        }
        finally
        {
            if (!Console.IsInputRedirected)
            {
                Console.WriteLine("Press Enter to close.");
                Console.ReadLine();
            }
        }
    }
}
