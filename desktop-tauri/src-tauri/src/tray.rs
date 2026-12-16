use crate::backend::{validate_ping, Backend, APP_ORIGIN_URL};
use crate::http_proxy::{fetch_summary, post_json_endpoint, proxy_http};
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
    tray::{MouseButton, TrayIconBuilder, TrayIconEvent},
    Manager,
};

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

pub fn setup(app: &tauri::AppHandle) -> tauri::Result<()> {
    let open = MenuItem::with_id(app, "open", "打开知枢工作台", true, None::<&str>)?;
    let clip = MenuItem::with_id(app, "clipboard", "收录剪贴板链接/口令", true, None::<&str>)?;
    let sync = MenuItem::with_id(app, "sync", "立即静默同步收藏夹", true, None::<&str>)?;
    let vault = MenuItem::with_id(app, "vault", "打开本地笔记目录", true, None::<&str>)?;
    let auto = CheckMenuItem::with_id(
        app,
        "autostart",
        "开机自动驻留托盘",
        true,
        is_autostart_enabled(),
        None::<&str>,
    )?;
    let quit = MenuItem::with_id(app, "quit", "彻底退出知枢", true, None::<&str>)?;
    let menu = Menu::with_items(
        app,
        &[
            &open,
            &PredefinedMenuItem::separator(app)?,
            &clip,
            &sync,
            &vault,
            &PredefinedMenuItem::separator(app)?,
            &auto,
            &PredefinedMenuItem::separator(app)?,
            &quit,
        ],
    )?;

    let mut builder = TrayIconBuilder::with_id("zhishu-tray")
        .menu(&menu)
        .tooltip("知枢工作台 · 正在启动引擎…");
    if let Some(icon) = app.default_window_icon().cloned() {
        builder = builder.icon(icon);
    }

    let exiting = app.state::<Arc<AtomicBool>>().inner().clone();
    let state = app.state::<Arc<Mutex<Backend>>>().inner().clone();
    let handle_menu = app.clone();
    let state_menu = state.clone();
    let auto_menu = auto.clone();
    let exiting_menu = exiting.clone();

    let handle_click = app.clone();
    let state_click = state.clone();

    let tray = builder
        .on_menu_event(move |app, e| match e.id().as_ref() {
            "open" => restore(&handle_menu, state_menu.clone()),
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
            "sync" => {
                let s = state_menu.clone();
                thread::spawn(move || {
                    let snapshot = s.lock().ok().and_then(|b| b.endpoint_snapshot());
                    if let Some((port, token)) = snapshot {
                        let _ = post_json_endpoint(port, &token, "/api/channels/sync", "{}");
                    }
                });
            }
            "vault" => {
                let vault_dir = state_menu
                    .lock()
                    .ok()
                    .map(|b| b.root.join("data").join("vault"));
                if let Some(p) = vault_dir {
                    let _ = std::fs::create_dir_all(&p);
                    let _ = std::process::Command::new("explorer.exe").arg(p).spawn();
                }
            }
            "autostart" => {
                let next = !is_autostart_enabled();
                let now_on = set_autostart(next);
                let _ = auto_menu.set_checked(now_on);
            }
            "quit" => {
                exiting_menu.store(true, Ordering::SeqCst);
                if let Ok(mut b) = state_menu.lock() {
                    b.shutdown();
                }
                app.exit(0);
            }
            _ => {}
        })
        .on_tray_icon_event(move |_tray, e| {
            if let TrayIconEvent::DoubleClick {
                button: MouseButton::Left,
                ..
            } = e
            {
                restore(&handle_click, state_click.clone());
            }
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

fn restore(app: &tauri::AppHandle, state: Arc<Mutex<Backend>>) {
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
            let _ = w.show();
            let _ = w.unminimize();
            let _ = w.set_focus();
        }
    });
}
