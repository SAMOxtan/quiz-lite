//! Minimal JNI bridge: two exported symbols, one shared extraction core.
//!
//! Host contract (old, kept for `EnhancedParser.probe()` and old plugins):
//!   `com.samo.quizlite.enhanced.Entry.parse(String, byte[])` -> nativeParse
//!
//! Streaming contract (v0.10.2, preferred):
//!   `Entry.parseToFile(String fileName, String inputPath, String outputPath)`
//!   -> nativeParseToFile -> `OK|chars|tables` / `ERR|reason`
//!
//! The streaming path never materialises the document in the Java heap:
//! SAF writes the raw bytes to a private file, Rust reads it, extracts, and
//! writes UTF-8 text to another private file. Only a ~40-byte status string
//! crosses the JNI boundary.
//!
//! A null / ERR return makes the host fall back to its built-in parser, so
//! every failure here is non-fatal.

mod xberg_logic;

use jni::objects::{JByteArray, JClass, JString};
use jni::sys::jstring;
use jni::JNIEnv;

#[no_mangle]
pub extern "system" fn Java_com_samo_quizlite_enhanced_Entry_nativeParse<'local>(
    mut env: JNIEnv<'local>,
    _class: JClass<'local>,
    name: JString<'local>,
    bytes: JByteArray<'local>,
) -> jstring {
    // Rust panics must never cross the FFI boundary into ART.
    let outcome = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        let file_name: String = env.get_string(&name).ok()?.into();
        let data: Vec<u8> = env.convert_byte_array(bytes).ok()?;
        let (text, _tables) = xberg_logic::extract_text(data, file_name)?;
        env.new_string(text).ok().map(|s| s.into_raw())
    }));
    match outcome {
        Ok(Some(ptr)) => ptr,
        _ => std::ptr::null_mut(),
    }
}

#[no_mangle]
pub extern "system" fn Java_com_samo_quizlite_enhanced_Entry_nativeParseToFile<'local>(
    mut env: JNIEnv<'local>,
    _class: JClass<'local>,
    name: JString<'local>,
    input_path: JString<'local>,
    output_path: JString<'local>,
) -> jstring {
    let outcome = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        let file_name: String = env.get_string(&name).ok()?.into();
        let in_path: String = env.get_string(&input_path).ok()?.into();
        let out_path: String = env.get_string(&output_path).ok()?.into();
        let status = xberg_logic::extract_to_file(&in_path, &out_path, file_name);
        env.new_string(status).ok().map(|s| s.into_raw())
    }));
    match outcome {
        Ok(Some(ptr)) => ptr,
        // Any failure here is a plain "plugin could not handle this file".
        // The host falls back; no JNIEnv use after catch_unwind, so no alias.
        _ => std::ptr::null_mut(),
    }
}
