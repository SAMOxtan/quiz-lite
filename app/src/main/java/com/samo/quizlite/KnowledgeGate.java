package com.samo.quizlite;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;

/**
 * v0.12.21: the SECOND line of defence for disabled knowledge libraries.
 *
 * The index is rebuilt asynchronously after a toggle. During that window the
 * engine can still hold chunks of a library the user just switched off, and
 * MoonseekIndex.search() filters only by facet label -- it has no enabled
 * column. Filtering the returned hits against the CURRENT enabled docId set
 * makes "off" take effect immediately, independent of rebuild timing.
 *
 * Chunk ids are "<docId>:<n>" where docId is "kb<entryId>" (RagChunker.make
 * and MoonseekIndex.rebuild agree on this). Pure JDK: JVM-testable.
 */
public final class KnowledgeGate {
    private KnowledgeGate() {}

    /** "kb12:3" -> "kb12". Ids without a separator are returned unchanged. */
    public static String docIdOf(String chunkId) {
        if (chunkId == null) return "";
        int i = chunkId.indexOf(':');
        return i < 0 ? chunkId : chunkId.substring(0, i);
    }

    /** Keep ONLY hits whose owning library is currently enabled. */
    public static List<RagHit> keepEnabled(List<RagHit> hits, Set<String> enabledDocIds) {
        List<RagHit> out = new ArrayList<>();
        if (hits == null || enabledDocIds == null || enabledDocIds.isEmpty()) return out;
        for (RagHit h : hits) {
            if (h == null) continue;
            if (enabledDocIds.contains(docIdOf(h.id))) out.add(h);
        }
        return out;
    }
}
