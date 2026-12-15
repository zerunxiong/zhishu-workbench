use std::{
    fs,
    io::{Read, Write},
    net::{SocketAddr, TcpStream},
    path::{Path, PathBuf},
    process::{Child, Command},
    time::{Duration, Instant},
};
pub struct Backend {
    pub root: PathBuf,
    pub port: u16,
    pub child: Option<Child>,
}
impl Backend {
    pub fn new() -> Self {
        let root = root_dir();
        let port = read_port(&root).unwrap_or(18790);
        Self {
            root,
            port,
            child: None,
        }
    }
    pub fn url(&mut self) -> Option<String> {
        self.ensure_running()
            .then(|| format!("http://127.0.0.1:{}/", self.port))
    }
    pub fn ping(&self) -> bool {
        self.request("GET", "/api/ping", "")
            .is_some_and(|x| is_http_200(&x))
    }
    pub fn get_summary(&self) -> Option<(String, String)> {
        let b = self.request("GET", "/api/summary", "")?;
        Some((
            json_value(&b, "total_records")?,
            json_value(&b, "workbench_open")?,
        ))
    }
    pub fn post_json(&self, path: &str, body: &str) -> bool {
        self.request("POST", path, body)
            .is_some_and(|x| is_http_200(&x))
    }
    fn request(&self, m: &str, p: &str, b: &str) -> Option<String> {
        let addr = SocketAddr::from(([127, 0, 0, 1], self.port));
        let mut s = TcpStream::connect_timeout(&addr, Duration::from_millis(150)).ok()?;
        s.set_read_timeout(Some(Duration::from_secs(3))).ok()?;
        s.set_write_timeout(Some(Duration::from_secs(3))).ok()?;
        let q=format!("{m} {p} HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\nContent-Type: application/json\r\nContent-Length: {}\r\n\r\n{b}",b.len());
        s.write_all(q.as_bytes()).ok()?;
        let mut o = String::new();
        s.read_to_string(&mut o).ok()?;
        Some(o)
    }
    pub fn ensure_running(&mut self) -> bool {
        let preferred = self.port;
        // Fast path (<0.1ms): only ping ports that are actually occupied; never waste 500ms connect timeouts on closed ports.
        let candidates = [preferred, 18790, 18791, 18792, 8790, 28790, 38790];
        let mut first_free: Option<u16> = None;
        for p in candidates {
            if is_port_free(p) {
                if first_free.is_none() {
                    first_free = Some(p);
                }
                if p == preferred {
                    // Preferred port is free -> skip probing other ports and spawn immediately!
                    break;
                }
                continue;
            }
            self.port = p;
            if self.ping() {
                return true;
            }
        }
        self.port = first_free.unwrap_or(preferred);
        if let Some(child) = self.child.as_mut() {
            if let Ok(Some(_)) = child.try_wait() {
                self.child = None;
            }
        }
        if self.child.is_none() {
            let py = [
                PathBuf::from(r"D:\APP\DouyinFavStudy\python\python.exe"),
                self.root.join("python/python.exe"),
            ]
            .into_iter()
            .find(|p| p.exists())
            .unwrap_or_else(|| PathBuf::from("python.exe"));
            let mut c = Command::new(py);
            c.args([
                "-X",
                "utf8",
                "khub_main.py",
                "serve",
                "--port",
                &self.port.to_string(),
            ])
            .current_dir(&self.root)
            .env("PYTHONIOENCODING", "utf-8");
            #[cfg(windows)]
            {
                use std::os::windows::process::CommandExt;
                c.creation_flags(0x08000000);
            }
            self.child = c.spawn().ok()
        }
        let t = Instant::now();
        while t.elapsed() < Duration::from_secs(18) {
            if !is_port_free(self.port) && self.ping() {
                return true;
            }
            std::thread::sleep(Duration::from_millis(60));
        }
        false
    }
    pub fn shutdown(&mut self) {
        let _ = self.post_json("/api/shutdown", "{}");
        if let Some(mut c) = self.child.take() {
            let _ = c.kill();
            let _ = c.wait();
        }
    }
}
pub fn root_dir() -> PathBuf {
    if let Some(v) = std::env::var_os("KHUB_ROOT_DIR") {
        return v.into();
    }
    if let Ok(mut p) = std::env::current_exe() {
        loop {
            if p.join("khub_main.py").exists() {
                return p;
            }
            if !p.pop() {
                break;
            }
        }
    }
    std::env::current_dir().unwrap_or_else(|_| PathBuf::from("."))
}
pub fn read_port(root: &Path) -> Option<u16> {
    let s = fs::read_to_string(root.join("data/settings.json")).ok()?;
    json_value(&s, "port")?.parse().ok()
}
pub fn json_value(s: &str, key: &str) -> Option<String> {
    let t = s
        .split_once(&format!("\"{key}\""))?
        .1
        .split_once(':')?
        .1
        .trim_start();
    let e = t.find(|c: char| !c.is_ascii_digit()).unwrap_or(t.len());
    Some(t[..e].to_string())
}
pub fn is_http_200(resp: &str) -> bool {
    resp.lines()
        .next()
        .and_then(|line| line.split_whitespace().nth(1))
        .is_some_and(|code| code == "200")
}
fn is_port_free(port: u16) -> bool {
    let addr = SocketAddr::from(([127, 0, 0, 1], port));
    std::net::TcpListener::bind(addr).is_ok()
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn fields() {
        assert_eq!(
            json_value(
                r#"{"total_records":12,"workbench_open":3}"#,
                "total_records"
            ),
            Some("12".into())
        );
        assert_eq!(
            json_value(r#"{"workbench_open":3}"#, "workbench_open"),
            Some("3".into())
        );
    }
    #[test]
    fn status() {
        assert!(is_http_200("HTTP/1.0 200 OK\r\nContent-Type: application/json\r\n"));
        assert!(is_http_200("HTTP/1.1 200 OK\r\n"));
        assert!(!is_http_200("HTTP/1.0 500 Internal Server Error\r\n"));
    }
}
