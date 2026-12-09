package com.samo.quizlite;

import android.content.Context;
import android.content.res.Configuration;

/**
 * Light / dark appearance.
 *
 * Default is SYSTEM: the app follows the platform night mode EXACTLY as before.
 * wrap() returns the original Context untouched on that path, so the default
 * behaviour cannot regress and cannot affect startup.
 *
 * LIGHT / DARK override uiMode on the Context. Doing it on the Context (rather
 * than only in a boolean helper) is what makes the -night resource qualifier,
 * Ui.color(), ThemeColors.isDark() and the system-bar appearance all agree --
 * including in windows that are NOT Activities (the SYSTEM_ALERT_WINDOW card).
 */
public final class ThemeAppearance {
    private ThemeAppearance() {}

    public static final String SYSTEM = "system";
    public static final String LIGHT = "light";
    public static final String DARK = "dark";

    public static final String[] MODES = {SYSTEM, LIGHT, DARK};
    public static final String[] LABELS = {"跟随系统", "亮色", "暗色"};

    public static String mode(Context c) {
        try { return new QuizPrefs(c).getAppearance(); }
        catch (Throwable t) { return SYSTEM; }
    }

    public static void setMode(Context c, String v) {
        try { new QuizPrefs(c).setAppearance(v); } catch (Throwable ignored) {}
    }

    /** The single source of truth for "are we dark?" in every window. */
    public static boolean isDark(Context c) {
        String m = mode(c);
        if (LIGHT.equals(m)) return false;
        if (DARK.equals(m)) return true;
        return systemDark(c);
    }

    private static boolean systemDark(Context c) {
        try {
            int mask = c.getResources().getConfiguration().uiMode
                    & Configuration.UI_MODE_NIGHT_MASK;
            return mask == Configuration.UI_MODE_NIGHT_YES;
        } catch (Throwable t) { return false; }
    }

    /**
     * Never throws and never changes the SYSTEM path. Any failure falls back to
     * the original context: appearance is cosmetic, launching is not.
     */
    public static Context wrap(Context base) {
        if (base == null) return null;
        try {
            String m = mode(base);
            if (!LIGHT.equals(m) && !DARK.equals(m)) return base;
            Configuration cfg = new Configuration(base.getResources().getConfiguration());
            cfg.uiMode = (cfg.uiMode & ~Configuration.UI_MODE_NIGHT_MASK)
                    | (DARK.equals(m) ? Configuration.UI_MODE_NIGHT_YES
                                      : Configuration.UI_MODE_NIGHT_NO);
            Context wrapped = base.createConfigurationContext(cfg);
            return wrapped == null ? base : wrapped;
        } catch (Throwable t) {
            return base;
        }
    }
}
