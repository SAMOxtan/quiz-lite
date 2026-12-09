package com.samo.quizlite;

/**
 * Executable design rules. Pure JDK (no Android imports) so CI actually verifies the
 * visual system instead of trusting a screenshot.
 *
 * These constants MIRROR res/values/colors.xml, res/values-night/colors.xml and
 * res/values/dimens.xml. If a token is edited without updating the mirror, the unit
 * test fails -- that is the point: spacing, radius, touch size and contrast are
 * invariants, not decoration.
 *
 * Rules applied (2025-2026 practice):
 *   - WCAG 2.1: small text (<18sp, or bold <14sp) needs >= 4.5:1; large text >= 3:1.
 *   - Android core app quality: every interactive target >= 48dp.
 *   - 8pt grid: spacing only uses 8 / 16 / 24 / 32dp.
 *   - Type scale: at most ~3 levels of hierarchy, strictly decreasing.
 */
public final class DesignTokens {
    private DesignTokens() {}

    public static final float MIN_CONTRAST_SMALL = 4.5f;
    public static final float MIN_CONTRAST_LARGE = 3.0f;

    public static final int[] SPACING_DP = {8, 16, 24, 32};
    public static final int TOUCH_TARGET_DP = 48;
    public static final int[] TYPE_SP = {24, 16, 14, 13, 12};
    // card / field / pill / scope-badge / sheet. Mirrors dimens.xml;
    // tools/ui_contract.py asserts it against the v5 prototype.
    public static final int[] RADIUS_DP = {20, 14, 999, 8, 28};

    // Motion.java mirrors these: micro 50-100ms, enter 200-300ms, exit faster,
    // stagger 20-40ms. No spring easing on common transitions.
    public static final int MOTION_MICRO_MS = 60;
    public static final int MOTION_ENTER_MS = 220;
    public static final int MOTION_EXIT_MS = 180;
    public static final int MOTION_STAGGER_MS = 24;

    // Light scheme (mirror of values/colors.xml)
    public static final class Light {
        public static final int SURFACE = 0xFFFFFFFF;
        public static final int SURFACE_VARIANT = 0xFFF4F6FB;
        public static final int SURFACE_CONTAINER = 0xFFECEFF7;
        public static final int LINE = 0xFFE4E8F2;
        public static final int CHIP_BG = 0xFFFFFFFF;
        public static final int TEXT_PRIMARY = 0xFF161B2E;
        public static final int TEXT_SECONDARY = 0xFF525B76;
        // WCAG-safe caption. The prototype's --text-3 (#7C86A0) is decorative
        // only; it is mirrored separately as TEXT_TERTIARY.
        public static final int TEXT_HINT = 0xFF5C6580;
        public static final int TEXT_TERTIARY = 0xFF7C86A0;
        public static final int TEXT_ON_VARIANT = 0xFF3C4560;
        public static final int ACCENT = 0xFF3B54C4;
        public static final int ACCENT_SOFT = 0xFFE8ECFF;
        public static final int ON_BRAND = 0xFFFFFFFF;
        public static final int BRAND_START = 0xFF4659A8;
        public static final int BRAND_END = 0xFF2F3F92;
        public static final int BRAND_INK = 0xFF2F3F92;
        public static final int HEADER_SUB = 0xFFDEE4FF;
        public static final int SUCCESS_BG = 0xFFE4F4EE;
        public static final int SUCCESS_TEXT = 0xFF0F6E52;
        public static final int FAIL_BG = 0xFFFBECEE;
        public static final int FAIL_TEXT = 0xFFB42F3B;
    }

    // Dark scheme (mirror of values-night/colors.xml)
    public static final class Dark {
        public static final int SURFACE = 0xFF1A1E2B;
        public static final int SURFACE_VARIANT = 0xFF232A3C;
        public static final int SURFACE_CONTAINER = 0xFF2C3448;
        public static final int LINE = 0xFF333B52;
        public static final int CHIP_BG = 0xFF1A1E2B;
        public static final int TEXT_PRIMARY = 0xFFEDF0FA;
        public static final int TEXT_SECONDARY = 0xFFAEB6CC;
        public static final int TEXT_HINT = 0xFF8993AE;
        public static final int TEXT_TERTIARY = 0xFF8993AE;
        public static final int TEXT_ON_VARIANT = 0xFFC6CDDF;
        public static final int ACCENT = 0xFFA8B4FF;
        // Prototype: .btn.primary { color:#12162a } on --brand in dark mode.
        public static final int ON_BRAND = 0xFF12162A;
        public static final int BRAND_START = 0xFF3A4780;
        public static final int BRAND_END = 0xFF283363;
        public static final int BRAND_INK = 0xFF0E1430;
        public static final int HEADER_SUB = 0xFFF0F3FF;
        public static final int SUCCESS_BG = 0xFF17382E;
        public static final int SUCCESS_TEXT = 0xFF7FD8B4;
        public static final int FAIL_BG = 0xFF381F26;
        public static final int FAIL_TEXT = 0xFFF29AA4;
    }

