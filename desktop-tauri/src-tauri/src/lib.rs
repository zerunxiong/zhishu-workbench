pub mod backend;
pub mod http_proxy;
pub mod tray;
pub mod win_os;

use std::{
    sync::{
        atomic::{AtomicBool, Ordering},
        Arc, Mutex, TryLockError,
    },
    thread,
    time::{Duration, Instant},
};
use tauri::{Emitter, Manager};
use tauri_plugin_updater::UpdaterExt;
use win_os::{notify, NoticeLevel};

const APP_TITLE: &str = "知枢工作台";
/// Pause before the automatic self-heal relaunch after a retryable boot failure.
const SELF_HEAL_PAUSE: Duration = Duration::from_millis(1500);
/// How long "quit" waits for an in-flight engine start to release the backend lock.
const QUIT_LOCK_WAIT: Duration = Duration::from_secs(5);
/// Absolute ceiling for quitting; the Job Object reaps the engine if we get here.
const QUIT_HARD_DEADLINE: Duration = Duration::from_secs(10);
const UPDATE_BUSY: &str = "已有更新检查正在进行，请稍候";

/// Window geometry persistence (`data/window_state.json`) with multi-monitor safety.
pub mod window_state {
    use serde::{Deserialize, Serialize};
    use std::{
        fs,
        path::{Path, PathBuf},
        sync::{mpsc, Arc, Mutex, MutexGuard},
        thread,
        time::Duration,
    };

    pub const FILE_NAME: &str = "window_state.json";
    /// Height of the title-bar band that must stay grabbable on some monitor.
    const TITLE_BAND: u32 = 40;
    const MIN_VISIBLE_WIDTH: i64 = 120;
    const MIN_VISIBLE_HEIGHT: i64 = 24;
    const MIN_SIDE: u32 = 200;
    const MAX_SIDE: u32 = 32_768;
    /// Windows parks minimized windows at (-32000, -32000); anything beyond this is bogus.
    const COORD_LIMIT: i32 = 30_000;
    const SAVE_DEBOUNCE: Duration = Duration::from_millis(600);

    #[derive(Serialize, Deserialize, Clone, Copy, Debug, PartialEq, Eq)]
    pub struct WindowGeometry {
        pub x: i32,
        pub y: i32,
        pub width: u32,
        pub height: u32,
        #[serde(default)]
        pub maximized: bool,
    }

    /// A monitor work area in physical pixels.
    #[derive(Clone, Copy, Debug, PartialEq, Eq)]
    pub struct ScreenRect {
        pub x: i32,
        pub y: i32,
        pub width: u32,
        pub height: u32,
    }

    #[derive(Clone, Copy, Debug, PartialEq, Eq)]
    pub struct RestorePlan {
        pub width: u32,
        pub height: u32,
        /// `None` means "let the OS center it" (no monitor information available).
        pub position: Option<(i32, i32)>,
        pub maximized: bool,
    }

    pub fn is_plausible(g: &WindowGeometry) -> bool {
        (MIN_SIDE..=MAX_SIDE).contains(&g.width)
            && (MIN_SIDE..=MAX_SIDE).contains(&g.height)
            && g.x.abs() < COORD_LIMIT
            && g.y.abs() < COORD_LIMIT
    }

    fn overlap(x: i32, y: i32, w: u32, h: u32, s: &ScreenRect) -> (i64, i64) {
        let (ax0, ay0) = (i64::from(x), i64::from(y));
        let (ax1, ay1) = (ax0 + i64::from(w), ay0 + i64::from(h));
        let (bx0, by0) = (i64::from(s.x), i64::from(s.y));
        let (bx1, by1) = (bx0 + i64::from(s.width), by0 + i64::from(s.height));
        (
            (ax1.min(bx1) - ax0.max(bx0)).max(0),
            (ay1.min(by1) - ay0.max(by0)).max(0),
        )
    }

    fn clamp_axis(pos: i32, origin: i32, span: u32, size: u32) -> i32 {
        let lo = i64::from(origin);
        let hi = (lo + i64::from(span) - i64::from(size)).max(lo);
        i64::from(pos).clamp(lo, hi) as i32
    }

    fn centered(screen: &ScreenRect, width: u32, height: u32) -> (i32, i32) {
        (
            screen.x + (screen.width.saturating_sub(width) / 2) as i32,
            screen.y + (screen.height.saturating_sub(height) / 2) as i32,
        )
    }

