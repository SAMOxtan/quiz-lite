package com.samo.quizlite;

import java.io.BufferedReader;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Iterator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.function.Consumer;

/**
 * Splits a parsed document into overlapping retrieval chunks.
 *
 * This is the ONLY text-preparation step left on the Java side. Retrieval
 * itself (tokenisation, CJK bigrams, BM25, facet filtering, ranking,
 * snapshots) is 100% moonseek WasmGC -- there is deliberately no Java
 * search implementation here.
 *
 * v0.10.1:
 *  - Breadcrumbs now record EVERY heading a chunk covers (max 2) instead of
 *    only the last one, and a heading equal to the file name is not repeated
 *    ("手册.docx · 手册.docx" -> "手册.docx").
 *  - A streaming entry point feeds chunks to a sink, so a multi-megabyte
 *    document is indexed with constant memory instead of building one huge
 *    String plus a List of every line.
 *
 * Pure Java: no Android, no third-party deps, unit-testable on the JVM.
 */
public final class RagChunker {
    public static final int DEFAULT_SIZE = 512;
    public static final int DEFAULT_OVERLAP = 80;
    /**
     * Guard against a genuinely runaway document, but high enough that a
     * multi-megabyte source is indexed IN FULL: 10000 x 512 chars ~= 5 million
     * characters (~15 MB of Chinese plain text). A 20 MB docx/pdf yields far
     * less text than its file size because most bytes are markup/fonts/images.
     */
    public static final int MAX_CHUNKS_PER_DOC = 10000;
    public static final int MAX_DOCS = 30;

    private RagChunker() {}

    public static class Chunk {
        public String id = "";       // "<docId>:<n>"
        public String title = "";    // source name + heading breadcrumb (weight 3)
        public String body = "";     // chunk text (weight 1)
        public String source = "";
    }

    /** Outcome of a streaming split. `truncated` makes a silently cut document visible. */
    public static final class Stats {
        public int chunks;
        public boolean truncated;
    }

    /** A line that looks like a heading becomes the breadcrumb for following chunks. */
    private static boolean looksLikeHeading(String line) {
        if (line.isEmpty() || line.length() > 60) return false;
        if (line.startsWith("#")) return true;
        if (line.matches("^[一二三四五六七八九十]+[、.．].*")) return true;
        if (line.matches("^第[0-9一二三四五六七八九十百]+[章节部分篇].*")) return true;
        if (line.matches("^[0-9]+(\\.[0-9]+)*[、.．\\s]+.*")) return true;
        // "第 N 行：表头: 值" lines produced by DocumentParser are table rows, never headings.
        return false;
    }

    private static String clean(String line) {
        return line.replace('\u00A0', ' ').replaceAll("[ \\t]+", " ").trim();
    }

    private static String headingText(String line) {
        return line.replaceAll("^#+\\s*", "").trim();
    }

    /** Strip a filename extension for duplicate-heading detection. */
    private static String stem(String s) {
        if (s == null) return "";
        int dot = s.lastIndexOf('.');
        return dot > 0 ? s.substring(0, dot).trim() : s.trim();
    }

    /**
     * Build a citation title from the source name and the headings this chunk
     * actually covers. Duplicate / file-name-equal headings are dropped.
     */
    static String title(String source, List<String> headings) {
        String src = source == null ? "" : source.trim();
        String base = stem(src).toLowerCase();
        List<String> kept = new ArrayList<>();
        Set<String> seen = new LinkedHashSet<>();
        for (String h : headings) {
            if (h == null) continue;
            String t = h.trim();
            if (t.isEmpty()) continue;
            String k = t.toLowerCase();
            // "手册.docx" + "# 手册" is the same label twice.
            if (!base.isEmpty() && (k.equals(base) || k.equals(src.toLowerCase()))) continue;
            if (base.contains(k) || k.contains(base) && !base.isEmpty()) continue;
            if (!seen.add(k)) continue;
            kept.add(t);
            if (kept.size() >= 2) break;
        }
        if (kept.isEmpty()) return src;
        // More than two headings in one chunk: keep first + last so the
        // citation describes the span, not just its opening section.
        if (headings.size() > 2) {
            String first = kept.get(0);
            String last = null;
            for (int i = headings.size() - 1; i >= 0 && last == null; i--) {
                String t = headings.get(i).trim().toLowerCase();
                if (!base.isEmpty() && (t.equals(base) || base.contains(t) || t.contains(base))) continue;
                if (t.equals(first.toLowerCase())) continue;
                last = headings.get(i).trim();
            }
            if (last != null && kept.size() > 1) kept = new ArrayList<>(Arrays.asList(first, last));
        }
        return src.isEmpty() ? String.join(" · ", kept) : src + " · " + String.join(" · ", kept);
    }

    // ------------------------------------------------------------------ core

