package com.samo.quizlite;

import android.view.accessibility.AccessibilityNodeInfo;

import java.util.ArrayList;
import java.util.List;

/**
 * Reads the *current foreground* screen through the accessibility service.
 * No virtual display, no screenshot guessing -- just visible text of the window the user sees.
 */
public final class ScreenReader {
    private static final int MAX_DEPTH = 25;

    private ScreenReader() {}

    public static class ScreenText {
        public final String packageName;
        public final String text;
        public final int nodeCount;
        public final boolean truncated;

        ScreenText(String packageName, String text, int nodeCount, boolean truncated) {
            this.packageName = packageName;
            this.text = text;
            this.nodeCount = nodeCount;
            this.truncated = truncated;
        }
    }

    public static ScreenText read(QuizAccessibilityService service, int maxChars, String selfPackage) {
        List<String> labels = new ArrayList<>();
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
            walk(root, 0, labels, selfPackage);
        }
        String text = TextAggregator.build(labels, maxChars);
        return new ScreenText(foreground, text, labels.size(), text.endsWith("[界面文字过长，已截断]"));
    }

    private static void walk(AccessibilityNodeInfo node, int depth,
                             List<String> out, String selfPackage) {
        if (node == null || depth > MAX_DEPTH) return;
        try {
            // Our own overlay window must never become part of the "question".
            CharSequence pkg = node.getPackageName();
            if (selfPackage != null && pkg != null && selfPackage.equals(pkg.toString())) return;
        } catch (Throwable ignored) {
        }

        boolean visible = safeBool(node, false, "visible");
        // If we cannot read the flag, assume a password field and skip it.
        boolean password = safeBool(node, true, "password");
        if (visible && !password) {
            String label = null;
            try {
                CharSequence t = node.getText();
                if (t != null && t.toString().trim().length() > 0) label = t.toString();
            } catch (Throwable ignored) {
            }
            if (label == null) {
                try {
                    CharSequence d = node.getContentDescription();
                    if (d != null && d.toString().trim().length() > 0) label = d.toString();
                } catch (Throwable ignored) {
                }
            }
            if (label != null) out.add(label.trim());
        }

        int count;
        try {
            count = node.getChildCount();
        } catch (Throwable t) {
            return;
        }
        for (int i = 0; i < count; i++) {
            AccessibilityNodeInfo child = null;
            try {
                child = node.getChild(i);
            } catch (Throwable ignored) {
            }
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
