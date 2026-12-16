use crate::backend::{validate_ping, AppPaths, Backend, APP_ORIGIN_URL};
use crate::http_proxy::{fetch_summary, post_json_endpoint, proxy_http};
use crate::win_os::{notify, open_folder, NoticeLevel};
use std::{
    sync::{
        atomic::{AtomicBool, Ordering},
        Arc, Mutex,
    },
    thread,
    time::Duration,
};
use tauri::{
    menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    Manager,
};

pub const TRAY_ID: &str = "zhishu-tray";
const APP_TITLE: &str = "知枢工作台";

/// Coalesces single + double click bursts into one restore worker.
static RESTORE_IN_FLIGHT: AtomicBool = AtomicBool::new(false);
static SYNC_IN_FLIGHT: AtomicBool = AtomicBool::new(false);

#[cfg(windows)]
fn is_autostart_enabled() -> bool {
    use winreg::{enums::HKEY_CURRENT_USER, RegKey};
    let hkcu = RegKey::predef(HKEY_CURRENT_USER);
    let Ok(key) = hkcu.open_subkey(r"Software\Microsoft\Windows\CurrentVersion\Run") else {
        return false;
    };
    key.get_value::<String, _>("KnowledgeStudio")
        .map(|v| !v.trim().is_empty())
        .unwrap_or(false)
}

#[cfg(not(windows))]
fn is_autostart_enabled() -> bool {
    false
}

#[cfg(windows)]
fn set_autostart(enable: bool) -> bool {
    use winreg::{enums::HKEY_CURRENT_USER, RegKey};
    let hkcu = RegKey::predef(HKEY_CURRENT_USER);
    let Ok((key, _)) = hkcu.create_subkey(r"Software\Microsoft\Windows\CurrentVersion\Run") else {
        return is_autostart_enabled();
    };
    if enable {
        if let Ok(exe) = std::env::current_exe() {
            let cmd = format!("\"{}\" --tray-only", exe.display());
            let _ = key.set_value("KnowledgeStudio", &cmd);
        }
    } else {
        let _ = key.delete_value("KnowledgeStudio");
    }
    is_autostart_enabled()
}

#[cfg(not(windows))]
fn set_autostart(_enable: bool) -> bool {
    false
}

/// Transient tray tooltip feedback; the periodic updater restores the summary within 12 s.
pub fn flash_tooltip(app: &tauri::AppHandle, text: &str) {
    if let Some(tray) = app.tray_by_id(TRAY_ID) {
        let _ = tray.set_tooltip(Some(text));
    }
}

pub fn setup(app: &tauri::AppHandle) -> tauri::Result<()> {
    let version = app.package_info().version.to_string();
    let header = MenuItem::with_id(
        app,
        "header",
        format!("{APP_TITLE} v{version}"),
        false,
        None::<&str>,
    )?;
    let open = MenuItem::with_id(app, "open", "显示主窗口", true, None::<&str>)?;
    let clip = MenuItem::with_id(app, "clipboard", "收录剪贴板链接/口令", true, None::<&str>)?;
    let sync = MenuItem::with_id(app, "sync", "立即同步全渠道", true, None::<&str>)?;
    let data = MenuItem::with_id(app, "data_dir", "打开本地数据目录", true, None::<&str>)?;
    let vault = MenuItem::with_id(app, "vault", "打开本地笔记目录", true, None::<&str>)?;
    let update = MenuItem::with_id(app, "update", "检查应用更新", true, None::<&str>)?;
    let auto = CheckMenuItem::with_id(
        app,
        "autostart",
        "开机自动驻留托盘",
        true,
        is_autostart_enabled(),
        None::<&str>,
    )?;
    let quit = MenuItem::with_id(app, "quit", "彻底退出知枢工作台", true, None::<&str>)?;
    let menu = Menu::with_items(
        app,
        &[
            &header,
            &PredefinedMenuItem::separator(app)?,
            &open,
            &PredefinedMenuItem::separator(app)?,
            &clip,
            &sync,
            &PredefinedMenuItem::separator(app)?,
            &data,
            &vault,
            &update,
            &PredefinedMenuItem::separator(app)?,
            &auto,
            &PredefinedMenuItem::separator(app)?,
            &quit,
        ],
    )?;

    let mut builder = TrayIconBuilder::with_id(TRAY_ID)
        .menu(&menu)
        // Left click restores the window; the menu stays on right click.
        .show_menu_on_left_click(false)
        .tooltip("知枢工作台 · 正在启动引擎…");
    if let Some(icon) = app.default_window_icon().cloned() {
        builder = builder.icon(icon);
    }

    let exiting = app.state::<Arc<AtomicBool>>().inner().clone();
    let state = app.state::<Arc<Mutex<Backend>>>().inner().clone();
    let paths = app.state::<AppPaths>().inner().clone();
    let state_menu = state.clone();
    let auto_menu = auto.clone();

    let tray = builder
        .on_menu_event(move |app, e| match e.id().as_ref() {
            "open" => restore(app, state_menu.clone()),
            "clipboard" => {
                let s = state_menu.clone();
                thread::spawn(move || {
                    if let Ok(mut c) = arboard::Clipboard::new() {
                        if let Ok(t) = c.get_text() {
                            let trimmed = t.trim();
                            if !trimmed.is_empty() {
                                let snapshot = s.lock().ok().and_then(|b| b.endpoint_snapshot());
                                if let Some((port, token)) = snapshot {
                                    let payload = serde_json::json!({
                                        "input": trimmed,
                                        "source": "tray_clipboard"
                                    })
                                    .to_string();
                                    let _ = post_json_endpoint(port, &token, "/api/ingest", &payload);
                                }
                            }
                        }
                    }
                });
            }
            "sync" => sync_all_channels(app, state_menu.clone()),
            "data_dir" => open_folder(&paths.data),
            "vault" => open_folder(&paths.data.join("vault")),
            "update" => crate::check_update_from_tray(app.clone()),
            "autostart" => {
                let next = !is_autostart_enabled();
                let now_on = set_autostart(next);
                let _ = auto_menu.set_checked(now_on);
            }
            "quit" => crate::graceful_quit(app),
            _ => {}
        })
        .on_tray_icon_event(move |tray, e| match e {
            TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            }
            | TrayIconEvent::DoubleClick {
                button: MouseButton::Left,
                ..
            } => {
                let app = tray.app_handle();
                let state = app.state::<Arc<Mutex<Backend>>>().inner().clone();
                restore(app, state);
            }
            _ => {}
        })
        .build(app)?;

    // Background tooltip updater every 12s (strictly lock-free across HTTP calls)
    let state_tip = state.clone();
    let exiting_tip = exiting.clone();
    thread::spawn(move || {
        while !exiting_tip.load(Ordering::SeqCst) {
            let snapshot = state_tip
                .try_lock()
                .ok()
                .and_then(|b| b.endpoint_snapshot());
            let tip = if let Some((port, token)) = snapshot {
                if let Some((total, wb)) = fetch_summary(port, &token) {
                    format!("知枢工作台 · 馆藏 {} 条 · 工作台 {} 项", total, wb)
                } else {
                    "知枢工作台 · 守候中".to_string()
                }
            } else {
                "知枢工作台 · 守候中".to_string()
            };
            let _ = tray.set_tooltip(Some(tip));
            for _ in 0..24 {
                if exiting_tip.load(Ordering::SeqCst) {
                    return;
                }
                thread::sleep(Duration::from_millis(500));
            }
        }
    });

    Ok(())
}

