// SPDX-License-Identifier: GPL-3.0-or-later
//! Text as PWCoCo writes it: the pieces of a log message (spdlog 1.8.1 with fmt 7.0.3) and of an
//! output file (`std::ofstream <<`), and the logger itself.
//!
//! Names (variants, alleles, files) are bytes, as `std::string` holds them: nothing here assumes
//! UTF-8.
use std::fs::File;
use std::io::Write;
use std::sync::Mutex;

/// One piece of a message or of a line of an output file.
pub trait Piece {
    fn put(&self, out: &mut Vec<u8>);
}

impl Piece for &str {
    fn put(&self, out: &mut Vec<u8>) { out.extend_from_slice(self.as_bytes()); }
}
impl Piece for String {
    fn put(&self, out: &mut Vec<u8>) { out.extend_from_slice(self.as_bytes()); }
}
impl Piece for &[u8] {
    fn put(&self, out: &mut Vec<u8>) { out.extend_from_slice(self); }
}
impl Piece for Vec<u8> {
    fn put(&self, out: &mut Vec<u8>) { out.extend_from_slice(self); }
}
impl Piece for &Vec<u8> {
    fn put(&self, out: &mut Vec<u8>) { out.extend_from_slice(self); }
}
impl Piece for usize {
    fn put(&self, out: &mut Vec<u8>) { out.extend_from_slice(self.to_string().as_bytes()); }
}
impl Piece for i64 {
    fn put(&self, out: &mut Vec<u8>) { out.extend_from_slice(self.to_string().as_bytes()); }
}
impl Piece for i32 {
    fn put(&self, out: &mut Vec<u8>) { out.extend_from_slice(self.to_string().as_bytes()); }
}
impl Piece for u16 {
    fn put(&self, out: &mut Vec<u8>) { out.extend_from_slice(self.to_string().as_bytes()); }
}

/// fmt 7.0.3's `{}` of a double (shortest digits that read back).
pub struct D(pub f64);
impl Piece for D {
    fn put(&self, out: &mut Vec<u8>) { out.extend_from_slice(fast_cxx::fmt703::shortest(self.0).as_bytes()); }
}
/// fmt 7.0.3's `{:.2f}`.
pub struct F2(pub f64);
impl Piece for F2 {
    fn put(&self, out: &mut Vec<u8>) { out.extend_from_slice(fast_cxx::fmt703::fixed(self.0, 2).as_bytes()); }
}
/// fmt 7.0.3's `{:.2e}`.
pub struct E2(pub f64);
impl Piece for E2 {
    fn put(&self, out: &mut Vec<u8>) { out.extend_from_slice(fast_cxx::fmt703::exp(self.0, 2).as_bytes()); }
}
/// `std::ostream << double` with the default precision of 6 (`%g`).
pub struct G(pub f64);
impl Piece for G {
    fn put(&self, out: &mut Vec<u8>) { out.extend_from_slice(fast_cxx::ostream(self.0, 6).as_bytes()); }
}

/// Concatenate pieces into bytes.
#[macro_export]
macro_rules! msg {
    ($($p:expr),* $(,)?) => {{
        let mut v: Vec<u8> = Vec::new();
        $( $crate::out::Piece::put(&$p, &mut v); )*
        v
    }};
}

#[derive(Clone, Copy)]
pub enum Level {
    Info,
    Warn,
    Error,
    Critical,
}

impl Level {
    fn name(self) -> &'static str {
        match self {
            Level::Info => "info",
            Level::Warn => "warning",
            Level::Error => "error",
            Level::Critical => "critical",
        }
    }
}

/// spdlog as PWCoCo sets it up: until `setup` the default logger (standard output, no logger
/// name); after it the logger "pwcoco_log" with two sinks, standard output and the log file (opened
/// for appending), both flushed after every message of level info or above.
pub struct Logger {
    stdout: Vec<u8>,
    named: bool,
    file: Option<File>,
    stamps: bool,
    /// the log file's name, for its error message
    file_name: Vec<u8>,
    /// `Note:` lines written before the log file was open (default mode): written at its top
    early: Vec<Vec<u8>>,
    /// the first output file that could not be written (results or log): the run ends with exit
    /// status 8
    write_error: Option<String>,
}

static LOG: Mutex<Option<Logger>> = Mutex::new(None);

fn with<R>(f: impl FnOnce(&mut Logger) -> R) -> R {
    let mut g = LOG.lock().unwrap_or_else(|e| e.into_inner());
    if g.is_none() {
        *g = Some(Logger { stdout: Vec::new(), named: false, file: None, stamps: true, file_name: Vec::new(), early: Vec::new(), write_error: None });
    }
    f(g.as_mut().unwrap())
}