    /// Decide where to put a restored window. `screens[0]` must be the primary monitor.
    ///
    /// The window keeps its saved position only if a usable part of its title bar
    /// lands on some monitor; otherwise (e.g. the secondary display was unplugged)
    /// it is re-centered on the primary monitor. Size is always clamped to the
    /// target work area so the window can never be larger than the screen.
    pub fn plan_restore(saved: WindowGeometry, screens: &[ScreenRect]) -> Option<RestorePlan> {
        if !is_plausible(&saved) {
            return None;
        }
        let screens: Vec<&ScreenRect> = screens
            .iter()
            .filter(|s| s.width > 0 && s.height > 0)
            .collect();
        let Some(primary) = screens.first().copied() else {
            return Some(RestorePlan {
                width: saved.width,
                height: saved.height,
                position: None,
                maximized: saved.maximized,
            });
        };

        let band = TITLE_BAND.min(saved.height);
        let visible = screens
            .iter()
            .copied()
            .map(|s| (s, overlap(saved.x, saved.y, saved.width, band, s)))
            .max_by_key(|(_, (w, h))| w * h)
            .filter(|(_, (w, h))| *w >= MIN_VISIBLE_WIDTH && *h >= MIN_VISIBLE_HEIGHT);

        let plan = match visible {
            Some((screen, _)) => {
                let width = saved.width.min(screen.width);
                let height = saved.height.min(screen.height);
                let mut pos = (saved.x, saved.y);
                if width != saved.width || height != saved.height {
                    pos = (
                        clamp_axis(saved.x, screen.x, screen.width, width),
                        clamp_axis(saved.y, screen.y, screen.height, height),
                    );
                }
                RestorePlan {
                    width,
                    height,
                    position: Some(pos),
                    maximized: saved.maximized,
                }
            }
            None => {
                let width = saved.width.min(primary.width);
                let height = saved.height.min(primary.height);
                RestorePlan {
                    width,
                    height,
                    position: Some(centered(primary, width, height)),
                    maximized: saved.maximized,
                }
            }
        };
        Some(plan)
    }

    pub fn load(path: &Path) -> Option<WindowGeometry> {
        let raw = fs::read_to_string(path).ok()?;
        serde_json::from_str(&raw).ok()
    }

    /// Atomic write (temp file + rename) so a crash never leaves a truncated state file.
    pub fn save(path: &Path, g: &WindowGeometry) -> std::io::Result<()> {
        if let Some(parent) = path.parent() {
            fs::create_dir_all(parent)?;
        }
        let tmp = path.with_extension("json.tmp");
        fs::write(&tmp, serde_json::to_vec_pretty(g)?)?;
        if let Err(err) = fs::rename(&tmp, path) {
            let _ = fs::remove_file(&tmp);
            return Err(err);
        }
        Ok(())
    }

    #[derive(Default)]
    struct Tracked {
        /// Last geometry while the window was in the normal (not maximized/minimized) state.
        normal: Option<WindowGeometry>,
        maximized: bool,
        dirty: bool,
    }

    /// Tracks the main window geometry in memory and persists it on a debounced worker,
    /// so drag/resize storms never hit the disk from the UI thread.
    pub struct WindowStateTracker {
        path: PathBuf,
        tracked: Mutex<Tracked>,
        tx: Mutex<Option<mpsc::Sender<()>>>,
    }

