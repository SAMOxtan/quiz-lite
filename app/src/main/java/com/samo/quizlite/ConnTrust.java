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
            SharedPreferences.Editor e = sp(c).edit()
                    .putBoolean("ok", ok)
                    .putString("key", ok ? key(a) : "")
                    .putBoolean("tested", true);
            // A failed test also invalidates a pending form probe.
            if (!ok) { e.remove("probe_key"); }
            e.commit();
        } catch (Throwable t) {
            Log.w(TAG, "mark failed", t);
        }
    }

    /** v0.12.19: remember the fingerprint of a form that REALLY passed
        test_connection. It is not yet a saved profile, so it must not turn
        the status strip green on its own; config_save adopts it. */
    public static void rememberProbe(Context c, LlmProfile a) {
        try { sp(c).edit().putString("probe_key", key(a)).commit(); }
        catch (Throwable t) { Log.w(TAG, "rememberProbe failed", t); }
    }

    /** Transfer a successful form test onto the profile JUST saved.
        Returns true only when the saved profile is byte-for-byte the form
        that was tested. Pure policy is delegated to shouldAdopt() so the
        rule itself is JVM-testable without an Android Context. */
    public static boolean adopt(Context c, LlmProfile saved) {
        String tested;
        try { tested = sp(c).getString("probe_key", ""); }
        catch (Throwable t) { tested = ""; }
        boolean ok = shouldAdopt(tested, key(saved));
        mark(c, ok, saved);          // mark(false,...) also clears the probe
        try { sp(c).edit().remove("probe_key").commit(); } catch (Throwable ignored) {}
        return ok;
    }

    /** Pure JDK policy: a pending test is adopted ONLY for the exact same
        profile fingerprint. */
    public static boolean shouldAdopt(String probeKey, String savedKey) {
        return probeKey != null && !probeKey.isEmpty() && probeKey.equals(savedKey);
    }

    public static void setTested(Context c) {
        try { sp(c).edit().putBoolean("tested", true).commit(); }
        catch (Throwable t) { Log.w(TAG, "setTested failed", t); }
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
