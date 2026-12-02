// Shared by the fuzz targets: run statistics. The daemon's pure modules are included unchanged, by path,
// at each target's crate root (ident.rs refers to crate::proto).
use std::sync::atomic::{AtomicU64, Ordering};
pub static CALLS: AtomicU64 = AtomicU64::new(0);
pub static REACHED_END: AtomicU64 = AtomicU64::new(0);
extern "C" fn report() {
    eprintln!("FZ_STATS calls={} reached_end={}", CALLS.load(Ordering::SeqCst), REACHED_END.load(Ordering::SeqCst));
}
pub fn init_report() {
    static ONCE: std::sync::Once = std::sync::Once::new();
    ONCE.call_once(|| unsafe {
        libc::atexit(report);
    });
}
