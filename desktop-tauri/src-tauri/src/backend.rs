use std::{
    fs,
    io::{Read, Seek, SeekFrom, Write},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{Arc, Mutex},
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

pub const APP_ORIGIN_URL: &str = if cfg!(windows) {
    "http://zhishu.localhost/"
} else {
    "zhishu://localhost/"
};

/// Number of trailing `server.log` lines surfaced in boot diagnostics.
pub const LOG_TAIL_LINES: usize = 15;
/// Upper bound of bytes scanned from the end of `server.log` (keeps diagnostics O(1)).
const LOG_TAIL_SCAN_BYTES: u64 = 64 * 1024;
/// Handshake window: the engine must publish its handshake file within this time.
const HANDSHAKE_TIMEOUT: Duration = Duration::from_secs(18);
/// Heartbeat window after a valid handshake: 40 x 100 ms = 4 s of `/api/ping` probes.
const HEARTBEAT_PROBES: u32 = 40;
const HEARTBEAT_INTERVAL: Duration = Duration::from_millis(100);

/// Why the most recent engine launch failed.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum BootFailureKind {
    /// `khub_main.py` is missing from the resolved root directory.
    EntryMissing,
    /// No Python runtime candidate could be found on disk or on PATH.
    PythonNotFound,
    /// A Python runtime exists but the OS refused to start it.
    SpawnFailed,
    /// The engine process exited before completing the handshake.
    ExitedEarly,
    /// The handshake file was forged, malformed or belonged to another process.
    HandshakeInvalid,
    /// The handshake succeeded but `/api/ping` never answered within 4 seconds.
    HeartbeatTimeout,
    /// No handshake file appeared within the handshake window.
    HandshakeTimeout,
}

impl BootFailureKind {
    pub fn code(self) -> &'static str {
        match self {
            Self::EntryMissing => "entry_missing",
            Self::PythonNotFound => "python_not_found",
            Self::SpawnFailed => "spawn_failed",
            Self::ExitedEarly => "exited_early",
            Self::HandshakeInvalid => "handshake_invalid",
            Self::HeartbeatTimeout => "heartbeat_timeout",
            Self::HandshakeTimeout => "handshake_timeout",
        }
    }

    /// Deterministic installation problems are not worth an automatic self-heal retry.
    pub fn retryable(self) -> bool {
        !matches!(self, Self::EntryMissing | Self::PythonNotFound)
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum BootPhase {
    #[default]
    Idle,
    Starting,
    /// A retryable failure happened and an automatic self-heal attempt is scheduled.
    Retrying,
    Ready,
    Failed,
}

impl BootPhase {
    pub fn code(self) -> &'static str {
        match self {
            Self::Idle => "idle",
            Self::Starting => "starting",
            Self::Retrying => "retrying",
            Self::Ready => "ready",
            Self::Failed => "failed",
        }
    }
}

/// Launch report shared outside the main backend mutex so diagnostics never wait
/// behind a slow (up to 18 s) engine start.
#[derive(Clone, Debug, Default)]
pub struct BootReport {
    pub phase: BootPhase,
    pub last_error: Option<String>,
    pub failure: Option<BootFailureKind>,
    pub exit_code: Option<i32>,
    pub python_path: Option<PathBuf>,
    pub root_dir: PathBuf,
    pub port: u16,
    pub attempts: u32,
    pub self_heal_attempts: u32,
    pub updated_unix: u64,
}

pub type SharedBootReport = Arc<Mutex<BootReport>>;

/// Immutable filesystem locations, managed separately so UI actions never take the backend lock.
#[derive(Clone, Debug)]
pub struct AppPaths {
    pub root: PathBuf,
    pub data: PathBuf,
}

impl AppPaths {
    pub fn from_root(root: &Path) -> Self {
        Self {
            root: root.to_path_buf(),
            data: data_dir(root),
        }
    }
}

pub struct Backend {
    pub root: PathBuf,
    pub port: u16,
    pub child: Option<Child>,
    pub token: String,
    pub job: Option<crate::win_os::ProcessJob>,
    pub report: SharedBootReport,
    heal_budget: u32,
}

impl Backend {
    pub fn new() -> Self {
        let root = root_dir();
        let report = BootReport {
            root_dir: root.clone(),
            python_path: Some(resolve_python(&root)),
            updated_unix: now_unix(),
            ..BootReport::default()
        };
        Self {
            root,
            port: 0,
            child: None,
            token: crate::win_os::generate_token_hex(),
            job: None,
            report: Arc::new(Mutex::new(report)),
            heal_budget: 0,
        }
    }

    pub fn paths(&self) -> AppPaths {
        AppPaths::from_root(&self.root)
    }

    pub fn endpoint_snapshot(&self) -> Option<(u16, String)> {
        (self.port > 0).then(|| (self.port, self.token.clone()))
    }

    pub fn child_endpoint_snapshot(&self) -> Option<(u16, String, u32)> {
        if self.port == 0 {
            return None;
        }
        self.child
            .as_ref()
            .map(|c| (self.port, self.token.clone(), c.id()))
    }

    pub fn url(&mut self) -> Option<String> {
        self.ensure_running().then(|| APP_ORIGIN_URL.to_string())
    }