    fn lock<T>(m: &Mutex<T>) -> MutexGuard<'_, T> {
        m.lock().unwrap_or_else(|p| p.into_inner())
    }

    impl WindowStateTracker {
        /// In-memory tracker without a background writer (flush manually).
        pub fn new(path: PathBuf) -> Self {
            Self {
                path,
                tracked: Mutex::new(Tracked::default()),
                tx: Mutex::new(None),
            }
        }

        /// Tracker with a debounced background writer.
        pub fn spawn(path: PathBuf) -> Arc<Self> {
            let tracker = Arc::new(Self::new(path));
            let (tx, rx) = mpsc::channel::<()>();
            *lock(&tracker.tx) = Some(tx);
            let weak = Arc::downgrade(&tracker);
            let _worker = thread::spawn(move || {
                while rx.recv().is_ok() {
                    // Wait for a quiet period before writing.
                    while rx.recv_timeout(SAVE_DEBOUNCE).is_ok() {}
                    match weak.upgrade() {
                        Some(t) => t.flush(),
                        None => return,
                    }
                }
            });
            tracker
        }

        pub fn path(&self) -> &Path {
            &self.path
        }

        /// Snapshot of what would be persisted.
        pub fn current(&self) -> Option<WindowGeometry> {
            let t = lock(&self.tracked);
            t.normal.map(|g| WindowGeometry {
                maximized: t.maximized,
                ..g
            })
        }

        /// Update the in-memory state; returns `true` when something changed.
        pub fn record(&self, normal: Option<WindowGeometry>, maximized: bool) -> bool {
            let mut t = lock(&self.tracked);
            let mut changed = false;
            if let Some(g) = normal.filter(is_plausible) {
                let g = WindowGeometry {
                    maximized: false,
                    ..g
                };
                if t.normal != Some(g) {
                    t.normal = Some(g);
                    changed = true;
                }
            }
            if t.maximized != maximized {
                t.maximized = maximized;
                changed = true;
            }
            if changed {
                t.dirty = true;
            }
            changed
        }

        /// Seed the tracker with a freshly restored geometry without marking it dirty.
        pub fn prime(&self, g: WindowGeometry) {
            if is_plausible(&g) {
                let mut t = lock(&self.tracked);
                t.normal = Some(WindowGeometry {
                    maximized: false,
                    ..g
                });
                t.maximized = g.maximized;
            }
        }

        /// Persist pending changes now. Errors are swallowed: geometry memory is best-effort.
        pub fn flush(&self) {
            let snapshot = {
                let mut t = lock(&self.tracked);
                if !t.dirty {
                    return;
                }
                t.dirty = false;
                t.normal.map(|g| WindowGeometry {
                    maximized: t.maximized,
                    ..g
                })
            };
            if let Some(g) = snapshot {
                if save(&self.path, &g).is_err() {
                    lock(&self.tracked).dirty = true;
                }
            }
        }

        /// Record a change and, if anything moved, schedule a debounced background save.
        pub fn update(&self, normal: Option<WindowGeometry>, maximized: bool) {
            if self.record(normal, maximized) {
                if let Some(tx) = lock(&self.tx).as_ref() {
                    let _ = tx.send(());
                }
            }
        }

        /// Capture the live window geometry (called from window move/resize/close events).
        pub fn observe(&self, w: &tauri::Window) {
            if w.is_minimized().unwrap_or(false) {
                return;
            }
            let maximized = w.is_maximized().unwrap_or(false);
            let normal = if maximized {
                None
            } else {
                match (w.outer_position(), w.inner_size()) {
                    (Ok(p), Ok(s)) => Some(WindowGeometry {
                        x: p.x,
                        y: p.y,
                        width: s.width,
                        height: s.height,
                        maximized: false,
                    }),
                    _ => None,
                }
            };
            self.update(normal, maximized);
        }

        /// Re-apply the saved geometry to the main window, guarding against off-screen positions.
        pub fn restore(&self, w: &tauri::WebviewWindow) {
            let Some(saved) = load(&self.path) else {
                return;
            };
            let mut screens: Vec<ScreenRect> = Vec::new();
            if let Ok(Some(m)) = w.primary_monitor() {
                screens.push(screen_of(&m));
            }
            if let Ok(all) = w.available_monitors() {
                for m in all {
                    let s = screen_of(&m);
                    if !screens.contains(&s) {
                        screens.push(s);
                    }
                }
            }
            let Some(plan) = plan_restore(saved, &screens) else {
                return;
            };
            let _ = w.set_size(tauri::PhysicalSize::new(plan.width, plan.height));
            match plan.position {
                Some((x, y)) => {
                    let _ = w.set_position(tauri::PhysicalPosition::new(x, y));
                    self.prime(WindowGeometry {
                        x,
                        y,
                        width: plan.width,
                        height: plan.height,
                        maximized: plan.maximized,
                    });
                }
                None => {
                    let _ = w.center();
                }
            }
            if plan.maximized {
                let _ = w.maximize();
            }
        }
    }

    fn screen_of(m: &tauri::Monitor) -> ScreenRect {
        let area = m.work_area();
        ScreenRect {
            x: area.position.x,
            y: area.position.y,
            width: area.size.width,
            height: area.size.height,
        }
    }
}

struct UpdateGuard;

impl Drop for UpdateGuard {
    fn drop(&mut self) {
        UPDATE_IN_FLIGHT.store(false, Ordering::SeqCst);
    }
}

static UPDATE_IN_FLIGHT: AtomicBool = AtomicBool::new(false);

