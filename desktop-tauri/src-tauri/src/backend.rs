use std::{fs, io::{Read, Write}, net::TcpStream, path::{Path, PathBuf}, process::{Child, Command}, time::{Duration, Instant}};

pub struct Backend { pub root: PathBuf, pub port: u16, child: Option<Child> }

impl Backend {
 pub fn new()->Self { let root=root_dir(); let port=read_port(&root).unwrap_or(18790); Self{root,port,child:None} }
 pub fn url(&mut self)->Option<String>{self.ensure_running().then(||format!("http://127.0.0.1:{}/",self.port))}
 pub fn ping(&self)->bool{self.request("GET","/api/ping","").is_some_and(|x|x.starts_with("HTTP/1.1 200"))}
 pub fn get_summary(&self)->Option<(String,String)>{let b=self.request("GET","/api/summary","")?;Some((json_value(&b,"total_records")?,json_value(&b,"workbench_open")?))}
 pub fn post_json(&self,path:&str,body:&str)->bool{self.request("POST",path,body).is_some_and(|x|x.starts_with("HTTP/1.1 200"))}
 fn request(&self,m:&str,p:&str,b:&str)->Option<String>{let mut s=TcpStream::connect_timeout(&("127.0.0.1",self.port).into(),Duration::from_millis(400)).ok()?;let q=format!("{m} {p} HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: {}\r\n\r\n{b}",b.len());s.write_all(q.as_bytes()).ok()?;let mut o=String::new();s.read_to_string(&mut o).ok()?;Some(o)}
 pub fn ensure_running(&mut self)->bool{if self.ping(){return true}for p in [self.port,18790,18791,18792,8790,28790,38790]{self.port=p;if self.ping(){return true}}if self.child.is_none(){let py=std::env::var_os("KHUB_PYTHON").map(PathBuf::from).filter(|p|p.exists()).or_else(||{let p=PathBuf::from(r"D:\APP\DouyinFavStudy\python\python.exe");p.exists().then_some(p)}).or_else(||{let p=self.root.join("python/python.exe");p.exists().then_some(p)}).unwrap_or_else(||PathBuf::from("python.exe"));let mut c=Command::new(py);c.args(["-X","utf8","khub_main.py","serve","--port",&self.port.to_string()]).current_dir(&self.root).env("PYTHONIOENCODING","utf-8");#[cfg(windows)]{use std::os::windows::process::CommandExt;c.creation_flags(0x08000000);}self.child=c.spawn().ok()}let t=Instant::now();while t.elapsed()<Duration::from_secs(18){if self.ping(){return true}std::thread::sleep(Duration::from_millis(350));}false}
 pub fn shutdown(&mut self){let _=self.post_json("/api/shutdown","{}");if let Some(mut c)=self.child.take(){let _=c.kill();let _=c.wait();}}
}
fn root_dir()->PathBuf{if let Some(v)=std::env::var_os("KHUB_ROOT_DIR"){return v.into()}if let Ok(mut p)=std::env::current_exe(){loop{if p.join("khub_main.py").exists(){return p}if !p.pop(){break}}}std::env::current_dir().unwrap_or_else(|_|PathBuf::from("."))}
fn read_port(root:&Path)->Option<u16>{let s=fs::read_to_string(root.join("data/settings.json")).ok()?;json_value(&s,"port")?.parse().ok()}
fn json_value(s:&str,key:&str)->Option<String>{let t=s.split_once(&format!("\"{key}\""))?.1.split_once(':')?.1.trim_start();let e=t.find(|c:char|!c.is_ascii_digit()).unwrap_or(t.len());Some(t[..e].to_string())}
#[cfg(test)]mod tests{use super::*;#[test]fn extract(){assert_eq!(json_value(r#"{"total_records":12}"#,"total_records"),Some("12".into()));}#[test]fn status(){assert!("HTTP/1.1 200 OK".starts_with("HTTP/1.1 200"));}}