    /// Start the engine and, on a retryable failure, transparently retry up to `retries`
    /// more times (self-heal). Non-retryable failures (missing entry / no Python) stop at once.
    pub fn url_with_self_heal(&mut self, retries: u32, pause: Duration) -> Option<String> {
        self.heal_budget = retries;
        let mut result = self.url();
        while result.is_none() && self.heal_budget > 0 && self.last_failure_retryable() {
            self.heal_budget -= 1;
            self.record(|r| r.self_heal_attempts += 1);
            append_log_line(
                &self.log_path(),
                "自愈：首次启动失败，正在清理残留进程并自动重试本地引擎…",
            );
            std::thread::sleep(pause);
            result = self.url();
        }
        self.heal_budget = 0;
        result
    }

    pub fn last_failure_retryable(&self) -> bool {
        lock_report(&self.report)
            .failure
            .map(BootFailureKind::retryable)
            .unwrap_or(false)
    }

    pub fn ping(&self) -> bool {
        if self.port == 0 {
            return false;
        }
        let Some(child) = self.child.as_ref() else {
            return false;
        };
        crate::http_proxy::proxy_http(self.port, &self.token, "GET", "/api/ping", &[], &[])
            .map(|r| r.status == 200 && validate_ping(&r.body, child.id(), self.port))
            .unwrap_or(false)
    }

    pub fn get_summary(&self) -> Option<(String, String)> {
        if self.port == 0 {
            return None;
        }
        crate::http_proxy::fetch_summary(self.port, &self.token)
    }

    pub fn post_json(&self, path: &str, body: &str) -> bool {
        if self.port == 0 {
            return false;
        }
        crate::http_proxy::post_json_endpoint(self.port, &self.token, path, body)
    }

    fn log_path(&self) -> PathBuf {
        data_dir(&self.root).join("server.log")
    }

    fn record<F: FnOnce(&mut BootReport)>(&self, f: F) {
        let mut report = lock_report(&self.report);
        f(&mut report);
        report.updated_unix = now_unix();
    }

    /// Record a launch failure in the shared report and append it to `server.log`.
    fn fail(&mut self, kind: BootFailureKind, message: String, exit_code: Option<i32>) -> bool {
        append_log_line(&self.log_path(), &format!("启动失败[{}]：{message}", kind.code()));
        let phase = if kind.retryable() && self.heal_budget > 0 {
            BootPhase::Retrying
        } else {
            BootPhase::Failed
        };
        self.record(|r| {
            r.phase = phase;
            r.failure = Some(kind);
            r.last_error = Some(message);
            r.exit_code = exit_code;
            r.port = 0;
        });
        false
    }