    /**
     * Shared engine for both the in-memory and streaming entry points.
     * Lines are consumed lazily; chunks are handed to the sink immediately.
     */
    private static Stats feed(String docId, String source, Iterator<String> rawLines,
                              int cap, int ov, Consumer<Chunk> sink) {
        Stats st = new Stats();
        StringBuilder buf = new StringBuilder();
        List<String> headings = new ArrayList<>();
        String carry = "";           // last heading, kept across an overlap boundary
        int n = 0;

        while (rawLines.hasNext() && n < MAX_CHUNKS_PER_DOC) {
            String line = clean(rawLines.next());
            if (line.isEmpty()) continue;
            if (looksLikeHeading(line)) {
                headings.add(headingText(line));
                carry = headingText(line);
            }
            if (buf.length() + line.length() + 1 > cap && buf.length() > 0) {
                sink.accept(make(docId, source, headings, buf.toString(), n++));
                String tail = buf.length() > ov
                        ? buf.substring(buf.length() - ov) : buf.toString();
                buf.setLength(0);
                buf.append(tail);
                // The overlap tail still belongs to the last heading.
                headings.clear();
                if (!carry.isEmpty()) headings.add(carry);
            }
            if (buf.length() > 0) buf.append('\n');
            buf.append(line);
        }
        if (buf.length() > 0 && n < MAX_CHUNKS_PER_DOC) {
            sink.accept(make(docId, source, headings, buf.toString(), n++));
        }
        st.chunks = n;
        // If lines remain, we stopped at MAX_CHUNKS_PER_DOC rather than EOF.
        st.truncated = rawLines.hasNext();
        return st;
    }

    private static Chunk make(String docId, String src, List<String> breadcrumb,
                              String body, int n) {
        Chunk c = new Chunk();
        c.id = docId + ":" + n;
        c.source = src == null ? "" : src.trim();
        c.title = title(c.source, breadcrumb);
        c.body = body.trim();
        return c;
    }

    // ------------------------------------------------------------------ API

    /** @param text already-parsed plain text (kept for JVM tests and small docs). */
    public static List<Chunk> split(String docId, String source, String text,
                                    int size, int overlap) {
        List<Chunk> out = new ArrayList<>();
        if (text == null || text.trim().isEmpty()) return out;
        int cap = size <= 0 ? DEFAULT_SIZE : Math.max(120, size);
        int ov = overlap < 0 ? 0 : Math.min(overlap, cap / 3);
        String src = source == null ? "" : source.trim();
        Iterator<String> lines = Arrays.asList(text.split("\\r?\\n")).iterator();
        feed(docId, src, lines, cap, ov, out::add);
        return out;
    }

    /**
     * Stream a large document without materialising it. Used by the indexer
     * for knowledge bases whose full text lives in a private file rather than
     * the SQLite preview column.
     *
     * @return number of chunks emitted (capped at MAX_CHUNKS_PER_DOC)
     */
    public static int splitStream(String docId, String source, BufferedReader reader,
                                  int size, int overlap, Consumer<Chunk> sink)
            throws IOException {
        return splitStreamWithStats(docId, source, reader, size, overlap, sink).chunks;
    }

    /** Streaming split that reports whether MAX_CHUNKS_PER_DOC cut the document. */
    public static Stats splitStreamWithStats(String docId, String source,
                                             BufferedReader reader,
                                             int size, int overlap,
                                             Consumer<Chunk> sink) throws IOException {
        return splitStreamWithStats(docId, source, readerIterator(reader), size, overlap, sink);
    }

    private static Stats splitStreamWithStats(String docId, String source,
                                              Iterator<String> lines,
                                              int size, int overlap,
                                              Consumer<Chunk> sink) throws IOException {
        int cap = size <= 0 ? DEFAULT_SIZE : Math.max(120, size);
        int ov = overlap < 0 ? 0 : Math.min(overlap, cap / 3);
        String src = source == null ? "" : source.trim();
        try {
            return feed(docId, src, lines, cap, ov, sink);
        } catch (java.io.UncheckedIOException e) {
            throw e.getCause();
        }
    }

    private static Iterator<String> readerIterator(BufferedReader reader) {
        return new Iterator<String>() {
            private String next;
            private boolean primed;

            private void prime() {
                if (primed) return;
                primed = true;
                try { next = reader.readLine(); }
                catch (IOException e) { throw new java.io.UncheckedIOException(e); }
            }

            @Override public boolean hasNext() { prime(); return next != null; }

            @Override public String next() {
                prime();
                if (next == null) throw new java.util.NoSuchElementException();
                String v = next;
                primed = false;
                return v;
            }
        };
    }

    /** Total chunks across all docs, used for the import progress line. */
    public static int total(List<List<Chunk>> groups) {
        int n = 0;
        if (groups != null) for (List<Chunk> g : groups) n += g.size();
        return n;
    }
}
