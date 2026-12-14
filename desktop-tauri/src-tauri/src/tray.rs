use crate::backend::Backend;
use std::{
    sync::{
        atomic::{AtomicBool, Ordering},
        Arc, Mutex,
    },
    thread,
};
use tauri::{
    menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem},
    tray::{MouseButton, TrayIconBuilder, TrayIconEvent},
    Manager,
};
pub fn setup(app: &tauri::AppHandle) -> tauri::Result<()> {
    let open = MenuItem::with_id(app, "open", "打开知枢工作台", true, None::<&str>)?;
    let clip = MenuItem::with_id(app, "clipboard", "收录剪贴板链接/口令", true, None::<&str>)?;
    let sync = MenuItem::with_id(app, "sync", "立即静默同步收藏夹", true, None::<&str>)?;
    let vault = MenuItem::with_id(app, "vault", "打开本地笔记目录", true, None::<&str>)?;
    let auto = CheckMenuItem::with_id(
        app,
        "autostart",
        "开机自动驻留托盘",
        false,
        true,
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
        .tooltip("知枢工作台 · 正在启动引擎");
    if let Some(icon) = app.default_window_icon().cloned() {
        builder = builder.icon(icon);
    }
    let exiting = app.state::<Arc<AtomicBool>>().inner().clone();
    let state = app.state::<Arc<Mutex<Backend>>>().inner().clone();
    let handle = app.clone();
    builder
        .on_menu_event(move |app, e| match e.id().as_ref() {
            "open" => restore(&handle, state.clone()),
            "clipboard" => {
                if let Ok(mut c) = arboard::Clipboard::new() {
                    if let Ok(t) = c.get_text() {
                        let _ = state.lock().map(|b| {
                            b.post_json(
                                "/api/ingest",
                                &serde_json::json!({"input":t.trim(),"source":"tray_clipboard"})
                                    .to_string(),
                            )
                        });
                    }
                }
            }
            "sync" => {
                let s = state.clone();
                thread::spawn(move || {
                    if let Ok(b) = s.lock() {
                        let _ = b.post_json("/api/channels/sync", "{}");
                    }
                })
            }
            "vault" => {
                if let Ok(b) = state.lock() {
                    let p = b.root.join("data/vault");
                    let _ = std::fs::create_dir_all(&p);
                    let _ = std::process::Command::new("explorer.exe").arg(p).spawn();
                }
            }
            "quit" => {
                exiting.store(true, Ordering::SeqCst);
                let _ = state.lock().map(|mut b| b.shutdown());
                app.exit(0)
            }
            _ => {}
        })
        .on_tray_icon_event(move |_tray, e| {
            if let TrayIconEvent::DoubleClick {
                button: MouseButton::Left,
                ..
            } = e
            {
                restore(&handle, state.clone());
            }
        })
        .build(app)?;
    Ok(())
}
fn restore(app: &tauri::AppHandle, state: Arc<Mutex<Backend>>) {
    let a = app.clone();
    thread::spawn(move || {
        if let Ok(mut b) = state.lock() {
            if b.ensure_running() {
                if let Some(w) = a.get_webview_window("main") {
                    let _ = w.show();
                    let _ = w.unminimize();
                    let _ = w.set_focus();
                }
            }
        }
    });
}
