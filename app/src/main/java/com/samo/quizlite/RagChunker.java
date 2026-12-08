package com.samo.quizlite;

import java.util.ArrayList;
import java.util.List;

/**
 * Splits a parsed document into overlapping retrieval chunks.
 *
 * This is the ONLY text-preparation step left on the Java side. Retrieval
 * itself (tokenisation, CJK bigrams, BM25, facet filtering, ranking,
 * snapshots) is 100% moonseek WasmGC -- there is deliberately no Java
 * search implementation here.
 *
 * Pure Java: no Android, no third-party deps, unit-testable on the JVM.
 */
public final class RagChunker {
    public static final int DEFAULT_SIZE = 512;
    public static final int DEFAULT_OVERLAP = 80;
    /** One runaway 20 MB document must not drown the index with tens of thousands of chunks. */
    public static final int MAX_CHUNKS_PER_DOC = 2000;
    public static final int MAX_DOCS = 30;

    private RagChunker() {}

    public static class Chunk {
        public String id = "";       // "<docId>:<n>"
        public String title = "";    // source name + heading breadcrumb (weight 3)
        public String body = "";     // chunk text (weight 1)
        public String source = "";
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

    /**
     * @param docId  stable id of the source knowledge base row
     * @param source human-readable source name (shown as citation)
     * @param text   already-parsed plain text
     */
    public static List<Chunk> split(String docId, String source, String text,
                                    int size, int overlap) {
        List<Chunk> out = new ArrayList<>();
        if (text == null || text.trim().isEmpty()) return out;
        int cap = size <= 0 ? DEFAULT_SIZE : Math.max(120, size);
        int ov = overlap < 0 ? 0 : Math.min(overlap, cap / 3);
        String src = source == null ? "" : source.trim();

        List<String> lines = new ArrayList<>();
        for (String raw : text.split("\\r?\\n")) {
            String l = clean(raw);
            if (!l.isEmpty()) lines.add(l);
        }
        if (lines.isEmpty()) return out;

        StringBuilder buf = new StringBuilder();
        String breadcrumb = "";
        for (String line : lines) {
            if (looksLikeHeading(line)) {
                breadcrumb = line.replaceAll("^#+\\s*", "");
            }
            if (buf.length() + line.length() + 1 > cap && buf.length() > 0) {
                out.add(make(docId, src, breadcrumb, buf.toString(), out.size(), ov));
                if (out.size() >= MAX_CHUNKS_PER_DOC) break;
                // Keep an overlap tail so a sentence straddling two chunks is still findable.
                String tail = buf.length() > ov
                        ? buf.substring(buf.length() - ov) : buf.toString();
                buf.setLength(0);
                buf.append(tail);
            }
            if (buf.length() > 0) buf.append('\n');
            buf.append(line);
        }
        if (buf.length() > 0 && out.size() < MAX_CHUNKS_PER_DOC) {
            out.add(make(docId, src, breadcrumb, buf.toString(), out.size(), 0));
        }
        return out;
    }

    private static Chunk make(String docId, String src, String breadcrumb,
                              String body, int n, @SuppressWarnings("unused") int overlap) {
        Chunk c = new Chunk();
        c.id = docId + ":" + n;
        c.source = src;
        c.title = breadcrumb.isEmpty() ? src : (src + " · " + breadcrumb);
        c.body = body.trim();
        return c;
    }

    /** Total chunks across all docs, used for the import progress line. */
    public static int total(List<List<Chunk>> groups) {
        int n = 0;
        if (groups != null) for (List<Chunk> g : groups) n += g.size();
        return n;
    }
}
