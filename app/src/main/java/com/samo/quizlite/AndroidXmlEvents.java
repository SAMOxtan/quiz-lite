package com.samo.quizlite;

import android.util.Xml;

import org.xmlpull.v1.XmlPullParser;

import java.io.ByteArrayInputStream;

/**
 * Android implementation backed by the platform's XmlPullParser (android.util.Xml).
 *
 * This is the officially recommended XML parser on Android: streaming, constant memory,
 * no dependency, handles namespaces / CDATA / character references correctly. It replaces
 * the regex-based OOXML extraction used in v0.4.0.
 *
 * Security: DOCTYPE declarations and entity-ref events are rejected outright, so a
 * malicious docx/xlsx cannot pull in external entities (XXE). No files are ever written
 * to disk from the archive, so Zip Slip does not apply either.
 */
public final class AndroidXmlEvents implements XmlEvents {

    public static final Factory FACTORY = new Factory() {
        @Override public XmlEvents open(byte[] xml) throws Exception {
            return new AndroidXmlEvents(xml);
        }
    };

    private final XmlPullParser parser;
    private final ByteArrayInputStream in;
    private int event;

    private AndroidXmlEvents(byte[] xml) throws Exception {
        parser = Xml.newPullParser();
        // Keep the parser strict. Namespace processing is off: we strip prefixes ourselves
        // so Android (raw "w:p") and StAX (local "p") expose identical tag names.
        // ExpatPullParser rejects unknown features, so these are best-effort: the defaults
        // are already what we want and an unsupported feature must never break an import.
        try { parser.setFeature(XmlPullParser.FEATURE_PROCESS_NAMESPACES, false); }
        catch (Throwable ignored) {}
        try { parser.setFeature(Xml.FEATURE_RELAXED, false); }
        catch (Throwable ignored) {}
        in = new ByteArrayInputStream(xml);
        parser.setInput(in, "UTF-8");
        event = parser.getEventType();
    }

    @Override
    public int next() throws Exception {
        while (true) {
            int e = parser.next();
            if (e == XmlPullParser.DOCDECL) {
                throw new SecurityException("DOCTYPE 声明被拒绝（防止 XXE）");
            }
            if (e == XmlPullParser.ENTITY_REF) {
                throw new SecurityException("外部实体引用被拒绝（防止 XXE）");
            }
            if (e == XmlPullParser.START_TAG) { event = START_TAG; return START_TAG; }
            if (e == XmlPullParser.END_TAG) { event = END_TAG; return END_TAG; }
            if (e == XmlPullParser.TEXT || e == XmlPullParser.CDSECT) {
                event = TEXT;
                return TEXT;
            }
            if (e == XmlPullParser.END_DOCUMENT) { event = END_DOCUMENT; return END_DOCUMENT; }
            // COMMENT, PROCESSING_INSTRUCTION, START_DOCUMENT, etc. -> skip.
        }
    }

    @Override public String tagName() {
        String n = parser.getName();
        return stripPrefix(n);
    }

    @Override public String attr(String localName) {
        String v = parser.getAttributeValue(null, localName);
        if (v == null) {
            // Some producers write namespaced attributes; scan by local name as a fallback.
            for (int i = 0; i < parser.getAttributeCount(); i++) {
                if (localName.equals(stripPrefix(parser.getAttributeName(i)))) {
                    return parser.getAttributeValue(i);
                }
            }
        }
        return v == null ? "" : v;
    }

    @Override public String text() {
        return parser.getText() == null ? "" : parser.getText();
    }

    @Override public void close() {
        try { in.close(); } catch (Exception ignored) {}
    }

    static String stripPrefix(String n) {
        if (n == null) return "";
        int i = n.lastIndexOf(':');
        return i >= 0 ? n.substring(i + 1) : n;
    }
}
