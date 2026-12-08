//! Runtime proof that the SLIM feature set still extracts every format
//! QuizLite promises. CI runs this on the host target with the exact same
//! `xberg` feature list as the arm64 .so, before packaging the plugin.
//!
//! It includes the PRODUCTION extraction module (src/xberg_logic.rs) as a
//! source-level module, so this is not a copy of the JNI bridge logic.
//!
//! `cargo run --manifest-path crates/ql-xberg-bridge/Cargo.toml --example smoke`

mod fixtures;

#[path = "../src/xberg_logic.rs"]
mod xberg_logic;

fn main() {
    let mut failed = 0usize;

    for c in fixtures::CASES {
        match xberg_logic::extract_text(c.bytes.to_vec(), c.name.to_string()) {
            Some((text, tables)) => {
                let needle = String::from_utf8_lossy(c.expect);
                if text.contains(needle.as_ref()) {
                    println!(
                        "PASS {:5}  {} bytes text, tables={}",
                        c.key,
                        text.len(),
                        tables
                    );
                } else {
                    eprintln!(
                        "FAIL {:5}  expected {:?} absent; got: {:?}",
                        c.key,
                        needle.as_ref(),
                        &text[..text.len().min(400)]
                    );
                    failed += 1;
                }
            }
            None => {
                eprintln!("FAIL {:5}  extract returned no document/text", c.key);
                failed += 1;
            }
        }
    }

    // The streaming contract: raw bytes in a file -> UTF-8 text in another
    // file, with only a short status string crossing back. This is exactly
    // what keeps a multi-megabyte document out of the Java heap.
    let dir = std::env::temp_dir().join(format!("ql-xberg-smoke-{}", std::process::id()));
    let _ = std::fs::create_dir_all(&dir);
    let input = dir.join("stream_in.txt");
    let output = dir.join("stream_out.txt");
    std::fs::write(
        &input,
        "# 流式导入\n交通费报销单笔上限 300 元，文末密钥ABCD。\n".as_bytes(),
    )
    .expect("write stream input");
    let status = xberg_logic::extract_to_file(
        input.to_str().unwrap(),
        output.to_str().unwrap(),
        "stream.txt".to_string(),
    );
    let ok_status = status.starts_with("OK|") && !status.contains("文末密钥ABCD");
    let ok_body = std::fs::read_to_string(&output)
        .map(|s| s.contains("文末密钥ABCD") && s.contains("300"))
        .unwrap_or(false);
    let tmp = output.with_extension("txt.tmp");
    let no_tmp = !tmp.exists();
    if ok_status && ok_body && no_tmp {
        println!("PASS STREAM  status={} utf8-file round-trip ok", status);
    } else {
        eprintln!(
            "FAIL STREAM  status_ok={} body_ok={} no_tmp={} status={}",
            ok_status, ok_body, no_tmp, status
        );
        failed += 1;
    }
    let _ = std::fs::remove_dir_all(&dir);

    if failed > 0 {
        eprintln!("PARSE_SMOKE_FAILED {} case(s)", failed);
        std::process::exit(1);
    }
    println!("PARSE_SMOKE_OK all 6 formats extracted");
}
