use std::process::Child;

#[cfg(windows)]
pub fn generate_token_hex() -> String {
    #[link(name = "bcrypt")]
    extern "system" { fn BCryptGenRandom(a: *mut core::ffi::c_void, b: *mut u8, n: u32, f: u32) -> i32; }
    let mut bytes = [0u8; 32];
    let ok = unsafe { BCryptGenRandom(std::ptr::null_mut(), bytes.as_mut_ptr(), 32, 2) } == 0;
    if !ok { return fallback_token(); }
    bytes.iter().map(|b| format!("{:02x}", b)).collect()
}
#[cfg(not(windows))]
pub fn generate_token_hex() -> String { fallback_token() }

fn fallback_token() -> String {
    use std::time::{SystemTime, UNIX_EPOCH};
    let mut x = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_nanos() as u64 ^ std::process::id() as u64;
    let mut out = String::with_capacity(64);
    for _ in 0..64 { x ^= x << 7; x ^= x >> 9; out.push(char::from(b"0123456789abcdef"[(x & 15) as usize])); }
    out
}

#[cfg(windows)]
pub struct ProcessJob { handle: *mut core::ffi::c_void }
#[cfg(windows)]
unsafe impl Send for ProcessJob {}
#[cfg(windows)]
impl ProcessJob {
    pub fn new() -> Option<Self> {
        #[repr(C)] struct JobObjectBasicLimitInformation { per_process_user_time_limit:i64, per_job_user_time_limit:i64, limit_flags:u32, minimum_working_set_size:usize, maximum_working_set_size:usize, active_process_limit:u32, affinity:usize, priority_class:u32, scheduling_class:u32 }
        #[repr(C)] struct Info { basic_limit_information:JobObjectBasicLimitInformation, io_info:[u64;6], process_memory_limit:usize, job_memory_limit:usize, peak_process_memory_used:usize, peak_job_memory_used:usize }
        #[link(name="kernel32")] extern "system" { fn CreateJobObjectW(a:*mut core::ffi::c_void,b:*const u16)->*mut core::ffi::c_void; fn SetInformationJobObject(h:*mut core::ffi::c_void,c:u32,i:*const Info,n:u32)->i32; }
        let h=unsafe{CreateJobObjectW(std::ptr::null_mut(),std::ptr::null())}; if h.is_null(){return None}
        let mut info: Info = unsafe { std::mem::zeroed() }; info.basic_limit_information.limit_flags=0x2000;
        if unsafe{SetInformationJobObject(h,9,&info,std::mem::size_of::<Info>() as u32)}==0 { return None } Some(Self{handle:h})
    }
 pub fn assign_child(&self, child:&Child)->bool { use std::os::windows::io::AsRawHandle; #[link(name="kernel32")] extern "system" { fn AssignProcessToJobObject(j:*mut core::ffi::c_void,p:*mut core::ffi::c_void)->i32; } unsafe{AssignProcessToJobObject(self.handle,child.as_raw_handle() as *mut _)!=0} }
}
#[cfg(windows)] impl Drop for ProcessJob { fn drop(&mut self){#[link(name="kernel32")]extern "system"{fn CloseHandle(h:*mut core::ffi::c_void)->i32;} unsafe{CloseHandle(self.handle);}} }
#[cfg(not(windows))] pub struct ProcessJob;
#[cfg(not(windows))] impl ProcessJob { pub fn new()->Option<Self>{Some(Self)} pub fn assign_child(&self,_:&Child)->bool{true} }

/// Severity of a lightweight desktop notice.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum NoticeLevel {
    Info,
    Error,
}

/// Show a lightweight, non-blocking native notice. The dialog runs on its own
/// thread so tray handlers and the event loop never wait on user interaction.
#[cfg(windows)]
pub fn notify(title: &str, body: &str, level: NoticeLevel) {
    #[link(name = "user32")]
    extern "system" {
        fn MessageBoxW(
            hwnd: *mut core::ffi::c_void,
            text: *const u16,
            caption: *const u16,
            flags: u32,
        ) -> i32;
    }
    const MB_ICONERROR: u32 = 0x10;
    const MB_ICONINFORMATION: u32 = 0x40;
    const MB_SETFOREGROUND: u32 = 0x1_0000;
    const MB_TOPMOST: u32 = 0x4_0000;
    let text = to_wide(body);
    let caption = to_wide(title);
    let icon = match level {
        NoticeLevel::Info => MB_ICONINFORMATION,
        NoticeLevel::Error => MB_ICONERROR,
    };
    let _worker = std::thread::spawn(move || unsafe {
        MessageBoxW(
            std::ptr::null_mut(),
            text.as_ptr(),
            caption.as_ptr(),
            icon | MB_SETFOREGROUND | MB_TOPMOST,
        );
    });
}

#[cfg(not(windows))]
pub fn notify(title: &str, body: &str, level: NoticeLevel) {
    eprintln!("[{level:?}] {title}: {body}");
}

#[cfg(windows)]
fn to_wide(s: &str) -> Vec<u16> {
    s.encode_utf16().chain(std::iter::once(0)).collect()
}

/// Open a directory in the platform file manager, creating it first. Failures are ignored.
pub fn open_folder(dir: &std::path::Path) {
    let _ = std::fs::create_dir_all(dir);
    #[cfg(windows)]
    let launcher = "explorer.exe";
    #[cfg(target_os = "macos")]
    let launcher = "open";
    #[cfg(all(not(windows), not(target_os = "macos")))]
    let launcher = "xdg-open";
    let _ = std::process::Command::new(launcher).arg(dir).spawn();
}

#[cfg(test)] mod tests { use super::*; #[cfg(windows)] #[test] fn wide_strings_are_nul_terminated(){let w=to_wide("知枢");assert_eq!(w.last(),Some(&0));assert_eq!(w.len(),3);} #[test] fn token_is_64_hex_and_unique(){let a=generate_token_hex();let b=generate_token_hex();assert_eq!(a.len(),64);assert!(a.chars().all(|c|c.is_ascii_hexdigit()&&(!c.is_ascii_uppercase())));assert_ne!(a,b);} #[test] fn job_object_creates_cleanly(){assert!(ProcessJob::new().is_some());} }
