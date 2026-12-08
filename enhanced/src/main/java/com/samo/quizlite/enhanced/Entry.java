package com.samo.quizlite.enhanced;

/**
 * The ONLY contract between QuizLite and the on-demand parser APK.
 *
 * The host calls this by reflection:
 *   Class.forName("com.samo.quizlite.enhanced.Entry", true, dexClassLoader)
 *       .getMethod("parse", String.class, byte[].class)
 *       .invoke(null, fileName, bytes)
 *
 * No Kotlin binding, no Jackson, no shared interface. The heavy lifting is a
 * single JNI call into a slim Rust build of xberg 1.5.5 (libql_xberg.so).
 *
 * Any exception / null result here makes EnhancedParser.parse() return null,
 * and KnowledgeActivity silently falls back to the built-in DocumentParser.
 */
public final class Entry {

    static {
        // DexClassLoader was created with librarySearchPath = filesDir/enhanced/lib,
        // where EnhancedParser.unpackNativeLibs() extracted this .so.
        System.loadLibrary("ql_xberg");
    }

    private static native String nativeParse(String fileName, byte[] bytes);

    public static String parse(String fileName, byte[] bytes) {
        if (bytes == null || bytes.length == 0) {
            throw new IllegalArgumentException("empty input");
        }
        return nativeParse(fileName, bytes);
    }

    private Entry() {}
}
