// 설비편집.exe 실행기(docs/local_exe.md 6장). Windows 기본 C# 컴파일러(.NET Framework 4, C# 5)로 만든다.
// 만드는 방법: poc/build/build_dist.py 가 csc.exe /codepage:65001 로 컴파일한다.
//
// 하는 일
//   1. 이미 실행 중이면(run.json 의 포트가 답하면) 브라우저만 연다.
//   2. 사용자 설정(%APPDATA%\설비편집\settings.env)이 없으면 기본값으로 만든다.
//   3. 8765부터 비어 있는 포트를 골라 python\python.exe 로 app\poc\bpa.py layout 을 창 없이 띄운다.
//      (pythonw 대신 python.exe 를 숨긴 콘솔로 띄운다. 한글·PowerShell·Claude Code 를 부를 때 창이 깜박이지 않는다.)
//   4. 서버가 답하면 기본 브라우저로 화면을 연다. 20초 안에 답하지 않으면 기록 위치를 알린다.
using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;

static class Launcher
{
    const string AppName = "설비편집";
    const int FirstPort = 8765;
    const int WaitSeconds = 20;

    static string baseDir, userDir, localDir, logDir, settingsFile, runFile;

    [STAThread]
    static int Main()
    {
        baseDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        userDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), AppName);
        localDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), AppName);
        logDir = Path.Combine(localDir, "logs");
        settingsFile = Path.Combine(userDir, "settings.env");
        runFile = Path.Combine(localDir, "run.json");

        bool created;
        using (Mutex mutex = new Mutex(true, "Local\\SeolbiPyeonjip-Launcher", out created))
        {
            if (!created)
            {
                // 다른 실행기가 서버를 띄우는 중이다. 끝날 때까지 기다렸다가 그 서버를 연다.
                try { mutex.WaitOne(TimeSpan.FromSeconds(WaitSeconds + 5)); } catch (AbandonedMutexException) { }
            }
            try
            {
                return Run();
            }
            catch (Exception e)
            {
                Error("실행하지 못했습니다.\n\n" + e.Message);
                return 1;
            }
            finally
            {
                try { mutex.ReleaseMutex(); } catch (ApplicationException) { }
            }
        }
    }

    static int Run()
    {
        Directory.CreateDirectory(userDir);
        Directory.CreateDirectory(logDir);

        int running = RunningPort();
        if (running > 0)
        {
            OpenBrowser(running);
            return 0;
        }

        string python = Path.Combine(baseDir, "python\\python.exe");
        string script = Path.Combine(baseDir, "app\\poc\\bpa.py");
        if (!File.Exists(python) || !File.Exists(script))
        {
            Error("배포 폴더가 온전하지 않습니다(python 또는 app 폴더가 없습니다).\n\n" + baseDir);
            return 1;
        }

        EnsureSettings();
        string workspace = Setting("BPA_WORKSPACE");
        if (string.IsNullOrEmpty(workspace)) workspace = DefaultWorkspace();

        int port = FreePort();
        string log = Path.Combine(logDir, "server-" + DateTime.Now.ToString("yyyyMMdd") + ".log");

        ProcessStartInfo psi = new ProcessStartInfo(python, "\"" + script + "\" layout --port " + port);
        psi.UseShellExecute = false;
        psi.CreateNoWindow = true;
        psi.WorkingDirectory = Path.GetDirectoryName(script);
        psi.EnvironmentVariables.Remove("PYTHONPATH");
        psi.EnvironmentVariables.Remove("PYTHONHOME");
        psi.EnvironmentVariables["BPA_WORKSPACE"] = workspace;
        psi.EnvironmentVariables["BPA_ENV_FILE"] = settingsFile;
        psi.EnvironmentVariables["BPA_LOG_FILE"] = log;
        Process proc = Process.Start(psi);

        DateTime until = DateTime.Now.AddSeconds(WaitSeconds);
        while (DateTime.Now < until)
        {
            if (proc.HasExited)
            {
                Error("화면 서버가 시작하지 못하고 끝났습니다.\n\n기록: " + log + "\n\n" + Tail(log));
                return 1;
            }
            if (Answers(port))
            {
                File.WriteAllText(runFile, "{\"port\": " + port + ", \"pid\": " + proc.Id + "}", new UTF8Encoding(false));
                OpenBrowser(port);
                return 0;
            }
            Thread.Sleep(300);
        }
        Error("화면 서버가 " + WaitSeconds + "초 안에 답하지 않았습니다.\n\n기록: " + log);
        return 1;
    }

    // run.json 의 포트에서 이 도구가 답하면 그 포트, 아니면 0
    static int RunningPort()
    {
        if (!File.Exists(runFile)) return 0;
        Match m = Regex.Match(File.ReadAllText(runFile), "\"port\"\\s*:\\s*(\\d+)");
        if (!m.Success) return 0;
        int port = int.Parse(m.Groups[1].Value);
        return Answers(port) ? port : 0;
    }

    static bool Answers(int port)
    {
        try
        {
            HttpWebRequest req = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:" + port + "/api/workspace");
            req.Proxy = null;
            req.Timeout = 1500;
            using (HttpWebResponse res = (HttpWebResponse)req.GetResponse())
            using (StreamReader r = new StreamReader(res.GetResponseStream(), Encoding.UTF8))
            {
                return res.StatusCode == HttpStatusCode.OK && r.ReadToEnd().Contains("\"api_version\"");
            }
        }
        catch (WebException)
        {
            return false;
        }
    }

    static int FreePort()
    {
        for (int p = FirstPort; p < FirstPort + 100; p++)
        {
            TcpListener l = new TcpListener(IPAddress.Loopback, p);
            try
            {
                l.Start();
                l.Stop();
                return p;
            }
            catch (SocketException) { }
        }
        throw new Exception("비어 있는 포트가 없습니다(" + FirstPort + "~" + (FirstPort + 99) + ").");
    }

    static string DefaultWorkspace()
    {
        return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), "사업계획서 설비");
    }

    static void EnsureSettings()
    {
        if (File.Exists(settingsFile)) return;
        string text =
            "# 설비편집 사용자 설정(이름=값). 줄 앞의 # 을 지우고 값을 넣으면 쓴다. 바꾼 뒤에는 프로그램을 다시 실행한다.\r\n" +
            "# 작업 폴더(고객사 폴더들을 담는 폴더)\r\n" +
            "BPA_WORKSPACE=" + DefaultWorkspace() + "\r\n" +
            "# 설비 찾기·장소 찾기에 쓸 모델(비우면 기본 모델)\r\n" +
            "# ANTHROPIC_MODEL=\r\n" +
            "# Claude Code 실행 파일 위치(비우면 자동으로 찾는다)\r\n" +
            "# CLAUDE_CLI=\r\n";
        File.WriteAllText(settingsFile, text, new UTF8Encoding(false));
    }

    static string Setting(string name)
    {
        if (!File.Exists(settingsFile)) return null;
        foreach (string raw in File.ReadAllLines(settingsFile, Encoding.UTF8))
        {
            string line = raw.Trim();
            if (line.Length == 0 || line.StartsWith("#")) continue;
            int i = line.IndexOf('=');
            if (i > 0 && line.Substring(0, i).Trim() == name)
                return line.Substring(i + 1).Trim().Trim('"', '\'');
        }
        return null;
    }

    static string Tail(string path)
    {
        try
        {
            using (FileStream fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
            using (StreamReader r = new StreamReader(fs, Encoding.UTF8))
            {
                string all = r.ReadToEnd();
                return all.Length > 1500 ? "..." + all.Substring(all.Length - 1500) : all;
            }
        }
        catch (IOException)
        {
            return "";
        }
    }

    static void OpenBrowser(int port)
    {
        Process.Start("http://127.0.0.1:" + port + "/");
    }

    static void Error(string message)
    {
        MessageBox.Show(message, AppName, MessageBoxButtons.OK, MessageBoxIcon.Error);
    }
}