/// Time stamps "[%Y-%m-%d %H:%M:%S.%e] " (UTC; spdlog uses local time). Off only for tests.
pub fn set_stamps(on: bool) { with(|l| l.stamps = on); }

fn stamp() -> String {
    let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default();
    let secs = now.as_secs() as i64;
    let ms = now.subsec_millis();
    let days = secs.div_euclid(86400);
    let rem = secs.rem_euclid(86400);
    // civil from days (Howard Hinnant)
    let z = days + 719468;
    let era = z.div_euclid(146097);
    let doe = z - era * 146097;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let y = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = if m <= 2 { y + 1 } else { y };
    format!("[{:04}-{:02}-{:02} {:02}:{:02}:{:02}.{:03}] ", y, m, d, rem / 3600, (rem / 60) % 60, rem % 60, ms)
}

/// A message held back by a thread of the batch (`capture`), replayed in a fixed order.
#[derive(Clone)]
pub enum Held {
    Log(Level, Vec<u8>),
    Note(Vec<u8>),
}

thread_local! {
    static CAPTURE: std::cell::RefCell<Option<Vec<Held>>> = const { std::cell::RefCell::new(None) };
}

/// Run `f` with this thread's messages held back; returns them with `f`'s result.
pub fn capture<T>(f: impl FnOnce() -> T) -> (T, Vec<Held>) {
    let prev = CAPTURE.with(|c| c.borrow_mut().replace(Vec::new()));
    let r = f();
    let held = CAPTURE.with(|c| std::mem::replace(&mut *c.borrow_mut(), prev)).unwrap_or_default();
    (r, held)
}

fn held(h: Held) -> Option<Held> {
    CAPTURE.with(|c| match c.borrow_mut().as_mut() {
        Some(v) => {
            v.push(h);
            None
        }
        None => Some(h),
    })
}

/// Write held messages as if they had been written now.
pub fn replay(v: &[Held]) {
    for h in v {
        match h {
            Held::Log(l, m) => log(*l, m),
            Held::Note(m) => note_line(m),
        }
    }
}

/// A `Note:` line: on standard error, and in the log file (not on standard output).
pub fn note_line(m: &[u8]) {
    let m = match held(Held::Note(m.to_vec())) {
        None => return,
        Some(Held::Note(m)) => m,
        Some(_) => unreachable!(),
    };
    with(|l| {
        let mut line = Vec::with_capacity(m.len() + 48);
        if l.stamps {
            line.extend_from_slice(stamp().as_bytes());
        }
        if l.named {
            line.extend_from_slice(b"[pwcoco_log] ");
        }
        line.extend_from_slice(b"[info] ");
        line.extend_from_slice(&m);
        line.push(b'\n');
        if l.file.is_some() {
            write_log(l, &line);
        } else if !crate::fix::exact() {
            l.early.push(m.clone());
        }
        flush_stdout(l);
        let mut e = m.clone();
        e.push(b'\n');
        let _ = std::io::stderr().write_all(&e);
    })
}

pub fn log(level: Level, m: &[u8]) {
    let m: Vec<u8> = match held(Held::Log(level, m.to_vec())) {
        None => return,
        Some(Held::Log(_, m)) => m,
        Some(_) => unreachable!(),
    };
    let m = &m[..];
    with(|l| {
        let mut line = Vec::with_capacity(m.len() + 48);
        if l.stamps {
            line.extend_from_slice(stamp().as_bytes());
        }
        if l.named {
            line.extend_from_slice(b"[pwcoco_log] ");
        }
        line.push(b'[');
        line.extend_from_slice(level.name().as_bytes());
        line.extend_from_slice(b"] ");
        line.extend_from_slice(m);
        line.push(b'\n');
        l.stdout.extend_from_slice(&line);
        if l.stdout.len() > 1 << 16 {
            flush_stdout(l);
        }
        write_log(l, &line);
    })
}

/// A line of the log file; the first error is kept (exit status 8 at the end).
fn write_log(l: &mut Logger, line: &[u8]) {
    if let Some(f) = l.file.as_mut() {
        if let Err(e) = f.write_all(line) {
            if l.write_error.is_none() {
                l.write_error = Some(format!("cannot write the log {}: {}", String::from_utf8_lossy(&l.file_name), strerror(&e)));
            }
        }
    }
}

/// An output file that could not be written by a path that goes on as the original does
/// (`--exact`): said on standard error now, the run ends with exit status 8.
pub fn write_failed(what: String) {
    let prefix = if crate::fix::exact() { "pwcoco_fast --exact: warning: " } else { "pwcoco_fast: warning: " };
    with(|l| {
        flush_stdout(l);
        eprintln!("{}{}", prefix, what);
        if l.write_error.is_none() {
            l.write_error = Some(what);
        }
    })
}

