import com.samo.quizlite.*;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;

/**
 * End-to-end pipeline probe, JVM half.
 *
 * Mirrors the exact Java-side code paths of QuizLite:
 *   KnowledgeActivity.parseDocument -> KnowledgeStore.upsert
 *     -> MoonseekIndex.rebuild (RagChunker.split + RagLabels.labelsFor)
 *   QuizController.resolveKnowledge
 *     -> MoonseekIndex.search (RagQuery.build + RagLabels.candidatesFor/quotaFor)
 *     -> RagPrompt.assemble
 *
 * The engine half (bridge.html dispatch + moonseek WasmGC) is exercised by
 * pipeline_bridge.mjs against the SAME JSON emitted here.
 *
 * Usage:
 *   java -cp classes PipelineProbe gen   <docs.json> <queries.json>
 *   java -cp classes PipelineProbe verify <hits.json>
 */
public final class PipelineProbe {

    // Text shaped exactly like what the slim xberg bridge returns:
    // doc.content + table.markdown rows, concatenated by ql-xberg-bridge/lib.rs.
    private static final String DOC_GENERAL =
            "# 员工手册\n"
          + "第三章 考勤\n"
          + "迟到超过三十分钟，每次扣款 200 元；月累计三次按旷工半日处理。\n"
          + "请假需提前一个工作日在系统提交，紧急情况当日补交。\n"
          + "第十章 报销\n"
          + "市内交通费凭票据实报实销，单笔上限 300 元。\n";

    private static final String DOC_WECHAT =
            "# 微信报销细则.xlsx\n"
          + "表 1 差旅标准\n"
          + "| 项目 | 上限 | 备注 |\n"
          + "| 交通费 | 300 | 需附票据 |\n"
          + "| 住宿费 | 600 | 一线城市 |\n"
          + "| 餐补 | 100 | 每日 |\n"
          + "交通费 300 元是微信内报销的上限，超出部分需总监审批。\n";

    private static final String DOC_OTHER =
            "# 无关产品的内部说明\n"
          + "本资料属于另一个 App，绝不应该出现在微信答题的检索结果里。\n"
          + "保密等级：内部，禁止跨应用引用。\n";

    /**
     * Simulates an enhanced-parse result far beyond the old 8000-char cap.
     * The unique tail marker only exists AFTER character 8000, so retrieving it
     * proves the whole document reached the index (issue #1).
     */
    private static final String DOC_LARGE = makeLargeDoc();

    private static String makeLargeDoc() {
        StringBuilder b = new StringBuilder();
        b.append("# 长篇资料\n");
        for (int i = 0; i < 300; i++) {
            b.append("第 ").append(i).append(" 节 常规条目内容，用于占位并撑开文档长度。\n");
        }
        b.append("附录 Z 结算口径\n");
        b.append("文末密钥ABCD 是这份资料最后一节的唯一标记，只有全文入库才可检索到。\n");
        return b.toString();
    }

    private static final String SCREEN_TEXT =
            "微信\n返回  更多\n"
          + "[单选题] 微信内交通费报销的单笔上限是多少？\n"
          + "A. 100 元\nB. 300 元\nC. 500 元\nD. 1000 元\n"
          + "确定  取消  分享\n";

    private static final String FOREGROUND_PKG = "com.tencent.mm";

    private static final class Source {
        long id; String name; String packages; String content;
        Source(long id, String name, String packages, String content) {
            this.id = id; this.name = name; this.packages = packages; this.content = content;
        }
    }

    private static final List<Source> SOURCES = Arrays.asList(
            new Source(1, "员工手册.docx", "*", DOC_GENERAL),
            new Source(2, "微信报销细则.xlsx", "com.tencent.mm", DOC_WECHAT),
            new Source(3, "无关资料.txt", "com.other.app", DOC_OTHER),
            new Source(4, "长篇资料.docx", "com.tencent.mm", DOC_LARGE));

