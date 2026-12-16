// SPDX-License-Identifier: GPL-3.0-or-later
//! Small pieces of the C++ standard library as PWCoCo uses them, and the way `--exact` stops.
use std::path::PathBuf;

/// A byte string (`std::string`).
pub type B = Vec<u8>;

/// Where `--exact` cannot follow the original: it crashes there (abort, segmentation fault), or
/// what it does is not defined by its code. `at` is the place in the original's source.
///
/// In the default mode the same type carries an error: `code` is the exit status (`fail`), `at` is
/// empty. Exit statuses: 2 command line or batch table, 3 `--exact` stops, 4 a summary-statistics
/// file, 5 the reference panel, 6 no analysis possible for the pair, 7 a numerical failure that no
/// correction covers, 8 an output file could not be written (AGENTS.md, "Exit status").
#[derive(Debug, Clone)]
pub struct Stop {
    pub cause: String,
    pub at: &'static str,
    pub code: i32,
}

pub type R<T> = Result<T, Stop>;

pub const EXIT_USAGE: i32 = 2;
pub const EXIT_STOP: i32 = 3;
pub const EXIT_INPUT: i32 = 4;
pub const EXIT_PANEL: i32 = 5;
pub const EXIT_NO_ANALYSIS: i32 = 6;
pub const EXIT_NUMERIC: i32 = 7;
/// An output file (result, log, batch table) could not be written completely, in both modes.
pub const EXIT_WRITE: i32 = 8;

/// Close a file and report the error of the close (a full disk or a network file system can
/// report it only there); `drop` would ignore it.
pub fn close_checked(f: std::fs::File) -> std::io::Result<()> {
    #[cfg(unix)]
    {
        use std::os::unix::io::IntoRawFd;
        extern "C" {
            fn close(fd: i32) -> i32;
        }
        let fd = f.into_raw_fd();
        // SAFETY: the descriptor is owned and closed once
        if unsafe { close(fd) } != 0 {
            let e = std::io::Error::last_os_error();
            // EINTR: the descriptor is closed all the same on Linux
            if e.raw_os_error() != Some(4) {
                return Err(e);
            }
        }
        Ok(())
    }
    #[cfg(not(unix))]
    {
        f.sync_all()
    }
}

/// Write `data` to the file `name` (created, or emptied if it exists; appended to with `append`),
/// checking the open, every write and the close. The error names the file and the system's reason.
pub fn write_checked(name: &[u8], data: &[u8], append: bool) -> Result<(), String> {
    use std::io::Write;
    let what = |e: &std::io::Error| format!("cannot write {}: {}", String::from_utf8_lossy(name), crate::out::strerror(e));
    let mut oo = std::fs::OpenOptions::new();
    if append {
        oo.append(true).create(true);
    } else {
        oo.write(true).create(true).truncate(true);
    }
    let mut f = oo.open(path_of(name)).map_err(|e| what(&e))?;
    f.write_all(data).map_err(|e| what(&e))?;
    close_checked(f).map_err(|e| what(&e))
}

/// Where `--exact` stops. In the default mode a place that no correction covers ends the same way,
/// with status 7.
pub fn stop<T>(at: &'static str, cause: impl Into<String>) -> R<T> {
    let code = if crate::fix::exact() { EXIT_STOP } else { EXIT_NUMERIC };
    Err(Stop { cause: cause.into(), at, code })
}

/// An error of the default mode: a message and an exit status.
pub fn fail<T>(code: i32, cause: impl Into<String>) -> R<T> { Err(Stop { cause: cause.into(), at: "", code }) }

pub fn path_of(b: &[u8]) -> PathBuf {
    #[cfg(unix)]
    {
        use std::os::unix::ffi::OsStrExt;
        PathBuf::from(std::ffi::OsStr::from_bytes(b))
    }
    #[cfg(not(unix))]
    {
        PathBuf::from(String::from_utf8_lossy(b).into_owned())
    }
}

pub fn bytes_of_os(s: &std::ffi::OsStr) -> B {
    #[cfg(unix)]
    {
        use std::os::unix::ffi::OsStrExt;
        s.as_bytes().to_vec()
    }
    #[cfg(not(unix))]
    {
        s.to_string_lossy().as_bytes().to_vec()
    }
}

/// `std::ifstream f(name)` and everything it can read: None if it cannot be opened; a folder opens
/// and reads as empty (Linux), and a read error ends the content.
pub fn read_file(name: &[u8]) -> Option<B> {
    use std::io::Read;
    let mut f = std::fs::File::open(path_of(name)).ok()?;
    let mut v = Vec::new();
    let mut buf = vec![0u8; 1 << 16];
    loop {
        match f.read(&mut buf) {
            Ok(0) => break,
            Ok(n) => v.extend_from_slice(&buf[..n]),
            Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
            Err(_) => break,
        }
    }
    Some(v)
}

