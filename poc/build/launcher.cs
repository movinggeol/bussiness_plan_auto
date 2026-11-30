// 설비편집.exe 실행기(docs/local_exe.md 6장). Windows 기본 C# 컴파일러(.NET Framework 4.5 이상, C# 5)로 만든다.
// 만드는 방법: poc/build/build_dist.py 가 csc.exe /codepage:65001 로 컴파일한다.
//
// 실행 방식(위에서부터 먼저 맞는 것)
//   개발 PC  settings.env 에 BPA_APP_DIR(저장소 poc 폴더)이 있으면 그 코드를 BPA_PYTHON(없으면 PATH 의 python.exe)으로 실행한다.
//            판 확인을 하지 않는다. 설정 파일은 저장소 .env 를 쓴다(BPA_ENV_FILE 을 넘기지 않는다).
//   시험용   실행기 옆에 python\ 과 app\ 이 있으면(out\dist 빌드) 그것을 실행한다. 판 확인을 하지 않는다.
//   배포     %LOCALAPPDATA%\설비편집\program 에 받은 프로그램을 실행한다. 시작할 때 NAS 배포 폴더(BPA_UPDATE_DIR)의
//            최신 판과 비교해 새 판이면 묻고 바뀐 부분만 받는다. 처음이면 묻지 않고 받는다.
//
// 공통
//   1. 이미 실행 중이면(run.json 의 포트가 답하면) 브라우저만 연다(판도 바꾸지 않는다).
//   2. 사용자 설정(%APPDATA%\설비편집\settings.env)이 없으면 기본값으로 만든다.
//   3. 8765부터 비어 있는 포트를 골라 python.exe 로 bpa.py layout 을 숨긴 콘솔로 띄운다
//      (pythonw 를 쓰면 한글·PowerShell·Claude Code 를 부를 때 창이 깜박인다).
//   4. 서버가 답하면 기본 브라우저로 화면을 연다. 20초 안에 답하지 않으면 기록 위치를 알린다.
//   5. 서버는 화면의 "프로그램 끝내기"로 끝나고, 브라우저를 닫은 채 30분(BPA_IDLE_EXIT_MIN)이 지나도 끝난다.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

static class Launcher
{
    const string AppName = "설비편집";
    const string DefaultUpdateDir = @"\\RoemKY\기획팀\2. 라이브러리\ㅎ.자동화 프로그램 파일\모델";
    const string FilesDir = "_files";          // NAS 배포 폴더 안의 부품 압축 파일(내용 해시가 이름에 들어간다)
    const int FirstPort = 8765;
    const int WaitSeconds = 20;
    const int NasSeconds = 8;                  // NAS 에 닿는지 기다리는 시간(연결이 없을 때 오래 멈추지 않게)
    const int IdleExitMinutes = 30;            // 화면 알림(1분마다)이 이만큼 없으면 서버가 스스로 끝난다(docs/local_exe.md 5.3절)
    static readonly Regex VersionRe = new Regex(@"^(\d{4}\.\d{2}\.\d{2})-(\d+)$");
    // (release.txt 의 키, 프로그램 폴더 안의 위치)
    static readonly string[][] Parts = {
        new[] { "python", @"python" },
        new[] { "poc", @"app\poc" },
        new[] { "templates", @"app\samples\templates" },
    };

    static string exePath, exeDir, userDir, localDir, logDir, settingsFile, runFile;

