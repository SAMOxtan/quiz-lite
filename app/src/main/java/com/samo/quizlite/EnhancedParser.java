package com.samo.quizlite;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Log;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.math.BigInteger;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

import dalvik.system.DexClassLoader;

/**
 * Optional on-demand parser. Nothing here is linked into the main APK: the
 * xberg AAR (Kotlin + Jackson + Rust .so) is pre-dexed by Gradle/CI into a
 * standalone plugin APK, downloaded only when the user asks for it.
 *
 * Maven is a BUILD-TIME resolver. An .aar fetched over HTTP at runtime has no
 * dex and its .so is in no nativeLibraryPath, so it simply cannot be executed.
 * That is the entire reason for the small plugin APK -- no DFM, no Play Core,
 * no plugin framework, no Activity proxy.
 */
public final class EnhancedParser {
    private static final String TAG = "QuizLite.Enhanced";
    public static final String DEFAULT_BASE =
            "https://github.com/SAMOxtan/quiz-lite/releases/download/lite-nightly/";
    private static final String APK_NAME = "QuizLite-enhanced-parser.apk";
    private static final String HASH_NAME = "QuizLite-enhanced-parser.apk.sha256";
    private static final String ENTRY = "com.samo.quizlite.enhanced.Entry";
    private static final int CONNECT_MS = 15000;
    private static final int READ_MS = 60000;
    private static final long MAX_PLUGIN_BYTES = 256L * 1024 * 1024;

    private EnhancedParser() {}

    private static SharedPreferences sp(Context c) {
        return c.getSharedPreferences("enhanced_parser", Context.MODE_PRIVATE);
    }

    public static boolean enabled(Context c) {
        return sp(c).getBoolean("enabled", false) && installed(c);
    }

    public static void setEnabled(Context c, boolean v) {
        sp(c).edit().putBoolean("enabled", v).commit();
    }

    public static String baseUrl(Context c) {
        return sp(c).getString("base", DEFAULT_BASE);
    }

    public static void setBaseUrl(Context c, String v) {
        sp(c).edit().putString("base",
                (v == null || v.trim().isEmpty()) ? DEFAULT_BASE : v.trim()).commit();
    }

    public static File pluginDir(Context c) {
        return new File(c.getFilesDir(), "enhanced");
    }

    public static File pluginApk(Context c) {
        return new File(pluginDir(c), APK_NAME);
    }

    public static boolean installed(Context c) {
        return pluginApk(c).isFile() && pluginApk(c).length() > 1024;
    }

    public static String installedVersion(Context c) {
        return sp(c).getString("version", "");
    }

    // ------------------------------------------------------------------ install

    public static class InstallResult {
        public boolean ok;
        public String message = "";
        public long bytes;
    }

    /** Download the plugin APK + its published SHA256, verify, unpack JNI libs. */
    public static InstallResult install(Context c) throws Exception {
        InstallResult r = new InstallResult();
        String base = baseUrl(c);
        if (!base.endsWith("/")) base += "/";

        String expected = new String(fetch(new URL(base + HASH_NAME), 4096),
                StandardCharsets.UTF_8).trim().split("\\s+")[0];
        if (expected.length() != 64 || !expected.matches("^[0-9a-fA-F]{64}$")) {
            r.message = "校验文件格式不对（应为 64 位 SHA256）";
            return r;
        }

        File dir = pluginDir(c);
        if (!dir.isDirectory() && !dir.mkdirs()) {
            r.message = "无法创建插件目录";
            return r;
        }
        File tmp = new File(dir, APK_NAME + ".tmp");
        // Stream to disk while hashing: the plugin can be >100 MB and must
        // never be held in a byte[] on a phone.
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        long size = downloadTo(new URL(base + APK_NAME), tmp, md, MAX_PLUGIN_BYTES);
        String actual = hex(md.digest());
        if (!expected.equalsIgnoreCase(actual)) {
            if (!tmp.delete()) Log.w(TAG, "rejected tmp delete failed");
            r.message = "校验失败：下载包与 Release 公布的 SHA256 不一致，已丢弃";
            return r;
        }

        File dst = pluginApk(c);
        if (dst.isFile() && !dst.delete()) Log.w(TAG, "old plugin delete failed");
        if (!tmp.renameTo(dst)) {
            r.message = "插件落盘失败";
            return r;
        }
        unpackNativeLibs(c, dst);

        sp(c).edit().putString("version", "1.5.5")
                .putString("sha256", actual).commit();
        r.ok = true;
        r.bytes = size;
        r.message = "已安装增强解析（" + (size / 1024 / 1024) + " MB）";
        return r;
    }

    public static void uninstall(Context c) {
        setEnabled(c, false);
        File dir = pluginDir(c);
        if (dir.isDirectory()) {
            File[] fs = dir.listFiles();
            if (fs != null) for (File f : fs) {
                if (!f.delete()) Log.w(TAG, "delete failed: " + f);
            }
        }
        sp(c).edit().remove("version").remove("sha256").commit();
    }