    fn engine_command(&self, python: &Path, handshake: &Path, log: &Path) -> Command {
        let mut c = Command::new(python);
        c.args(["-X", "utf8", "khub_main.py", "serve", "--port", "0"])
            .current_dir(&self.root)
            .env("PYTHONIOENCODING", "utf-8")
            .env("ZHISHU_IPC_TOKEN", &self.token)
            .env("ZHISHU_HANDSHAKE_FILE", handshake)
            // Route stderr into server.log so even pre-bootstrap tracebacks
            // (bad runtime, missing stdlib, import errors) become readable diagnostics.
            .stderr(engine_stderr(log));
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            c.creation_flags(0x08000000);
        }
        c
    }

    pub fn ensure_running(&mut self) -> bool {
        if self.port > 0 && self.ping() {
            return true;
        }

        if let Some(child) = self.child.as_mut() {
            if let Ok(Some(_)) = child.try_wait() {
                self.child = None;
                self.port = 0;
            } else {
                // Existing child is unresponsive; terminate cleanly before respawning.
                self.shutdown();
            }
        } else {
            self.port = 0;
        }

        self.record(|r| {
            r.phase = BootPhase::Starting;
            r.attempts += 1;
            r.last_error = None;
            r.failure = None;
            r.exit_code = None;
            r.port = 0;
            r.root_dir = self.root.clone();
        });

        if !self.root.join("khub_main.py").is_file() {
            let msg = format!(
                "未找到本地引擎入口 khub_main.py（根目录：{}）。安装包可能不完整，请重新安装，或通过 KHUB_ROOT_DIR 指定正确目录。",
                self.root.display()
            );
            return self.fail(BootFailureKind::EntryMissing, msg, None);
        }

        let log = self.log_path();
        let token_prefix = &self.token[..self.token.len().min(12)];
        let hs = std::env::temp_dir().join(format!(
            "zhishu_hs_{}_{}.json",
            std::process::id(),
            token_prefix
        ));
        let _ = fs::remove_file(&hs);

        // Self-heal: walk every runtime candidate instead of giving up on the first broken one.
        let exe = std::env::current_exe().ok();
        let candidates =
            python_launch_order(&self.root, exe.as_deref(), std::env::var_os("ZHISHU_PYTHON"));
        let mut spawn_errors: Vec<(PathBuf, std::io::Error)> = Vec::new();
        let mut spawned: Option<(Child, PathBuf)> = None;
        for py in candidates {
            append_log_line(
                &log,
                &format!("正在启动本地引擎：python={} root={}", py.display(), self.root.display()),
            );
            match self.engine_command(&py, &hs, &log).spawn() {
                Ok(child) => {
                    spawned = Some((child, py));
                    break;
                }
                Err(err) => spawn_errors.push((py, err)),
            }
        }

        let Some((child, py)) = spawned else {
            let _ = fs::remove_file(&hs);
            let all_missing = spawn_errors
                .iter()
                .all(|(_, e)| e.kind() == std::io::ErrorKind::NotFound);
            let detail = spawn_errors
                .iter()
                .map(|(p, e)| format!("{}（{e}）", p.display()))
                .collect::<Vec<_>>()
                .join("；");
            let (kind, msg) = if all_missing {
                (
                    BootFailureKind::PythonNotFound,
                    format!("找不到可用的 Python 运行时。已尝试：{detail}。请重新安装知枢工作台，或设置环境变量 ZHISHU_PYTHON 指向 python.exe。"),
                )
            } else {
                (
                    BootFailureKind::SpawnFailed,
                    format!("无法启动 Python 子进程：{detail}。可能被安全软件拦截或运行时已损坏。"),
                )
            };
            return self.fail(kind, msg, None);
        };

        self.record(|r| r.python_path = Some(py.clone()));

        if self.job.is_none() {
            self.job = crate::win_os::ProcessJob::new();
        }
        if let Some(j) = self.job.as_ref() {
            j.assign_child(&child);
        }

        let pid = child.id();
        self.child = Some(child);

        let t = Instant::now();
        while t.elapsed() < HANDSHAKE_TIMEOUT {
            if let Some(ch) = self.child.as_mut() {
                if let Ok(Some(status)) = ch.try_wait() {
                    self.child = None;
                    self.port = 0;
                    let _ = fs::remove_file(&hs);
                    let code = status.code();
                    let code_text = code.map_or_else(|| "未知".to_string(), |c| c.to_string());
                    let explain = code
                        .and_then(describe_exit_code)
                        .map(|d| format!("：{d}"))
                        .unwrap_or_default();
                    let msg = format!(
                        "本地引擎进程启动后异常退出（退出码 {code_text}{explain}），请展开诊断详情查看日志摘要。"
                    );
                    return self.fail(BootFailureKind::ExitedEarly, msg, code);
                }
            }

            if let Ok(raw) = fs::read_to_string(&hs) {
                let _ = fs::remove_file(&hs);
                if let Some(port) = validate_handshake(&raw, pid) {
                    self.port = port;
                    for _ in 0..HEARTBEAT_PROBES {
                        if self.ping() {
                            append_log_line(&log, &format!("本地引擎就绪：port={port} pid={pid}"));
                            self.record(|r| {
                                r.phase = BootPhase::Ready;
                                r.port = port;
                                r.last_error = None;
                                r.failure = None;
                                r.exit_code = None;
                            });
                            return true;
                        }
                        if let Some(ch) = self.child.as_mut() {
                            if let Ok(Some(status)) = ch.try_wait() {
                                self.child = None;
                                self.port = 0;
                                let code = status.code();
                                let code_text =
                                    code.map_or_else(|| "未知".to_string(), |c| c.to_string());
                                let explain = code
                                    .and_then(describe_exit_code)
                                    .map(|d| format!("：{d}"))
                                    .unwrap_or_default();
                                let msg = format!(
                                    "本地引擎握手后异常退出（退出码 {code_text}{explain}），请展开诊断详情查看日志摘要。"
                                );
                                return self.fail(BootFailureKind::ExitedEarly, msg, code);
                            }
                        }
                        std::thread::sleep(HEARTBEAT_INTERVAL);
                    }
                    self.shutdown();
                    let msg = format!(
                        "本地引擎已在端口 {port} 完成握手，但 4 秒内未通过安全心跳校验（/api/ping）。可能被防火墙/安全软件拦截本机回环连接。"
                    );
                    return self.fail(BootFailureKind::HeartbeatTimeout, msg, None);
                }
                self.shutdown();
                return self.fail(
                    BootFailureKind::HandshakeInvalid,
                    "握手文件校验失败（应用标识 / 协议版本 / 进程 PID 不匹配），已拒绝连接以保障安全。".to_string(),
                    None,
                );
            }

            std::thread::sleep(Duration::from_millis(50));
        }

        let _ = fs::remove_file(&hs);
        self.shutdown();
        self.fail(
            BootFailureKind::HandshakeTimeout,
            format!(
                "等待本地引擎握手超时（{} 秒）。磁盘繁忙、首次解压或安全软件扫描都可能导致变慢，请稍后重试。",
                HANDSHAKE_TIMEOUT.as_secs()
            ),
            None,
        )
    }

    pub fn shutdown(&mut self) {
        if self.port > 0 {
            let _ = self.post_json("/api/shutdown", "{}");
        }
        if let Some(mut c) = self.child.take() {
            let deadline = Instant::now() + Duration::from_secs(3);
            let mut exited = false;
            while Instant::now() < deadline {
                if let Ok(Some(_)) = c.try_wait() {
                    exited = true;
                    break;
                }
                std::thread::sleep(Duration::from_millis(50));
            }
            if !exited {
                let _ = c.kill();
                let _ = c.wait();
            }
        }
        self.port = 0;
        self.record(|r| {
            r.port = 0;
            if r.phase == BootPhase::Ready {
                r.phase = BootPhase::Idle;
            }
        });
    }
}

impl Default for Backend {
    fn default() -> Self {
        Self::new()
    }
}

