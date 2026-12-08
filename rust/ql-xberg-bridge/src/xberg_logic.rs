//! Shared extraction logic.
//!
//! Both the JNI bridge (`lib.rs`) and the CI parse smoke (`examples/smoke.rs`)
//! include THIS file as a module, so the smoke test exercises exactly the same
//! code path that ships in `libql_xberg.so` -- no copy, no rlib crate-type
//! (which would inflate the .so by ~4 MB).

use xberg::{extract, ExtractInput, ExtractionConfig};

pub fn mime_for(name: &str) -> &'static str {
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

/// Extract plain text + tables from in-memory bytes.
///
/// Returns `(text, table_count)`. Tables are the whole point of "enhanced"
/// parsing: prefer their markdown rendering, fall back to plain rows.
/// Input is always bytes, never a URL -- there is no network / SSRF surface.
pub fn extract_text(data: Vec<u8>, file_name: String) -> Option<(String, usize)> {
    if data.is_empty() {
        return None;
    }
    let input = ExtractInput::from_bytes(data, mime_for(&file_name), Some(file_name));
    let config = ExtractionConfig::default();

    // xberg::extract is async; a tiny current-thread runtime is enough.
    let rt = tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()
        .ok()?;
    let out = rt.block_on(extract(input, &config)).ok()?;
    let doc = out.results.into_iter().next()?;

    let mut text = doc.content;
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
    if trimmed.is_empty() {
        None
    } else {
        Some((trimmed, doc.tables.len()))
    }
}

/// Write extracted text as UTF-8 to `output_path` via a temp file + rename,
/// so a killed process never leaves a half-written knowledge base.
///
/// Returns a short machine-readable status string (`OK|chars|tables` or
/// `ERR|reason`) -- NEVER the document text. This is what keeps a 20 MB
/// document out of the Java heap entirely.
pub fn extract_to_file(
    input_path: &str,
    output_path: &str,
    file_name: String,
) -> String {
    let data = match std::fs::read(input_path) {
        Ok(d) => d,
        Err(e) => return format!("ERR|read:{}", e),
    };
    let (text, tables) = match extract_text(data, file_name) {
        Some(v) => v,
        None => return "ERR|empty".to_string(),
    };
    let chars = text.chars().count();
    let tmp = format!("{}.tmp", output_path);
    if let Err(e) = std::fs::write(&tmp, text.as_bytes()) {
        return format!("ERR|write:{}", e);
    }
    if let Err(e) = std::fs::rename(&tmp, output_path) {
        let _ = std::fs::remove_file(&tmp);
        return format!("ERR|rename:{}", e);
    }
    format!("OK|{}|{}", chars, tables)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn file_roundtrip_keeps_utf8_and_never_returns_text() {
        let dir = std::env::temp_dir().join(format!("ql-xberg-test-{}", std::process::id()));
        let _ = std::fs::create_dir_all(&dir);
        let input = dir.join("in.txt");
        let output = dir.join("out.txt");
        let body = "# 标题\n交通费上限 300 元，文末密钥ABCD。\n";
        std::fs::write(&input, body.as_bytes()).unwrap();

        let status = extract_to_file(
            input.to_str().unwrap(),
            output.to_str().unwrap(),
            "note.txt".to_string(),
        );
        assert!(status.starts_with("OK|"), "status = {}", status);
        assert!(!status.contains("交通费"), "status must not carry document text");
        assert!(output.is_file());
        assert!(!output.with_extension("txt.tmp").is_file());
        let got = std::fs::read_to_string(&output).unwrap();
        assert!(got.contains("文末密钥ABCD"), "got = {}", got);
        assert!(got.contains("300"));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn missing_input_is_a_status_not_a_panic() {
        let status = extract_to_file("/definitely/not/here.bin", "/tmp/x.out", "a.pdf".into());
        assert!(status.starts_with("ERR|"), "status = {}", status);
    }
}
