use std::{
    fs,
    path::{Path, PathBuf},
    process::{Child, Command},
    time::{Duration, Instant},
};

pub const APP_ORIGIN_URL: &str = if cfg!(windows) {
    "http://zhishu.localhost/"
} else {
    "zhishu://localhost/"
};

pub struct Backend {
    pub root: PathBuf,
    pub port: u16,
    pub child: Option<Child>,
    pub token: String,
    pub job: Option<crate::win_os::ProcessJob>,
}

impl Backend {
    pub fn new() -> Self {
        let root = root_dir();
        Self {
            root,
            port: 0,
            child: None,
            token: crate::win_os::generate_token_hex(),
            job: None,
        }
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

        let py = resolve_python(&self.root);
        let token_prefix = &self.token[..self.token.len().min(12)];
        let hs = std::env::temp_dir().join(format!(
            "zhishu_hs_{}_{}.json",
            std::process::id(),
            token_prefix
        ));
        let _ = fs::remove_file(&hs);

        let mut c = Command::new(py);
        c.args(["-X", "utf8", "khub_main.py", "serve", "--port", "0"])
            .current_dir(&self.root)
            .env("PYTHONIOENCODING", "utf-8")
            .env("ZHISHU_IPC_TOKEN", &self.token)
            .env("ZHISHU_HANDSHAKE_FILE", &hs);
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            c.creation_flags(0x08000000);
        }

        let Ok(child) = c.spawn() else {
            let _ = fs::remove_file(&hs);
            return false;
        };

        if self.job.is_none() {
            self.job = crate::win_os::ProcessJob::new();
        }
        if let Some(j) = self.job.as_ref() {
            j.assign_child(&child);
        }

        let pid = child.id();
        self.child = Some(child);

        let t = Instant::now();
        while t.elapsed() < Duration::from_secs(18) {
            if let Some(ch) = self.child.as_mut() {
                if let Ok(Some(_)) = ch.try_wait() {
                    self.child = None;
                    self.port = 0;
                    let _ = fs::remove_file(&hs);
                    return false;
                }
            }

            if let Ok(raw) = fs::read_to_string(&hs) {
                let _ = fs::remove_file(&hs);
                if let Some(port) = validate_handshake(&raw, pid) {
                    self.port = port;
                    for _ in 0..40 {
                        if self.ping() {
                            return true;
                        }
                        std::thread::sleep(Duration::from_millis(100));
                    }
                }
                self.shutdown();
                return false;
            }

            std::thread::sleep(Duration::from_millis(50));
        }

        let _ = fs::remove_file(&hs);
        self.shutdown();
        false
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
    }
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

fn resolve_python_from(
    root: &Path,
    exe: Option<&Path>,
    configured: Option<std::ffi::OsString>,
) -> PathBuf {
    python_candidates(root, exe, configured)
        .into_iter()
        .find(|p| p.is_file())
        // Let Command resolve python.exe through PATH when no bundled/override runtime exists.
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
        time::{SystemTime, UNIX_EPOCH},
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
}
