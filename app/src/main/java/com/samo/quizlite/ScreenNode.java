package com.samo.quizlite;

/**
 * A single visible accessibility node, flattened into pure data.
 *
 * ScreenReader converts AccessibilityNodeInfo -> ScreenNode; everything after that
 * (filtering, de-duplication, repeated-node statistics, prompt building) is plain JDK
 * and therefore unit-testable on the JVM without android.jar stubs.
 */
public final class ScreenNode {
    public String pkg = "";
    public String viewId = "";
    public String className = "";
    public String text = "";
    public String description = "";
    public boolean visible = true;
    public boolean password = false;

    public ScreenNode() {}

    public static ScreenNode of(String pkg, String viewId, String className,
                                String text, String description) {
        ScreenNode n = new ScreenNode();
        n.pkg = s(pkg);
        n.viewId = s(viewId);
        n.className = s(className);
        n.text = s(text);
        n.description = s(description);
        return n;
    }

    /** What would actually be put into the prompt: text first, then contentDescription. */
    public String label() {
        String t = text == null ? "" : text.trim();
        if (!t.isEmpty()) return t;
        String d = description == null ? "" : description.trim();
        return d;
    }

    public boolean hasLabel() { return !label().isEmpty(); }

    /**
     * Identity used for "this same control appears every time" statistics.
     * Prefer the resource id (stable across content changes); otherwise fall back to
     * class + normalised label so id-less buttons can still be suggested.
     */
    public String controlKey() {
        String id = viewId == null ? "" : viewId.trim();
        if (!id.isEmpty()) return "id:" + id;
        String cls = className == null ? "" : className.trim();
        String lab = label();
        if (lab.length() > 40) lab = lab.substring(0, 40);
        return "cls:" + cls + "|" + lab;
    }

    private static String s(String v) { return v == null ? "" : v; }
}
