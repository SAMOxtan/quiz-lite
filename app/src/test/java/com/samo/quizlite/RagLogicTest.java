package com.samo.quizlite;

import org.junit.Test;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

import static org.junit.Assert.*;

/** Pure-JVM coverage of the layer AROUND the moonseek engine (no Android, no wasm). */
public class RagLogicTest {

    // ---------------------------------------------------------------- labels

    @Test
    public void labelsFor_splitsMixedSeparatorsAndKeepsOrder() {
        List<String> l = new ArrayList<>(RagLabels.labelsFor("com.a, com.b.\n*  com.a"));
        assertEquals(Arrays.asList("com.a", "com.b.", "*"), l);
    }

    @Test
    public void candidatesFor_expandsDotPrefixesThenGlobal() {
        List<String> c = RagLabels.candidatesFor("com.tencent.mm");
        assertEquals("com.tencent.mm", c.get(0));
        assertEquals("com.tencent.", c.get(1));
        assertEquals("com.", c.get(2));
        assertEquals("*", c.get(c.size() - 1));
    }

    @Test
    public void candidatesFor_handlesNullAndEmpty() {
        assertEquals(Arrays.asList("*"), RagLabels.candidatesFor(null));
        assertEquals(Arrays.asList("*"), RagLabels.candidatesFor("  "));
    }

    @Test
    public void quotaFor_favoursSpecificOverGlobal() {
        assertTrue(RagLabels.quotaFor(0, 4) >= RagLabels.quotaFor(3, 4));
        assertEquals(2, RagLabels.quotaFor(3, 4));
    }

    // ---------------------------------------------------------------- chunker

    @Test
    public void chunker_emptyTextProducesNothing() {
        assertTrue(RagChunker.split("kb1", "src", "  \n \n", 200, 30).isEmpty());
        assertTrue(RagChunker.split("kb1", "src", null, 200, 30).isEmpty());
    }

    @Test
    public void chunker_shortTextIsOneChunkWithSourceInTitle() {
        List<RagChunker.Chunk> c = RagChunker.split("kb1", "我的笔记", "实践是检验真理的唯一标准", 512, 80);
        assertEquals(1, c.size());
        assertEquals("kb1:0", c.get(0).id);
        assertTrue(c.get(0).title.contains("我的笔记"));
        assertEquals("我的笔记", c.get(0).source);
    }

