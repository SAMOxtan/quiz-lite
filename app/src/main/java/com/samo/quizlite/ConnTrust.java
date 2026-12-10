package com.samo.quizlite;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Log;

/**
 * ONE source of truth for "is this model configuration actually usable?".
 *
 * A profile that merely EXISTS is not configured, and a configured profile is
 * not verified until test_connection really reached the gateway. v0.12.3
 * introduced this for the WebView, but the native fallback screen
 * (the old native settings screen) still wrote "生效中" unconditionally --
 * the exact same class of bug on a different render path. Both now call here.
 *
 * The result lives in its own SharedPreferences file so a corrupt/legacy
 * value can never poison QuizPrefs, and the key is bound to every field that
 * affects connectivity: editing any of them invalidates the claim.
 */
public final class ConnTrust {

    private static final String TAG = "QuizLite.ConnTrust";
    /** Kept identical to the v0.12.3 file name so existing installs keep state. */
    private static final String FILE = "quiz_lite_conn";

    private ConnTrust() {}

    private static SharedPreferences sp(Context c) {
        return c.getApplicationContext().getSharedPreferences(FILE, Context.MODE_PRIVATE);
    }

    public static String key(LlmProfile a) {
        if (a == null) return "";
        return a.id + "|" + n(a.baseUrl) + "|" + n(a.model) + "|" + n(a.apiKey) +
                "|" + (a.fullEndpoint ? "1" : "0");
    }

    private static String n(String s) { return s == null ? "" : s; }

    /** A profile is "complete" when it has the two fields a request needs. */
    public static boolean complete(LlmProfile a) {
        return a != null
                && a.baseUrl != null && !a.baseUrl.trim().isEmpty()
                && a.model != null && !a.model.trim().isEmpty();
    }

    public static void mark(Context c, boolean ok, LlmProfile a) {
        try {
            sp(c).edit()
                    .putBoolean("ok", ok)
                    .putString("key", ok ? key(a) : "")
                    .putBoolean("tested", true)
                    .commit();
        } catch (Throwable t) {
            Log.w(TAG, "mark failed", t);
        }
    }

    public static void setTested(Context c) {
        try { sp(c).edit().putBoolean("tested", true).commit(); }
        catch (Throwable t) { Log.w(TAG, "setTested failed", t); }
    }

    public static boolean tested(Context c) {
        try { return sp(c).getBoolean("tested", false); }
        catch (Throwable t) { return false; }
    }

    /** True ONLY for a complete profile whose exact fields passed a real test. */
    public static boolean verified(Context c, LlmProfile a) {
        if (!complete(a)) return false;
        try {
            SharedPreferences p = sp(c);
            return p.getBoolean("ok", false) && key(a).equals(p.getString("key", ""));
        } catch (Throwable t) {
            return false;
        }
    }

    /** Shared status wording so WebView and native can never drift apart. */
    public static String label(Context c, LlmProfile a) {
        if (!complete(a)) return "未配置";
        return verified(c, a) ? "生效中" : "待验证";
    }
}