    private static String j(String s) {
        if (s == null) return "\"\"";
        StringBuilder b = new StringBuilder("\"");
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            switch (c) {
                case '"': b.append("\\\""); break;
                case '\\': b.append("\\\\"); break;
                case '\n': b.append("\\n"); break;
                case '\r': b.append("\\r"); break;
                case '\t': b.append("\\t"); break;
                default:
                    if (c < 0x20) b.append(String.format("\\u%04x", (int) c));
                    else b.append(c);
            }
        }
        return b.append('"').toString();
    }

    private static void w(String path, String content) throws IOException {
        Files.write(Paths.get(path), content.getBytes(StandardCharsets.UTF_8));
    }

    private static String r(String path) throws IOException {
        return new String(Files.readAllBytes(Paths.get(path)), StandardCharsets.UTF_8);
    }

    // ------------------------------------------------------------------ gen

    private static void gen(String docsPath, String queriesPath) throws Exception {
        // Mirror MoonseekIndex.rebuild(): init, then one "add" per BATCH of 40.
        StringBuilder docs = new StringBuilder("{\"docs\":[");
        int total = 0;
        for (Source s : SOURCES) {
            Set<String> labels = new LinkedHashSet<>(RagLabels.labelsFor(s.packages));
            if (labels.isEmpty()) labels.add(RagLabels.GLOBAL);
            StringBuilder la = new StringBuilder("[");
            boolean first = true;
            for (String l : labels) {
                if (!first) la.append(',');
                la.append(j(l)); first = false;
            }
            la.append(']');
            List<RagChunker.Chunk> chunks;
            if (s.content.length() > 8000) {
                // Same streaming path the Android indexer uses for private
                // full-text files, so a 20 MB document never becomes a String.
                final List<RagChunker.Chunk> streamed = new ArrayList<>();
                try (java.io.BufferedReader br = new java.io.BufferedReader(
                        new java.io.StringReader(s.content))) {
                    RagChunker.splitStream("kb" + s.id, s.name, br,
                            RagChunker.DEFAULT_SIZE, RagChunker.DEFAULT_OVERLAP,
                            streamed::add);
                }
                chunks = streamed;
            } else {
                chunks = RagChunker.split("kb" + s.id, s.name, s.content,
                        RagChunker.DEFAULT_SIZE, RagChunker.DEFAULT_OVERLAP);
            }
            for (RagChunker.Chunk c : chunks) {
                if (total > 0) docs.append(',');
                docs.append("{\"id\":").append(j(c.id))
                    .append(",\"title\":").append(j(c.title))
                    .append(",\"body\":").append(j(c.body))
                    .append(",\"labels\":").append(la).append('}');
                total++;
            }
            System.out.println("SOURCE " + s.name + " labels=" + labels
                    + " chunks=" + chunks.size());
        }
        docs.append("]}");
        w(docsPath, docs.toString());

        // Mirror MoonseekIndex.search(): one "search" per candidate label.
        String query = RagQuery.build(SCREEN_TEXT);
        List<String> labels = RagLabels.candidatesFor(FOREGROUND_PKG);
        StringBuilder q = new StringBuilder("{\"query\":").append(j(query))
                .append(",\"candidates\":[");
        for (int i = 0; i < labels.size(); i++) {
            int quota = RagLabels.quotaFor(i, labels.size());
            int limit = Math.max(quota * 2, 6);
            if (i > 0) q.append(',');
            q.append("{\"label\":").append(j(labels.get(i)))
             .append(",\"limit\":").append(limit)
             .append(",\"quota\":").append(quota).append('}');
        }
        q.append("]");   // close the candidates array first
        q.append(",\"tailQuery\":\"\\\"文末\\\" OR \\\"密钥\\\" OR \\\"ABCD\\\"\"");
        q.append("}");   // close the root object
        w(queriesPath, q.toString());

        System.out.println("TOTAL_CHUNKS " + total);
        System.out.println("SCREEN_QUERY " + query);
        System.out.println("CANDIDATES " + labels);
        if (total == 0) throw new IllegalStateException("RagChunker produced no chunks");
        if (query.isEmpty()) throw new IllegalStateException("RagQuery produced an empty query");
    }

    // ------------------------------------------------------------------ verify

    /** Tiny JSON reader for the fixed shape emitted by pipeline_bridge.mjs. */
    private static List<Map<String, String>> parseArr(String json, String key) {
        List<Map<String, String>> out = new ArrayList<>();
        int i = json.indexOf("\"" + key + "\"");
        if (i < 0) return out;
        i = json.indexOf('[', i);
        int depth = 0, start = -1;
        for (int p = i; p < json.length(); p++) {
            char c = json.charAt(p);
            if (c == '[') { depth++; if (depth == 1) start = p + 1; }
            else if (c == ']') { depth--; if (depth == 0) { parseObjects(json.substring(start, p), out); break; } }
        }
        return out;
    }

    private static void parseObjects(String body, List<Map<String, String>> out) {
        int depth = 0, start = -1;
        boolean inStr = false, esc = false;
        for (int p = 0; p < body.length(); p++) {
            char c = body.charAt(p);
            if (esc) { esc = false; continue; }
            if (c == '\\') { esc = true; continue; }
            if (c == '"') { inStr = !inStr; continue; }
            if (inStr) continue;
            if (c == '{') { depth++; if (depth == 1) start = p + 1; }
            else if (c == '}') {
                depth--;
                if (depth == 0 && start >= 0) { out.add(fields(body.substring(start, p))); start = -1; }
            }
        }
    }

    private static Map<String, String> fields(String obj) {
        Map<String, String> m = new LinkedHashMap<>();
        int p = 0;
        while (p < obj.length()) {
            int k1 = obj.indexOf('"', p); if (k1 < 0) break;
            int k2 = obj.indexOf('"', k1 + 1); if (k2 < 0) break;
            String key = obj.substring(k1 + 1, k2);
            int colon = obj.indexOf(':', k2); if (colon < 0) break;
            int v = colon + 1;
            while (v < obj.length() && Character.isWhitespace(obj.charAt(v))) v++;
            String val;
            if (v < obj.length() && obj.charAt(v) == '"') {
                StringBuilder b = new StringBuilder();
                v++;
                while (v < obj.length()) {
                    char c = obj.charAt(v++);
                    if (c == '\\' && v < obj.length()) {
                        char e = obj.charAt(v++);
                        switch (e) {
                            case 'n': b.append('\n'); break;
                            case 'r': b.append('\r'); break;
                            case 't': b.append('\t'); break;
                            case 'u': b.append((char) Integer.parseInt(obj.substring(v, v + 4), 16)); v += 4; break;
                            default: b.append(e);
                        }
                    } else if (c == '"') break;
                    else b.append(c);
                }
                val = b.toString();
                p = v;
            } else {
                int e = v;
                while (e < obj.length() && obj.charAt(e) != ',' && obj.charAt(e) != '}') e++;
                val = obj.substring(v, e).trim();
                p = e;
            }
            m.put(key, val);
        }
        return m;
    }

    private static void verify(String hitsPath) throws Exception {
        String json = r(hitsPath);
        // Flat shape from pipeline_bridge.mjs: {"hits":[{id,score,source,body,label},...], ...}
        List<Map<String, String>> hits = parseArr(json, "hits");
        Map<String, Integer> perLabel = new LinkedHashMap<>();
        List<RagHit> all = new ArrayList<>();
        int emptySource = 0;
        System.out.println("=== per-label retrieval ===");
        for (Map<String, String> h : hits) {
            String label = h.getOrDefault("label", "?");
            perLabel.merge(label, 1, Integer::sum);
            RagHit r = new RagHit();
            r.id = h.getOrDefault("id", "");
            r.source = h.getOrDefault("source", "");
            r.body = h.getOrDefault("body", "");
            r.label = label;
            try { r.score = Double.parseDouble(h.getOrDefault("score", "0")); }
            catch (NumberFormatException ignored) { r.score = 0; }
            if (r.source == null || r.source.trim().isEmpty()) emptySource++;
            all.add(r);
            System.out.println("  [" + label + "] " + r.id
                    + "  score=" + String.format("%.4f", r.score)
                    + "  source=" + (r.source.isEmpty() ? "<EMPTY>" : r.source));
        }
        for (Map.Entry<String, Integer> e : perLabel.entrySet())
            System.out.println("  label=" + e.getKey() + " hits=" + e.getValue());
        int groupsWithHits = perLabel.size();

        List<RagHit> dedup = RagPrompt.dedupe(all, 5);
        RagPrompt.Result pr = RagPrompt.assemble(dedup, 4000);
        System.out.println("=== prompt assembly ===");
        System.out.println("  chunks=" + pr.chunks + " names=" + pr.names
                + " truncated=" + pr.truncated + " emptySource=" + emptySource);
        System.out.println("---- block ----");
        System.out.println(pr.block);
        System.out.println("---------------");

        List<String> fails = new ArrayList<>();
        if (groupsWithHits == 0) fails.add("no label returned any hit (BM25/OR query broken)");
        if (pr.chunks == 0) fails.add("RagPrompt produced zero chunks");
        if (!pr.block.contains(RagPrompt.HEADER) || !pr.block.contains(RagPrompt.FOOTER))
            fails.add("prompt missing data-isolation header/footer");
        if (!pr.block.contains("交通费")) fails.add("expected answer evidence '交通费' absent");
        if (pr.block.contains("另一个 App")) fails.add("facet isolation LEAKED another app's doc");
        if (pr.names.isEmpty() || pr.names.contains("本地资料"))
            fails.add("citation source names lost (hits[].title may be missing)");
        // The tail marker lives after char 8000 of a 12k+ doc. If the old
        // preview-only path were still in place this could never be indexed.
        boolean tailFound = false;
        for (RagHit h : all) if (h.body.contains("文末密钥ABCD")) tailFound = true;
        if (!tailFound) fails.add("full-text tail was NOT indexed (8000-char cap regression)");
        if (emptySource > 0) fails.add(emptySource + " hits have empty source (bridge h.title missing)");

        if (!fails.isEmpty()) {
            for (String f : fails) System.out.println("FAIL: " + f);
            System.out.println("PIPELINE_PROBE_FAILED");
            System.exit(1);
        }
        System.out.println("PIPELINE_PROBE_OK java<->wasm pipeline intact");
    }

    public static void main(String[] args) throws Exception {
        if (args.length == 3 && "gen".equals(args[0])) gen(args[1], args[2]);
        else if (args.length == 2 && "verify".equals(args[0])) verify(args[1]);
        else { System.err.println("usage: gen|verify ..."); System.exit(2); }
    }
}