/// Enqueue a full multi-channel sync on a worker thread; the endpoint snapshot is taken
/// with `try_lock` so a slow engine start never blocks the tray.
fn sync_all_channels(app: &tauri::AppHandle, state: Arc<Mutex<Backend>>) {
    if SYNC_IN_FLIGHT.swap(true, Ordering::SeqCst) {
        return;
    }
    let app = app.clone();
    thread::spawn(move || {
        let snapshot = state.try_lock().ok().and_then(|b| b.endpoint_snapshot());
        let queued = snapshot
            .map(|(port, token)| post_json_endpoint(port, &token, "/api/channels/sync", "{}"))
            .unwrap_or(false);
        if queued {
            flash_tooltip(&app, "知枢工作台 · 已加入全渠道同步队列，正在后台同步…");
        } else {
            notify(
                APP_TITLE,
                "本地引擎尚未就绪，暂时无法同步。请稍候片刻，或点击「显示主窗口」查看启动状态。",
                NoticeLevel::Error,
            );
        }
        SYNC_IN_FLIGHT.store(false, Ordering::SeqCst);
    });
}

pub fn restore(app: &tauri::AppHandle, state: Arc<Mutex<Backend>>) {
    if RESTORE_IN_FLIGHT.swap(true, Ordering::SeqCst) {
        return;
    }
    let a = app.clone();
    thread::spawn(move || {
        let target_url = {
            let snap = state
                .try_lock()
                .ok()
                .and_then(|b| b.child_endpoint_snapshot());
            if let Some((port, token, pid)) = snap {
                let healthy = proxy_http(port, &token, "GET", "/api/ping", &[], &[])
                    .map(|r| r.status == 200 && validate_ping(&r.body, pid, port))
                    .unwrap_or(false);
                if healthy {
                    Some(APP_ORIGIN_URL.to_string())
                } else {
                    state.lock().ok().and_then(|mut b| b.url())
                }
            } else if state.try_lock().is_err() {
                // Engine start in progress: show the boot screen now instead of waiting.
                None
            } else {
                state.lock().ok().and_then(|mut b| b.url())
            }
        };

        if let Some(w) = a.get_webview_window("main") {
            if let Some(url) = target_url {
                let needs_nav = w
                    .url()
                    .map(|u| {
                        !u.as_str().contains("zhishu.localhost")
                            && !u.as_str().starts_with("zhishu://localhost")
                    })
                    .unwrap_or(true);
                if needs_nav {
                    if let Ok(parsed) = url.parse() {
                        let _ = w.navigate(parsed);
                    }
                }
            }
            bring_to_front(&w);
        }
        RESTORE_IN_FLIGHT.store(false, Ordering::SeqCst);
    });
}

/// Show, unminimize and raise above other windows (works around Windows focus-steal guards).
pub fn bring_to_front(w: &tauri::WebviewWindow) {
    let _ = w.show();
    let _ = w.unminimize();
    let _ = w.set_always_on_top(true);
    let _ = w.set_focus();
    let _ = w.set_always_on_top(false);
}