fn lock_report(report: &SharedBootReport) -> std::sync::MutexGuard<'_, BootReport> {
    report.lock().unwrap_or_else(|poisoned| poisoned.into_inner())
}

fn now_unix() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

pub fn data_dir(root: &Path) -> PathBuf {
    root.join("data")
}

fn engine_stderr(log: &Path) -> Stdio {
    if let Some(parent) = log.parent() {
        let _ = fs::create_dir_all(parent);
    }
    fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(log)
        .map(Stdio::from)
        .unwrap_or_else(|_| Stdio::inherit())
}

/// Best-effort marker line in `server.log`; failures are silently ignored.
fn append_log_line(log: &Path, message: &str) {
    if let Some(parent) = log.parent() {
        let _ = fs::create_dir_all(parent);
    }
    if let Ok(mut f) = fs::OpenOptions::new().create(true).append(true).open(log) {
        let _ = writeln!(f, "[zhishu-desktop {}] {message}", now_unix());
    }
}

/// Human readable explanation for common Windows / Python exit codes.
pub fn describe_exit_code(code: i32) -> Option<&'static str> {
    match code {
        1 => Some("引擎内部异常，详见日志摘要"),
        2 => Some("启动参数或入口文件错误"),
        3 => Some("引擎主动中止"),
        9009 => Some("系统未找到 Python 命令"),
        // 0xC0000135 STATUS_DLL_NOT_FOUND
        -1073741515 => Some("缺少运行所需的 DLL（可能缺少 VC++ 运行库或 Python 运行时损坏）"),
        // 0xC0000005 STATUS_ACCESS_VIOLATION
        -1073741819 => Some("进程发生内存访问冲突"),
        // 0xC000013A STATUS_CONTROL_C_EXIT
        -1073741510 => Some("进程被系统或用户中断"),
        _ => None,
    }
}

/// Plain-language next step for ordinary users, derived from failure kind and log evidence.
pub fn boot_hint(
    failure: Option<BootFailureKind>,
    exit_code: Option<i32>,
    log_tail: &[String],
) -> Option<String> {
    let failure = failure?;
    let log = log_tail.join("\n");
    let has = |needles: &[&str]| needles.iter().any(|n| log.contains(n));

    let hint = match failure {
        BootFailureKind::EntryMissing => "安装包缺少引擎文件，请重新安装知枢工作台。",
        BootFailureKind::PythonNotFound => {
            "未找到内置 Python 运行时，请重新安装知枢工作台（安装包已内置运行时，无需单独安装 Python）。"
        }
        BootFailureKind::SpawnFailed => {
            "系统拒绝启动内置 Python，请将知枢工作台加入安全软件白名单后点击「重试启动」。"
        }
        _ if has(&["ModuleNotFoundError", "No module named", "ImportError"]) => {
            "引擎依赖缺失或损坏，请重新安装知枢工作台以修复运行时。"
        }
        _ if has(&["Address already in use", "WinError 10048", "WinError 10013"]) => {
            "本机端口被占用或被拦截，请关闭占用程序或稍后点击「重试启动」。"
        }
        _ if has(&["database is locked"]) => {
            "数据库被另一个知枢进程占用，请在任务管理器结束残留进程后重试。"
        }
        _ if has(&["PermissionError", "Access is denied", "拒绝访问"]) => {
            "数据目录无写入权限或被安全软件锁定，请检查数据目录权限后重试。"
        }
        _ if has(&["No space left", "WinError 112", "磁盘空间不足"]) => {
            "磁盘空间不足，请清理磁盘后重试。"
        }
        _ if has(&["SyntaxError", "UnicodeDecodeError"]) => {
            "引擎文件已损坏，请重新安装知枢工作台。"
        }
        BootFailureKind::ExitedEarly if exit_code == Some(-1073741515) => {
            "缺少系统运行库，请安装最新的 Microsoft Visual C++ 运行库后重试。"
        }
        BootFailureKind::ExitedEarly => "引擎启动后异常退出，请点击「复制诊断信息」发送给技术支持。",
        BootFailureKind::HandshakeInvalid => "检测到异常握手，已出于安全考虑拒绝连接，请点击「重试启动」。",
        BootFailureKind::HeartbeatTimeout => {
            "本机回环连接被拦截，请将知枢工作台加入防火墙/安全软件白名单后重试。"
        }
        BootFailureKind::HandshakeTimeout => "引擎启动较慢，请稍候片刻后点击「重试启动」。",
    };
    Some(hint.to_string())
}

/// Replace long hex runs (tokens, secrets) so copied diagnostics never leak credentials.
pub fn redact_secrets(line: &str) -> String {
    const MIN_RUN: usize = 32;
    let mut out = String::with_capacity(line.len());
    let mut run = String::new();
    let flush = |run: &mut String, out: &mut String| {
        if run.len() >= MIN_RUN {
            out.push_str("[已脱敏]");
        } else {
            out.push_str(run);
        }
        run.clear();
    };
    for ch in line.chars() {
        if ch.is_ascii_hexdigit() {
            run.push(ch);
        } else {
            flush(&mut run, &mut out);
            out.push(ch);
        }
    }
    flush(&mut run, &mut out);
    out
}