async fn check_and_install_update_with<F>(
    app: &tauri::AppHandle,
    on_found: F,
) -> Result<Option<String>, String>
where
    F: FnOnce(&str) + Send,
{
    if UPDATE_IN_FLIGHT.swap(true, Ordering::SeqCst) {
        return Err(UPDATE_BUSY.to_string());
    }
    let _guard = UpdateGuard;
    let updater = app.updater().map_err(|e| e.to_string())?;
    let Some(update) = updater.check().await.map_err(|e| e.to_string())? else {
        return Ok(None);
    };
    let version = update.version.clone();
    on_found(&version);
    update
        .download_and_install(|_, _| {}, || {})
        .await
        .map_err(|e| e.to_string())?;
    Ok(Some(version))
}

async fn check_and_install_update(app: &tauri::AppHandle) -> Result<Option<String>, String> {
    check_and_install_update_with(app, |_| {}).await
}

#[tauri::command]
async fn check_app_update(app: tauri::AppHandle) -> Result<Option<String>, String> {
    check_and_install_update(&app).await
}

/// Tray "检查应用更新": runs on the async runtime and reports the outcome with a light notice.
pub(crate) fn check_update_from_tray(app: tauri::AppHandle) {
    tray::flash_tooltip(&app, "知枢工作台 · 正在检查更新…");
    let _task = tauri::async_runtime::spawn(async move {
        let current = app.package_info().version.to_string();
        let found_current = current.clone();
        let result = check_and_install_update_with(&app, move |v| {
            notify(
                APP_TITLE,
                &format!(
                    "发现新版本 v{v}（当前 v{found_current}），正在后台下载并安装，完成后知枢工作台将自动重启。"
                ),
                NoticeLevel::Info,
            );
        })
        .await;
        match result {
            Ok(None) => notify(
                APP_TITLE,
                &format!("当前已是最新版本 v{current}。"),
                NoticeLevel::Info,
            ),
            Ok(Some(v)) => notify(
                APP_TITLE,
                &format!("新版本 v{v} 已安装完成，重启知枢工作台后生效。"),
                NoticeLevel::Info,
            ),
            Err(e) if e == UPDATE_BUSY => {
                notify(APP_TITLE, "正在检查或下载更新，请稍候…", NoticeLevel::Info)
            }
            Err(e) => notify(
                APP_TITLE,
                &format!("检查更新失败：{e}\n请检查网络连接后重试。"),
                NoticeLevel::Error,
            ),
        }
    });
}

fn spawn_silent_auto_update(app: tauri::AppHandle) {
    // Delay on a dedicated thread so neither first paint nor an async runtime worker is blocked.
    let _worker = std::thread::spawn(move || {
        std::thread::sleep(std::time::Duration::from_secs(8));
        let _task = tauri::async_runtime::spawn(async move {
            // Offline hosts, missing releases and rejected updates are intentionally silent.
            let _ = check_and_install_update(&app).await;
        });
    });
}

/// Tray "彻底退出": persist window state, hide immediately, gracefully stop the engine
/// (3 s budget inside `Backend::shutdown`) off the main thread, then exit.
pub(crate) fn graceful_quit(app: &tauri::AppHandle) {
    let exiting = app.state::<Arc<AtomicBool>>().inner().clone();
    if exiting.swap(true, Ordering::SeqCst) {
        return;
    }
    if let Some(tracker) = app.try_state::<Arc<window_state::WindowStateTracker>>() {
        tracker.flush();
    }
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.hide();
    }
    let state = app.state::<Arc<Mutex<backend::Backend>>>().inner().clone();
    let app = app.clone();
    thread::spawn(move || {
        let _watchdog = thread::spawn(|| {
            thread::sleep(QUIT_HARD_DEADLINE);
            std::process::exit(0);
        });
        let deadline = Instant::now() + QUIT_LOCK_WAIT;
        loop {
            match state.try_lock() {
                Ok(mut b) => {
                    b.shutdown();
                    break;
                }
                Err(TryLockError::Poisoned(p)) => {
                    p.into_inner().shutdown();
                    break;
                }
                Err(TryLockError::WouldBlock) if Instant::now() < deadline => {
                    thread::sleep(Duration::from_millis(50));
                }
                // An engine start is still holding the lock; the Job Object reaps it on exit.
                Err(TryLockError::WouldBlock) => break,
            }
        }
        app.exit(0);
    });
}

#[tauri::command]
fn get_backend_url(s: tauri::State<'_, Arc<Mutex<backend::Backend>>>) -> Option<String> {
    s.try_lock()
        .ok()
        .and_then(|b| b.endpoint_snapshot())
        .map(|_| backend::APP_ORIGIN_URL.to_string())
}