    /** DexClassLoader's librarySearchPath must contain the .so for the plugin's own loadLibrary. */
    private static void unpackNativeLibs(Context c, File apk) throws Exception {
        File libDir = new File(pluginDir(c), "lib");
        if (!libDir.isDirectory() && !libDir.mkdirs()) return;
        File[] old = libDir.listFiles();
        if (old != null) for (File f : old) {
            if (!f.delete()) Log.w(TAG, "old so delete failed");
        }
        try (ZipInputStream zin = new ZipInputStream(new FileInputStream(apk))) {
            ZipEntry e;
            while ((e = zin.getNextEntry()) != null) {
                String n = e.getName();
                if (!e.isDirectory() && n.startsWith("lib/arm64-v8a/")
                        && n.endsWith(".so")) {
                    File out = new File(libDir, n.substring(n.lastIndexOf('/') + 1));
                    try (FileOutputStream fo = new FileOutputStream(out)) {
                        copy(zin, fo);
                    }
                }
                zin.closeEntry();
            }
        }
    }

    // ------------------------------------------------------------------ parse

    /** @return extracted text, or null when the plugin is absent/broken -> caller falls back. */
    public static String parse(Context c, String fileName, byte[] bytes) {
        if (!enabled(c) || !installed(c)) return null;
        try {
            File dir = pluginDir(c);
            File dexOut = new File(dir, "dex");
            if (!dexOut.isDirectory() && !dexOut.mkdirs()) return null;
            File libDir = new File(dir, "lib");
            DexClassLoader cl = new DexClassLoader(
                    pluginApk(c).getAbsolutePath(),
                    dexOut.getAbsolutePath(),
                    libDir.getAbsolutePath(),
                    EnhancedParser.class.getClassLoader());
            Class<?> entry = Class.forName(ENTRY, true, cl);
            Object text = entry.getMethod("parse", String.class, byte[].class)
                    .invoke(null, fileName, bytes);
            if (text == null || text.toString().trim().isEmpty()) return null;
            return text.toString();
        } catch (Throwable t) {
            Log.w(TAG, "enhanced parse failed, falling back: " + t);
            return null;
        }
    }

    /** Cheap self-check for the UI: is the plugin actually loadable right now? */
    public static String probe(Context c) {
        if (!installed(c)) return "未安装";
        String text = parse(c, "probe.txt", "轻答增强解析自检".getBytes(StandardCharsets.UTF_8));
        return text == null ? "已安装但无法加载（将自动回退）" : "可用";
    }

    // ------------------------------------------------------------------ io

    private static byte[] fetch(URL url, int max) throws Exception {
        HttpURLConnection conn = (HttpURLConnection) url.openConnection();
        conn.setInstanceFollowRedirects(true);
        conn.setConnectTimeout(CONNECT_MS);
        conn.setReadTimeout(READ_MS);
        conn.setRequestMethod("GET");
        try {
            int code = conn.getResponseCode();
            if (code < 200 || code >= 300) {
                throw new IllegalStateException("HTTP " + code + "：" + url);
            }
            try (InputStream in = conn.getInputStream();
                 ByteArrayOutputStream bos = new ByteArrayOutputStream()) {
                byte[] buf = new byte[32768];
                int n;
                while ((n = in.read(buf)) > 0) {
                    bos.write(buf, 0, n);
                    if (bos.size() > max) throw new IllegalStateException("下载内容超出上限");
                }
                return bos.toByteArray();
            }
        } finally {
            conn.disconnect();
        }
    }

    private static long downloadTo(URL url, File dst, MessageDigest md, long max)
            throws Exception {
        HttpURLConnection conn = (HttpURLConnection) url.openConnection();
        conn.setInstanceFollowRedirects(true);
        conn.setConnectTimeout(CONNECT_MS);
        conn.setReadTimeout(READ_MS);
        conn.setRequestMethod("GET");
        try {
            int code = conn.getResponseCode();
            if (code < 200 || code >= 300) {
                throw new IllegalStateException("HTTP " + code + "：" + url);
            }
            try (InputStream in = conn.getInputStream();
                 FileOutputStream out = new FileOutputStream(dst)) {
                byte[] buf = new byte[32768];
                long total = 0;
                int n;
                while ((n = in.read(buf)) > 0) {
                    out.write(buf, 0, n);
                    md.update(buf, 0, n);
                    total += n;
                    if (total > max) throw new IllegalStateException("下载内容超出上限");
                }
                out.flush();
                return total;
            }
        } finally {
            conn.disconnect();
        }
    }

    private static void copy(InputStream in, OutputStream out) throws Exception {
        byte[] buf = new byte[32768];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
    }

    private static String hex(byte[] d) {
        String h = new BigInteger(1, d).toString(16);
        while (h.length() < 64) h = "0" + h;
        return h;
    }
}
