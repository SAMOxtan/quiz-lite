package com.samo.quizlite;

import java.util.ArrayList;
import java.util.List;
import java.util.regex.Pattern;
import java.util.regex.PatternSyntaxException;

/**
 * One user-authored screen-reading filter rule. Pure JDK so the whole rules engine is
 * unit-testable in CI (java.util.regex works on the JVM; org.json does not).
 *
 * Types:
 *   TEXT_REGEX   regex against the visible label (text or contentDescription)
 *   EXACT_TEXT   exact label match, trimmed
 *   VIEW_ID      regex against android resource id (com.foo:id/btn_ad)
 *   CLASS_NAME   regex against the widget class (android.widget.TextView ...)
 *   PACKAGE      regex against the node's package (coarse: skip a whole app's widgets)
 *
 * scopePkg empty = all apps; otherwise the rule applies only to that foreground package.
 */
public final class FilterRule {
    public static final String TEXT_REGEX = "text_regex";
    public static final String EXACT_TEXT = "exact_text";
    public static final String VIEW_ID = "view_id";
    public static final String CLASS_NAME = "class_name";
    public static final String PACKAGE = "package";

    public static final String[] TYPES = {TEXT_REGEX, EXACT_TEXT, VIEW_ID, CLASS_NAME, PACKAGE};
    public static final String[] TYPE_LABELS = {"文本正则", "精确文本", "控件 ID", "控件类名", "包名"};
    /** v0.12.12 C3: the editor hint lives WITH the enum it describes.
        A fifth hardcoded array in HybridBridge used to be indexed by
        TYPES.length, so adding a rule type silently produced an
        ArrayIndexOutOfBoundsException in state(). */
    public static final String[] TYPE_HINTS = {
        "匹配界面文字，支持正则表达式",
        "文字完全相同才跳过",
        "按控件资源 ID 匹配（正则）",
        "按控件类名匹配（正则）",
        "按 App 包名匹配（正则）"};

    /** Index-safe: a new rule type without a hint gets a generic one, never a crash. */
    public static String typeHint(String t) {
        // Do NOT normalise: an unknown type must fall through to the generic
        // hint instead of silently borrowing TEXT_REGEX's hint.
        for (int i = 0; i < TYPES.length; i++) {
            if (TYPES[i].equals(t) && i < TYPE_HINTS.length) return TYPE_HINTS[i];
        }
        return "按此类型匹配读屏节点";
    }

    public String id = "";
    public String type = TEXT_REGEX;
    public String scopePkg = "";
    public String pattern = "";
    public String label = "";
    public boolean enabled = true;
    public long createdTs = 0L;

    private transient Pattern compiled;
    private transient boolean compileFailed;

    public static FilterRule create(String type, String scopePkg, String pattern, String label) {
        FilterRule r = new FilterRule();
        r.id = LlmProfile.newId();
        r.type = normaliseType(type);
        r.scopePkg = scopePkg == null ? "" : scopePkg.trim();
        r.pattern = pattern == null ? "" : pattern;
        r.label = label == null ? "" : label.trim();
        r.createdTs = System.currentTimeMillis();
        return r;
    }

    public static String normaliseType(String t) {
        if (t != null) for (String k : TYPES) if (k.equals(t)) return k;
        return TEXT_REGEX;
    }

    public static String typeLabel(String t) {
        String k = normaliseType(t);
        for (int i = 0; i < TYPES.length; i++) if (TYPES[i].equals(k)) return TYPE_LABELS[i];
        return TYPE_LABELS[0];
    }

    /** Returns null when OK, otherwise a Chinese error to show in the editor. */
    public String validate() {
        if (pattern == null || pattern.trim().isEmpty()) return "规则内容不能为空";
        if (TEXT_REGEX.equals(type) || VIEW_ID.equals(type)
                || CLASS_NAME.equals(type) || PACKAGE.equals(type)) {
            try { Pattern.compile(pattern); }
            catch (PatternSyntaxException e) { return "正则表达式不合法：" + e.getDescription(); }
        }
        return null;
    }

