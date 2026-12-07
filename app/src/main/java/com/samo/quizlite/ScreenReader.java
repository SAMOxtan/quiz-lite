package com.samo.quizlite;

import android.os.Build;
import android.view.accessibility.AccessibilityNodeInfo;

import java.util.ArrayList;
import java.util.List;

/**
 * Reads the *current foreground* screen through the accessibility service.
 * No virtual display, no screenshot guessing -- just visible text of the window the user sees.
 *
 * Filtering pipeline (all decisions are pure JDK and unit-testable):
 *   AccessibilityNodeInfo -> ScreenNode -> ScreenFilter -> labels -> TextAggregator
 */
public final class ScreenReader {
    private static final int MAX_DEPTH = 25;

    private ScreenReader() {}

    public static class ScreenText {
        public final String packageName;
        public final String text;
        public final int nodeCount;
        public final int filteredCount;
        public final boolean truncated;
        /** Nodes that survived filtering, in reading order -- used for repeat statistics. */
        public final List<ScreenNode> keptNodes;

        ScreenText(String packageName, String text, int nodeCount, int filteredCount,
                   boolean truncated, List<ScreenNode> keptNodes) {
            this.packageName = packageName;
            this.text = text;
            this.nodeCount = nodeCount;
            this.filteredCount = filteredCount;
            this.truncated = truncated;
            this.keptNodes = keptNodes;
        }
    }

    public static ScreenText read(QuizAccessibilityService service, int maxChars,
                                   String selfPackage) {
        return read(service, maxChars, selfPackage, new ArrayList<FilterRule>());
    }

    public static ScreenText read(QuizAccessibilityService service, int maxChars,
                                   String selfPackage, List<FilterRule> rules) {
        List<ScreenNode> nodes = new ArrayList<>();
        String foreground = "";
        AccessibilityNodeInfo root = null;
        try {
            root = service.getRootInActiveWindow();
        } catch (Throwable ignored) {
            // Some ROMs throw when the window is transitioning; treat as unreadable.
        }
        if (root != null) {
            try {
                CharSequence pkg = root.getPackageName();
                if (pkg != null) foreground = pkg.toString();
            } catch (Throwable ignored) {
            }
            walk(root, 0, nodes, selfPackage);
        }

        ScreenFilter filter = new ScreenFilter(rules, foreground);
        List<ScreenNode> kept = new ArrayList<>();
        for (ScreenNode n : nodes) if (filter.keep(n)) kept.add(n);
        int filtered = 0;
        for (ScreenNode n : nodes) {
            if (n != null && n.visible && !n.password && n.hasLabel() && !filter.keep(n)) filtered++;
        }
        String text = TextAggregator.build(filter.labels(kept), maxChars);
        return new ScreenText(foreground, text, kept.size(), filtered,
                text.endsWith("[界面文字过长，已截断]"), kept);
    }

    private static void walk(AccessibilityNodeInfo node, int depth,
                             List<ScreenNode> out, String selfPackage) {
        if (node == null || depth > MAX_DEPTH) return;
        String pkg = "";
        try {
            CharSequence p = node.getPackageName();
            if (p != null) pkg = p.toString();
        } catch (Throwable ignored) {
        }
        // Our own overlay window must never become part of the "question".
        if (selfPackage != null && !pkg.isEmpty() && selfPackage.equals(pkg)) return;

        ScreenNode n = new ScreenNode();
        n.pkg = pkg;
        n.visible = safeBool(node, false, "visible");
        // If we cannot read the flag, assume a password field and skip it.
        n.password = safeBool(node, true, "password");
        try {
            CharSequence t = node.getText();
            if (t != null) n.text = t.toString();
        } catch (Throwable ignored) {
        }
        try {
            CharSequence d = node.getContentDescription();
            if (d != null) n.description = d.toString();
        } catch (Throwable ignored) {
        }
        try {
            if (Build.VERSION.SDK_INT >= 18) {
                CharSequence id = node.getViewIdResourceName();
                if (id != null) n.viewId = id.toString();
            }
        } catch (Throwable ignored) {
        }
        try {
            CharSequence cls = node.getClassName();
            if (cls != null) n.className = cls.toString();
        } catch (Throwable ignored) {
        }
        out.add(n);

        int count;
        try { count = node.getChildCount(); }
        catch (Throwable t) { return; }
        for (int i = 0; i < count; i++) {
            AccessibilityNodeInfo child = null;
            try { child = node.getChild(i); } catch (Throwable ignored) {}
            walk(child, depth + 1, out, selfPackage);
        }
    }

    private static boolean safeBool(AccessibilityNodeInfo node, boolean fallback, String which) {
        try {
            return "visible".equals(which) ? node.isVisibleToUser() : node.isPassword();
        } catch (Throwable t) {
            return fallback;
        }
    }
}
