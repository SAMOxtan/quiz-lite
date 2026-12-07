package com.samo.quizlite;

import java.nio.charset.Charset;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * JVM-unit-test adapter for XmlEvents. ZERO dependencies, pure JDK.
 *
 * Background: Android Gradle Plugin puts android.jar on the unit-test bootclasspath,
 * which hides javax.xml.stream -- a StAX adapter compiles locally but fails in CI.
 * This is a deliberately small TEST DOUBLE: it turns an XML string into the exact
 * event stream a real parser would emit (entities decoded, CDATA kept verbatim,
 * comments skipped, self-closing tags expanded to START+END, DOCTYPE rejected).
 *
 * The production parser is AndroidXmlEvents (android.util.Xml.newPullParser), a real
 * platform XML parser. This class only lets the OOXML state machine be tested on the JVM
 * without pulling any jar into the test classpath.
 */
public final class TestXmlEvents implements XmlEvents {

    public static final Factory FACTORY = new Factory() {
        @Override public XmlEvents open(byte[] xml) throws Exception {
            return new TestXmlEvents(xml);
        }
    };

    private static final class Ev {
        int type;
        String tag = "";
        String text = "";
        Map<String, String> attrs = new LinkedHashMap<>();
    }

    private final List<Ev> events;
    private int cursor = -1;
    private Ev current = new Ev();

    private TestXmlEvents(byte[] xml) {
        events = tokenize(new String(xml, Charset.forName("UTF-8")));
    }

    @Override public int next() {
        cursor++;
        if (cursor >= events.size()) {
            current = new Ev();
            return END_DOCUMENT;
        }
        current = events.get(cursor);
        return current.type;
    }

    @Override public String tagName() { return current.tag; }

    @Override public String attr(String localName) {
        String v = current.attrs.get(localName);
        return v == null ? "" : v;
    }

    @Override public String text() { return current.text; }

    @Override public void close() {}

    // ------------------------------------------------------------------ tokenizer

    private static List<Ev> tokenize(String s) {
        List<Ev> out = new ArrayList<>();
        int i = 0, n = s.length();
        while (i < n) {
            if (s.startsWith("<!--", i)) {
                int end = s.indexOf("-->", i + 4);
                i = end < 0 ? n : end + 3;
                continue;
            }
            if (s.startsWith("<![CDATA[", i)) {
                int end = s.indexOf("]]>", i + 9);
                String raw = end < 0 ? s.substring(i + 9) : s.substring(i + 9, end);
                addText(out, raw);           // CDATA content is already literal, no entity decode
                i = end < 0 ? n : end + 3;
                continue;
            }
            if (s.startsWith("<?", i)) {
                int end = s.indexOf("?>", i + 2);
                i = end < 0 ? n : end + 2;
                continue;
            }
            if (s.startsWith("<!", i)) {
                // DOCTYPE / internal DTD subset: refuse, same as the production parser.
                throw new SecurityException("DOCTYPE 声明被拒绝（防止 XXE）");
            }
            if (s.charAt(i) == '<') {
                int end = findTagEnd(s, i + 1);
                if (end < 0) break;
                String inner = s.substring(i + 1, end).trim();
                i = end + 1;
                if (inner.isEmpty()) continue;
                if (inner.startsWith("/")) {
                    Ev e = new Ev(); e.type = END_TAG; e.tag = strip(inner.substring(1).trim());
                    out.add(e);
                } else {
                    boolean selfClosing = inner.endsWith("/");
                    if (selfClosing) inner = inner.substring(0, inner.length() - 1).trim();
                    Ev e = new Ev();
                    e.type = START_TAG;
                    parseStart(inner, e);
                    out.add(e);
                    if (selfClosing) {
                        Ev close = new Ev(); close.type = END_TAG; close.tag = e.tag;
                        out.add(close);
                    }
                }
                continue;
            }
            int next = s.indexOf('<', i);
            if (next < 0) next = n;
            addText(out, decodeEntities(s.substring(i, next)));
            i = next;
        }
        return out;
    }

    /** Find the '>' that closes a tag, ignoring '>' inside quoted attribute values. */
    private static int findTagEnd(String s, int from) {
        char quote = 0;
        for (int i = from; i < s.length(); i++) {
            char c = s.charAt(i);
            if (quote != 0) {
                if (c == quote) quote = 0;
            } else if (c == '"' || c == '\'') {
                quote = c;
            } else if (c == '>') {
                return i;
            }
        }
        return -1;
    }

    private static void parseStart(String inner, Ev e) {
        int p = 0, n = inner.length();
        while (p < n && !isSpace(inner.charAt(p)) && inner.charAt(p) != '/') p++;
        e.tag = strip(inner.substring(0, p));
        while (p < n) {
            while (p < n && (isSpace(inner.charAt(p)) || inner.charAt(p) == '/')) p++;
            int start = p;
            while (p < n && !isSpace(inner.charAt(p)) && inner.charAt(p) != '='
                    && inner.charAt(p) != '/') p++;
            if (start == p) { p++; continue; }
            String key = strip(inner.substring(start, p));
            while (p < n && isSpace(inner.charAt(p))) p++;
            String value = "";
            if (p < n && inner.charAt(p) == '=') {
                p++;
                while (p < n && isSpace(inner.charAt(p))) p++;
                if (p < n && (inner.charAt(p) == '"' || inner.charAt(p) == '\'')) {
                    char q = inner.charAt(p++);
                    int vs = p;
                    while (p < n && inner.charAt(p) != q) p++;
                    value = decodeEntities(inner.substring(vs, p));
                    if (p < n) p++;
                } else {
                    int vs = p;
                    while (p < n && !isSpace(inner.charAt(p)) && inner.charAt(p) != '/') p++;
                    value = decodeEntities(inner.substring(vs, p));
                }
            }
            e.attrs.put(key, value);
        }
    }

    private static void addText(List<Ev> out, String text) {
        if (text.isEmpty()) return;
        // Merge adjacent TEXT events, like IS_COALESCING on a real parser.
        if (!out.isEmpty() && out.get(out.size() - 1).type == TEXT) {
            out.get(out.size() - 1).text += text;
            return;
        }
        Ev e = new Ev(); e.type = TEXT; e.text = text;
        out.add(e);
    }

    private static String decodeEntities(String s) {
        if (s.indexOf('&') < 0) return s;
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c != '&') { b.append(c); continue; }
            int semi = s.indexOf(';', i + 1);
            if (semi < 0 || semi - i > 12) { b.append(c); continue; }
            String ent = s.substring(i + 1, semi);
            String decoded = null;
            if (ent.equals("amp")) decoded = "&";
            else if (ent.equals("lt")) decoded = "<";
            else if (ent.equals("gt")) decoded = ">";
            else if (ent.equals("quot")) decoded = "\"";
            else if (ent.equals("apos")) decoded = "'";
            else if (ent.startsWith("#")) {
                try {
                    String num = ent.substring(1);
                    int cp = num.startsWith("x") || num.startsWith("X")
                            ? Integer.parseInt(num.substring(1), 16)
                            : Integer.parseInt(num, 10);
                    decoded = new String(Character.toChars(cp));
                } catch (Throwable ignored) {}
            }
            if (decoded == null) { b.append(c); continue; }
            b.append(decoded);
            i = semi;
        }
        return b.toString();
    }

    private static boolean isSpace(char c) {
        return c == ' ' || c == '\t' || c == '\n' || c == '\r';
    }

    private static String strip(String name) {
        int i = name.lastIndexOf(':');
        return i >= 0 ? name.substring(i + 1) : name;
    }
}
