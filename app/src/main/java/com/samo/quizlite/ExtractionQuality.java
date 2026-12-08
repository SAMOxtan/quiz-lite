package com.samo.quizlite;

/**
 * Explicit quality model for extracted document text. Pure JDK, unit-testable on the JVM.
 *
 * The point is to stop silently storing garbage in a knowledge base: CID-mapped PDFs,
 * broken ToUnicode tables and binary OLE2 scans often yield text that is non-empty but
 * unusable. We measure replacement characters / private-use glyphs / control noise and
 * refuse to pass suspect text to the model.
 *
 * Thresholds follow the common production heuristic of ~0.5% bad characters (see the
 * research report bundled with this release); they are deliberately conservative.
 */
public final class ExtractionQuality {
    private ExtractionQuality() {}

    public enum Verdict { EMPTY, NO_TEXT_LAYER, GARBLED, CLEAN }

    /** 0.5% -- a single U+FFFD in a short page already trips this. */
    public static final double BAD_CHAR_THRESHOLD = 0.005;
    /** If fewer than this share of characters are ordinary readable text, call it garbled. */
    public static final double READABLE_THRESHOLD = 0.35;

    /** Classic mojibake markers produced by GBK<->UTF-8 round trips. */
    private static final String[] MOJIBAKE = {"锟斤拷", "烫烫烫", "屯屯屯", "锘"};

    public static final class Metrics {
        public int totalChars;
        public int visibleChars;
        public int badChars;
        public int readableChars;
        public int mojibakeHits;
        public double badRatio;
        public double readableRatio;
        public Verdict verdict = Verdict.EMPTY;

        public boolean usable() {
            return verdict == Verdict.CLEAN;
        }

        /** Promote a clean-but-empty result to an explicit "no text layer" verdict.
         *  Used by PdfScanProbe, which renders pages and can tell a scan from a short note. */
        public void markNoTextLayer() {
            verdict = Verdict.NO_TEXT_LAYER;
        }

        public String shortLine() {
            return "有效字符 " + visibleChars + " · 乱码 " + badChars
                    + "（" + String.format(java.util.Locale.US, "%.2f%%", badRatio * 100) + "）"
                    + " · 可读率 " + String.format(java.util.Locale.US, "%.0f%%", readableRatio * 100);
        }

        public String advice() {
            switch (verdict) {
                case EMPTY:
                case NO_TEXT_LAYER:
                    return "没有检测到文字层：这很可能是扫描件 / 纯图片 PDF。"
                            + "请在 WPS、Office 或系统相册里「另存为 txt / docx」，或先用 OCR 工具转成文字再导入。";
                case GARBLED:
                    return "提取到的文字乱码比例过高，已拒绝入库，避免把噪声塞进知识库误导模型。"
                            + "常见原因是 PDF 嵌入字体缺少 ToUnicode 映射表，或旧版 xls/doc 的二进制编码。"
                            + "建议另存为 docx / xlsx / txt 后重新导入。";
                default:
                    return "文字层质量正常，可直接使用。";
            }
        }

        public String verdictLabel() {
            switch (verdict) {
                case EMPTY: return "✗ 无内容";
                case NO_TEXT_LAYER: return "✗ 无文字层（疑似扫描件）";
                case GARBLED: return "! 乱码过多，已拦截";
                default: return "✓ 文字层正常";
            }
        }
    }

    /** Streaming equivalent of {@link #of(String)}: constant memory even for a 20 MB document. */
    public static Metrics ofReader(java.io.BufferedReader reader) throws java.io.IOException {
        Metrics m = new Metrics();
        // Keep only the last 3 characters so a mojibake marker spanning a
        // boundary is still detected, without holding the whole text.
        StringBuilder window = new StringBuilder(4);
        String line;
        boolean first = true;
        while ((line = reader.readLine()) != null) {
            if (!first) countChar('\n', m, window);
            first = false;
            for (int i = 0; i < line.length(); i++) countChar(line.charAt(i), m, window);
        }
        return finish(m);
    }

    private static void countChar(char c, Metrics m, StringBuilder window) {
        m.totalChars++;
        if (Character.isWhitespace(c)) {
            window.setLength(0);
            return;
        }
        m.visibleChars++;
        if (isBad(c)) m.badChars++;
        else if (isReadable(c)) m.readableChars++;

        if (window.length() >= 3) window.deleteCharAt(0);
        window.append(c);
        String w = window.toString();
        for (String marker : MOJIBAKE) {
            if (w.endsWith(marker)) { m.mojibakeHits++; break; }
        }
    }

    public static Metrics of(String text) {
        Metrics m = new Metrics();
        if (text == null || text.isEmpty()) return m;

        for (String marker : MOJIBAKE) {
            int idx = 0;
            while ((idx = text.indexOf(marker, idx)) >= 0) {
                m.mojibakeHits++;
                idx += marker.length();
            }
        }

        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            m.totalChars++;
            if (Character.isWhitespace(c)) continue;
            m.visibleChars++;
            if (isBad(c)) {
                m.badChars++;
            } else if (isReadable(c)) {
                m.readableChars++;
            }
        }
        return finish(m);
    }

    private static Metrics finish(Metrics m) {

        // Mojibake markers count as bad characters too (3 chars each).
        m.badChars += m.mojibakeHits * 3;
        m.badRatio = m.visibleChars == 0 ? 0 : (double) m.badChars / m.visibleChars;
        m.readableRatio = m.visibleChars == 0 ? 0 : (double) m.readableChars / m.visibleChars;

        // A short clean string is perfectly valid (a one-line formula, a 5-character
        // label). "No text layer" is a rendering judgement, not a character count, so it
        // is set explicitly by PdfScanProbe instead of being guessed here.
        if (m.visibleChars == 0) {
            m.verdict = Verdict.EMPTY;
        } else if (m.badRatio > BAD_CHAR_THRESHOLD
                || m.mojibakeHits > 0
                || m.readableRatio < READABLE_THRESHOLD) {
            m.verdict = Verdict.GARBLED;
        } else {
            m.verdict = Verdict.CLEAN;
        }
        return m;
    }

    private static boolean isBad(char c) {
        if (c == '\uFFFD' || c == '\uFFFE' || c == '\uFFFF') return true;
        if (c == '\u25A1' || c == '\u25A0' || c == '\uFFFC') return true;  // tofu boxes
        // Unicode private use areas: unmapped glyph ids from subset embedded fonts.
        if (c >= '\uE000' && c <= '\uF8FF') return true;
        // C0 controls other than tab/newline/CR.
        if (c < 0x20 && c != '\n' && c != '\r' && c != '\t') return true;
        if (c >= '\u0080' && c <= '\u009F') return true;                    // C1 controls
        return false;
    }

    private static boolean isReadable(char c) {
        if (Character.isLetterOrDigit(c)) return true;
        if (c >= '\u4E00' && c <= '\u9FFF') return true;                     // CJK
        if (c >= '\u3000' && c <= '\u303F') return true;                     // CJK punctuation
        if (c >= '\uFF00' && c <= '\uFFEF') return true;                     // fullwidth
        if (c >= 0x20 && c <= 0x7E) return true;                             // ASCII
        // Common punctuation / symbols that legitimately appear in documents.
        return "，。！？；：、（）《》【】“”‘’—…·+-=*/%.,!?;:()[]{}<>\"'#$@&_\\|~^`"
                .indexOf(c) >= 0;
    }
}