/// Close the log file (checking the close) and return the first output file that could not be
/// written, if any.
pub fn finish_writes() -> Option<String> {
    with(|l| {
        flush_stdout(l);
        if let Some(f) = l.file.take() {
            if let Err(e) = crate::util::close_checked(f) {
                if l.write_error.is_none() {
                    l.write_error = Some(format!("cannot write the log {}: {}", String::from_utf8_lossy(&l.file_name), strerror(&e)));
                }
            }
        }
        l.write_error.clone()
    })
}

pub fn info(m: Vec<u8>) { log(Level::Info, &m) }
pub fn warn(m: Vec<u8>) { log(Level::Warn, &m) }
pub fn error(m: Vec<u8>) { log(Level::Error, &m) }
pub fn critical(m: Vec<u8>) { log(Level::Critical, &m) }

/// `std::cout << ...` (shares the buffer of standard output with the logger, as stdio does).
pub fn cout(m: &[u8]) { with(|l| l.stdout.extend_from_slice(m)) }

fn flush_stdout(l: &mut Logger) {
    let so = std::io::stdout();
    let mut h = so.lock();
    let _ = h.write_all(&l.stdout);
    let _ = h.flush();
    l.stdout.clear();
}

pub fn flush() {
    with(|l| {
        flush_stdout(l);
        if let Some(f) = l.file.as_mut() {
            let _ = f.flush();
        }
    })
}

/// strerror's text for the errors a file can fail with.
pub fn strerror(e: &std::io::Error) -> String {
    match e.raw_os_error() {
        Some(1) => "Operation not permitted".into(),
        Some(2) => "No such file or directory".into(),
        Some(5) => "Input/output error".into(),
        Some(13) => "Permission denied".into(),
        Some(17) => "File exists".into(),
        Some(20) => "Not a directory".into(),
        Some(21) => "Is a directory".into(),
        Some(27) => "File too large".into(),
        Some(28) => "No space left on device".into(),
        Some(30) => "Read-only file system".into(),
        Some(36) => "File name too long".into(),
        Some(40) => "Too many levels of symbolic links".into(),
        Some(122) => "Disk quota exceeded".into(),
        Some(n) => format!("Unknown error {}", n),
        None => e.to_string(),
    }
}

/// spdlog's `basic_file_sink` (append): `file_helper::open` creates the folders of the path
/// (`os::create_dir(os::dir_name(fname))`), then `fopen(fname, "ab")`; it tries 5 times.
pub fn open_log_file(path: &[u8]) -> Result<File, String> {
    let p = crate::util::path_of(path);
    let mut last = None;
    for _ in 0..5 {
        create_dir(dir_name(path));
        match std::fs::OpenOptions::new().append(true).create(true).open(&p) {
            Ok(f) => return Ok(f),
            Err(e) => last = Some(e),
        }
    }
    let e = last.unwrap();
    Err(format!("Failed opening file {} for writing: {}", String::from_utf8_lossy(path), strerror(&e)))
}

fn dir_name(p: &[u8]) -> &[u8] { crate::util::dir_name_on(p, crate::util::WINDOWS) }

fn create_dir(path: &[u8]) {
    let exists = |s: &[u8]| std::fs::metadata(crate::util::path_of(s)).is_ok();
    if exists(path) || path.is_empty() {
        return;
    }
    let mut off = 0usize;
    loop {
        let tok = path[off..].iter().position(|&c| crate::util::is_sep(c, crate::util::WINDOWS)).map(|i| i + off).unwrap_or(path.len());
        let sub = &path[..tok];
        if !sub.is_empty() && !exists(sub) {
            #[cfg_attr(not(unix), allow(unused_mut))]
            let mut b = std::fs::DirBuilder::new();
            #[cfg(unix)]
            {
                use std::os::unix::fs::DirBuilderExt;
                b.mode(0o755);
            }
            if b.create(crate::util::path_of(sub)).is_err() {
                return;
            }
        }
        off = tok + 1;
        if off >= path.len() {
            break;
        }
    }
}

/// `set_default_logger(pwcoco_log)` with the file sink.
/// In the default mode the `Note:` lines said before (on standard error) are written first, as
/// they would have been written had the file been open.
pub fn setup(file: File, name: &[u8]) {
    with(|l| {
        l.named = true;
        l.file = Some(file);
        l.file_name = name.to_vec();
        for m in std::mem::take(&mut l.early) {
            let mut line = Vec::with_capacity(m.len() + 48);
            if l.stamps {
                line.extend_from_slice(stamp().as_bytes());
            }
            line.extend_from_slice(b"[pwcoco_log] [info] ");
            line.extend_from_slice(&m);
            line.push(b'\n');
            write_log(l, &line);
        }
    })
}