#[tauri::command]
fn get_backend_status(s: tauri::State<'_, Arc<Mutex<backend::Backend>>>) -> bool {
    s.try_lock()
        .ok()
        .and_then(|b| b.endpoint_snapshot())
        .is_some()
}

/// Readable boot diagnostics: `last_error`, `python_path`, `root_dir`, `log_tail`, `port`
/// (plus phase / hint / exit code). Never touches the backend lock, so it answers
/// instantly even while an engine start is in progress.
#[tauri::command]
async fn get_boot_diagnostics(app: tauri::AppHandle) -> serde_json::Value {
    let report = app.state::<backend::SharedBootReport>().inner().clone();
    tauri::async_runtime::spawn_blocking(move || backend::collect_diagnostics(&report))
        .await
        .unwrap_or_else(|e| {
            serde_json::json!({
                "ok": false,
                "phase": "unknown",
                "last_error": format!("诊断信息采集失败：{e}"),
                "log_tail": [],
                "port": 0,
            })
        })
}

fn emit_boot_failed(app: &tauri::AppHandle) {
    let report = app.state::<backend::SharedBootReport>().inner().clone();
    let diag = backend::collect_diagnostics(&report);
    let _ = app.emit("backend-failed", diag);
    tray::flash_tooltip(app, "知枢工作台 · 本地引擎启动失败（打开主窗口查看诊断）");
}

#[tauri::command]
async fn retry_backend_start(
    app: tauri::AppHandle,
    s: tauri::State<'_, Arc<Mutex<backend::Backend>>>,
) -> Result<bool, String> {
    let state = s.inner().clone();
    tauri::async_runtime::spawn_blocking(move || {
        let url = state.lock().ok().and_then(|mut b| b.url());
        if let Some(u) = url {
            let _ = app.emit("backend-ready", u);
            return true;
        }
        emit_boot_failed(&app);
        false
    })
    .await
    .map_err(|e| e.to_string())
}

#[tauri::command]
fn open_log_folder(paths: tauri::State<'_, backend::AppPaths>) {
    win_os::open_folder(&paths.data);
}