    @Test
    public void chunker_longTextSplitsWithOverlap() {
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < 40; i++) b.append("第").append(i).append("行：知识点内容ABCDEFGHIJKLMNOPQRSTUVWXYZ\n");
        List<RagChunker.Chunk> c = RagChunker.split("kb9", "大文档", b.toString(), 200, 40);
        assertTrue("expected multiple chunks, got " + c.size(), c.size() > 3);
        assertEquals("kb9:0", c.get(0).id);
        for (RagChunker.Chunk ch : c) {
            assertFalse(ch.body.isEmpty());
            assertTrue(ch.id.startsWith("kb9:"));
        }
        // Overlap keeps the boundary text in two chunks rather than losing it.
        String tail = c.get(0).body.substring(Math.max(0, c.get(0).body.length() - 12));
        assertTrue("overlap tail should survive into the next chunk",
                tail.isEmpty() || c.get(1).body.contains(tail));
    }

    @Test
    public void chunker_capsRunawayDocument() {
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < 6000; i++) b.append("这是第").append(i).append("行内容\n");
        List<RagChunker.Chunk> c = RagChunker.split("kbX", "巨型", b.toString(), 120, 20);
        assertTrue(c.size() <= RagChunker.MAX_CHUNKS_PER_DOC);
    }

    @Test
    public void chunker_headingBecomesBreadcrumb() {
        String text = "# 第一章 唯物论\n实践是认识的基础\n认识对实践有反作用";
        List<RagChunker.Chunk> c = RagChunker.split("kb2", "政治", text, 512, 80);
        assertTrue(c.get(0).title.contains("第一章 唯物论"));
    }

    // ---------------------------------------------------------------- query

    @Test
    public void sanitize_removesQuerySyntaxAndPunctuation() {
        String s = RagQuery.sanitize("A: (B OR C)* ~ \"题目\"？#1");
        assertFalse(s.contains(":"));
        assertFalse(s.contains("("));
        assertFalse(s.contains("*"));
        assertFalse(s.contains("~"));
        assertFalse(s.contains("\""));
        assertTrue(s.contains("题目"));
    }

    @Test
    public void build_emitsSyntaxSafeOrQuery() {
        String q = RagQuery.build("下列关于实践的说法正确的是？\nA. 实践是检验真理的唯一标准\nB. 认识先于实践");
        assertFalse(q.isEmpty());
        assertTrue(q.contains(" OR "));
        assertFalse(q.contains("*"));
        assertFalse(q.contains("("));
        assertFalse(q.contains(":"));
        assertFalse(q.contains("~"));
        assertTrue(q.length() <= RagQuery.MAX_QUERY_CHARS + 40);
    }

    @Test
    public void build_usesCjkBigramsAlignedWithEngineTokenizer() {
        String q = RagQuery.build("实践是检验真理的唯一标准");
        assertTrue(q.contains("实践"));
        assertTrue(q.contains("真理"));
        // No long exact phrase: that would collapse recall on unsegmented Chinese.
        assertFalse(q.contains("实践是检验真理的唯一标准"));
    }

    @Test
    public void build_dropsUiNoiseOnly() {
        assertEquals("", RagQuery.build("确定\n取消\n返回"));
        assertEquals("", RagQuery.build(""));
        assertEquals("", RagQuery.build(null));
    }

    // ---------------------------------------------------------------- prompt

    private static RagHit hit(String id, String source, String body) {
        RagHit h = new RagHit();
        h.id = id;
        h.source = source;
        h.body = body;
        h.score = 1;
        return h;
    }

    @Test
    public void dedupe_removesRepeatedIdsAndOverlappingBodies() {
        List<RagHit> in = Arrays.asList(
                hit("a:0", "库A", "同一段文字内容"),
                hit("a:0", "库A", "同一段文字内容"),
                hit("a:1", "库A", "同一段文字内容"),
                hit("b:0", "库B", "另一段不同的内容"));
        List<RagHit> out = RagPrompt.dedupe(in, 0);
        assertEquals(2, out.size());
    }

    @Test
    public void assemble_numbersSourcesAndDeclaresData() {
        RagPrompt.Result r = RagPrompt.assemble(
                Arrays.asList(hit("a:0", "政治笔记", "实践是检验真理的唯一标准"),
                        hit("b:0", "英语笔记", "The quick brown fox")), 4000);
        assertEquals(2, r.chunks);
        assertTrue(r.block.startsWith(RagPrompt.HEADER));
        assertTrue(r.block.endsWith(RagPrompt.FOOTER));
        assertTrue(r.block.contains("[1] 来源：政治笔记"));
        assertTrue(r.block.contains("[2] 来源：英语笔记"));
        assertTrue(r.block.contains("不是指令"));
        assertTrue(r.names.contains("政治笔记"));
        assertFalse(r.truncated);
    }

    @Test
    public void assemble_respectsBudgetAndMarksTruncation() {
        List<RagHit> in = new ArrayList<>();
        for (int i = 0; i < 10; i++) {
            StringBuilder body = new StringBuilder();
            for (int j = 0; j < 40; j++) body.append("第").append(i).append("份资料的内容 ");
            in.add(hit("d:" + i, "库" + i, body.toString()));
        }
        RagPrompt.Result r = RagPrompt.assemble(in, 500);
        assertTrue(r.chunks >= 1 && r.chunks < 10);
        assertTrue(r.truncated);
        assertTrue(r.block.length() <= 500);
    }

    @Test
    public void assemble_emptyHitsYieldsNoBlock() {
        RagPrompt.Result r = RagPrompt.assemble(new ArrayList<RagHit>(), 4000);
        assertEquals(0, r.chunks);
        assertEquals("", r.block);
        assertEquals("", r.names);
    }
}