    [STAThread]
    static int Main()
    {
        exePath = Application.ExecutablePath;
        exeDir = Path.GetDirectoryName(exePath);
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
                // 다른 실행기가 서버를 띄우거나 판을 받는 중이다. 끝날 때까지 기다렸다가 그 서버를 연다.
                try { mutex.WaitOne(TimeSpan.FromMinutes(10)); } catch (AbandonedMutexException) { }
            }
            try
            {
                return Run();
            }
            catch (Exception e)
            {
                Log("오류: " + e);
                Error("실행하지 못했습니다.\n\n" + e.Message + "\n\n기록: " + LauncherLog());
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
        TryDelete(exePath + ".old");   // 지난번에 바꿔 넣은 실행기의 이전 파일

        int running = RunningPort();
        if (running > 0)
        {
            OpenBrowser(running);
            return 0;
        }

        EnsureSettings();
        string python, script;
        bool devMode = false;
        string appDir = Setting("BPA_APP_DIR");
        if (!string.IsNullOrEmpty(appDir))
        {
            devMode = true;
            script = Path.Combine(appDir, "bpa.py");
            python = Setting("BPA_PYTHON");
            if (string.IsNullOrEmpty(python)) python = FindOnPath("python.exe");
            if (string.IsNullOrEmpty(python) || !File.Exists(python))
                throw new Exception("개발 PC 실행(BPA_APP_DIR)에 쓸 Python 을 찾지 못했습니다. settings.env 에 BPA_PYTHON=<python.exe 경로> 를 넣으십시오.");
            if (!File.Exists(script))
                throw new Exception("BPA_APP_DIR 에 bpa.py 가 없습니다: " + appDir);
        }
        else
        {
            string program = IsProgramDir(exeDir) ? exeDir : Path.Combine(localDir, "program");
            if (program != exeDir) CheckUpdate(program);
            python = Path.Combine(program, @"python\python.exe");
            script = Path.Combine(program, @"app\poc\bpa.py");
            if (!IsProgramDir(program))
                throw new Exception("프로그램 파일이 없습니다. NAS 배포 폴더에 연결한 뒤 다시 실행하십시오.\n" + UpdateDir());
        }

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
        psi.EnvironmentVariables["BPA_LOG_FILE"] = log;
        psi.EnvironmentVariables["BPA_IDLE_EXIT_MIN"] = IdleExitMinutes.ToString();   // 브라우저를 닫은 채 이만큼 지나면 서버가 끝난다
        if (!devMode) psi.EnvironmentVariables["BPA_ENV_FILE"] = settingsFile;
        Log("서버 시작: " + python + " " + psi.Arguments + (devMode ? " (개발 PC)" : ""));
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

    static bool IsProgramDir(string dir)
    {
        return File.Exists(Path.Combine(dir, @"python\python.exe")) && File.Exists(Path.Combine(dir, @"app\poc\bpa.py"));
    }

    // ---- 판 올리기(docs/local_exe.md 6.3절)

    static string UpdateDir()
    {
        string d = Setting("BPA_UPDATE_DIR");
        return string.IsNullOrEmpty(d) ? DefaultUpdateDir : d;
    }

    // NAS 의 가장 높은 판 폴더(release.txt 가 있는 것). 닿지 않거나 없으면 null
    static string NewestRelease(string updateDir)
    {
        if (!Directory.Exists(updateDir)) return null;
        string best = null;
        foreach (string d in Directory.GetDirectories(updateDir))
        {
            string name = Path.GetFileName(d);
            if (!VersionRe.IsMatch(name) || !File.Exists(Path.Combine(d, "release.txt"))) continue;
            if (best == null || CompareVersion(name, Path.GetFileName(best)) > 0) best = d;
        }
        return best;
    }

    static int CompareVersion(string a, string b)
    {
        Match ma = VersionRe.Match(a ?? ""), mb = VersionRe.Match(b ?? "");
        if (!ma.Success) return mb.Success ? -1 : 0;
        if (!mb.Success) return 1;
        int c = string.CompareOrdinal(ma.Groups[1].Value, mb.Groups[1].Value);
        return c != 0 ? c : int.Parse(ma.Groups[2].Value).CompareTo(int.Parse(mb.Groups[2].Value));
    }

    static void CheckUpdate(string program)
    {
        string updateDir = UpdateDir();
        string release = null;
        Task<string> find = Task.Run(() => NewestRelease(updateDir));
        try
        {
            if (find.Wait(TimeSpan.FromSeconds(NasSeconds))) release = find.Result;
        }
        catch (AggregateException e)
        {
            Log("판 확인 실패: " + e.InnerException.Message);
        }
        bool installed = IsProgramDir(program);
        if (release == null)
        {
            Log("판 확인: NAS 배포 폴더에 닿지 않거나 판이 없습니다(" + updateDir + ")");
            return;
        }
        string newest = Path.GetFileName(release);
        string current = ReadFirstLine(Path.Combine(program, "version.txt"));
        if (installed && CompareVersion(newest, current) <= 0) return;
        if (installed)
        {
            DialogResult ans = MessageBox.Show("새 판이 있습니다. 지금 바꾸시겠습니까?\n\n지금 판: " + current + "\n새 판: " + newest +
                "\n\n바뀐 내용: " + Path.Combine(release, "바뀐 내용.txt"), AppName, MessageBoxButtons.YesNo, MessageBoxIcon.Question);
            if (ans != DialogResult.Yes) return;
        }
        Exception err = null;
        WithProgress(installed ? "새 판(" + newest + ")을 받고 있습니다." : "처음 실행합니다. 프로그램 파일을 받고 있습니다(1~2분).", delegate
        {
            try { Install(updateDir, release, program); }
            catch (Exception e) { err = e; }
        });
        if (err != null)
        {
            Log("판 받기 실패: " + err);
            if (!IsProgramDir(program)) throw new Exception("프로그램 파일을 받지 못했습니다.\n" + err.Message);
            MessageBox.Show("새 판을 받지 못해 지금 판으로 실행합니다.\n\n" + err.Message, AppName, MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
    }

    // release 의 부품 중 바뀐 것만 받아 바꿔 넣는다. 부품마다 이전 폴더를 .old 로 하나 남긴다(되돌리기용).
    static void Install(string updateDir, string release, string program)
    {
        Dictionary<string, string> rel = ReadKv(Path.Combine(release, "release.txt"));
        string partsFile = Path.Combine(program, "parts.txt");
        Dictionary<string, string> have = ReadKv(partsFile);
        string download = Path.Combine(program, "_download");
        Directory.CreateDirectory(download);
        foreach (string[] part in Parts)
        {
            string want;
            if (!rel.TryGetValue(part[0], out want)) throw new Exception("release.txt 에 " + part[0] + " 가 없습니다");
            string target = Path.Combine(program, part[1]);
            string had;
            if (have.TryGetValue(part[0], out had) && had == want && Directory.Exists(target)) continue;
            string zip = Path.Combine(download, want);
            Log("받기: " + want);
            File.Copy(Path.Combine(updateDir, FilesDir, want), zip, true);
            string staging = target + ".new", old = target + ".old";
            DeleteDir(staging);
            ZipFile.ExtractToDirectory(zip, staging);
            DeleteDir(old);
            Directory.CreateDirectory(Path.GetDirectoryName(target));
            if (Directory.Exists(target)) Directory.Move(target, old);
            try
            {
                Directory.Move(staging, target);
            }
            catch
            {
                if (Directory.Exists(old) && !Directory.Exists(target)) Directory.Move(old, target);
                throw;
            }
            have[part[0]] = want;
            WriteKv(partsFile, have);
            TryDelete(zip);
        }
        string version = Path.GetFileName(release);
        File.WriteAllText(Path.Combine(program, "version.txt"), version + "\r\n", new UTF8Encoding(false));
        Log("판 바꿈: " + version);
        UpdateSelf(release, rel);
    }

    // 실행기 자신도 새 판의 것으로 바꾼다(다음 실행부터). 실행 중인 파일은 이름을 바꿀 수 있으므로 .old 로 옮기고 새 파일을 둔다.
    // NAS 에 있는 실행기를 바로 눌렀을 때는 NAS 파일을 건드리지 않는다.
    static void UpdateSelf(string release, Dictionary<string, string> rel)
    {
        string want, src = Path.Combine(release, AppName + ".exe");
        if (!rel.TryGetValue("launcher", out want) || !File.Exists(src) || exePath.StartsWith(@"\\")) return;
        if (string.Equals(Sha256(exePath), want, StringComparison.OrdinalIgnoreCase)) return;
        try
        {
            TryDelete(exePath + ".old");
            File.Move(exePath, exePath + ".old");
            File.Copy(src, exePath);
            Log("실행기 바꿈: " + exePath);
        }
        catch (Exception e)
        {
            Log("실행기를 바꾸지 못함: " + e.Message);
            if (!File.Exists(exePath) && File.Exists(exePath + ".old")) File.Move(exePath + ".old", exePath);
        }
    }

    static void WithProgress(string text, Action work)
    {
        Form f = new Form();
        f.Text = AppName;
        f.Width = 420;
        f.Height = 130;
        f.FormBorderStyle = FormBorderStyle.FixedDialog;
        f.ControlBox = false;
        f.StartPosition = FormStartPosition.CenterScreen;
        Label l = new Label();
        l.Text = text;
        l.Dock = DockStyle.Fill;
        l.TextAlign = System.Drawing.ContentAlignment.MiddleCenter;
        f.Controls.Add(l);
        f.Shown += delegate
        {
            ThreadPool.QueueUserWorkItem(delegate
            {
                work();
                f.BeginInvoke((Action)delegate { f.Close(); });
            });
        };
        Application.Run(f);
    }

    // ---- 서버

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

    // ---- 설정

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
            "# CLAUDE_CLI=\r\n" +
            "# 새 판을 확인할 NAS 배포 폴더(비우면 " + DefaultUpdateDir + ")\r\n" +
            "# BPA_UPDATE_DIR=\r\n";
        File.WriteAllText(settingsFile, text, new UTF8Encoding(false));
    }

    static string Setting(string name)
    {
        string v;
        return ReadKv(settingsFile).TryGetValue(name, out v) ? v : null;
    }

    static Dictionary<string, string> ReadKv(string path)
    {
        Dictionary<string, string> d = new Dictionary<string, string>();
        if (!File.Exists(path)) return d;
        foreach (string raw in File.ReadAllLines(path, Encoding.UTF8))
        {
            string line = raw.Trim();
            if (line.Length == 0 || line.StartsWith("#")) continue;
            int i = line.IndexOf('=');
            if (i > 0) d[line.Substring(0, i).Trim()] = line.Substring(i + 1).Trim().Trim('"', '\'');
        }
        return d;
    }

    static void WriteKv(string path, Dictionary<string, string> d)
    {
        StringBuilder sb = new StringBuilder();
        foreach (KeyValuePair<string, string> kv in d) sb.Append(kv.Key).Append('=').Append(kv.Value).Append("\r\n");
        File.WriteAllText(path, sb.ToString(), new UTF8Encoding(false));
    }

    static string FindOnPath(string exe)
    {
        foreach (string dir in (Environment.GetEnvironmentVariable("PATH") ?? "").Split(';'))
        {
            if (dir.Trim().Length == 0 || dir.IndexOf("WindowsApps", StringComparison.OrdinalIgnoreCase) >= 0) continue;
            try
            {
                string p = Path.Combine(dir.Trim(), exe);
                if (File.Exists(p)) return p;
            }
            catch (ArgumentException) { }
        }
        return null;
    }

    // ---- 도움 함수

    static string ReadFirstLine(string path)
    {
        if (!File.Exists(path)) return "";
        foreach (string line in File.ReadAllLines(path, Encoding.UTF8)) return line.Trim();
        return "";
    }

    static string Sha256(string path)
    {
        using (SHA256 h = SHA256.Create())
        using (FileStream fs = File.OpenRead(path))
        {
            return BitConverter.ToString(h.ComputeHash(fs)).Replace("-", "").ToLowerInvariant();
        }
    }

    static void TryDelete(string path)
    {
        try { if (File.Exists(path)) File.Delete(path); } catch (Exception) { }
    }

    static void DeleteDir(string path)
    {
        if (Directory.Exists(path)) Directory.Delete(path, true);
    }

    static string LauncherLog()
    {
        return Path.Combine(logDir, "launcher.log");
    }

    static void Log(string text)
    {
        try
        {
            Directory.CreateDirectory(logDir);
            File.AppendAllText(LauncherLog(), "[" + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "] " + text + "\r\n", new UTF8Encoding(false));
        }
        catch (Exception) { }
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
