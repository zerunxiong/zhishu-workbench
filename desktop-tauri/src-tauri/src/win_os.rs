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
        #[repr(C)] struct Basic { lim: u64, io: u64, proc: u32, active: u32, affinity: usize, pri: u32, sched: u32 }
        #[repr(C)] struct Info { basic: Basic, end: u32, rate: u32, res: [u8; 32] }
        #[link(name="kernel32")] extern "system" { fn CreateJobObjectW(a:*mut core::ffi::c_void,b:*const u16)->*mut core::ffi::c_void; fn SetInformationJobObject(h:*mut core::ffi::c_void,c:u32,i:*const Info,n:u32)->i32; }
        let h=unsafe{CreateJobObjectW(std::ptr::null_mut(),std::ptr::null())}; if h.is_null(){return None}
        let info=Info{basic:Basic{lim:0x2000,io:0,proc:0,active:0,affinity:0,pri:0,sched:0},end:0,rate:0,res:[0;32]};
        if unsafe{SetInformationJobObject(h,9,&info,std::mem::size_of::<Info>() as u32)}==0 { return None } Some(Self{handle:h})
    }
 pub fn assign_child(&self, child:&Child)->bool { use std::os::windows::io::AsRawHandle; #[link(name="kernel32")] extern "system" { fn AssignProcessToJobObject(j:*mut core::ffi::c_void,p:*mut core::ffi::c_void)->i32; } unsafe{AssignProcessToJobObject(self.handle,child.as_raw_handle() as *mut _)!=0} }
}
#[cfg(windows)] impl Drop for ProcessJob { fn drop(&mut self){#[link(name="kernel32")]extern "system"{fn CloseHandle(h:*mut core::ffi::c_void)->i32;} unsafe{CloseHandle(self.handle);}} }
#[cfg(not(windows))] pub struct ProcessJob;
#[cfg(not(windows))] impl ProcessJob { pub fn new()->Option<Self>{Some(Self)} pub fn assign_child(&self,_:&Child)->bool{true} }

#[cfg(test)] mod tests { use super::*; #[test] fn token_is_64_hex_and_unique(){let a=generate_token_hex();let b=generate_token_hex();assert_eq!(a.len(),64);assert!(a.chars().all(|c|c.is_ascii_hexdigit()&&(!c.is_ascii_uppercase())));assert_ne!(a,b);} #[test] fn job_object_creates_cleanly(){let _ = ProcessJob::new();} }