/// The lines `std::getline(stream, line)` gives (split at '\n'; no empty line after a final '\n').
pub fn getlines(d: &[u8]) -> Vec<&[u8]> {
    if d.is_empty() {
        return Vec::new();
    }
    let mut v: Vec<&[u8]> = d.split(|&c| c == b'\n').collect();
    if d.last() == Some(&b'\n') {
        v.pop();
    }
    v
}

/// The fields `std::getline(ss, field, sep)` gives from a line: no field from an empty line, and none
/// after a final separator.
pub fn getline_fields(line: &[u8], sep: u8) -> Vec<&[u8]> {
    if line.is_empty() {
        return Vec::new();
    }
    let mut v: Vec<&[u8]> = line.split(|&c| c == sep).collect();
    if line.last() == Some(&sep) {
        v.pop();
    }
    v
}

/// `string2upper`: `::toupper` in the C locale (ASCII letters only).
pub fn upper(s: &[u8]) -> B { s.iter().map(|c| c.to_ascii_uppercase()).collect() }

/// `isNumber`: every character a digit (true for the empty string).
pub fn is_number(s: &[u8]) -> bool { s.iter().all(|c| c.is_ascii_digit()) }

/// Windows paths: `\\` separates as `/` does, and `X:` starts an absolute or drive-relative path.
/// Elsewhere only `/` (the original's rule on Linux), so no byte changes there.
pub const WINDOWS: bool = cfg!(windows);

/// A path separator: `/`, and on Windows also `\\`.
pub fn is_sep(c: u8, windows: bool) -> bool { c == b'/' || (windows && c == b'\\') }

/// The length of a Windows drive prefix (`C:`), 0 if none or not Windows.
fn drive_len(p: &[u8], windows: bool) -> usize {
    if windows && p.len() >= 2 && p[0].is_ascii_alphabetic() && p[1] == b':' {
        2
    } else {
        0
    }
}

/// `std::filesystem::path(p).filename()`: the part after the last separator (and on Windows after
/// a drive prefix), empty if the path ends with one. Linux: the original's rule (`/` only).
pub fn filename_on(p: &[u8], windows: bool) -> B {
    match p.iter().rposition(|&c| is_sep(c, windows)) {
        Some(i) => p[i + 1..].to_vec(),
        None => p[drive_len(p, windows)..].to_vec(),
    }
}

pub fn filename(p: &[u8]) -> B { filename_on(p, WINDOWS) }

/// The folder part of a path, with its final separator (`a/b/` of `a/b/c`); empty if none. On
/// Windows a bare drive prefix (`C:` of `C:x.txt`) is kept.
pub fn parent_on(p: &[u8], windows: bool) -> B {
    match p.iter().rposition(|&c| is_sep(c, windows)) {
        Some(i) => p[..i + 1].to_vec(),
        None => p[..drive_len(p, windows)].to_vec(),
    }
}

/// The folder part of a path without its final separator (`a/b` of `a/b/c`); empty if none.
pub fn dir_name_on(p: &[u8], windows: bool) -> &[u8] {
    match p.iter().rposition(|&c| is_sep(c, windows)) {
        Some(i) => &p[..i],
        None => &[],
    }
}

/// A path that is not relative to a folder: starts with `/`; on Windows also with `\\` or a drive
/// prefix.
pub fn is_absolute_on(p: &[u8], windows: bool) -> bool { p.first().is_some_and(|&c| is_sep(c, windows)) || drive_len(p, windows) > 0 }

/// `std::max_element` with `<`: the first of the largest.
pub fn max_element(v: &[f64]) -> usize {
    let mut m = 0;
    for i in 1..v.len() {
        if v[m] < v[i] {
            m = i;
        }
    }
    m
}

/// `std::min_element` with `<`: the first of the smallest.
pub fn min_element(v: &[f64]) -> usize {
    let mut m = 0;
    for i in 1..v.len() {
        if v[i] < v[m] {
            m = i;
        }
    }
    m
}

/// `std::abs(std::complex<double>(x))` = `hypot(x, 0)` = |x|.
pub fn absi(x: f64) -> f64 { x.abs() }

/// `isFloatEqual(lhs, rhs)`: |lhs - rhs| < DBL_EPSILON.
pub fn is_float_equal(l: f64, r: f64) -> bool { absi(l - r) < f64::EPSILON }

