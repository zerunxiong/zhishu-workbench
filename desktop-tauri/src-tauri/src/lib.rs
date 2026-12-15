mod backend;
mod http_proxy;
mod tray;
#[allow(dead_code)]
mod win_os;
use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc, Mutex,
};
use tauri::{Emitter, Manager};
#[tauri::command]
fn get_backend_url(s: tauri::State<'_, Arc<Mutex<backend::Backend>>>) -> Option<String> {
    s.lock().ok()?.url()
}
#[tauri::command]
fn get_backend_status(s: tauri::State<'_, Arc<Mutex<backend::Backend>>>) -> bool {
    s.lock().map(|mut b| b.ensure_running()).unwrap_or(false)
}
#[tauri::command]
fn retry_backend_start(s: tauri::State<'_, Arc<Mutex<backend::Backend>>>) -> bool {
    s.lock().map(|mut b| b.ensure_running()).unwrap_or(false)
}
#[tauri::command]
fn open_log_folder(s: tauri::State<'_, Arc<Mutex<backend::Backend>>>) {
    if let Ok(b) = s.lock() {
        let _ = std::process::Command::new("explorer")
            .arg(b.root.join("data"))
            .spawn();
    }
}
pub fn run() {
    let b = Arc::new(Mutex::new(backend::Backend::new()));
    let exiting = Arc::new(AtomicBool::new(false));
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(w) = app.get_webview_window("main") {
                let _ = w.show();
                let _ = w.unminimize();
                let _ = w.set_focus();
            }
        }))
        .manage(b.clone())
        .manage(exiting.clone())
        .invoke_handler(tauri::generate_handler![
            get_backend_url,
            get_backend_status,
            retry_backend_start,
            open_log_folder
        ])
        .on_window_event(move |w, e| {
            if let tauri::WindowEvent::CloseRequested { api, .. } = e {
                if !exiting.load(Ordering::SeqCst) {
                    api.prevent_close();
                    let _ = w.hide();
                }
            }
        })
        .setup(move |app| {
            tray::setup(app.handle())?;
            if std::env::args().any(|a| a.eq_ignore_ascii_case("--tray-only")) {
                if let Some(w) = app.get_webview_window("main") {
                    let _ = w.hide();
                }
            }
            let apph = app.handle().clone();
            let state = b.clone();
            std::thread::spawn(move || {
                if let Ok(mut x) = state.lock() {
                    if x.ensure_running() {
                        let _ = apph.emit("backend-ready", x.url().unwrap_or_default());
                    }
                }
            });
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("tauri run failed");
}
