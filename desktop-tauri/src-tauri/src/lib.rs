pub mod backend;
pub mod http_proxy;
pub mod tray;
pub mod win_os;

use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc, Mutex,
};
use tauri::{Emitter, Manager};
use tauri_plugin_updater::UpdaterExt;

async fn check_and_install_update(app: &tauri::AppHandle) -> Result<Option<String>, String> {
    let updater = app.updater().map_err(|e| e.to_string())?;
    let Some(update) = updater.check().await.map_err(|e| e.to_string())? else {
        return Ok(None);
    };
    let version = update.version.clone();
    update
        .download_and_install(|_, _| {}, || {})
        .await
        .map_err(|e| e.to_string())?;
    Ok(Some(version))
}

#[tauri::command]
async fn check_app_update(app: tauri::AppHandle) -> Result<Option<String>, String> {
    check_and_install_update(&app).await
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
        false
    })
    .await
    .map_err(|e| e.to_string())
}

#[tauri::command]
fn open_log_folder(s: tauri::State<'_, Arc<Mutex<backend::Backend>>>) {
    let data_dir = s.lock().ok().map(|b| b.root.join("data"));
    if let Some(dir) = data_dir {
        let _ = std::fs::create_dir_all(&dir);
        let _ = std::process::Command::new("explorer").arg(dir).spawn();
    }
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
    let b = Arc::new(Mutex::new(backend::Backend::new()));
    let exiting = Arc::new(AtomicBool::new(false));
    let state_single = b.clone();
    let state_proto = b.clone();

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
                let _ = w.show();
                let _ = w.unminimize();
                let _ = w.set_focus();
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
        .invoke_handler(tauri::generate_handler![
            get_backend_url,
            get_backend_status,
            retry_backend_start,
            open_log_folder,
            check_app_update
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
            spawn_silent_auto_update(app.handle().clone());
            if std::env::args().any(|a| a.eq_ignore_ascii_case("--tray-only")) {
                if let Some(w) = app.get_webview_window("main") {
                    let _ = w.hide();
                }
            }
            let apph = app.handle().clone();
            let state = b.clone();
            std::thread::spawn(move || {
                let ready_url = state.lock().ok().and_then(|mut x| x.url());
                if let Some(u) = ready_url {
                    let _ = apph.emit("backend-ready", u);
                }
            });
            Ok(())
        })
        .plugin(tauri_plugin_updater::Builder::new().build())
        .run(tauri::generate_context!())
        .expect("tauri run failed");
}
