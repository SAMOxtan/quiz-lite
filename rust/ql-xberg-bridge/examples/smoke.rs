//! Runtime proof that the SLIM feature set still extracts every format
//! QuizLite promises. CI runs this on the host target with the exact same
//! `xberg` feature list as the arm64 .so, before packaging the plugin.
//!
//! `cargo run --manifest-path crates/ql-xberg-bridge/Cargo.toml --example smoke`

mod fixtures;

use xberg::{extract, ExtractInput, ExtractionConfig};

fn main() {
    let rt = tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()
        .expect("tokio runtime");
    let cfg = ExtractionConfig::default();
    let mut failed = 0usize;

    for c in fixtures::CASES {
        let input = ExtractInput::from_bytes(
            c.bytes.to_vec(),
            c.mime,
            Some(c.name.to_string()),
        );
        let outcome = rt.block_on(extract(input, &cfg));
        match outcome {
            Ok(out) => match out.results.into_iter().next() {
                Some(doc) => {
                    // Mirror ql-xberg-bridge/src/lib.rs: content + tables.
                    let mut text = doc.content;
                    for t in &doc.tables {
                        if !t.markdown.is_empty() {
                            text.push_str(&t.markdown);
                        } else {
                            for row in &t.cells {
                                text.push_str(&row.join(" | "));
                            }
                        }
                    }
                    let needle = String::from_utf8_lossy(c.expect);
                    if text.contains(needle.as_ref()) {
                        println!("PASS {:5}  {} bytes text, tables={}",
                                 c.key, text.len(), doc.tables.len());
                    } else {
                        eprintln!("FAIL {:5}  expected {:?} absent; got: {:?}",
                                  c.key, needle.as_ref(),
                                  &text[..text.len().min(400)]);
                        failed += 1;
                    }
                }
                None => {
                    eprintln!("FAIL {:5}  extract returned zero documents", c.key);
                    failed += 1;
                }
            },
            Err(e) => {
                eprintln!("FAIL {:5}  extract error: {}", c.key, e);
                failed += 1;
            }
        }
    }

    if failed > 0 {
        eprintln!("PARSE_SMOKE_FAILED {}/{} formats", failed, fixtures::CASES.len());
        std::process::exit(1);
    }
    println!("PARSE_SMOKE_OK all {} formats extracted", fixtures::CASES.len());
}
