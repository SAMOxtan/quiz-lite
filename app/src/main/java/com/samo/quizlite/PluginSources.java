package com.samo.quizlite;

import java.net.URL;
import java.util.ArrayList;
import java.util.List;

/**
 * Pure-JDK download-source policy for the optional enhanced-parser plugin.
 *
 * Kept free of ALL android.* / dalvik.* references so it can be unit-tested on
 * a plain JVM (see QuizLogicTest.pluginSourcePolicy). EnhancedParser only adds
 * SharedPreferences persistence and the actual HTTP work.
 *
 * GitHub Releases are frequently unreachable from CN networks. Free mirror
 * prefixes have a short lifetime, so the policy is a POOL with automatic
 * failover rather than one hard-coded host: if the first mirror is down,
 * rate-limited, or serves a stale body, the next one is tried, and the official
 * URL is always the last resort. The APK is SHA256-verified regardless of which
 * source served it.
 */
public final class PluginSources {
    private PluginSources() {}

    public static final String OFFICIAL_BASE =
            "https://github.com/SAMOxtan/quiz-lite/releases/download/lite-nightly/";

    /* Verified working for raw / release / clone in 2026-11; ordered by the
       2026-09 single-connection speed test:
       ghproxy.net ~1.19 MB/s > gh-proxy.com ~0.69 > ghfast.top ~0.22. */
    public static final String[] MIRROR_PREFIXES = {
            "https://ghproxy.net/", "https://gh-proxy.com/", "https://ghfast.top/"};

    public static final String SOURCE_AUTO = "auto";
    public static final String SOURCE_OFFICIAL = "official";

    public static boolean isMirrorPrefix(String v) {
        if (v == null) return false;
        String t = v.trim();
        for (String m : MIRROR_PREFIXES) if (m.equals(t)) return true;
        return false;
    }

    public static boolean validSource(String v) {
        if (v == null) return false;
        String t = v.trim();
        return SOURCE_AUTO.equals(t) || SOURCE_OFFICIAL.equals(t)
                || isMirrorPrefix(t) || t.startsWith("https://");
    }

    /** Mirror prefix + the FULL official URL. everything downstream still
        builds `base + fileName`, so no URL assembly has to change. */
    public static String mirrorUrl(String prefix, String officialUrl) {
        if (prefix == null || prefix.trim().isEmpty()) return officialUrl;
        String p = prefix.trim();
        if (!p.endsWith("/")) p += "/";
        return p + officialUrl;
    }

    public static String hostOf(String url) {
        try { return new URL(url).getHost(); }
        catch (Throwable t) { return url.length() > 28 ? url.substring(0, 28) : url; }
    }

    public static String sourceLabel(String source) {
        String v = source == null ? SOURCE_AUTO : source.trim();
        if (SOURCE_OFFICIAL.equals(v)) return "GitHub 官方直连";
        if (SOURCE_AUTO.equals(v)) return "自动镜像（推荐）";
        if (isMirrorPrefix(v)) return "镜像 · " + hostOf(v);
        return "自定义地址";
    }

    /**
     * Ordered list of base URLs to try. Pure function -> unit-testable.
     * A user-supplied custom base wins outright (no silent switching).
     */
    public static List<String> candidateBasesFor(String source, String custom) {
        List<String> out = new ArrayList<>();
        if (custom != null && !custom.trim().isEmpty()) {
            String c = custom.trim();
            out.add(c.endsWith("/") ? c : c + "/");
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
}
