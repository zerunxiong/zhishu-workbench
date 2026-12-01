using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

namespace KnowledgeStudio
{
    static class Program
    {
        private const string MutexName = @"Local\KnowledgeStudioAppMutex_v1";
        private const string WakeEventName = @"Local\KnowledgeStudioWakeEvent_v1";
        private const string RunRegPath = @"Software\Microsoft\Windows\CurrentVersion\Run";
        private const string RunRegName = "KnowledgeStudio";

        [STAThread]
        static void Main(string[] args)
        {
            bool trayOnly = false;
            foreach (string a in args)
            {
                if (string.Equals(a, "--tray-only", StringComparison.OrdinalIgnoreCase))
                    trayOnly = true;
            }

            bool createdNew;
            using (Mutex mutex = new Mutex(true, MutexName, out createdNew))
            {
                if (!createdNew)
                {
                    // 已在运行：唤醒已有实例打开桌面窗口后立即退出
                    try
                    {
                        using (EventWaitHandle evt = EventWaitHandle.OpenExisting(WakeEventName))
                        {
                            evt.Set();
                        }
                    }
                    catch { }
                    return;
                }

                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                using (StudioTrayContext ctx = new StudioTrayContext(trayOnly))
                {
                    Application.Run(ctx);
                }
            }
        }

        public static bool IsAutoStartEnabled()
        {
            try
            {
                using (RegistryKey key = Registry.CurrentUser.OpenSubKey(RunRegPath, false))
                {
                    if (key == null) return false;
                    object val = key.GetValue(RunRegName);
                    return val != null && val.ToString().Length > 0;
                }
            }
            catch { return false; }
        }

        public static void SetAutoStart(bool enable, string exePath)
        {
            try
            {
                using (RegistryKey key = Registry.CurrentUser.OpenSubKey(RunRegPath, true))
                {
                    if (key == null) return;
                    if (enable)
                        key.SetValue(RunRegName, "\"" + exePath + "\" --tray-only");
                    else
                        key.DeleteValue(RunRegName, false);
                }
            }
            catch { }
        }
    }

    class StudioTrayContext : ApplicationContext
    {
        private readonly NotifyIcon _tray;
        private readonly string _rootDir;
        private readonly string _exePath;
        private int _port;
        private string _baseUrl;
        private Process _serverProc;
        private EventWaitHandle _wakeEvent;
        private Thread _wakeThread;
        private System.Windows.Forms.Timer _statusTimer;
        private volatile bool _exiting = false;
        private ToolStripMenuItem _miAutoStart;

        public StudioTrayContext(bool trayOnly)
        {
            WebRequest.DefaultWebProxy = null; // 禁用 .NET 默认 WPAD 代理自动探测阻塞，实现毫秒级本地通信
            _exePath = Application.ExecutablePath;
            _rootDir = Path.GetDirectoryName(_exePath);
            _port = ReadConfiguredPort(_rootDir);
            _baseUrl = "http://127.0.0.1:" + _port;

            Icon appIcon = SystemIcons.Application;
            string icoPath = Path.Combine(_rootDir, "assets", "app.ico");
            if (File.Exists(icoPath))
            {
                try { appIcon = new Icon(icoPath); } catch { }
            }

            ContextMenuStrip menu = new ContextMenuStrip();
            var miOpen = new ToolStripMenuItem("🖥️ 打开知枢工作台", null, (s, e) => OpenAppWindow());
            miOpen.Font = new Font(menu.Font, FontStyle.Bold);

            var miClip = new ToolStripMenuItem("📋 收录剪贴板链接/口令", null, (s, e) => IngestClipboard());
            var miSync = new ToolStripMenuItem("🔄 立即静默同步收藏夹", null, (s, e) => TriggerSyncAll());
            var miVault = new ToolStripMenuItem("📂 打开本地笔记目录", null, (s, e) => OpenVaultFolder());

            _miAutoStart = new ToolStripMenuItem("🚀 开机自动驻留托盘", null, (s, e) => ToggleAutoStart());
            _miAutoStart.Checked = Program.IsAutoStartEnabled();

            var miExit = new ToolStripMenuItem("❌ 彻底退出知枢", null, (s, e) => ShutdownAll());

            menu.Items.Add(miOpen);
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(miClip);
            menu.Items.Add(miSync);
            menu.Items.Add(miVault);
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(_miAutoStart);
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(miExit);

            _tray = new NotifyIcon
            {
                Icon = appIcon,
                Text = "知枢工作台 · 正在启动引擎…",
                ContextMenuStrip = menu,
                Visible = true
            };
            _tray.DoubleClick += (s, e) => OpenAppWindow();

            // 监听二次双击图标唤醒事件
            _wakeEvent = new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\KnowledgeStudioWakeEvent_v1");
            _wakeThread = new Thread(WakeLoop) { IsBackground = true };
            _wakeThread.Start();

            // 启动后台核心服务并在就绪后打开独立窗口
            ThreadPool.QueueUserWorkItem(_ =>
            {
                bool ok = EnsureBackendStarted();
                if (ok)
                {
                    UpdateTooltip();
                    if (!trayOnly)
                        OpenAppWindow();
                    else
                        ShowBalloon("知枢工作台已在托盘就绪", "后台静默守候收藏夹同步，双击托盘图标可随时打开工作台。");
                }
                else
                {
                    ShowBalloon("知枢后台服务启动异常", "请检查 data/server.log 日志或运行环境。", ToolTipIcon.Warning);
                }
            });

            _statusTimer = new System.Windows.Forms.Timer { Interval = 12000 };
            _statusTimer.Tick += (s, e) => ThreadPool.QueueUserWorkItem(_ => UpdateTooltip());
            _statusTimer.Start();
        }

