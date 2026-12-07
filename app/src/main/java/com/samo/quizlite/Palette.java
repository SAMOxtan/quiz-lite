package com.samo.quizlite;

/**
 * Pure colour maths: no Android imports, so it can be unit-tested on the JVM.
 * Used to turn one seed colour (from the wallpaper or a preset) into a small tonal brand
 * ramp -- a zero-dependency approximation of Material You dynamic colour.
 */
public final class Palette {
    private Palette() {}

    public static int argb(int r, int g, int b) {
        return 0xFF000000 | ((r & 0xFF) << 16) | ((g & 0xFF) << 8) | (b & 0xFF);
    }

    public static float[] toHsl(int argb) {
        float r = ((argb >> 16) & 0xFF) / 255f;
        float g = ((argb >> 8) & 0xFF) / 255f;
        float b = (argb & 0xFF) / 255f;
        float max = Math.max(r, Math.max(g, b));
        float min = Math.min(r, Math.min(g, b));
        float l = (max + min) / 2f;
        float s = 0f, h = 0f;
        if (max != min) {
            float d = max - min;
            s = l > 0.5f ? d / (2f - max - min) : d / (max + min);
            if (max == r) h = ((g - b) / d + (g < b ? 6f : 0f));
            else if (max == g) h = ((b - r) / d + 2f);
            else h = ((r - g) / d + 4f);
            h /= 6f;
        }
        return new float[]{h, s, l};
    }

    public static int fromHsl(float h, float s, float l) {
        h = ((h % 1f) + 1f) % 1f;
        s = clamp(s, 0f, 1f);
        l = clamp(l, 0f, 1f);
        if (s == 0f) {
            int v = (int) (l * 255);
            return argb(v, v, v);
        }
        float q = l < 0.5f ? l * (1f + s) : l + s - l * s;
        float p = 2f * l - q;
        return argb((int) (hue2rgb(p, q, h + 1f / 3f) * 255),
                (int) (hue2rgb(p, q, h) * 255),
                (int) (hue2rgb(p, q, h - 1f / 3f) * 255));
    }

    private static float hue2rgb(float p, float q, float t) {
        if (t < 0f) t += 1f;
        if (t > 1f) t -= 1f;
        if (t < 1f / 6f) return p + (q - p) * 6f * t;
        if (t < 1f / 2f) return q;
        if (t < 2f / 3f) return p + (q - p) * (2f / 3f - t) * 6f;
        return p;
    }

    private static float clamp(float v, float lo, float hi) {
        return Math.max(lo, Math.min(hi, v));
    }

    /** Normalise an arbitrary wallpaper colour into a calm, readable brand seed.
     *  Saturation is capped lower than before: one restrained accent instead of a
     *  vibrating high-chroma gradient across the whole header. */
    public static int normaliseSeed(int argb) {
        float[] hsl = toHsl(argb);
        hsl[1] = clamp(hsl[1], 0.30f, 0.60f);
        hsl[2] = clamp(hsl[2], 0.46f, 0.62f);
        return fromHsl(hsl[0], hsl[1], hsl[2]);
    }

    /** @return {start, center, end, accent, accentSoft, headerSub}
     *  Darker tonal header + near-white caption keeps small text well above 4.5:1. */
    public static int[] brand(int seedArgb, boolean dark) {
        float[] hsl = toHsl(normaliseSeed(seedArgb));
        float h = hsl[0], s = hsl[1];
        if (dark) s *= 0.62f;
        int start = fromHsl(h, s * 0.55f, dark ? 0.34f : 0.46f);
        int center = fromHsl(h, s * 0.80f, dark ? 0.30f : 0.40f);
        int end = fromHsl(h, s, dark ? 0.24f : 0.33f);
        int accent = fromHsl(h, dark ? s * 1.15f : s, dark ? 0.76f : 0.44f);
        int accentSoft = fromHsl(h, s * 0.30f, dark ? 0.20f : 0.92f);
        int headerSub = fromHsl(h, s * 0.16f, dark ? 0.94f : 0.93f);
        return new int[]{start, center, end, accent, accentSoft, headerSub};
    }

    public static int mix(int a, int b, float ratioB) {
        float r = clamp(ratioB, 0f, 1f);
        int ar = (a >> 16) & 0xFF, ag = (a >> 8) & 0xFF, ab = a & 0xFF;
        int br = (b >> 16) & 0xFF, bg = (b >> 8) & 0xFF, bb = b & 0xFF;
        return argb((int) (ar + (br - ar) * r),
                (int) (ag + (bg - ag) * r),
                (int) (ab + (bb - ab) * r));
    }
}
