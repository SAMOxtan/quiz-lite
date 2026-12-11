package com.samo.quizlite;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Applies FilterRule list to ScreenNode list, and turns repeated-node statistics into
 * one-click suggestions. Pure JDK -- no Android imports, fully unit-testable.
 */
public final class ScreenFilter {

    /** How many separate reads a control must appear in before we suggest filtering it. */
    public static final int SUGGEST_MIN_SESSIONS = 3;
    /** Long text is probably the question itself; never auto-suggest removing it. */
    public static final int SUGGEST_MAX_LABEL = 40;

    private final List<FilterRule> rules;
    private final String foregroundPkg;

    public ScreenFilter(List<FilterRule> rules, String foregroundPkg) {
        this.rules = rules == null ? new ArrayList<>() : rules;
        this.foregroundPkg = foregroundPkg == null ? "" : foregroundPkg;
    }

    public boolean keep(ScreenNode n) {
        if (n == null || !n.visible || n.password || !n.hasLabel()) return false;
        for (FilterRule r : rules) {
            if (r != null && r.matches(n, foregroundPkg)) return false;
        }
        return true;
    }

    /** Filtered labels in reading order, ready for TextAggregator.build(). */
    public List<String> labels(List<ScreenNode> nodes) {
        List<String> out = new ArrayList<>();
        if (nodes == null) return out;
        for (ScreenNode n : nodes) if (keep(n)) out.add(n.label());
        return out;
    }

    /** v0.12.22 G1: content identity of two rules, INDEPENDENT of enabled.
        Shared by the suggestion card (state) and rule_accept so "already have
        this rule" and "restore this rule" can never drift apart. Pure JDK. */
    public static boolean sameContent(FilterRule a, FilterRule b) {
        if (a == null || b == null) return false;
        return eq(a.type, b.type) && eq(a.scopePkg, b.scopePkg)
                && eq(a.pattern, b.pattern);
    }

    private static boolean eq(String a, String b) {
        return a == null ? b == null : a.equals(b);
    }

    public int ruleCount() {
        int c = 0;
        for (FilterRule r : rules) if (r != null && r.enabled) c++;
        return c;
    }

    /** One read-session's contribution, de-duplicated by control key. */
    public static Map<String, String> sessionKeys(List<ScreenNode> kept) {
        Map<String, String> out = new LinkedHashMap<>();
        if (kept == null) return out;
        for (ScreenNode n : kept) {
            if (n == null) continue;
            String key = n.controlKey();
            if (!out.containsKey(key)) out.put(key, n.label());
        }
        return out;
    }

    // ------------------------------------------------------------ repeated-node advice

    /** One row of accumulated statistics (pure data, mirrored by FilterStatsStore). */
    public static final class Seen {
        public String pkg = "";
        public String key = "";
        public String firstText = "";
        public int sessions = 0;
        public boolean varied = false;
        public long lastTs = 0L;

        public Seen(String pkg, String key, String firstText, int sessions,
                    boolean varied, long lastTs) {
            this.pkg = pkg; this.key = key; this.firstText = firstText;
            this.sessions = sessions; this.varied = varied; this.lastTs = lastTs;
        }
    }

    public static final class Advice {
        public final Seen seen;
        public final FilterRule rule;
        public final String reason;

        Advice(Seen seen, FilterRule rule, String reason) {
            this.seen = seen; this.rule = rule; this.reason = reason;
        }
    }

    /**
     * A control is worth suggesting when:
     *   - it appeared in >= SUGGEST_MIN_SESSIONS separate reads,
     *   - its text never changed (varied == false),
     *   - the text is short (a chrome label, not the question),
     *   - it has not already been ignored / turned into a rule.
     */
    public static List<Advice> advice(List<Seen> stats, List<String> ignoredKeys) {
        List<Advice> out = new ArrayList<>();
        if (stats == null) return out;
        List<String> ignored = ignoredKeys == null ? new ArrayList<>() : ignoredKeys;
        for (Seen s : stats) {
            if (s == null || s.varied || s.sessions < SUGGEST_MIN_SESSIONS) continue;
            if (s.firstText == null || s.firstText.trim().isEmpty()) continue;
            if (s.firstText.length() > SUGGEST_MAX_LABEL) continue;
            if (ignored.contains(s.pkg + "|" + s.key)) continue;
            String text = s.firstText.trim();
            FilterRule r;
            String why;
            if (s.key.startsWith("id:")) {
                String id = s.key.substring(3);
                r = FilterRule.create(FilterRule.VIEW_ID, s.pkg,
                        FilterRule.quote(id), "重复控件");
                why = "控件 " + FilterRule.shortPkg(id) + " 在 " + s.sessions
                        + " 次读屏里内容始终是「" + text + "」";
            } else {
                r = FilterRule.create(FilterRule.EXACT_TEXT, s.pkg, text, "重复文本");
                why = "「" + text + "」在 " + s.sessions + " 次读屏里都出现且内容不变";
            }
            out.add(new Advice(s, r, why));
        }
        return out;
    }

    public static String ignoredKey(String pkg, String controlKey) {
        return (pkg == null ? "" : pkg) + "|" + (controlKey == null ? "" : controlKey);
    }
}
