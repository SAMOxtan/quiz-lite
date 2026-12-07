package com.samo.quizlite;

import javax.xml.stream.XMLInputFactory;
import javax.xml.stream.XMLStreamConstants;
import javax.xml.stream.XMLStreamReader;

import java.io.ByteArrayInputStream;

/**
 * JVM test adapter: JDK built-in StAX, a real XML parser, zero test dependencies.
 *
 * Mirrors AndroidXmlEvents semantics exactly (local tag names, DOCTYPE rejection,
 * entity decoding already done by the parser), so the OOXML reader is tested against
 * the same behaviour it gets on a real device -- CDATA, numeric character references,
 * attributes containing '>', self-closing tags, comments with fake tags, etc.
 */
public final class StaxXmlEvents implements XmlEvents {

    public static final Factory FACTORY = new Factory() {
        @Override public XmlEvents open(byte[] xml) throws Exception {
            return new StaxXmlEvents(xml);
        }
    };

    private final XMLStreamReader reader;
    private final ByteArrayInputStream in;

    private StaxXmlEvents(byte[] xml) throws Exception {
        XMLInputFactory f = XMLInputFactory.newInstance();
        // OWASP XXE guidance: no DTD, no external entities, no external resolver.
        f.setProperty(XMLInputFactory.SUPPORT_DTD, false);
        f.setProperty(XMLInputFactory.IS_SUPPORTING_EXTERNAL_ENTITIES, false);
        try { f.setProperty(XMLInputFactory.IS_COALESCING, true); }
        catch (Throwable ignored) {}   // optional on some StAX implementations
        in = new ByteArrayInputStream(xml);
        try {
            reader = f.createXMLStreamReader(in, "UTF-8");
        } catch (Exception e) {
            in.close();
            throw e;
        }
    }

    @Override
    public int next() throws Exception {
        while (reader.hasNext()) {
            int e = reader.next();
            if (e == XMLStreamConstants.DTD) {
                throw new SecurityException("DOCTYPE 声明被拒绝（防止 XXE）");
            }
            if (e == XMLStreamConstants.ENTITY_REFERENCE) {
                throw new SecurityException("外部实体引用被拒绝（防止 XXE）");
            }
            if (e == XMLStreamConstants.START_ELEMENT) return START_TAG;
            if (e == XMLStreamConstants.END_ELEMENT) return END_TAG;
            if (e == XMLStreamConstants.CHARACTERS
                    || e == XMLStreamConstants.CDATA
                    || e == XMLStreamConstants.SPACE) return TEXT;
            if (e == XMLStreamConstants.END_DOCUMENT) return END_DOCUMENT;
        }
        return END_DOCUMENT;
    }

    @Override public String tagName() {
        return strip(reader.getLocalName());
    }

    @Override public String attr(String localName) {
        String v = reader.getAttributeValue(null, localName);
        if (v == null) {
            for (int i = 0; i < reader.getAttributeCount(); i++) {
                if (localName.equals(strip(reader.getAttributeName(i).getLocalPart()))) {
                    return reader.getAttributeValue(i);
                }
            }
        }
        return v == null ? "" : v;
    }

    @Override public String text() {
        return reader.getText() == null ? "" : reader.getText();
    }

    @Override public void close() throws Exception {
        try { reader.close(); } finally { in.close(); }
    }

    private static String strip(String n) {
        if (n == null) return "";
        int i = n.lastIndexOf(':');
        return i >= 0 ? n.substring(i + 1) : n;
    }
}
