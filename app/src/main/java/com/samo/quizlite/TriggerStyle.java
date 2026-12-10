package com.samo.quizlite;

/**
 * Pure-JDK configuration maths for the bottom-right "答" trigger button.
 * No Android imports: the exact same numbers are consumed by QuizOverlay (real window),
 * OverlayPreview (embedded + real preview) and the JVM unit tests.
 *
 * Four knobs: size (dp), shape (circle / rounded square), colour (brand or 4 presets),
 * alpha (A channel). The card's inner text buttons also get a text-size knob.
 */
public final class TriggerStyle {
    private TriggerStyle() {}

    public static final int SIZE_MIN = 40;
    public static final int SIZE_MAX = 80;
    public static final int SIZE_DEFAULT = 56;

    public static final int ALPHA_MIN = 0x60;   // 96
    public static final int ALPHA_MAX = 0xF2;   // 242
    public static final int ALPHA_DEFAULT = 0xCC; // 204

    public static final int CARD_TEXT_MIN = 11;
    public static final int CARD_TEXT_MAX = 18;
    public static final int CARD_TEXT_DEFAULT = 12;

    public static final String SHAPE_CIRCLE = "circle";
    public static final String SHAPE_ROUNDED = "rounded";
    public static final String[] SHAPES = {SHAPE_CIRCLE, SHAPE_ROUNDED};
    public static final String[] SHAPE_LABELS = {"圆形", "圆角方形"};

    /** v0.12.5: the accent UI offers exactly two choices -- follow the theme,
     *  or a user-picked custom colour. Presets are still available as quick
     *  swatches inside the colour panel, but are not separate modes. */
    public static final String COLOR_BRAND = "brand";
    public static final String COLOR_CUSTOM = "custom";
    public static final String[] COLOR_MODES = {COLOR_BRAND, COLOR_CUSTOM};
    public static final String[] COLOR_LABELS = {"跟随主题", "自定义"};
    public static final int CUSTOM_DEFAULT = 0x3B54C4;

    public static int normaliseCustom(int rgb) {
        int c = rgb & 0xFFFFFF;
        return c == 0 ? CUSTOM_DEFAULT : c;
    }

    public static String customHex(int rgb) {
        return String.format("#%06X", normaliseCustom(rgb));
    }

    /** Parse "#RRGGBB" (with or without '#'); falls back on malformed input. */
    public static int parseHex(String hex, int fallback) {
        if (hex == null) return fallback;
        try {
            String h = hex.trim().replace("#", "");
            if (h.length() != 6) return fallback;
            return normaliseCustom(Integer.parseInt(h, 16));
        } catch (Throwable t) {
            return fallback;
        }
    }

    public static int clampSize(int dp) {
        return Math.max(SIZE_MIN, Math.min(SIZE_MAX, dp));
    }

    public static int clampAlpha(int a) {
        return Math.max(ALPHA_MIN, Math.min(ALPHA_MAX, a));
    }

    public static int clampCardText(int sp) {
        return Math.max(CARD_TEXT_MIN, Math.min(CARD_TEXT_MAX, sp));
    }

    /** 0..100 seek position -> size in dp. */
    public static int seekToSize(int progress) {
        int p = Math.max(0, Math.min(100, progress));
        return clampSize(SIZE_MIN + Math.round(p * (SIZE_MAX - SIZE_MIN) / 100f));
    }

    public static int sizeToSeek(int dp) {
        return Math.max(0, Math.min(100,
                Math.round((clampSize(dp) - SIZE_MIN) * 100f / (SIZE_MAX - SIZE_MIN))));
    }

    public static int seekToAlpha(int progress) {
        int p = Math.max(0, Math.min(100, progress));
        return clampAlpha(ALPHA_MIN + Math.round(p * (ALPHA_MAX - ALPHA_MIN) / 100f));
    }

    public static int alphaToSeek(int a) {
        return Math.max(0, Math.min(100,
                Math.round((clampAlpha(a) - ALPHA_MIN) * 100f / (ALPHA_MAX - ALPHA_MIN))));
    }

    public static String normaliseShape(String s) {
        return SHAPE_ROUNDED.equals(s) ? SHAPE_ROUNDED : SHAPE_CIRCLE;
    }

    public static String normaliseColor(String s) {
        if (COLOR_CUSTOM.equals(s)) return COLOR_CUSTOM;
        return COLOR_BRAND;
    }

    public static int indexOfColor(String mode) {
        String m = normaliseColor(mode);
        for (int i = 0; i < COLOR_MODES.length; i++) if (COLOR_MODES[i].equals(m)) return i;
        return 0;
    }

    public static String shapeLabel(String s) {
        return SHAPE_ROUNDED.equals(normaliseShape(s)) ? SHAPE_LABELS[1] : SHAPE_LABELS[0];
    }

    /** RGB for a mode; brand uses the runtime accent passed in. */
    public static int rgb(String mode, int brandRgb) {
        return rgb(mode, brandRgb, CUSTOM_DEFAULT);
    }

    public static int rgb(String mode, int brandRgb, int customRgb) {
        return COLOR_CUSTOM.equals(normaliseColor(mode))
                ? normaliseCustom(customRgb) : (brandRgb & 0xFFFFFF);
    }

    /** Full ARGB used by GradientDrawable.setColor(). */
    public static int argb(String mode, int brandRgb, int alpha) {
        return argb(mode, brandRgb, CUSTOM_DEFAULT, alpha);
    }

    public static int argb(String mode, int brandRgb, int customRgb, int alpha) {
        int c = rgb(mode, brandRgb, customRgb);
        return androidArgb(clampAlpha(alpha), (c >> 16) & 0xFF, (c >> 8) & 0xFF, c & 0xFF);
    }

    /** Kept as a separate method so the pure-JDK tests never touch android.graphics.Color. */
    private static int androidArgb(int a, int r, int g, int b) {
        return (a << 24) | (r << 16) | (g << 8) | b;
    }

    public static int alphaPercent(int a) {
        return Math.round(clampAlpha(a) * 100f / 255f);
    }

    /** Change-detection key for QuizOverlay: rebuild the window only when style actually changed. */
    public static String key(int size, String shape, String color, int alpha) {
        return key(size, shape, color, CUSTOM_DEFAULT, alpha);
    }

    public static String key(int size, String shape, String color, int customRgb, int alpha) {
        return clampSize(size) + "|" + normaliseShape(shape) + "|"
                + normaliseColor(color) + "|" + normaliseCustom(customRgb)
                + "|" + clampAlpha(alpha);
    }
}
