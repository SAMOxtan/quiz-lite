package com.samo.quizlite;

/**
 * Minimal pull-style XML event surface, kept as a pure JDK interface so the OOXML reader
 * can use Android's platform parser in the app and a real StAX parser in JVM unit tests,
 * without ever putting org.xmlpull / android.util.Xml into the pure-Java parser class.
 *
 * Implementations MUST be a real XML parser and MUST reject DOCTYPE / external entities:
 * OOXML parts are user-supplied, untrusted files. This is the XXE boundary.
 */
public interface XmlEvents extends AutoCloseable {

    int START_TAG = 1;
    int END_TAG = 2;
    int TEXT = 3;
    int END_DOCUMENT = 4;

    /** Advance to the next interesting event. Whitespace/processing noise is skipped. */
    int next() throws Exception;

    /** Local tag name, namespace prefix stripped (e.g. "w:p" -> "p"). */
    String tagName();

    /** Attribute value by local name; null/"" when absent. */
    String attr(String localName);

    /** Text of the current TEXT event, with entities/CDATA already decoded by the parser. */
    String text();

    @Override void close() throws Exception;

    interface Factory {
        /** @param xml UTF-8 encoded XML bytes */
        XmlEvents open(byte[] xml) throws Exception;
    }
}
