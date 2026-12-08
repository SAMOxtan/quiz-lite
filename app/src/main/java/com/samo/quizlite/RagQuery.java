package com.samo.quizlite;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Locale;
import java.util.Set;

/**
 * Turns the foreground screen text into a small, syntax-safe moonseek query.
 *
 * Screen text is NOT a good query: it contains buttons, ads, chat chrome and
 * can be thousands of characters. Feeding it verbatim builds a giant query
 * expression and lets "*" / ":" / "(" from the UI alter the parser's meaning.
 *
 * v0.10.1: the old builder took only the first 8 bigrams PER LINE, so the
 * tail of a long question ("...报销的单笔上限是多少") lost exactly the words
 * that matter ("报销", "上限"). Now every candidate is collected globally,
 * weighted, then the top-N are emitted. No line can starve another, and a
 * term repeated across lines gains weight instead of being dropped.
 *
 * Pure Java: no Android, no third-party deps, unit-testable on the JVM.
 */
public final class RagQuery {
    public static final int MAX_TERMS = 32;
    public static final int MAX_QUERY_CHARS = 320;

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
            int cp = s.codePointAt(i);
            if (!isCjk(cp)) return false;
            if (Character.charCount(cp) > 1) i += Character.charCount(cp) - 1;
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
        if (line.matches(".*[A-DＡ-Ｄ][.、．:：].*")) s -= 2;   // option rows are weaker evidence
        if (line.matches(".*(填空|选择|判断|单选|多选|下列|以下|正确的是|错误的是).*")) s += 5;
        if (line.length() >= 8 && line.length() <= 300) s += 2;
        return s;
    }

    private static final class Cand {
        double weight;
        int order;
    }

    /**
     * Build an OR-of-quoted-terms query. Returns "" when nothing usable remains,
     * in which case the caller skips retrieval instead of sending a junk query.
     */
    public static String build(String screenText) {
        if (screenText == null) return "";

        Map<String, Cand> cand = new LinkedHashMap<>();
        int order = 0;

        for (String raw : screenText.split("\\r?\\n")) {
            String line = raw.trim();
            if (line.isEmpty() || NOISE.contains(line)) continue;
            double lw = 1.0 + Math.max(0, scoreLine(line)) * 0.35;
            if (line.matches(".*[A-DＡ-Ｄ][.、．:：].*")) lw *= 0.5;  // option numbers mislead BM25

            String clean = sanitize(line);
            for (String token : clean.split(" ")) {
                if (token.isEmpty() || NOISE.contains(token)) continue;
                if (token.length() > 48) token = token.substring(0, 48);

                List<String> units = new ArrayList<>();
                if (allCjk(token)) {
                    if (token.length() < 2) continue;              // single CJK char = noise
                    // moonseek indexes CJK as overlapping bigrams. Emit EVERY
                    // bigram (not just the leading 8); global weighting decides
                    // which ones survive, so a long question keeps its tail.
                    for (int i = 0; i + 2 <= token.length(); i++) {
                        units.add(token.substring(i, i + 2));
                    }
                    if (units.isEmpty()) units.add(token);
                } else {
                    if (token.length() == 1 && !isCjk(token.codePointAt(0))) continue;
                    units.add(token.toLowerCase(Locale.ROOT));
                }

                for (String u : units) {
                    if (u.isEmpty() || NOISE.contains(u)) continue;
                    Cand c = cand.get(u);
                    if (c == null) {
                        c = new Cand();
                        c.order = order++;
                        cand.put(u, c);
                        c.weight = lw;
                    } else {
                        // A term seen on several lines is probably central to the question.
                        c.weight += lw * 0.45;
                    }
                    // Pure numbers from option rows are already down-weighted by lw.
                    if (u.matches("^\\d+$")) c.weight *= 0.6;
                }
            }
        }
        if (cand.isEmpty()) return "";

        List<Map.Entry<String, Cand>> ranked = new ArrayList<>(cand.entrySet());
        ranked.sort(Comparator.<Map.Entry<String, Cand>>comparingDouble(e -> -e.getValue().weight)
                .thenComparingInt(e -> e.getValue().order));

        StringBuilder q = new StringBuilder();
        int taken = 0;
        for (Map.Entry<String, Cand> e : ranked) {
            if (taken >= MAX_TERMS) break;
            String term = '"' + e.getKey().replace("\"", "\"\"") + '"';
            if (q.length() > 0 && q.length() + 4 + term.length() > MAX_QUERY_CHARS) break;
            if (q.length() > 0) q.append(" OR ");
            q.append(term);
            taken++;
        }
        return q.toString();
    }
}