    /** Does this rule remove the node? Invalid regex never silently drops content. */
    public boolean matches(ScreenNode n, String foregroundPkg) {
        if (n == null || !enabled) return false;
        String pkg = n.pkg == null || n.pkg.isEmpty()
                ? (foregroundPkg == null ? "" : foregroundPkg) : n.pkg;
        if (!scopePkg.isEmpty() && !scopePkg.equals(pkg)) return false;

        String target;
        switch (type) {
            case EXACT_TEXT:
                return n.label().equals(pattern == null ? "" : pattern.trim());
            case VIEW_ID: target = n.viewId; break;
            case CLASS_NAME: target = n.className; break;
            case PACKAGE: target = pkg; break;
            case TEXT_REGEX:
            default: target = n.label(); break;
        }
        if (target == null) target = "";
        Pattern p = regex();
        if (p == null) return false;   // invalid rule -> keep the node
        return p.matcher(target).find();
    }

    private Pattern regex() {
        if (EXACT_TEXT.equals(type)) return null;
        if (compiled != null || compileFailed) return compiled;
        try { compiled = Pattern.compile(pattern == null ? "" : pattern); }
        catch (PatternSyntaxException e) { compileFailed = true; }
        return compiled;
    }

    /** Escape a literal so a one-click suggestion produces a safe exact regex. */
    public static String quote(String s) {
        return Pattern.quote(s == null ? "" : s);
    }

    public static String shortPkg(String p) {
        if (p == null) return "";
        int i = p.lastIndexOf('.');
        return i > 0 && i < p.length() - 1 ? p.substring(i + 1) : p;
    }

    // ------------------------------------------------------------ storage codec

    private static final char REC = '\u0002';
    private static final char FLD = '\u0001';

    public static String encode(List<FilterRule> rules) {
        if (rules == null || rules.isEmpty()) return "";
        StringBuilder out = new StringBuilder();
        for (FilterRule r : rules) {
            if (r == null) continue;
            if (out.length() > 0) out.append(REC);
            String[] vals = {r.id, r.type, r.scopePkg, r.pattern, r.label,
                    r.enabled ? "1" : "0", String.valueOf(r.createdTs)};
            String[] keys = {"i", "t", "s", "p", "l", "e", "c"};
            for (int j = 0; j < keys.length; j++) {
                if (j > 0) out.append(FLD);
                out.append(keys[j]).append('=').append(ProfileCodec.hex(vals[j]));
            }
        }
        return out.toString();
    }

    public static List<FilterRule> decode(String blob) {
        List<FilterRule> out = new ArrayList<>();
        if (blob == null || blob.trim().isEmpty()) return out;
        for (String rec : blob.split(String.valueOf(REC), -1)) {
            if (rec == null || rec.trim().isEmpty()) continue;
            FilterRule r = new FilterRule();
            boolean any = false;
            for (String f : rec.split(String.valueOf(FLD), -1)) {
                int eq = f.indexOf('=');
                if (eq < 0) continue;
                String v = ProfileCodec.unhex(f.substring(eq + 1));
                if (v == null) continue;
                any = true;
                switch (f.substring(0, eq)) {
                    case "i": r.id = v; break;
                    case "t": r.type = normaliseType(v); break;
                    case "s": r.scopePkg = v; break;
                    case "p": r.pattern = v; break;
                    case "l": r.label = v; break;
                    case "e": r.enabled = "1".equals(v); break;
                    case "c":
                        try { r.createdTs = Long.parseLong(v); } catch (Exception ignored) {}
                        break;
                    default: break;
                }
            }
            if (any && r.id.isEmpty()) r.id = LlmProfile.newId();
            if (any) out.add(r);
        }
        return out;
    }
}
