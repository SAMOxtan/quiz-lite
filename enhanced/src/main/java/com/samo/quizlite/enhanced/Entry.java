package com.samo.quizlite.enhanced;

/**
 * The ONLY contract between QuizLite and the on-demand parser APK.
 *
 * The host calls this by reflection:
 *   Class.forName("com.samo.quizlite.enhanced.Entry", true, dexClassLoader)
 *
 * Two entry points:
 *
 *  1) parse(String fileName, byte[] bytes) -> String
 *     Legacy. Kept for EnhancedParser.probe() and for older plugin APKs.
 *
 *  2) parseToFile(String fileName, String inputPath, String outputPath) -> String
 *     Preferred since v0.10.2. The raw document is already staged in a private
 *     file; Rust reads it, extracts, and writes UTF-8 text to outputPath. The
 *     return value is ONLY a short status ("OK|chars|tables" / "ERR|reason"),
 *     never the document text, so a multi-megabyte file never enters the Java
 *     heap. If this method does not exist (old plugin), the host falls back
 *     to parse() / the built-in parser.
 *
 * No Kotlin binding, no Jackson, no shared interface. The heavy lifting is a
 * single JNI call into a slim Rust build of xberg 1.5.5 (libql_xberg.so).
 *
 * Any exception / null / ERR result makes the host fall back gracefully.
 */
public final class Entry {

    static {
        // DexClassLoader was created with librarySearchPath = filesDir/enhanced/lib,
        // where EnhancedParser.unpackNativeLibs() extracted this .so.
        System.loadLibrary("ql_xberg");
    }

    private static native String nativeParse(String fileName, byte[] bytes);

    private static native String nativeParseToFile(
            String fileName, String inputPath, String outputPath);

    public static String parse(String fileName, byte[] bytes) {
        if (bytes == null || bytes.length == 0) {
            throw new IllegalArgumentException("empty input");
        }
        return nativeParse(fileName, bytes);
    }

    /**
     * @return "OK|&lt;chars&gt;|&lt;tables&gt;" on success, "ERR|&lt;reason&gt;" otherwise.
     *         The extracted text is in outputPath, NOT in the return value.
     */
    public static String parseToFile(String fileName, String inputPath, String outputPath) {
        if (fileName == null || inputPath == null || outputPath == null) {
            return "ERR|null-argument";
        }
        String status = nativeParseToFile(fileName, inputPath, outputPath);
        return status == null ? "ERR|native-returned-null" : status;
    }

    private Entry() {}
}