        private int ReadConfiguredPort(string root)
        {
            try
            {
                string sp = Path.Combine(root, "data", "settings.json");
                if (File.Exists(sp))
                {
                    string txt = File.ReadAllText(sp, Encoding.UTF8);
                    int idx = txt.IndexOf("\"port\"");
                    if (idx >= 0)
                    {
                        int colon = txt.IndexOf(':', idx);
                        if (colon > 0)
                        {
                            StringBuilder sb = new StringBuilder();
                            for (int i = colon + 1; i < txt.Length && i < colon + 15; i++)
                            {
                                if (char.IsDigit(txt[i])) sb.Append(txt[i]);
                                else if (sb.Length > 0) break;
                            }
                            int p;
                            if (int.TryParse(sb.ToString(), out p) && p > 1000 && p < 65535)
                                return PickBindablePort(p);
                        }
                    }
                }
            }
            catch { }
            return PickBindablePort(18790);
        }

        private int PickBindablePort(int preferred)
        {
            int[] cands = new int[] { preferred, 18790, 18791, 18792, 8790, 28790, 38790 };
            foreach (int c in cands)
            {
                // 1) 先用毫秒级 TcpListener 检测端口是否空闲可用
                try
                {
                    TcpListener l = new TcpListener(IPAddress.Loopback, c);
                    l.Start();
                    l.Stop();
                    return c;
                }
                catch { }

                // 2) 若端口已被占用，检查是不是已在运行的知枢实例
                try
                {
                    HttpWebRequest req = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:" + c + "/api/ping");
                    req.Proxy = null;
                    req.Timeout = 500;
                    using (HttpWebResponse r = (HttpWebResponse)req.GetResponse())
                    {
                        if (r.StatusCode == HttpStatusCode.OK) return c;
                    }
                }
                catch { }
            }
            return preferred;
        }

        private void WakeLoop()
        {
            while (!_exiting)
            {
                if (_wakeEvent.WaitOne(1000))
                {
                    if (!_exiting) OpenAppWindow();
                }
            }
        }

        private bool PingBackend()
        {
            try
            {
                HttpWebRequest req = (HttpWebRequest)WebRequest.Create(_baseUrl + "/api/ping");
                req.Timeout = 1500;
                using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                {
                    return resp.StatusCode == HttpStatusCode.OK;
                }
            }
            catch { return false; }
        }

        private string FindPythonExe()
        {
            string[] candidates = new string[]
            {
                @"D:\APP\DouyinFavStudy\python\python.exe",
                Path.Combine(_rootDir, "python", "python.exe"),
                "python.exe"
            };
            foreach (string c in candidates)
            {
                if (Path.IsPathRooted(c))
                {
                    if (File.Exists(c)) return c;
                }
                else
                {
                    return c;
                }
            }
            return "python.exe";
        }

        private bool EnsureBackendStarted()
        {
            if (PingBackend()) return true;

            string py = FindPythonExe();
            string entry = Path.Combine(_rootDir, "khub_main.py");
            ProcessStartInfo psi = new ProcessStartInfo
            {
                FileName = py,
                Arguments = "-X utf8 \"" + entry + "\" serve --port " + _port,
                WorkingDirectory = _rootDir,
                UseShellExecute = false,
                CreateNoWindow = true,
                WindowStyle = ProcessWindowStyle.Hidden
            };
            psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";

            try
            {
                _serverProc = Process.Start(psi);
            }
            catch (Exception)
            {
                return false;
            }

            for (int i = 0; i < 35; i++)
            {
                Thread.Sleep(500);
                if (PingBackend()) return true;
            }
            return false;
        }