    /** sRGB relative luminance, WCAG 2.1 definition. */
    public static double luminance(int argb) {
        double r = linear((argb >> 16) & 0xFF);
        double g = linear((argb >> 8) & 0xFF);
        double b = linear(argb & 0xFF);
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    }

    private static double linear(int c) {
        double v = c / 255.0;
        return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
    }

    public static float contrast(int a, int b) {
        double la = luminance(a), lb = luminance(b);
        double hi = Math.max(la, lb), lo = Math.min(la, lb);
        return (float) ((hi + 0.05) / (lo + 0.05));
    }

    /** All foreground/background pairs that must stay readable for small text. */
    public static String[][] smallTextPairs() {
        return new String[][]{
                pair("light primary/surface", Light.TEXT_PRIMARY, Light.SURFACE),
                pair("light secondary/surface", Light.TEXT_SECONDARY, Light.SURFACE),
                pair("light caption/surface", Light.TEXT_HINT, Light.SURFACE),
                pair("light caption/variant", Light.TEXT_HINT, Light.SURFACE_VARIANT),
                pair("light chip text", Light.TEXT_ON_VARIANT, Light.CHIP_BG),
                pair("light accent/surface", Light.ACCENT, Light.SURFACE),
                pair("light accent/soft", Light.ACCENT, Light.ACCENT_SOFT),
                pair("light on-brand", Light.ON_BRAND, Light.ACCENT),
                pair("light header sub/start", Light.HEADER_SUB, Light.BRAND_START),
                pair("light header sub/end", Light.HEADER_SUB, Light.BRAND_END),
                pair("light success text", Light.SUCCESS_TEXT, Light.SUCCESS_BG),
                pair("light fail text", Light.FAIL_TEXT, Light.FAIL_BG),

                pair("dark primary/surface", Dark.TEXT_PRIMARY, Dark.SURFACE),
                pair("dark secondary/surface", Dark.TEXT_SECONDARY, Dark.SURFACE),
                pair("dark caption/surface", Dark.TEXT_HINT, Dark.SURFACE),
                pair("dark caption/chip", Dark.TEXT_HINT, Dark.CHIP_BG),
                pair("dark chip text", Dark.TEXT_ON_VARIANT, Dark.CHIP_BG),
                pair("dark accent/surface", Dark.ACCENT, Dark.SURFACE),
                pair("dark on-brand", Dark.ON_BRAND, Dark.ACCENT),
                pair("dark header sub/start", Dark.HEADER_SUB, Dark.BRAND_START),
                pair("dark header sub/end", Dark.HEADER_SUB, Dark.BRAND_END),
                pair("dark success text", Dark.SUCCESS_TEXT, Dark.SUCCESS_BG),
                pair("dark fail text", Dark.FAIL_TEXT, Dark.FAIL_BG),
        };
    }

    private static String[] pair(String name, int fg, int bg) {
        return new String[]{name, String.valueOf(fg), String.valueOf(bg)};
    }

    /** @return first failing rule description, or null when everything passes. */
    public static String validate() {
        for (int dp : SPACING_DP) {
            if (dp % 8 != 0) return "spacing not on 8pt grid: " + dp;
        }
        if (TOUCH_TARGET_DP < 48) return "touch target below 48dp";
        for (int i = 1; i < TYPE_SP.length; i++) {
            if (TYPE_SP[i] >= TYPE_SP[i - 1]) return "type scale not strictly decreasing";
        }
        if (MOTION_MICRO_MS < 50 || MOTION_MICRO_MS > 100) return "micro motion out of 50-100ms";
        if (MOTION_ENTER_MS < 200 || MOTION_ENTER_MS > 300) return "enter out of 200-300ms";
        if (MOTION_EXIT_MS < 150 || MOTION_EXIT_MS >= MOTION_ENTER_MS) return "exit must be faster";
        if (MOTION_STAGGER_MS < 20 || MOTION_STAGGER_MS > 40) return "stagger out of 20-40ms";
        for (String[] p : smallTextPairs()) {
            float c = contrast(Integer.parseInt(p[1]), Integer.parseInt(p[2]));
            if (c < MIN_CONTRAST_SMALL) {
                return p[0] + " contrast " + String.format(java.util.Locale.US, "%.2f", c)
                        + " < " + MIN_CONTRAST_SMALL;
            }
        }
        return null;
    }
}
