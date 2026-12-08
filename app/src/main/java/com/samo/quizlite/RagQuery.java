package com.samo.quizlite;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/**
 * Turns the foreground screen text into a small, syntax-safe moonseek query.
 *
 * Screen text is NOT a good query: it contains buttons, ads, chat chrome and
 * can be thousands of characters. Feeding it verbatim builds a giant query
 * expression and lets "*" / ":" / "(" from the UI alter the parser's meaning.
 * We keep only CJK / Latin / digits, drop UI noise, prefer question lines,
 * then emit an explicit OR of quoted terms so recall stays high and no
 * character can be interpreted as query syntax.
 *
 * Pure Java: no Android, no third-party deps, unit-testable on the JVM.
 */
public final class RagQuery {
    public static final int MAX_TERMS = 24;
    public static final int MAX_QUERY_CHARS = 240;

    private static final Set<String> NOISE = new LinkedHashSet<>();
    static {
        String[] words = {
            "确定", "取消", "返回", "提交", "下一步", "上一步", "登录", "注册", "搜索",
            "分享", "收藏", "点赞", "评论", "更多", "展开", "收起", "复制", "刷新",
            "设置", "我的", "首页", "消息", "发现", "立即", "购买", "下载", "打开",
            "跳过", "同意", "不同意", "知道了", "加载中", "暂无数据", "网络异常",
            "OK", "Cancel", "Back", "Next", "Submit", "Share", "Like", "More"
        };
        for (String w : words) NOISE.add(w);
    }

    private RagQuery() {}

    private static boolean isCjk(int cp) {
        return (cp >= 0x4E00 && cp <= 0x9FFF)
            || (cp >= 0x3400 && cp <= 0x4DBF)
            || (cp >= 0x3040 && cp <= 0x30FF)
            || (cp >= 0xAC00 && cp <= 0xD7AF);
    }

    private static boolean allCjk(String s) {
        if (s == null || s.isEmpty()) return false;
        for (int i = 0; i < s.length(); i++) {
            if (!isCjk(s.codePointAt(i))) return false;
        }
        return true;
    }

    /** Keep only characters moonseek's tokenizer can index; everything else becomes a space. */
    public static String sanitize(String raw) {
        if (raw == null) return "";
        StringBuilder b = new StringBuilder(raw.length());
        for (int i = 0; i < raw.length(); ) {
            int cp = raw.codePointAt(i);
            i += Character.charCount(cp);
            if (isCjk(cp) || Character.isLetterOrDigit(cp)) b.appendCodePoint(cp);
            else b.append(' ');
        }
        return b.toString().replaceAll("\\s+", " ").trim();
    }

    /** Prefer lines that actually look like a question or carry options. */
    private static int scoreLine(String line) {
        int s = 0;
        if (line.contains("?") || line.contains("？")) s += 6;
        if (line.matches(".*[A-DＡ-Ｄ][.、．:：].*")) s += 4;
        if (line.matches(".*(填空|选择|判断|单选|多选|下列|以下|正确的是|错误的是).*")) s += 4;
        if (line.length() >= 8 && line.length() <= 300) s += 2;
        return s;
    }

    /**
     * Build an OR-of-quoted-terms query. Returns "" when nothing usable remains,
     * in which case the caller skips retrieval instead of sending a junk query.
     */
    public static String build(String screenText) {
        if (screenText == null) return "";
        List<String> ranked = new ArrayList<>();
        for (String raw : screenText.split("\\r?\\n")) {
            String line = raw.trim();
            if (line.isEmpty() || NOISE.contains(line)) continue;
            ranked.add(line);
        }
        // Stable insertion sort: question-looking lines first, original order preserved.
        ranked.sort((a, b) -> {
            int d = scoreLine(b) - scoreLine(a);
            return d != 0 ? d : 0;
        });

        Set<String> terms = new LinkedHashSet<>();
        for (String line : ranked) {
            String clean = sanitize(line);
            int perLine = 0;
            for (String token : clean.split(" ")) {
                if (token.isEmpty() || NOISE.contains(token)) continue;
                if (token.length() > 40) token = token.substring(0, 40);
                // moonseek indexes CJK as overlapping bigrams. Emit the same
                // units on the query side instead of one long phrase, otherwise
                // a whole Chinese sentence becomes an exact-phrase requirement
                // and recall collapses.
                if (allCjk(token) && token.length() > 2) {
                    for (int i = 0; i + 2 <= token.length()
                            && perLine < 8 && terms.size() < MAX_TERMS; i++) {
                        if (terms.add(token.substring(i, i + 2))) perLine++;
                    }
                } else {
                    if (token.length() == 1 && !isCjk(token.codePointAt(0))) continue;
                    if (terms.add(token)) perLine++;
                }
                if (terms.size() >= MAX_TERMS || perLine >= 8) break;
            }
            if (terms.size() >= MAX_TERMS) break;
        }
        if (terms.isEmpty()) return "";

        StringBuilder q = new StringBuilder();
        for (String t : terms) {
            if (q.length() > 0) q.append(" OR ");
            q.append('"').append(t).append('"');
            if (q.length() >= MAX_QUERY_CHARS) break;
        }
        return q.toString();
    }
}