        private void OpenAppWindow()
        {
            string url = _baseUrl + "/";
            string profileDir = Path.Combine(_rootDir, "data", "app_window");
            Directory.CreateDirectory(profileDir);

            string[] browsers = new string[]
            {
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86), @"Microsoft\Edge\Application\msedge.exe"),
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), @"Microsoft\Edge\Application\msedge.exe"),
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), @"Google\Chrome\Application\chrome.exe")
            };

            foreach (string b in browsers)
            {
                if (File.Exists(b))
                {
                    try
                    {
                        Process.Start(new ProcessStartInfo
                        {
                            FileName = b,
                            Arguments = "--app=" + url + " --user-data-dir=\"" + profileDir + "\" --window-size=1460,920",
                            UseShellExecute = false
                        });
                        return;
                    }
                    catch { }
                }
            }
            try { Process.Start(new ProcessStartInfo { FileName = url, UseShellExecute = true }); } catch { }
        }

        private void IngestClipboard()
        {
            string clip = "";
            try
            {
                if (Clipboard.ContainsText())
                    clip = (Clipboard.GetText() ?? "").Trim();
            }
            catch { }

            if (string.IsNullOrEmpty(clip))
            {
                ShowBalloon("剪贴板为空", "请先复制一条视频或文章链接/分享口令。", ToolTipIcon.Info);
                return;
            }

            ThreadPool.QueueUserWorkItem(_ =>
            {
                string escaped = clip.Replace("\\", "\\\\").Replace("\"", "\\\"").Replace("\r", " ").Replace("\n", "\\n");
                string body = "{\"input\":\"" + escaped + "\",\"source\":\"tray_clipboard\"}";
                if (PostJson("/api/ingest", body))
                    ShowBalloon("已加入知枢脱水队列", clip.Length > 48 ? clip.Substring(0, 48) + "…" : clip);
                else
                    ShowBalloon("投递未成功", "请确认剪贴板中包含有效链接或文件路径。", ToolTipIcon.Warning);
            });
        }

        private void TriggerSyncAll()
        {
            ThreadPool.QueueUserWorkItem(_ =>
            {
                if (PostJson("/api/channels/sync", "{}"))
                    ShowBalloon("已启动静默同步", "正在后台拉取抖音、B站等开启的收藏夹并自动脱水。");
            });
        }

        private void OpenVaultFolder()
        {
            string vault = Path.Combine(_rootDir, "data", "vault");
            Directory.CreateDirectory(vault);
            try { Process.Start("explorer.exe", "\"" + vault + "\""); } catch { }
        }

        private void ToggleAutoStart()
        {
            bool next = !_miAutoStart.Checked;
            Program.SetAutoStart(next, _exePath);
            _miAutoStart.Checked = Program.IsAutoStartEnabled();
            ShowBalloon(
                _miAutoStart.Checked ? "已开启开机自启" : "已关闭开机自启",
                _miAutoStart.Checked ? "下次登录 Windows 时知枢将自动静默驻留右下角托盘。" : "已取消开机自动运行。"
            );
        }

        private bool PostJson(string apiPath, string jsonBody)
        {
            try
            {
                byte[] bytes = Encoding.UTF8.GetBytes(jsonBody);
                HttpWebRequest req = (HttpWebRequest)WebRequest.Create(_baseUrl + apiPath);
                req.Method = "POST";
                req.ContentType = "application/json; charset=utf-8";
                req.ContentLength = bytes.Length;
                req.Timeout = 8000;
                using (Stream s = req.GetRequestStream())
                {
                    s.Write(bytes, 0, bytes.Length);
                }
                using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                {
                    return (int)resp.StatusCode >= 200 && (int)resp.StatusCode < 300;
                }
            }
            catch { return false; }
        }

        private void UpdateTooltip()
        {
            if (_exiting) return;
            try
            {
                HttpWebRequest req = (HttpWebRequest)WebRequest.Create(_baseUrl + "/api/summary");
                req.Timeout = 2000;
                using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                using (StreamReader sr = new StreamReader(resp.GetResponseStream(), Encoding.UTF8))
                {
                    string json = sr.ReadToEnd();
                    string total = ExtractJsonInt(json, "\"total_records\"");
                    string wb = ExtractJsonInt(json, "\"workbench_open\"");
                    string tip = "知枢工作台 · 馆藏 " + total + " 条 · 工作台 " + wb + " 项";
                    if (tip.Length > 62) tip = tip.Substring(0, 62);
                    _tray.Text = tip;
                }
            }
            catch
            {
                _tray.Text = "知枢工作台 · 守候中";
            }
        }

        private string ExtractJsonInt(string json, string key)
        {
            int idx = json.IndexOf(key);
            if (idx < 0) return "-";
            int colon = json.IndexOf(':', idx);
            if (colon < 0) return "-";
            StringBuilder sb = new StringBuilder();
            for (int i = colon + 1; i < json.Length && i < colon + 16; i++)
            {
                if (char.IsDigit(json[i])) sb.Append(json[i]);
                else if (sb.Length > 0) break;
            }
            return sb.Length > 0 ? sb.ToString() : "0";
        }

        private void ShowBalloon(string title, string text, ToolTipIcon icon = ToolTipIcon.Info)
        {
            try { _tray.ShowBalloonTip(2800, title, text, icon); } catch { }
        }

        private void ShutdownAll()
        {
            _exiting = true;
            _statusTimer.Stop();
            try { _wakeEvent.Set(); } catch { }
            PostJson("/api/shutdown", "{}");
            try
            {
                if (_serverProc != null && !_serverProc.HasExited)
                    _serverProc.Kill();
            }
            catch { }
            _tray.Visible = false;
            _tray.Dispose();
            Application.Exit();
        }
    }
}