/// libstdc++'s `std::stable_sort` of doubles with `operator<` (GCC 13, `_S_chunk_size` 7, a buffer
/// of (n + 1) / 2 elements), operation for operation, so that a NaN ends where it ends there.
pub fn stable_sort_f64(v: &mut [f64]) {
    let n = v.len();
    if n == 0 {
        return;
    }
    let half = n.div_ceil(2);
    let mut buf = vec![0.0f64; half.max(1)];
    stable_sort_adaptive(v, half, &mut buf);
}

fn lt(a: f64, b: f64) -> bool { a < b }

fn insertion_sort(v: &mut [f64]) {
    if v.is_empty() {
        return;
    }
    for i in 1..v.len() {
        if lt(v[i], v[0]) {
            let val = v[i];
            v.copy_within(0..i, 1);
            v[0] = val;
        } else {
            // __unguarded_linear_insert
            let val = v[i];
            let mut last = i;
            let mut next = i - 1;
            while lt(val, v[next]) {
                v[last] = v[next];
                last = next;
                next -= 1;
            }
            v[last] = val;
        }
    }
}

fn chunk_insertion_sort(v: &mut [f64], chunk: usize) {
    let mut f = 0;
    while v.len() - f >= chunk {
        insertion_sort(&mut v[f..f + chunk]);
        f += chunk;
    }
    insertion_sort(&mut v[f..]);
}

fn move_merge(a: &[f64], b: &[f64], out: &mut [f64]) {
    let (mut i, mut j, mut k) = (0, 0, 0);
    while i < a.len() && j < b.len() {
        if lt(b[j], a[i]) {
            out[k] = b[j];
            j += 1;
        } else {
            out[k] = a[i];
            i += 1;
        }
        k += 1;
    }
    while i < a.len() {
        out[k] = a[i];
        i += 1;
        k += 1;
    }
    while j < b.len() {
        out[k] = b[j];
        j += 1;
        k += 1;
    }
}

fn merge_sort_loop(src: &[f64], dst: &mut [f64], step: usize) {
    let two = 2 * step;
    let n = src.len();
    let mut f = 0;
    while n - f >= two {
        move_merge(&src[f..f + step], &src[f + step..f + two], &mut dst[f..f + two]);
        f += two;
    }
    let s = std::cmp::min(n - f, step);
    move_merge(&src[f..f + s], &src[f + s..n], &mut dst[f..n]);
}

fn merge_sort_with_buffer(v: &mut [f64], buf: &mut [f64]) {
    let len = v.len();
    let mut step = 7;
    chunk_insertion_sort(v, step);
    let buf = &mut buf[..len];
    while step < len {
        merge_sort_loop(v, buf, step);
        step *= 2;
        merge_sort_loop(buf, v, step);
        step *= 2;
    }
}

fn stable_sort_adaptive(v: &mut [f64], middle: usize, buf: &mut [f64]) {
    {
        let (a, b) = v.split_at_mut(middle);
        merge_sort_with_buffer(a, buf);
        merge_sort_with_buffer(b, buf);
    }
    let len1 = middle;
    let len2 = v.len() - middle;
    if len1 <= len2 {
        // __move_merge_adaptive: first half into the buffer, merged forward
        buf[..len1].copy_from_slice(&v[..len1]);
        let (mut i, mut j, mut k) = (0usize, middle, 0usize);
        while i < len1 && j < v.len() {
            if lt(v[j], buf[i]) {
                v[k] = v[j];
                j += 1;
            } else {
                v[k] = buf[i];
                i += 1;
            }
            k += 1;
        }
        while i < len1 {
            v[k] = buf[i];
            i += 1;
            k += 1;
        }
    } else {
        // __move_merge_adaptive_backward: second half into the buffer, merged backward
        buf[..len2].copy_from_slice(&v[middle..]);
        if len1 == 0 {
            v[..len2].copy_from_slice(&buf[..len2]);
            return;
        }
        if len2 == 0 {
            return;
        }
        let mut last1 = middle - 1; // in v
        let mut last2 = len2 - 1; // in buf
        let mut result = v.len();
        loop {
            if lt(buf[last2], v[last1]) {
                result -= 1;
                v[result] = v[last1];
                if last1 == 0 {
                    // move_backward(first2, ++last2, result)
                    let cnt = last2 + 1;
                    v[result - cnt..result].copy_from_slice(&buf[..cnt]);
                    return;
                }
                last1 -= 1;
            } else {
                result -= 1;
                v[result] = buf[last2];
                if last2 == 0 {
                    return;
                }
                last2 -= 1;
            }
        }
    }
}

