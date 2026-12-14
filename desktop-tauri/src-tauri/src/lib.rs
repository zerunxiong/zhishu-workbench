mod backend;
use std::sync::Mutex;
use tauri::{Manager,Emitter};
#[tauri::command]
fn get_backend_url(state:tauri::State<'_,Mutex<backend::Backend>>)->Option<String>{state.lock().ok()?.url()}
#[tauri::command]
fn get_backend_status(state:tauri::State<'_,Mutex<backend::Backend>>)->bool{state.lock().map(|mut b|b.ensure_running()).unwrap_or(false)}
#[tauri::command]
fn retry_backend_start(state:tauri::State<'_,Mutex<backend::Backend>>)->bool{state.lock().map(|mut b|b.ensure_running()).unwrap_or(false)}
#[tauri::command]
fn open_log_folder(state:tauri::State<'_,Mutex<backend::Backend>>){if let Ok(b)=state.lock(){let _=std::process::Command::new("explorer").arg(b.root.join("data")).spawn();}}
pub fn run(){let backend=Mutex::new(backend::Backend::new());tauri::Builder::default().manage(backend).invoke_handler(tauri::generate_handler![get_backend_url,get_backend_status,retry_backend_start,open_log_folder]).setup(|app|{let s=app.state::<Mutex<backend::Backend>>();if let Ok(mut b)=s.lock(){if b.ensure_running(){let _=app.emit("backend-ready",b.url().unwrap_or_default());}}Ok(())}).run(tauri::generate_context!()).expect("tauri run failed");}
