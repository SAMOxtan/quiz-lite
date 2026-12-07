package com.samo.quizlite;

/**
 * Pure-JDK style maths for the answer-card preview. Kept free of Android imports so it
 * can be unit-tested on the JVM; the actual card views live in QuizOverlay /
 * OverlayPreview and must stay visually identical to these numbers.
 *
 * The alpha value is the A channel used by QuizOverlay:
 *   Color.argb(alpha, 16, 18, 26)
 * QuizPrefs clamps it to 0x60..0xF2 (96..242).
 */
public final class OverlayStyle {
    private OverlayStyle() {}

    public static final int ALPHA_MIN = 0x60;   // 96
    public static final int ALPHA_MAX = 0xF2;   // 242
    public static final int ALPHA_DEFAULT = 0xD9; // 217

    public static final String CARD_TITLE_NORMAL = "轻答 · 答题模式";
    public static final String CARD_TITLE_LOADING = "轻答 · 答题中…";
    public static final String CARD_TITLE_PREVIEW = "轻答 · 样式预览";

    public static int clampAlpha(int v) {
        return Math.max(ALPHA_MIN, Math.min(ALPHA_MAX, v));
    }

    /** 0..100 seek-bar position -> alpha channel. */
    public static int seekToAlpha(int progress) {
        int p = Math.max(0, Math.min(100, progress));
        return clampAlpha(ALPHA_MIN + Math.round(p * (ALPHA_MAX - ALPHA_MIN) / 100f));
    }

    /** alpha channel -> 0..100 seek-bar position. */
    public static int alphaToSeek(int alpha) {
        int a = clampAlpha(alpha);
        return Math.max(0, Math.min(100,
                Math.round((a - ALPHA_MIN) * 100f / (ALPHA_MAX - ALPHA_MIN))));
    }

    /** Human-readable opacity, e.g. 217 -> "85%". */
    public static int alphaPercent(int alpha) {
        return Math.round(clampAlpha(alpha) * 100f / 255f);
    }

    public static String dismissLabel(int seconds) {
        int s = Math.max(0, Math.min(300, seconds));
        return s == 0 ? "常驻不收起" : (s + " 秒后自动收起");
    }

    /** Compact sample answer: shows the minimum card height. */
    public static String shortAnswer() {
        return "答案：B\n\n由动能定理 ½mv² = mgh 得 v = √(2gh)，"
                + "代入 h = 5 m、g ≈ 9.8 m/s²，得 v ≈ 9.9 m/s。";
    }

    /** Long sample answer: shows how the card grows upward and becomes scrollable. */
    public static String longAnswer() {
        return "答案：B\n\n"
                + "【解题步骤】\n"
                + "1. 受力分析：物体只受重力与斜面支持力，支持力不做功。\n"
                + "2. 由动能定理 ½mv² = mgh，质量 m 约去，得 v = √(2gh)。\n"
                + "3. 代入 h = 5 m、g ≈ 9.8 m/s²，v ≈ √98 ≈ 9.9 m/s。\n\n"
                + "【易错点】\n"
                + "· 若题目给的是斜面长度 L 与倾角 θ，则 h = L·sinθ，不能直接用 L。\n"
                + "· 有摩擦时需减去摩擦力做功 Wf = μmg cosθ · L。\n"
                + "· 选择题里出现 7 m/s 通常是把 g 取 10 又漏了系数 2 的结果。\n\n"
                + "【结论】选 B。长答案会向上生长，超过屏幕 38% 后正文内部滚动，"
                + "不会盖住上半屏的题目，也不会挡住底部导航条。";
    }

    public static String sampleAnswer(boolean longText) {
        return longText ? longAnswer() : shortAnswer();
    }
}
