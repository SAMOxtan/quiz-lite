#!/usr/bin/env python3
"""v0.12.7 plugin download source (idempotent).

User report #2: "增加解析插件的安装/更新地址换成镜像网站的".

Design (researched 2026-11/2026-09 mirror availability + APK-download best
practice):
  * DEFAULT source = AUTO: a POOL of three GitHub-Release mirror prefixes that
    were verified working in 2026-11, ordered by the 2026-09 single-connection
    speed test, with the official GitHub URL as the last fallback.
  * Every candidate is tried in order: fetch .sha256 -> download APK -> verify
    SHA256 -> unpack. Any failure (HTTP, timeout, short body, hash mismatch)
    discards the temp file and moves to the next source.
  * Determininate progress never DECREASES: only the first candidate reports a
    0..100 percentage; failovers switch to an indeterminate label instead of
    rewinding the bar (M3 determinate rule).
  * The user can pin one mirror, force official, or set a custom base URL.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite")


def rep(s, a, b, label):
    if a not in s:
        raise SystemExit("PATCH_MISSING " + label)
    return s.replace(a, b, 1)


def main():
    # ==================================================== EnhancedParser
    p = os.path.join(J, "EnhancedParser.java")
    s = open(p, encoding="utf-8").read()
    if "MIRROR_PREFIXES" not in s:
        s = rep(s,
'''    public static final String DEFAULT_BASE =
            "https://github.com/SAMOxtan/quiz-lite/releases/download/lite-nightly/";''',
'''    /** Official GitHub Release directory (last-resort fallback + mirror target). */
    public static final String OFFICIAL_BASE =
            "https://github.com/SAMOxtan/quiz-lite/releases/download/lite-nightly/";
    /** Kept for source compatibility: mirrors are applied to this URL. */
    public static final String DEFAULT_BASE = OFFICIAL_BASE;

    /* GitHub Release mirror prefixes. Verified working for raw / release /
       clone in 2026-11; ordered by the 2026-09 single-connection speed test
       (ghproxy.net ~1.19 MB/s > gh-proxy.com ~0.69 > ghfast.top ~0.22).
       Free mirrors come and go, hence the pool + automatic failover. */
    public static final String[] MIRROR_PREFIXES = {
            "https://ghproxy.net/", "https://gh-proxy.com/", "https://ghfast.top/"};
    public static final String SOURCE_AUTO = "auto";
    public static final String SOURCE_OFFICIAL = "official";''', "EnhancedParser constants")

        # imports
        s = rep(s, 'import java.util.zip.ZipEntry;',
                'import java.util.ArrayList;\nimport java.util.List;\nimport java.util.zip.ZipEntry;',
                "EnhancedParser imports")

        s = rep(s,
'''    public static String baseUrl(Context c) {
        return sp(c).getString("base", DEFAULT_BASE);
    }

    public static void setBaseUrl(Context c, String v) {
        sp(c).edit().putString("base",
                (v == null || v.trim().isEmpty()) ? DEFAULT_BASE : v.trim()).commit();
    }''',
'''    /** Human-readable label of the currently selected download source. */
    public static String sourceLabel(Context c) {
        String v = source(c);
        if (SOURCE_OFFICIAL.equals(v)) return "GitHub 官方直连";
        if (SOURCE_AUTO.equals(v)) return "自动镜像（推荐）";
        if (isMirrorPrefix(v)) return "镜像 · " + hostOf(v);
        return "自定义地址";
    }

    public static String source(Context c) {
        return sp(c).getString("source", SOURCE_AUTO);
    }

    public static void setSource(Context c, String v) {
        sp(c).edit().putString("source", validSource(v) ? v.trim() : SOURCE_AUTO).commit();
    }

    public static boolean validSource(String v) {
        if (v == null) return false;
        String t = v.trim();
        return SOURCE_AUTO.equals(t) || SOURCE_OFFICIAL.equals(t)
                || isMirrorPrefix(t) || t.startsWith("https://");
    }

    public static boolean isMirrorPrefix(String v) {
        if (v == null) return false;
        String t = v.trim();
        for (String m : MIRROR_PREFIXES) if (m.equals(t)) return true;
        return false;
    }

    /** The FIRST candidate -- what the settings UI shows as "current address". */
    public static String baseUrl(Context c) {
        List<String> b = candidateBases(c);
        return b.isEmpty() ? OFFICIAL_BASE : b.get(0);
    }

    public static void setBaseUrl(Context c, String v) {
        sp(c).edit().putString("base",
                (v == null || v.trim().isEmpty()) ? "" : v.trim()).commit();
    }

    private static String customBase(Context c) {
        String v = sp(c).getString("base", "");
        return v == null ? "" : v.trim();
    }

    private static String normaliseBase(String v) {
        return v.endsWith("/") ? v : v + "/";
    }

    /** Mirror prefix + the FULL official URL. The rest of the downloader keeps
        building `base + fileName`, so no URL logic has to change. */
    static String mirrorUrl(String prefix, String officialUrl) {
        if (prefix == null || prefix.trim().isEmpty()) return officialUrl;
        String p = prefix.trim();
        if (!p.endsWith("/")) p += "/";
        return p + officialUrl;
    }

    /** Pure function, unit-testable without a Context. */
    static List<String> candidateBasesFor(String source, String custom) {
        List<String> out = new ArrayList<>();
        if (custom != null && !custom.trim().isEmpty()) {
            out.add(normaliseBase(custom.trim()));
            return out;
        }
        String v = source == null ? SOURCE_AUTO : source.trim();
        if (SOURCE_OFFICIAL.equals(v)) {
            out.add(OFFICIAL_BASE);
        } else if (isMirrorPrefix(v)) {
            out.add(mirrorUrl(v, OFFICIAL_BASE));
            out.add(OFFICIAL_BASE);           // pinned mirror still falls back once
        } else {
            for (String m : MIRROR_PREFIXES) out.add(mirrorUrl(m, OFFICIAL_BASE));
            out.add(OFFICIAL_BASE);
        }
        return out;
    }

    static List<String> candidateBases(Context c) {
        return candidateBasesFor(source(c), customBase(c));
    }

    static String hostOf(String url) {
        try { return new URL(url).getHost(); }
        catch (Throwable t) { return url.length() > 28 ? url.substring(0, 28) : url; }
    }''', "EnhancedParser source API")

        old_install = '''    /** Download the plugin APK + its published SHA256, verify, unpack JNI libs. */
    public static InstallResult install(Context c) throws Exception {
        return install(c, null);
    }

    public static InstallResult install(Context c, Progress cb) throws Exception {
        InstallResult r = new InstallResult();
        String base = baseUrl(c);
        if (!base.endsWith("/")) base += "/";

        emit(cb, "正在获取校验文件", 3, "读取 Release 公布的 SHA256");
        String expected = new String(fetch(new URL(base + HASH_NAME), 4096),
                StandardCharsets.UTF_8).trim().split("\\\\s+")[0];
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
        emit(cb, "正在下载增强解析插件", 10, "准备连接…");
        long size = downloadTo(new URL(base + APK_NAME), tmp, md, MAX_PLUGIN_BYTES, cb);
        emit(cb, "正在校验 SHA256", 88, "已接收 " + human(size) + " · 校验完整性");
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
        emit(cb, "正在解包 native 库", 95, "校验通过 · 写入插件目录");
        unpackNativeLibs(c, dst);
        emit(cb, "安装完成", 100, human(size));

        sp(c).edit().putString("version", "1.5.5")
                .putString("sha256", actual).commit();
        r.ok = true;
        r.bytes = size;
        r.message = "已安装增强解析（" + (size / 1024 / 1024) + " MB）";
        return r;
    }'''
        new_install = '''    /** Download the plugin APK + its published SHA256, verify, unpack JNI libs. */
    public static InstallResult install(Context c) throws Exception {
        return install(c, null);
    }

    /** Try every configured download source in order. A mirror that is down,
        times out, is rate-limited or serves a stale/wrong body is discarded
        and the next one is tried; the official URL is always the last resort. */
    public static InstallResult install(Context c, Progress cb) throws Exception {
        List<String> bases = candidateBases(c);
        InstallResult r = new InstallResult();
        StringBuilder failures = new StringBuilder();
        for (int i = 0; i < bases.size(); i++) {
            String base = bases.get(i);
            // M3 determinate progress must never decrease. Only the first
            // candidate reports percentages; failovers use an indeterminate
            // bar with an explanatory detail instead of rewinding 60% -> 10%.
            final boolean primary = i == 0;
            Progress p = primary ? cb : (stage, pct, detail) ->
                    emit(cb, "备用源 · " + stage, -1,
                            hostOf(base) + " · " + detail);
            if (i > 0) {
                emit(cb, "正在切换下载源", -1,
                        "上一个源不可用，改用 " + hostOf(base));
            }
            try {
                InstallResult one = installFrom(c, base, p);
                if (one.ok) {
                    one.message += "（源：" + hostOf(base) + "）";
                    return one;
                }
                failures.append(hostOf(base)).append("：").append(one.message).append("；");
            } catch (Throwable t) {
                String m = t.getMessage() == null ? t.getClass().getSimpleName() : t.getMessage();
                failures.append(hostOf(base)).append("：").append(m).append("；");
                Log.w(TAG, "source failed " + hostOf(base) + ": " + m);
            }
            File tmp = new File(pluginDir(c), APK_NAME + ".tmp");
            if (tmp.isFile() && !tmp.delete()) Log.w(TAG, "tmp cleanup failed");
        }
        r.ok = false;
        r.message = "所有下载源均失败：" + failures;
        return r;
    }

    private static InstallResult installFrom(Context c, String base, Progress cb)
            throws Exception {
        InstallResult r = new InstallResult();
        if (!base.endsWith("/")) base += "/";

        emit(cb, "正在获取校验文件", 3, "读取 Release 公布的 SHA256");
        String expected = new String(fetch(new URL(base + HASH_NAME), 4096),
                StandardCharsets.UTF_8).trim().split("\\\\s+")[0];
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
        emit(cb, "正在下载增强解析插件", 10, "准备连接 " + hostOf(base) + "…");
        long size = downloadTo(new URL(base + APK_NAME), tmp, md, MAX_PLUGIN_BYTES, cb);
        emit(cb, "正在校验 SHA256", 88, "已接收 " + human(size) + " · 校验完整性");
        String actual = hex(md.digest());
        if (!expected.equalsIgnoreCase(actual)) {
            if (!tmp.delete()) Log.w(TAG, "rejected tmp delete failed");
            r.message = "校验失败：下载包与公布的 SHA256 不一致，已丢弃";
            return r;
        }

        File dst = pluginApk(c);
        if (dst.isFile() && !dst.delete()) Log.w(TAG, "old plugin delete failed");
        if (!tmp.renameTo(dst)) {
            r.message = "插件落盘失败";
            return r;
        }
        emit(cb, "正在解包 native 库", 95, "校验通过 · 写入插件目录");
        unpackNativeLibs(c, dst);
        emit(cb, "安装完成", 100, human(size));

        sp(c).edit().putString("version", "1.5.5")
                .putString("sha256", actual).commit();
        r.ok = true;
        r.bytes = size;
        r.message = "已安装增强解析（" + (size / 1024 / 1024) + " MB）";
        return r;
    }'''
        s = rep(s, old_install, new_install, "EnhancedParser install")
        open(p, "w", encoding="utf-8").write(s)
        print("EnhancedParser: mirror pool + failover + source API added")
    else:
        print("EnhancedParser mirror already present")

    # ==================================================== HybridBridge
    p = os.path.join(J, "HybridBridge.java")
    s = open(p, encoding="utf-8").read()
    if 'case "plugin_source"' not in s:
        s = rep(s,
'''            put(o, "plugin", new JSONObject()
                    .put("installed", EnhancedParser.installed(app))
                    .put("version", EnhancedParser.installedVersion(app))
                    .put("enabled", EnhancedParser.enabled(app)));''',
'''            put(o, "plugin", new JSONObject()
                    .put("installed", EnhancedParser.installed(app))
                    .put("version", EnhancedParser.installedVersion(app))
                    .put("enabled", EnhancedParser.enabled(app))
                    .put("source", EnhancedParser.source(app))
                    .put("sourceLabel", EnhancedParser.sourceLabel(app))
                    .put("baseUrl", EnhancedParser.baseUrl(app)));''', "HybridBridge state plugin")

        s = rep(s,
'''            case "rag_topk": {
                prefs.setRagTopK(integer(p, "value", prefs.getRagTopK()));
                return result(true, "");
            }''',
'''            case "rag_topk": {
                prefs.setRagTopK(integer(p, "value", prefs.getRagTopK()));
                return result(true, "");
            }
            case "plugin_source": {
                String v = str(p, "value", EnhancedParser.SOURCE_AUTO);
                if (!EnhancedParser.validSource(v)) {
                    return result(false, "未知的下载源：" + v);
                }
                EnhancedParser.setSource(app, v);
                return result(true, EnhancedParser.sourceLabel(app));
            }''', "HybridBridge plugin_source")
        open(p, "w", encoding="utf-8").write(s)
        print("HybridBridge: plugin_source action + state fields added")
    else:
        print("HybridBridge plugin_source already present")

    print("PATCH_MIRROR_V0127_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
