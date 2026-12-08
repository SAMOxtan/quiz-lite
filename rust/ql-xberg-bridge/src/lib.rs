//! Minimal JNI bridge: one exported symbol, one extraction call.
//!
//! Host contract (unchanged): QuizLite reflects
//! `com.samo.quizlite.enhanced.Entry.parse(String, byte[])`.
//! That Java class does `System.loadLibrary("ql_xberg")` and calls
//! `nativeParse`. A null return tells the host to fall back to its built-in
//! parser, so every failure here is non-fatal.

use jni::objects::{JByteArray, JClass, JString};
use jni::sys::jstring;
use jni::JNIEnv;

fn mime_for(name: &str) -> &'static str {
    let n = name.to_ascii_lowercase();
    if n.ends_with(".pdf") {
        "application/pdf"
    } else if n.ends_with(".docx") {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    } else if n.ends_with(".xlsx") {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    } else if n.ends_with(".pptx") {
        "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    } else if n.ends_with(".xls") {
        "application/vnd.ms-excel"
    } else if n.ends_with(".doc") {
        "application/msword"
    } else if n.ends_with(".csv") {
        "text/csv"
    } else if n.ends_with(".tsv") {
        "text/tab-separated-values"
    } else if n.ends_with(".html") || n.ends_with(".htm") {
        "text/html"
    } else if n.ends_with(".xml") {
        "application/xml"
    } else if n.ends_with(".json") {
        "application/json"
    } else if n.ends_with(".md") || n.ends_with(".markdown") || n.ends_with(".txt") {
        "text/plain"
    } else {
        // ExtractionConfig defaults to MimeDetectionPolicy::PreferContent,
        // so xberg still sniffs the magic bytes for anything unknown.
        "application/octet-stream"
    }
}

fn parse_inner(env: &mut JNIEnv<'_>, name: &JString<'_>, bytes: &JByteArray<'_>) -> Option<String> {
    let file_name: String = env.get_string(name).ok()?.into();
    let data: Vec<u8> = env.convert_byte_array(bytes).ok()?;
    if data.is_empty() {
        return None;
    }

    let input = xberg::ExtractInput::from_bytes(
        data,
        mime_for(&file_name),
        Some(file_name),
    );
    let config = xberg::ExtractionConfig::default();

    // xberg::extract is async; a tiny current-thread runtime is enough because
    // we feed it bytes, never a URL (no network / no SSRF surface).
    let rt = tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()
        .ok()?;
    let out = rt.block_on(xberg::extract(input, &config)).ok()?;
    let doc = out.results.into_iter().next()?;

    let mut text = doc.content;
    // Tables are the whole point of "enhanced" parsing. Prefer the markdown
    // rendering; fall back to plain rows when it is empty.
    for table in &doc.tables {
        text.push('\n');
        if !table.markdown.is_empty() {
            text.push_str(&table.markdown);
        } else {
            for row in &table.cells {
                text.push_str(&row.join(" | "));
                text.push('\n');
            }
        }
    }
    let trimmed = text.trim().to_string();
    if trimmed.is_empty() { None } else { Some(trimmed) }
}

#[no_mangle]
pub extern "system" fn Java_com_samo_quizlite_enhanced_Entry_nativeParse<'local>(
    mut env: JNIEnv<'local>,
    _class: JClass<'local>,
    name: JString<'local>,
    bytes: JByteArray<'local>,
) -> jstring {
    // Rust panics must never cross the FFI boundary into ART.
    let outcome = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        let text = parse_inner(&mut env, &name, &bytes)?;
        env.new_string(text).ok().map(|s| s.into_raw())
    }));
    match outcome {
        Ok(Some(ptr)) => ptr,
        _ => std::ptr::null_mut(),
    }
}