fn unavailable_response(is_api: bool, detail: &str) -> tauri::http::Response<Vec<u8>> {
    if is_api {
        let body = serde_json::json!({
            "ok": false,
            "error": detail,
        })
        .to_string()
        .into_bytes();
        tauri::http::Response::builder()
            .status(503)
            .header("Content-Type", "application/json; charset=utf-8")
            .header("Cache-Control", "no-store")
            .header("Content-Length", body.len().to_string())
            .body(body)
            .expect("valid 503 json response")
    } else {
        let html = format!(
            "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">\
             <title>知枢工作台</title>\
             <style>body{{margin:0;min-height:100vh;display:grid;place-items:center;\
             font-family:system-ui,'Segoe UI',sans-serif;background:#F7F8FA;color:#101216}}\
             @media(prefers-color-scheme:dark){{body{{background:#101216;color:#f3f4f6}}}}\
             .box{{text-align:center;padding:32px;border-radius:18px}}\
             button{{margin-top:16px;padding:8px 16px;border:0;border-radius:8px;\
             background:#2563EB;color:#fff;cursor:pointer}}</style></head>\
             <body><div class=\"box\"><h3>知枢本地引擎暂未就绪</h3>\
             <p>{detail}</p><button onclick=\"location.reload()\">刷新重试</button>\
             </div></body></html>"
        );
        let body = html.into_bytes();
        tauri::http::Response::builder()
            .status(503)
            .header("Content-Type", "text/html; charset=utf-8")
            .header("Cache-Control", "no-store")
            .header("Content-Length", body.len().to_string())
            .body(body)
            .expect("valid 503 html response")
    }
}

pub fn run() {
    let backend = backend::Backend::new();
    let report = backend.report.clone();
    let paths = backend.paths();
    let tracker = window_state::WindowStateTracker::spawn(paths.data.join(window_state::FILE_NAME));
    let b = Arc::new(Mutex::new(backend));
    let exiting = Arc::new(AtomicBool::new(false));
    let state_single = b.clone();
    let state_proto = b.clone();
    let tracker_events = tracker.clone();
    let tracker_setup = tracker.clone();

    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(move |app, _args, _cwd| {
            let ready = state_single
                .try_lock()
                .ok()
                .and_then(|guard| guard.endpoint_snapshot())
                .is_some();
            if let Some(w) = app.get_webview_window("main") {
                if ready {
                    let needs_nav = w
                        .url()
                        .map(|u| {
                            !u.as_str().contains("zhishu.localhost")
                                && !u.as_str().starts_with("zhishu://localhost")
                        })
                        .unwrap_or(true);
                    if needs_nav {
                        if let Ok(parsed) = backend::APP_ORIGIN_URL.parse() {
                            let _ = w.navigate(parsed);
                        }
                    }
                }
                tray::bring_to_front(&w);
            }
        }))
        .register_asynchronous_uri_scheme_protocol("zhishu", move |_ctx, request, responder| {
            // Fast snapshot under lock, then drop lock immediately before any network I/O.
            let snapshot = state_proto
                .lock()
                .ok()
                .and_then(|guard| guard.endpoint_snapshot());
            let raw_pq = request
                .uri()
                .path_and_query()
                .map(|pq| pq.as_str())
                .filter(|s| !s.is_empty())
                .unwrap_or("/");
            let path = if raw_pq.starts_with('/') {
                raw_pq.to_string()
            } else {
                format!("/{raw_pq}")
            };
            let is_api = path.starts_with("/api/");

            let Some((port, token)) = snapshot else {
                responder.respond(unavailable_response(
                    is_api,
                    "本地引擎正在启动中，请稍候刷新…",
                ));
                return;
            };

            std::thread::spawn(move || {
                let method = request.method().as_str().to_string();
                let headers: Vec<(String, String)> = request
                    .headers()
                    .iter()
                    .filter_map(|(k, v)| {
                        Some((k.as_str().to_string(), v.to_str().ok()?.to_string()))
                    })
                    .collect();

                let resp = match http_proxy::proxy_http(
                    port,
                    &token,
                    &method,
                    &path,
                    &headers,
                    request.body(),
                ) {
                    Ok(proxied) => {
                        let mut builder = tauri::http::Response::builder().status(proxied.status);
                        for (k, v) in &proxied.headers {
                            if let (Ok(name), Ok(val)) = (
                                tauri::http::header::HeaderName::from_bytes(k.as_bytes()),
                                tauri::http::header::HeaderValue::from_str(v),
                            ) {
                                builder = builder.header(name, val);
                            }
                        }
                        builder = builder.header("Content-Length", proxied.body.len().to_string());
                        builder.body(proxied.body).unwrap_or_else(|_| {
                            unavailable_response(is_api, "反向代理响应构造异常")
                        })
                    }
                    Err(err) => unavailable_response(
                        is_api,
                        &format!("无法连接到本地知枢引擎：{err}"),
                    ),
                };
                responder.respond(resp);
            });
        })
        .manage(b.clone())
        .manage(exiting.clone())
        .manage(report)
        .manage(paths)
        .manage(tracker)
        .invoke_handler(tauri::generate_handler![
            get_backend_url,
            get_backend_status,
            get_boot_diagnostics,
            retry_backend_start,
            open_log_folder,
            check_app_update
        ])
        .on_window_event(move |w, e| {
            let is_main = w.label() == "main";
            match e {
                tauri::WindowEvent::Moved(_) | tauri::WindowEvent::Resized(_) if is_main => {
                    tracker_events.observe(w);
                }
                tauri::WindowEvent::CloseRequested { api, .. } => {
                    if is_main {
                        tracker_events.observe(w);
                        tracker_events.flush();
                    }
                    if !exiting.load(Ordering::SeqCst) {
                        api.prevent_close();
                        let _ = w.hide();
                    }
                }
                tauri::WindowEvent::Destroyed if is_main => tracker_events.flush(),
                _ => {}
            }
        })
        .setup(move |app| {
            tray::setup(app.handle())?;
            if let Some(w) = app.get_webview_window("main") {
                tracker_setup.restore(&w);
            }
            spawn_silent_auto_update(app.handle().clone());
            if std::env::args().any(|a| a.eq_ignore_ascii_case("--tray-only")) {
                if let Some(w) = app.get_webview_window("main") {
                    let _ = w.hide();
                }
            }
            let apph = app.handle().clone();
            let state = b.clone();
            std::thread::spawn(move || {
                let ready_url = state
                    .lock()
                    .ok()
                    .and_then(|mut x| x.url_with_self_heal(1, SELF_HEAL_PAUSE));
                match ready_url {
                    Some(u) => {
                        let _ = apph.emit("backend-ready", u);
                    }
                    None => emit_boot_failed(&apph),
                }
            });
            Ok(())
        })
        .plugin(tauri_plugin_updater::Builder::new().build())
        .run(tauri::generate_context!())
        .expect("tauri run failed");
}

#[cfg(test)]
mod tests {
    use super::window_state::*;
    use std::{
        fs,
        path::PathBuf,
        sync::atomic::{AtomicU64, Ordering},
        time::{SystemTime, UNIX_EPOCH},
    };

    static DIR_SEQ: AtomicU64 = AtomicU64::new(0);

    struct TempDir(PathBuf);

    impl TempDir {
        fn new(label: &str) -> Self {
            let nonce = SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .expect("clock")
                .as_nanos();
            let seq = DIR_SEQ.fetch_add(1, Ordering::Relaxed);
            let p = std::env::temp_dir().join(format!(
                "zhishu-winstate-{label}-{}-{nonce}-{seq}",
                std::process::id()
            ));
            fs::create_dir_all(&p).expect("create temp dir");
            Self(p)
        }
    }

    impl Drop for TempDir {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    const PRIMARY: ScreenRect = ScreenRect {
        x: 0,
        y: 0,
        width: 1920,
        height: 1040,
    };
    const RIGHT: ScreenRect = ScreenRect {
        x: 1920,
        y: 0,
        width: 2560,
        height: 1400,
    };

    fn geo(x: i32, y: i32, width: u32, height: u32) -> WindowGeometry {
        WindowGeometry {
            x,
            y,
            width,
            height,
            maximized: false,
        }
    }

    #[test]
    fn keeps_visible_window_exactly_where_it_was() {
        let plan = plan_restore(geo(100, 80, 1460, 920), &[PRIMARY]).expect("plan");
        assert_eq!(plan.position, Some((100, 80)));
        assert_eq!((plan.width, plan.height), (1460, 920));
        assert!(!plan.maximized);
    }

    #[test]
    fn keeps_window_on_secondary_monitor_while_it_is_connected() {
        let plan = plan_restore(geo(2100, 120, 1600, 1000), &[PRIMARY, RIGHT]).expect("plan");
        assert_eq!(plan.position, Some((2100, 120)));
        assert_eq!((plan.width, plan.height), (1600, 1000));
    }

    #[test]
    fn recenters_on_primary_after_secondary_monitor_is_unplugged() {
        let plan = plan_restore(geo(2100, 120, 1600, 1000), &[PRIMARY]).expect("plan");
        assert_eq!((plan.width, plan.height), (1600, 1000));
        assert_eq!(plan.position, Some(((1920 - 1600) / 2, (1040 - 1000) / 2)));
    }

    #[test]
    fn recenters_when_title_bar_is_above_or_beside_every_screen() {
        // Title bar pushed above the top edge: cannot be dragged back.
        let above = plan_restore(geo(200, -500, 1200, 800), &[PRIMARY]).expect("plan");
        assert_eq!(above.position, Some(((1920 - 1200) / 2, (1040 - 800) / 2)));
        // Only a 50px sliver remains on the left screen edge: too small to grab.
        let sliver = plan_restore(geo(-1150, 100, 1200, 800), &[PRIMARY]).expect("plan");
        assert_eq!(sliver.position, Some(((1920 - 1200) / 2, (1040 - 800) / 2)));
        // Partially off-screen but with a grabbable title bar is respected.
        let partial = plan_restore(geo(-600, 100, 1200, 800), &[PRIMARY]).expect("plan");
        assert_eq!(partial.position, Some((-600, 100)));
    }

    #[test]
    fn clamps_oversized_window_into_target_work_area() {
        let plan = plan_restore(geo(300, 200, 3000, 2000), &[PRIMARY]).expect("plan");
        assert_eq!((plan.width, plan.height), (1920, 1040));
        assert_eq!(plan.position, Some((0, 0)));
    }

    #[test]
    fn handles_negative_coordinate_monitor_layouts() {
        let left = ScreenRect {
            x: -1600,
            y: -200,
            width: 1600,
            height: 900,
        };
        let plan = plan_restore(geo(-1500, -150, 1200, 700), &[PRIMARY, left]).expect("plan");
        assert_eq!(plan.position, Some((-1500, -150)));
    }

    #[test]
    fn carries_maximized_flag_and_rejects_bogus_geometry() {
        let mut g = geo(100, 100, 1460, 920);
        g.maximized = true;
        assert!(plan_restore(g, &[PRIMARY]).expect("plan").maximized);

        // Minimized windows report (-32000, -32000) on Windows.
        assert_eq!(plan_restore(geo(-32000, -32000, 1460, 920), &[PRIMARY]), None);
        assert_eq!(plan_restore(geo(100, 100, 0, 0), &[PRIMARY]), None);
        assert_eq!(plan_restore(geo(100, 100, 100_000, 900), &[PRIMARY]), None);
    }

    #[test]
    fn without_monitor_info_keeps_size_and_lets_os_center() {
        let plan = plan_restore(geo(5000, 5000, 1460, 920), &[]).expect("plan");
        assert_eq!(plan.position, None);
        assert_eq!((plan.width, plan.height), (1460, 920));
        let zero = ScreenRect {
            x: 0,
            y: 0,
            width: 0,
            height: 0,
        };
        assert_eq!(plan_restore(geo(10, 10, 1460, 920), &[zero]).expect("plan").position, None);
    }

    #[test]
    fn save_and_load_round_trip_and_tolerate_corruption() {
        let dir = TempDir::new("roundtrip");
        let path = dir.0.join("data").join(FILE_NAME);
        assert_eq!(load(&path), None, "missing file yields defaults");

        let mut g = geo(120, 90, 1500, 950);
        g.maximized = true;
        save(&path, &g).expect("save creates parent dirs");
        assert_eq!(load(&path), Some(g));
        assert!(!path.with_extension("json.tmp").exists(), "temp file renamed away");

        // Overwriting an existing state file succeeds cleanly on Windows too.
        let g2 = geo(240, 140, 1280, 760);
        save(&path, &g2).expect("overwrite existing state file");
        assert_eq!(load(&path), Some(g2));
        assert!(!path.with_extension("json.tmp").exists(), "temp file renamed away on overwrite");

        fs::write(&path, "{ definitely not json").expect("corrupt file");
        assert_eq!(load(&path), None, "corrupt file is ignored silently");

        // Older files without the `maximized` field still load.
        fs::write(&path, r#"{"x":1,"y":2,"width":1300,"height":800}"#).expect("legacy file");
        assert_eq!(load(&path), Some(geo(1, 2, 1300, 800)));
    }

    #[test]
    fn tracker_keeps_normal_geometry_while_maximized_and_flushes_once() {
        let dir = TempDir::new("tracker");
        let path = dir.0.join(FILE_NAME);
        let tracker = WindowStateTracker::new(path.clone());
        assert_eq!(tracker.path(), path.as_path());

        assert!(tracker.record(Some(geo(10, 20, 1400, 900)), false));
        assert!(!tracker.record(Some(geo(10, 20, 1400, 900)), false), "no-op change");
        // Bogus minimized geometry is ignored.
        assert!(!tracker.record(Some(geo(-32000, -32000, 160, 28)), false));
        // Maximizing keeps the last normal bounds for un-maximize after restart.
        assert!(tracker.record(None, true));
        let mut expected = geo(10, 20, 1400, 900);
        expected.maximized = true;
        assert_eq!(tracker.current(), Some(expected));

        tracker.flush();
        assert_eq!(load(&path), Some(expected));

        // Clean state: flushing again must not rewrite the file.
        fs::remove_file(&path).expect("remove state");
        tracker.flush();
        assert!(!path.exists());
    }

    #[test]
    fn tracker_prime_is_not_dirty_and_flush_failure_is_silent() {
        let dir = TempDir::new("prime");
        // A directory squatting on the target path makes the rename fail.
        let blocked = dir.0.join("blocked.json");
        fs::create_dir_all(blocked.join("child")).expect("block path");
        let tracker = WindowStateTracker::new(blocked.clone());
        tracker.prime(geo(5, 6, 1300, 800));
        assert_eq!(tracker.current(), Some(geo(5, 6, 1300, 800)));
        tracker.flush(); // nothing dirty -> no write attempted
        assert!(tracker.record(Some(geo(7, 8, 1300, 800)), false));
        tracker.flush(); // must not panic even though persistence fails
        assert!(blocked.is_dir());
        assert!(!blocked.with_extension("json.tmp").exists(), "failed rename cleans up temp file");
    }

    #[test]
    fn debounced_tracker_eventually_persists() {
        let dir = TempDir::new("debounce");
        let path = dir.0.join(FILE_NAME);
        let tracker = WindowStateTracker::spawn(path.clone());
        // A burst of move events collapses into one write after the quiet period.
        for x in 0..20 {
            tracker.update(Some(geo(30 + x, 40, 1280, 800)), false);
        }
        let deadline = std::time::Instant::now() + std::time::Duration::from_secs(5);
        while load(&path).is_none() && std::time::Instant::now() < deadline {
            std::thread::sleep(std::time::Duration::from_millis(50));
        }
        assert_eq!(load(&path), Some(geo(49, 40, 1280, 800)));
    }
}