/// `v_calc_median`: one value as it is; otherwise sorted by `std::stable_sort`, the middle value or
/// the mean of the two middle ones. With no value the original reads `b[0]` and `b[-1]` of an empty
/// vector (a null pointer): it crashes.
pub fn v_calc_median(x: &[f64]) -> R<f64> {
    let size = x.len();
    if size == 1 {
        return Ok(x[0]);
    }
    if size == 0 {
        return stop("src/helper_funcs.cpp:295", "the median of no values (v_calc_median reads element 0 of an empty vector)");
    }
    let mut b = x.to_vec();
    stable_sort_f64(&mut b);
    if size % 2 == 1 {
        Ok(b[(size - 1) / 2])
    } else {
        Ok((b[size / 2] + b[size / 2 - 1]) / 2.0)
    }
}

/// `checkEntry`: -1 for ".", "NA", "" and for text `std::stod` rejects (either exception).
pub fn check_entry(t: &[u8], val: &mut f64) {
    if t == b"." || t == b"NA" || t.is_empty() {
        *val = -1.0;
    } else {
        *val = match fast_cxx::libstdcxx::stod(t) {
            Ok(v) => v,
            Err(_) => -1.0,
        };
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn paths_linux() {
        let w = false;
        assert_eq!(filename_on(b"a/b/c.txt", w), b"c.txt");
        assert_eq!(filename_on(b"c.txt", w), b"c.txt");
        assert_eq!(filename_on(b"a/b/", w), b"");
        assert_eq!(filename_on(b"a\\b\\c.txt", w), b"a\\b\\c.txt");
        assert_eq!(filename_on(b"C:x.txt", w), b"C:x.txt");
        assert_eq!(parent_on(b"a/b/c.txt", w), b"a/b/");
        assert_eq!(parent_on(b"c.txt", w), b"");
        assert_eq!(parent_on(b"a\\c.txt", w), b"");
        assert_eq!(dir_name_on(b"a/b/c", w), b"a/b");
        assert_eq!(dir_name_on(b"a\\b", w), b"");
        assert!(is_absolute_on(b"/x", w));
        assert!(!is_absolute_on(b"x/y", w));
        assert!(!is_absolute_on(b"\\x", w));
        assert!(!is_absolute_on(b"C:\\x", w));
        assert!(!is_absolute_on(b"", w));
    }

    #[test]
    fn paths_windows() {
        let w = true;
        assert_eq!(filename_on(b"C:\\data\\gwas.txt", w), b"gwas.txt");
        assert_eq!(filename_on(b"data/sub\\gwas.txt", w), b"gwas.txt");
        assert_eq!(filename_on(b"\\\\server\\share\\e.txt", w), b"e.txt");
        assert_eq!(filename_on(b"C:gwas.txt", w), b"gwas.txt");
        assert_eq!(filename_on(b"gwas.txt", w), b"gwas.txt");
        assert_eq!(filename_on(b"a\\", w), b"");
        assert_eq!(parent_on(b"C:\\data\\gwas.txt", w), b"C:\\data\\");
        assert_eq!(parent_on(b"C:gwas.txt", w), b"C:");
        assert_eq!(parent_on(b"gwas.txt", w), b"");
        assert_eq!(dir_name_on(b"C:\\a\\log", w), b"C:\\a");
        assert_eq!(dir_name_on(b"a/b\\log", w), b"a/b");
        assert!(is_absolute_on(b"C:\\x", w));
        assert!(is_absolute_on(b"c:/x", w));
        assert!(is_absolute_on(b"\\x", w));
        assert!(is_absolute_on(b"/x", w));
        assert!(!is_absolute_on(b"x\\y", w));
        assert!(!is_absolute_on(b"1:x", w));
    }

    #[test]
    fn stable_sort_sorts() {
        let mut s = 12345u64;
        for n in 0..200 {
            let mut v: Vec<f64> = (0..n)
                .map(|_| {
                    s ^= s << 13;
                    s ^= s >> 7;
                    s ^= s << 17;
                    (s % 50) as f64
                })
                .collect();
            let mut w = v.clone();
            stable_sort_f64(&mut v);
            w.sort_by(|a, b| a.partial_cmp(b).unwrap());
            assert_eq!(v, w, "n = {}", n);
        }
    }

    #[test]
    fn fields() {
        assert_eq!(getline_fields(b"a\tb\t", b'\t'), vec![&b"a"[..], b"b"]);
        assert_eq!(getline_fields(b"\ta", b'\t'), vec![&b""[..], b"a"]);
        assert!(getline_fields(b"", b'\t').is_empty());
        assert_eq!(getlines(b"a\n\nb"), vec![&b"a"[..], b"", b"b"]);
    }
}
