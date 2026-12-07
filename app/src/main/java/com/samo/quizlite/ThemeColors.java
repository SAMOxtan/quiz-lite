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
            0xFF6A76C9, 0xFF4A5BF9, 0xFF0E9F8A, 0xFFE2604F, 0xFF8B5CF6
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
        if (TEAL.equals(mode)) return 0xFF0E9F8A;
        if (CORAL.equals(mode)) return 0xFFE2604F;
        if (VIOLET.equals(mode)) return 0xFF8B5CF6;
        return 0xFF4A5BF9; // INDIGO fallback
    }

    private static int wallpaperSeed(Context c) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O_MR1) return 0;
        return WallpaperSeed.get(c);
    }

    public static Brand resolve(Context c) {
        String mode = new QuizPrefs(c).getThemeMode();
        int seed = WALLPAPER.equals(mode) ? wallpaperSeed(c) : presetSeed(mode);
        if (seed == 0) seed = presetSeed(INDIGO);
        boolean dark = isDark(c);
        int[] ramp = Palette.brand(seed, dark);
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

    private static GradientDrawable ramp(Brand b, float radiusDp, Context c) {
        GradientDrawable g = new GradientDrawable(
                GradientDrawable.Orientation.TL_BR, new int[]{b.start, b.center, b.end});
        g.setCornerRadius(dp(c, (int) radiusDp));
        return g;
    }

    /** Apply the resolved brand to the standard views of either screen. */
    public static void apply(Activity a, float headerRadiusDp) {
        Brand b = resolve(a);
        View header = a.findViewById(R.id.header);
        if (header != null) header.setBackground(ramp(b, headerRadiusDp, a));

        View save = a.findViewById(R.id.save);
        if (save != null) save.setBackground(ramp(b, 14, a));

        View sub = a.findViewById(R.id.header_sub);
        if (sub instanceof TextView) ((TextView) sub).setTextColor(b.headerSub);

        View caption = a.findViewById(R.id.brand_caption);
        if (caption instanceof TextView) ((TextView) caption).setTextColor(b.headerSub);

        View accentText = a.findViewById(R.id.accent_text);
        if (accentText instanceof TextView) ((TextView) accentText).setTextColor(b.accent);
    }

    /**
     * Edge-to-edge system bars. The tonal header is dark in BOTH schemes, so status bar
     * icons stay light; navigation icons follow the light/dark surface underneath.
     * Uses the modern InsetsController on API 30+ and the legacy flags below that.
     */
    public static void applySystemBarAppearance(Window w, boolean dark) {
        w.setStatusBarColor(Color.TRANSPARENT);
        w.setNavigationBarColor(Color.TRANSPARENT);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            WindowInsetsController ic = w.getInsetsController();
            if (ic != null) {
                ic.setSystemBarsAppearance(0,
                        WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS);
                ic.setSystemBarsAppearance(
                        dark ? 0 : WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS,
                        WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS);
            }
            return;
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            View decor = w.getDecorView();
            int flags = decor.getSystemUiVisibility()
                    & ~View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                if (dark) flags &= ~View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
                else flags |= View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
            }
            decor.setSystemUiVisibility(flags);
        }
    }

    public static int statusBarHeight(Context c) {
        int id = c.getResources().getIdentifier("status_bar_height", "dimen", "android");
        int h = id > 0 ? c.getResources().getDimensionPixelSize(id) : dp(c, 24);
        return Math.max(h, dp(c, 16));
    }

    public static int navigationBarHeight(Context c) {
        int id = c.getResources().getIdentifier("navigation_bar_height", "dimen", "android");
        int h = id > 0 ? c.getResources().getDimensionPixelSize(id) : dp(c, 48);
        // Gesture navigation reports a small/0 value; keep a comfortable safe area anyway.
        return Math.max(h, dp(c, 16));
    }
}
