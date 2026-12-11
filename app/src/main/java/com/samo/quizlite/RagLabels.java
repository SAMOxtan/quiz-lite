package com.samo.quizlite;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/**
 * Package-binding labels shared by the indexer and the querier.
 *
 * moonseek facets are exact-match, so a trailing-dot prefix binding such as
 * "com.tencent." is stored as its own label. At query time the foreground
 * package is expanded into the ordered candidate labels that could match it,
 * highest priority first. Filtering happens INSIDE the engine, before ranking.
 *
 * Pure Java: no Android, no third-party deps, unit-testable on the JVM.
 */
public final class RagLabels {
    public static final String GLOBAL = "*";
    private static final int MAX_CANDIDATES = 8;

    private RagLabels() {}

    /** Split a knowledge-base binding string ("com.a, com.b.\n*") into labels. */
    public static Set<String> labelsFor(String rawBinding) {
        Set<String> out = new LinkedHashSet<>();
        if (rawBinding == null) return out;
        for (String t : rawBinding.split("[,，\\s]+")) {
            String s = t.trim();
            if (!s.isEmpty()) out.add(s);
        }
        return out;
    }

    /**
     * Ordered candidate labels for a foreground package.
     * "com.tencent.mm" -> ["com.tencent.mm", "com.tencent.", "com.", "*"]
     */
    public static List<String> candidatesFor(String pkg) {
        List<String> out = new ArrayList<>();
        if (pkg == null || pkg.trim().isEmpty()) {
            out.add(GLOBAL);
            return out;
        }
        String p = pkg.trim();
        out.add(p);
        int dot = p.lastIndexOf('.');
        while (dot > 0 && out.size() < MAX_CANDIDATES - 1) {
            out.add(p.substring(0, dot + 1));
            dot = p.lastIndexOf('.', dot - 1);
        }
        out.add(GLOBAL);
        return out;
    }

    /** Quota per candidate label: specific matches get more, the global兜底 gets fewer. */
    public static int quotaFor(int index, int total) {
        if (index == 0) return 3;
        if (index == total - 1) return 2;
        return 2;
    }

    /**
     * Human-readable description of how this knowledge base participates in
     * retrieval. The engine now STACKS the general group and the app-specific
     * group (each queried separately, merged by quota) instead of letting a
     * higher tier replace lower ones -- the list row must say the same thing.
     */
    public static String bindingSummary(String rawBinding) {
        Set<String> set = labelsFor(rawBinding);
        // v0.12.21: an EMPTY binding is GLOBAL, not "excluded". rebuild()
        // adds RagLabels.GLOBAL when labels.isEmpty(), and the form's
        // placeholder says 留空=通用组. The old wording claimed the opposite.
        if (set.isEmpty()) return "未绑定包名（通用组，所有 App）";
        boolean global = set.contains(GLOBAL);
        List<String> specific = new ArrayList<>();
        for (String s : set) if (!GLOBAL.equals(s)) specific.add(s);
        if (global && specific.isEmpty()) return "通用组（所有 App）";
        if (global) return "通用组 + " + specific.size() + " 个 App 分组叠加";
        return specific.size() == 1 ? "App 分组：" + specific.get(0)
                : specific.size() + " 个 App 分组叠加";
    }
}