/// Read the last `max_lines` non-empty lines of a log, scanning at most 64 KiB from the end.
pub fn read_log_tail(path: &Path, max_lines: usize) -> Vec<String> {
    let Ok(mut file) = fs::File::open(path) else {
        return Vec::new();
    };
    let len = file.metadata().map(|m| m.len()).unwrap_or(0);
    let start = len.saturating_sub(LOG_TAIL_SCAN_BYTES);
    if file.seek(SeekFrom::Start(start)).is_err() {
        return Vec::new();
    }
    let mut buf = Vec::new();
    if file.read_to_end(&mut buf).is_err() {
        return Vec::new();
    }
    let text = String::from_utf8_lossy(&buf);
    let mut lines: Vec<&str> = text.lines().collect();
    if start > 0 && !lines.is_empty() {
        // First line is likely cut in the middle after seeking.
        lines.remove(0);
    }
    let kept: Vec<String> = lines
        .into_iter()
        .map(|l| l.trim_end_matches('\r'))
        .filter(|l| !l.trim().is_empty())
        .map(redact_secrets)
        .collect();
    let skip = kept.len().saturating_sub(max_lines);
    kept.into_iter().skip(skip).collect()
}

/// Pure JSON rendering of diagnostics (no I/O) so the payload shape is unit-testable.
pub fn diagnostics_json(report: &BootReport, log_tail: &[String], log_path: &Path) -> serde_json::Value {
    serde_json::json!({
        "ok": report.phase == BootPhase::Ready,
        "phase": report.phase.code(),
        "last_error": report.last_error,
        "failure": report.failure.map(BootFailureKind::code),
        "retryable": report.failure.map(BootFailureKind::retryable),
        "exit_code": report.exit_code,
        "hint": boot_hint(report.failure, report.exit_code, log_tail),
        "python_path": report.python_path.as_ref().map(|p| p.display().to_string()),
        "root_dir": report.root_dir.display().to_string(),
        "data_dir": data_dir(&report.root_dir).display().to_string(),
        "log_path": log_path.display().to_string(),
        "log_tail": log_tail,
        "port": report.port,
        "attempts": report.attempts,
        "self_heal_attempts": report.self_heal_attempts,
        "updated_at": report.updated_unix,
        "app_version": env!("CARGO_PKG_VERSION"),
        "os": format!("{} {}", std::env::consts::OS, std::env::consts::ARCH),
    })
}

/// Snapshot the shared report under a short lock, then read the log tail lock-free.
pub fn collect_diagnostics(report: &SharedBootReport) -> serde_json::Value {
    let snapshot = lock_report(report).clone();
    let log_path = data_dir(&snapshot.root_dir).join("server.log");
    let tail = read_log_tail(&log_path, LOG_TAIL_LINES);
    diagnostics_json(&snapshot, &tail, &log_path)
}

fn python_candidates(
    root: &Path,
    exe: Option<&Path>,
    configured: Option<std::ffi::OsString>,
) -> Vec<PathBuf> {
    let mut candidates = Vec::with_capacity(5);
    if let Some(dir) = exe.and_then(Path::parent) {
        candidates.push(dir.join("resources/python/python.exe"));
        candidates.push(dir.join("python/python.exe"));
    }
    candidates.push(root.join("python/python.exe"));
    if let Some(value) = configured.filter(|v| !v.is_empty()) {
        candidates.push(PathBuf::from(value));
    }
    candidates
}

/// Every existing runtime in priority order, always ending with PATH lookup of `python.exe`.
fn python_launch_order(
    root: &Path,
    exe: Option<&Path>,
    configured: Option<std::ffi::OsString>,
) -> Vec<PathBuf> {
    let mut order: Vec<PathBuf> = Vec::with_capacity(5);
    for p in python_candidates(root, exe, configured) {
        if p.is_file() && !order.contains(&p) {
            order.push(p);
        }
    }
    // Let Command resolve python.exe through PATH when no bundled/override runtime exists.
    let path_python = PathBuf::from("python.exe");
    if !order.contains(&path_python) {
        order.push(path_python);
    }
    order
}

fn resolve_python_from(
    root: &Path,
    exe: Option<&Path>,
    configured: Option<std::ffi::OsString>,
) -> PathBuf {
    python_launch_order(root, exe, configured)
        .into_iter()
        .next()
        .unwrap_or_else(|| PathBuf::from("python.exe"))
}

fn resolve_python(root: &Path) -> PathBuf {
    let exe = std::env::current_exe().ok();
    resolve_python_from(root, exe.as_deref(), std::env::var_os("ZHISHU_PYTHON"))
}

pub fn validate_handshake(raw: &str, pid: u32) -> Option<u16> {
    let v: serde_json::Value = serde_json::from_str(raw).ok()?;
    let p = u16::try_from(v["port"].as_u64()?).ok()?;
    (v["app"] == "zhishu"
        && v["protocol"] == 1
        && v["pid"].as_u64() == Some(pid as u64)
        && p > 0)
        .then_some(p)
}

pub fn validate_ping(body: &[u8], pid: u32, port: u16) -> bool {
    let Ok(v) = serde_json::from_slice::<serde_json::Value>(body) else {
        return false;
    };
    v["ok"] == true
        && v["app"] == "zhishu"
        && v["protocol"] == 1
        && v["pid"].as_u64() == Some(pid as u64)
        && v["port"].as_u64() == Some(port as u64)
}

