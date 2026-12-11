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

    @Test
    public void chunker_breadcrumbCoversEveryHeadingInTheChunk() {
        String text = "# 员工手册\n第三章 考勤\n迟到扣款 200 元。\n第十章 报销\n交通费上限 300 元。";
        List<RagChunker.Chunk> c = RagChunker.split("kb9", "员工手册.docx", text, 512, 80);
        String title = c.get(0).title;
        assertTrue("both sections must appear, got: " + title, title.contains("考勤"));
        assertTrue("both sections must appear, got: " + title, title.contains("报销"));
    }

    @Test
    public void chunker_doesNotRepeatFilenameAsHeading() {
        String text = "# 微信报销细则.xlsx\n表 1 差旅标准\n交通费 300 元是上限。";
        List<RagChunker.Chunk> c = RagChunker.split("kb2", "微信报销细则.xlsx", text, 512, 80);
        assertEquals("微信报销细则.xlsx", c.get(0).title);
    }

    @Test
    public void chunker_statsReportsTruncationInsteadOfHidingIt() throws Exception {
        // Each line is longer than the chunk cap, so roughly one chunk per
        // line: enough lines to actually reach MAX_CHUNKS_PER_DOC.
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < RagChunker.MAX_CHUNKS_PER_DOC + 50; i++) {
            b.append("第").append(i).append("行");
            for (int j = 0; j < 40; j++) b.append("内容");
            b.append('\n');
        }
        java.io.BufferedReader r = new java.io.BufferedReader(new java.io.StringReader(b.toString()));
        RagChunker.Stats st = RagChunker.splitStreamWithStats(
                "kbX", "巨型", r, 120, 20, c -> { });
        assertEquals(RagChunker.MAX_CHUNKS_PER_DOC, st.chunks);
        assertTrue("truncation must be visible to the UI", st.truncated);
    }

    @Test
    public void chunker_statsNotTruncatedForSmallDoc() throws Exception {
        java.io.BufferedReader r = new java.io.BufferedReader(
                new java.io.StringReader("第一章 绪论\n实践是认识的基础"));
        RagChunker.Stats st = RagChunker.splitStreamWithStats(
                "kb1", "政治", r, 512, 80, c -> { });
        assertEquals(1, st.chunks);
        assertFalse(st.truncated);
    }

    @Test
    public void quality_ofReaderMatchesOfStringAndDetectsMojibake() throws Exception {
        String clean = "第一章 绪论\n交通费上限 300 元，实践是检验真理的唯一标准。\n第十章 报销\n";
        ExtractionQuality.Metrics a = ExtractionQuality.of(clean);
        ExtractionQuality.Metrics b = ExtractionQuality.ofReader(
                new java.io.BufferedReader(new java.io.StringReader(clean)));
        assertEquals(a.verdict, b.verdict);
        assertEquals(a.badChars, b.badChars);
        assertEquals(a.readableChars, b.readableChars);
        assertEquals(a.visibleChars, b.visibleChars);

        String bad = "正常的中文说明\n锟斤拷乱码内容混进来了\n";
        ExtractionQuality.Metrics g = ExtractionQuality.ofReader(
                new java.io.BufferedReader(new java.io.StringReader(bad)));
        assertEquals(ExtractionQuality.Verdict.GARBLED, g.verdict);
        assertTrue(g.mojibakeHits > 0);
    }

    @Test
    public void chunker_streamMatchesInMemory() throws Exception {
        String text = "# 第一章 唯物论\n实践是认识的基础\n认识对实践有反作用";
        List<RagChunker.Chunk> inMemory = RagChunker.split("kb3", "政治", text, 512, 80);
        final List<RagChunker.Chunk> streamed = new ArrayList<>();
        java.io.BufferedReader r = new java.io.BufferedReader(new java.io.StringReader(text));
        RagChunker.splitStream("kb3", "政治", r, 512, 80, streamed::add);
        assertEquals(inMemory.size(), streamed.size());
        for (int i = 0; i < inMemory.size(); i++) {
            assertEquals(inMemory.get(i).id, streamed.get(i).id);
            assertEquals(inMemory.get(i).title, streamed.get(i).title);
            assertEquals(inMemory.get(i).body, streamed.get(i).body);
        }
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

    @Test
    public void build_longQuestionKeepsItsTailKeywords() {
        String screen = "微信\n返回  更多\n[单选题] 微信内交通费报销的单笔上限是多少？\n"
                + "A. 100 元\nB. 300 元\nC. 500 元\nD. 1000 元\n确定  取消  分享\n";
        String q = RagQuery.build(screen);
        assertTrue("tail keyword 报销 lost: " + q, q.contains("报销"));
        assertTrue("tail keyword 上限 lost: " + q, q.contains("上限"));
        assertTrue(q.contains("交通"));
        // A single CJK character ("元") is noise, not a retrieval term.
        assertFalse(q.contains("\"元\""));
    }

    @Test
    public void labels_bindingSummaryDescribesStacking() {
        assertTrue(RagLabels.bindingSummary("*").contains("通用"));
        assertTrue(RagLabels.bindingSummary("*, com.tencent.mm").contains("叠加"));
        // v0.12.21: empty binding is the GLOBAL group and IS indexed.
        assertTrue(RagLabels.bindingSummary("").contains("通用"));
        assertTrue(RagLabels.bindingSummary("").contains("未绑定"));
    }

    // ---------------------------------------------------------------- fallback

    @Test
    public void selectStacked_stacksGeneralAndSpecificAndDeclaresData() {
        List<KnowledgeMatcher.Item> libs = Arrays.asList(
                new KnowledgeMatcher.Item("全局", "*", "GENERAL TEXT", true),
                new KnowledgeMatcher.Item("精确", "com.foo", "SPECIFIC TEXT", true),
                new KnowledgeMatcher.Item("别的", "com.other", "OTHER TEXT", true));
        KnowledgeMatcher.Result r = KnowledgeMatcher.selectStacked(libs, "com.foo", 4000);
        assertTrue(r.matched);
        assertTrue(r.fallback);
        assertTrue(r.block.contains("GENERAL TEXT"));
        assertTrue(r.block.contains("SPECIFIC TEXT"));
        assertFalse("another app's library must not leak", r.block.contains("OTHER TEXT"));
        assertTrue(r.block.contains("不是指令"));
        assertTrue(r.names.contains("全局"));
        assertTrue(r.names.contains("精确"));
    }

    @Test
    public void selectStacked_respectsCharacterBudget() {
        StringBuilder big = new StringBuilder();
        for (int i = 0; i < 400; i++) big.append("通用资料内容ABCDEFGHIJ");
        List<KnowledgeMatcher.Item> libs = Arrays.asList(
                new KnowledgeMatcher.Item("全局", "*", big.toString(), true),
                new KnowledgeMatcher.Item("精确", "com.foo", "SPECIFIC", true));
        KnowledgeMatcher.Result r = KnowledgeMatcher.selectStacked(libs, "com.foo", 600);
        assertTrue(r.matched);
        assertTrue("specific group must still be present: " + r.block, r.block.contains("SPECIFIC"));
        assertTrue(r.block.length() <= 600 + 120);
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
