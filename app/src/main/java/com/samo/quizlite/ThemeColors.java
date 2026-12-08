package com.samo.quizlite;

import android.app.Activity;
import android.content.Context;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.view.View;
import android.view.Window;
import android.view.WindowInsetsController;
import android.widget.TextView;

/**
 * Material-You-like theming with zero dependencies.
 *
 * On Android 8.1+ we read the wallpaper's primary colour through the public
 * WallpaperManager.getWallpaperColors() API and build a small tonal ramp from it.
 * If the OEM returns nothing (or the user picked a fixed preset), we fall back to one
 * of four curated seeds. It is an approximation of dynamic colour -- not the full
 * 13-tone palette of the platform -- but it is entirely platform API.
 */
public final class ThemeColors {
    private ThemeColors() {}

    public static final String WALLPAPER = "wallpaper";
    public static final String INDIGO = "indigo";
    public static final String TEAL = "teal";
    public static final String CORAL = "coral";
    public static final String VIOLET = "violet";

    public static final String[] MODES = {WALLPAPER, INDIGO, TEAL, CORAL, VIOLET};
    public static final String[] LABELS = {"跟随壁纸", "靛蓝", "青绿", "珊瑚", "紫罗兰"};
    public static final int[] DOT_COLORS = {
            0xFF5B67A0, 0xFF3B54C4, 0xFF2C8C7A, 0xFFC0584C, 0xFF7361B8
    };

    public static class Brand {
        public int start, center, end, accent, accentSoft, headerSub;
        public boolean dark;
    }

    public static boolean isDark(Context c) {
        int mask = c.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK;
        return mask == Configuration.UI_MODE_NIGHT_YES;
    }

    public static int presetSeed(String mode) {
        if (TEAL.equals(mode)) return 0xFF2C8C7A;
        if (CORAL.equals(mode)) return 0xFFC0584C;
        if (VIOLET.equals(mode)) return 0xFF7361B8;
        return 0xFF3B54C4; // INDIGO fallback
    }

    private static int wallpaperSeed(Context c) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O_MR1) return 0;
        return WallpaperSeed.get(c);
    }

    /** Never throws: a bad wallpaper seed or an OEM colour API must not kill launch. */
    public static Brand resolve(Context c) {
        boolean dark;
        try { dark = isDark(c); } catch (Throwable t) { dark = false; }
        int[] ramp = null;
        try {
            String mode = new QuizPrefs(c).getThemeMode();
            int seed = WALLPAPER.equals(mode) ? wallpaperSeed(c) : presetSeed(mode);
            if (seed == 0) seed = presetSeed(INDIGO);
            ramp = Palette.brand(seed, dark);
        } catch (Throwable ignored) {
            ramp = null;
        }
        if (ramp == null || ramp.length < 6) {
            // Static, dependency-free fallback matching the brand tokens.
            ramp = dark
                    ? new int[]{0xFF3A4780, 0xFF34417A, 0xFF283363,
                                0xFFA8B4FF, 0xFF2A3258, 0xFFF0F3FF}
                    : new int[]{0xFF4659A8, 0xFF3B54C4, 0xFF2F3F92,
                                0xFF3B54C4, 0xFFE8ECFF, 0xFFDEE4FF};
        }
        Brand b = new Brand();
        b.dark = dark;
        b.start = ramp[0];
        b.center = ramp[1];
        b.end = ramp[2];
        b.accent = ramp[3];
        b.accentSoft = ramp[4];
        b.headerSub = ramp[5];
        return b;
    }

    private static int dp(Context c, int v) {
        return (int) (v * c.getResources().getDisplayMetrics().density);
    }

    /** Two close tones, not a loud three-stop ramp. */
    private static GradientDrawable headerRamp(Brand b, float radiusDp, Context c) {
        GradientDrawable g = new GradientDrawable(
                GradientDrawable.Orientation.TL_BR, new int[]{b.start, b.end});
        g.setCornerRadius(dp(c, (int) radiusDp));
        return g;
    }

    /** One solid accent block for the single primary action on screen. */
    private static GradientDrawable solid(int color, float radiusDp, Context c) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(c, (int) radiusDp));
        return g;
    }

    /** Apply the resolved brand to the standard views of either screen. */
    public static void apply(Activity a, float headerRadiusDp) {
        // Purely cosmetic. Wrapped as a whole so a missing view id, an OEM
        // GradientDrawable quirk or a bad colour ramp can never abort onCreate.
        try {
            Brand b = resolve(a);
            View header = a.findViewById(R.id.header);
            if (header != null) header.setBackground(headerRamp(b, headerRadiusDp, a));

            View save = a.findViewById(R.id.save);
            if (save != null) save.setBackground(solid(b.center, 14, a));

            View sub = a.findViewById(R.id.header_sub);
            if (sub instanceof TextView) ((TextView) sub).setTextColor(b.headerSub);

            View caption = a.findViewById(R.id.brand_caption);
            if (caption instanceof TextView) ((TextView) caption).setTextColor(b.headerSub);

            View accentText = a.findViewById(R.id.accent_text);
            if (accentText instanceof TextView) ((TextView) accentText).setTextColor(b.accent);
        } catch (Throwable ignored) {}
    }

    /**
     * Edge-to-edge system bars. The tonal header is dark in BOTH schemes, so status bar
     * icons stay light; navigation icons follow the light/dark surface underneath.
     * Uses the modern InsetsController on API 30+ and the legacy flags below that.
     */
    /**
     * Three independent fallbacks. On compatibility layers that report
     * SDK_INT >= 30 but lack WindowInsetsController, w.getInsetsController()
     * throws NoSuchMethodError (an Error, not an Exception) -- hence Throwable.
     */
    public static void applySystemBarAppearance(Window w, boolean dark) {
        if (w == null) return;
        try { w.setStatusBarColor(Color.TRANSPARENT); } catch (Throwable ignored) {}
        try { w.setNavigationBarColor(Color.TRANSPARENT); } catch (Throwable ignored) {}

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            try {
                WindowInsetsController ic = w.getInsetsController();
                if (ic != null) {
                    ic.setSystemBarsAppearance(0,
                            WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS);
                    ic.setSystemBarsAppearance(
                            dark ? 0 : WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS,
                            WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS);
                }
                return;   // modern path succeeded, do not double-apply
            } catch (Throwable ignored) {
                // Fall through to the legacy flag path.
            }
        }
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                View decor = w.getDecorView();
                if (decor == null) return;
                int flags = decor.getSystemUiVisibility()
                        & ~View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    if (dark) flags &= ~View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
                    else flags |= View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
                }
                decor.setSystemUiVisibility(flags);
            }
        } catch (Throwable ignored) {
            // Worst case: system bars keep their default appearance. Still
            // launchable, which is the whole point.
        }
    }

    public static int statusBarHeight(Context c) {
        int fallback = dp(c, 24);
        try {
            int id = c.getResources().getIdentifier("status_bar_height", "dimen", "android");
            if (id > 0) fallback = c.getResources().getDimensionPixelSize(id);
        } catch (Throwable ignored) {}
        return Math.max(fallback, dp(c, 16));
    }

    public static int navigationBarHeight(Context c) {
        int fallback = dp(c, 48);
        try {
            int id = c.getResources().getIdentifier("navigation_bar_height", "dimen", "android");
            if (id > 0) fallback = c.getResources().getDimensionPixelSize(id);
        } catch (Throwable ignored) {}
        return Math.max(fallback, dp(c, 16));
    }
}