fn root_dir_from(
    configured: Option<std::ffi::OsString>,
    exe: Option<&Path>,
    fallback: PathBuf,
) -> PathBuf {
    if let Some(value) = configured.filter(|v| !v.is_empty()) {
        return PathBuf::from(value);
    }

    if let Some(dir) = exe.and_then(Path::parent) {
        for candidate in [
            dir.join("resources/app"),
            dir.join("app"),
            dir.to_path_buf(),
        ] {
            if candidate.join("khub_main.py").is_file() {
                return candidate;
            }
        }

        for ancestor in dir.ancestors() {
            if ancestor.join("khub_main.py").is_file() {
                return ancestor.to_path_buf();
            }
        }
    }
    fallback
}

pub fn root_dir() -> PathBuf {
    let exe = std::env::current_exe().ok();
    let fallback = std::env::current_dir().unwrap_or_else(|_| PathBuf::from("."));
    root_dir_from(
        std::env::var_os("KHUB_ROOT_DIR"),
        exe.as_deref(),
        fallback,
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{
        ffi::OsString,
        sync::atomic::{AtomicU64, Ordering},
    };

    static TEST_DIR_ID: AtomicU64 = AtomicU64::new(0);

    struct TestDir(PathBuf);

    impl TestDir {
        fn new(label: &str) -> Self {
            let nonce = SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .expect("system clock after epoch")
                .as_nanos();
            let sequence = TEST_DIR_ID.fetch_add(1, Ordering::Relaxed);
            let path = std::env::temp_dir().join(format!(
                "zhishu-backend-{label}-{}-{nonce}-{sequence}",
                std::process::id()
            ));
            fs::create_dir_all(&path).expect("create test directory");
            Self(path)
        }

        fn join(&self, path: &str) -> PathBuf {
            self.0.join(path)
        }
    }

    impl Drop for TestDir {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    fn touch(path: &Path) {
        fs::create_dir_all(path.parent().expect("file parent")).expect("create file parent");
        fs::write(path, []).expect("create test file");
    }

    #[test]
    fn endpoint_snapshot_reflects_port_state() {
        let mut b = Backend::new();
        assert!(b.endpoint_snapshot().is_none());
        b.port = 51234;
        let (port, tok) = b.endpoint_snapshot().expect("snapshot present");
        assert_eq!(port, 51234);
        assert_eq!(tok, b.token);
        assert_eq!(tok.len(), 64);
    }

    #[test]
    fn validate_handshake_accepts_valid_and_rejects_forged() {
        let valid = r#"{"app":"zhishu","version":"2.0.0","protocol":1,"pid":4321,"port":54321}"#;
        assert_eq!(validate_handshake(valid, 4321), Some(54321));

        // Forged app
        let bad_app = r#"{"app":"other","protocol":1,"pid":4321,"port":54321}"#;
        assert_eq!(validate_handshake(bad_app, 4321), None);

        // Forged protocol
        let bad_proto = r#"{"app":"zhishu","protocol":2,"pid":4321,"port":54321}"#;
        assert_eq!(validate_handshake(bad_proto, 4321), None);

        // Forged pid
        assert_eq!(validate_handshake(valid, 9999), None);

        // Invalid / zero / overflow port
        let zero_port = r#"{"app":"zhishu","protocol":1,"pid":4321,"port":0}"#;
        assert_eq!(validate_handshake(zero_port, 4321), None);
        let overflow_port = r#"{"app":"zhishu","protocol":1,"pid":4321,"port":70000}"#;
        assert_eq!(validate_handshake(overflow_port, 4321), None);

        // Malformed JSON
        assert_eq!(validate_handshake("{not-json", 4321), None);
    }

    #[test]
    fn validate_ping_accepts_valid_and_rejects_forged() {
        let valid = br#"{"ok":true,"app":"zhishu","protocol":1,"pid":4321,"port":54321}"#;
        assert!(validate_ping(valid, 4321, 54321));

        // ok != true
        let not_ok = br#"{"ok":false,"app":"zhishu","protocol":1,"pid":4321,"port":54321}"#;
        assert!(!validate_ping(not_ok, 4321, 54321));

        // Forged app
        let bad_app = br#"{"ok":true,"app":"evil","protocol":1,"pid":4321,"port":54321}"#;
        assert!(!validate_ping(bad_app, 4321, 54321));

        // Forged protocol
        let bad_proto = br#"{"ok":true,"app":"zhishu","protocol":99,"pid":4321,"port":54321}"#;
        assert!(!validate_ping(bad_proto, 4321, 54321));

        // Forged pid
        assert!(!validate_ping(valid, 1111, 54321));

        // Forged port
        assert!(!validate_ping(valid, 4321, 18790));

        // Malformed JSON
        assert!(!validate_ping(b"invalid", 4321, 54321));
    }

    #[test]
    fn root_dir_prefers_explicit_override() {
        let temp = TestDir::new("root-override");
        let configured = temp.join("configured-root");
        let exe = temp.join("install/zhishu-desktop.exe");
        let fallback = temp.join("fallback");
        let resolved = root_dir_from(
            Some(configured.clone().into_os_string()),
            Some(&exe),
            fallback,
        );
        assert_eq!(resolved, configured);
    }

    #[test]
    fn root_dir_finds_packaged_resource_layouts_in_priority_order() {
        let temp = TestDir::new("packaged-root");
        let exe = temp.join("install/zhishu-desktop.exe");
        let resources_app = temp.join("install/resources/app");
        let sibling_app = temp.join("install/app");
        let exe_dir = temp.join("install");
        touch(&resources_app.join("khub_main.py"));
        touch(&sibling_app.join("khub_main.py"));
        touch(&exe_dir.join("khub_main.py"));

        assert_eq!(
            root_dir_from(None, Some(&exe), temp.join("fallback")),
            resources_app
        );
        fs::remove_file(resources_app.join("khub_main.py")).expect("remove first candidate");
        assert_eq!(
            root_dir_from(None, Some(&exe), temp.join("fallback")),
            sibling_app
        );
        fs::remove_file(sibling_app.join("khub_main.py")).expect("remove second candidate");
        assert_eq!(
            root_dir_from(None, Some(&exe), temp.join("fallback")),
            exe_dir
        );
    }

    #[test]
    fn root_dir_walks_ancestors_for_development_builds() {
        let temp = TestDir::new("development-root");
        let project = temp.join("project");
        let exe = project.join("desktop-tauri/src-tauri/target/debug/zhishu-desktop.exe");
        touch(&project.join("khub_main.py"));
        assert_eq!(
            root_dir_from(None, Some(&exe), temp.join("fallback")),
            project
        );
    }

    #[test]
    fn python_resolution_prefers_bundled_runtimes_then_override_then_path() {
        let temp = TestDir::new("python-resolution");
        let exe = temp.join("install/zhishu-desktop.exe");
        let root = temp.join("source");
        let resources_python = temp.join("install/resources/python/python.exe");
        let sibling_python = temp.join("install/python/python.exe");
        let root_python = root.join("python/python.exe");
        let configured = temp.join("override/python.exe");
        touch(&resources_python);
        touch(&sibling_python);
        touch(&root_python);
        touch(&configured);

        assert_eq!(
            resolve_python_from(
                &root,
                Some(&exe),
                Some(configured.clone().into_os_string()),
            ),
            resources_python
        );
        fs::remove_file(&resources_python).expect("remove resources runtime");
        assert_eq!(
            resolve_python_from(&root, Some(&exe), Some(configured.clone().into_os_string())),
            sibling_python
        );
        fs::remove_file(&sibling_python).expect("remove sibling runtime");
        assert_eq!(
            resolve_python_from(&root, Some(&exe), Some(configured.clone().into_os_string())),
            root_python
        );
        fs::remove_file(&root_python).expect("remove root runtime");
        assert_eq!(
            resolve_python_from(&root, Some(&exe), Some(configured.clone().into_os_string())),
            configured
        );
        assert_eq!(
            resolve_python_from(&root, Some(&exe), Some(OsString::new())),
            PathBuf::from("python.exe")
        );
    }

    #[test]
    fn python_launch_order_lists_all_runtimes_then_path_fallback() {
        let temp = TestDir::new("launch-order");
        let exe = temp.join("install/zhishu-desktop.exe");
        let root = temp.join("source");
        let resources_python = temp.join("install/resources/python/python.exe");
        let root_python = root.join("python/python.exe");
        touch(&resources_python);
        touch(&root_python);

        let order = python_launch_order(
            &root,
            Some(&exe),
            // Duplicate of an existing candidate must not be retried twice.
            Some(root_python.clone().into_os_string()),
        );
        assert_eq!(
            order,
            vec![resources_python, root_python, PathBuf::from("python.exe")]
        );

        let empty = TestDir::new("launch-order-empty");
        assert_eq!(
            python_launch_order(&empty.join("root"), None, None),
            vec![PathBuf::from("python.exe")]
        );
    }

    #[test]
    fn failure_kinds_classify_retryability() {
        assert!(!BootFailureKind::EntryMissing.retryable());
        assert!(!BootFailureKind::PythonNotFound.retryable());
        for kind in [
            BootFailureKind::SpawnFailed,
            BootFailureKind::ExitedEarly,
            BootFailureKind::HandshakeInvalid,
            BootFailureKind::HeartbeatTimeout,
            BootFailureKind::HandshakeTimeout,
        ] {
            assert!(kind.retryable(), "{} should be retryable", kind.code());
        }
    }

    #[test]
    fn missing_entry_fails_fast_with_readable_report_and_no_self_heal() {
        let temp = TestDir::new("missing-entry");
        let mut b = Backend::new();
        b.root = temp.join("empty-root");
        fs::create_dir_all(&b.root).expect("create root");

        let started = Instant::now();
        assert_eq!(b.url_with_self_heal(1, Duration::from_millis(10)), None);
        assert!(started.elapsed() < Duration::from_secs(2), "must not wait for a handshake");
        assert!(b.child.is_none());
        assert_eq!(b.port, 0);

        let report = b.report.lock().expect("report").clone();
        assert_eq!(report.phase, BootPhase::Failed);
        assert_eq!(report.failure, Some(BootFailureKind::EntryMissing));
        assert_eq!(report.attempts, 1);
        assert_eq!(report.self_heal_attempts, 0, "deterministic failures are not retried");
        assert!(report.last_error.as_deref().unwrap_or("").contains("khub_main.py"));

        let diag = collect_diagnostics(&b.report);
        assert_eq!(diag["phase"], "failed");
        assert_eq!(diag["failure"], "entry_missing");
        assert_eq!(diag["retryable"], false);
        assert_eq!(diag["root_dir"], b.root.display().to_string());
        assert!(diag["hint"].as_str().unwrap_or("").contains("重新安装"));
        // The failure marker itself is appended to data/server.log and surfaces in the tail.
        let tail = diag["log_tail"].as_array().expect("log tail array");
        assert!(tail
            .iter()
            .any(|l| l.as_str().unwrap_or("").contains("entry_missing")));
    }

    #[test]
    fn diagnostics_json_exposes_required_fields() {
        let report = BootReport {
            phase: BootPhase::Failed,
            last_error: Some("本地引擎进程启动后异常退出（退出码 1）".into()),
            failure: Some(BootFailureKind::ExitedEarly),
            exit_code: Some(1),
            python_path: Some(PathBuf::from(r"C:\App\python\python.exe")),
            root_dir: PathBuf::from(r"C:\App"),
            port: 0,
            attempts: 2,
            self_heal_attempts: 1,
            updated_unix: 42,
        };
        let tail = vec!["Traceback (most recent call last):".to_string(), "ModuleNotFoundError: No module named 'x'".to_string()];
        let v = diagnostics_json(&report, &tail, Path::new(r"C:\App\data\server.log"));
        for key in ["last_error", "python_path", "root_dir", "log_tail", "port"] {
            assert!(v.get(key).is_some(), "missing key {key}");
        }
        assert_eq!(v["ok"], false);
        assert_eq!(v["phase"], "failed");
        assert_eq!(v["exit_code"], 1);
        assert_eq!(v["port"], 0);
        assert_eq!(v["attempts"], 2);
        assert_eq!(v["self_heal_attempts"], 1);
        assert_eq!(v["python_path"], r"C:\App\python\python.exe");
        assert_eq!(v["log_tail"].as_array().map(Vec::len), Some(2));
        assert!(v["hint"].as_str().unwrap_or("").contains("依赖"));
    }

    #[test]
    fn boot_hint_prefers_log_evidence_and_falls_back_to_kind() {
        assert_eq!(boot_hint(None, None, &[]), None);
        let lines = |s: &str| vec![s.to_string()];
        assert!(boot_hint(Some(BootFailureKind::ExitedEarly), Some(1), &lines("OSError: [WinError 10048] Address in use"))
            .unwrap()
            .contains("端口"));
        assert!(boot_hint(Some(BootFailureKind::ExitedEarly), Some(1), &lines("sqlite3.OperationalError: database is locked"))
            .unwrap()
            .contains("数据库"));
        assert!(boot_hint(Some(BootFailureKind::ExitedEarly), Some(-1073741515), &[])
            .unwrap()
            .contains("Visual C++"));
        assert!(boot_hint(Some(BootFailureKind::HeartbeatTimeout), None, &[])
            .unwrap()
            .contains("防火墙"));
        assert!(boot_hint(Some(BootFailureKind::PythonNotFound), None, &lines("No module named x"))
            .unwrap()
            .contains("Python"));
        assert_eq!(describe_exit_code(9009), Some("系统未找到 Python 命令"));
        assert_eq!(describe_exit_code(12345), None);
    }

    #[test]
    fn redact_secrets_masks_long_hex_runs_only() {
        let token = "a".repeat(64);
        assert_eq!(redact_secrets(&format!("token={token} ok")), "token=[已脱敏] ok");
        assert_eq!(redact_secrets("port=54321 pid=0xdeadbeef"), "port=54321 pid=0xdeadbeef");
        assert_eq!(redact_secrets("中文日志 cafe"), "中文日志 cafe");
    }

    #[test]
    fn read_log_tail_returns_last_lines_and_handles_large_or_missing_files() {
        let temp = TestDir::new("log-tail");
        let missing = temp.join("missing.log");
        assert!(read_log_tail(&missing, 15).is_empty());

        let small = temp.join("small.log");
        fs::write(&small, "first\r\n\r\nsecond\nthird\n").expect("write small log");
        assert_eq!(read_log_tail(&small, 15), vec!["first", "second", "third"]);
        assert_eq!(read_log_tail(&small, 2), vec!["second", "third"]);

        let big = temp.join("big.log");
        let mut content = String::new();
        for i in 0..5000 {
            content.push_str(&format!("line-{i:05} 引擎日志 padding padding padding\n"));
        }
        assert!(content.len() as u64 > LOG_TAIL_SCAN_BYTES);
        fs::write(&big, &content).expect("write big log");
        let tail = read_log_tail(&big, LOG_TAIL_LINES);
        assert_eq!(tail.len(), LOG_TAIL_LINES);
        assert!(tail[0].starts_with("line-04985"));
        assert!(tail[LOG_TAIL_LINES - 1].starts_with("line-04999"));
    }

    #[test]
    fn shutdown_moves_ready_report_back_to_idle() {
        let mut b = Backend::new();
        b.record(|r| {
            r.phase = BootPhase::Ready;
            r.port = 50000;
        });
        b.shutdown();
        let report = b.report.lock().expect("report").clone();
        assert_eq!(report.phase, BootPhase::Idle);
        assert_eq!(report.port, 0);
    }
}
