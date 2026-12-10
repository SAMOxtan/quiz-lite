#!/usr/bin/env python3
"""v0.12.11 batch 1/3 — Java layer.

1) ragTopK: the WebUI offered 12 but QuizPrefs clamped to 10. Make the
   option array the single source of truth, expose it in state().
2) Enhanced parser: HTML migration (v0.12.5) dropped the whole
   EnhancedParser.parseToFile/parse call chain, so an installed+enabled
   plugin never touched an imported xlsx. Restore streaming + fallbacks.
3) Filter rules: rule_add hardcoded TEXT_REGEX, no type/label/validate;
   the "建议/推荐屏蔽" card was a hardcoded demo stub. Restore real types,
   regex validation and the FilterStatsStore-driven suggestion engine.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QP = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/QuizPrefs.java")
HB = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/HybridBridge.java")


def rep(s, a, b, label, count=1):
    if a not in s:
        raise SystemExit("PATCH_MISSING " + label)
    return s.replace(a, b, count)


def main():
    # ---------------------------------------------------------- 1. ragTopK
    q = open(QP, encoding="utf-8").read()
    q = rep(q,
'''    /** How many moonseek-ranked chunks are injected into the prompt. */
    public int getRagTopK() { return clamp(sp.getInt("rag_top_k", 5), 1, 10); }
    public void setRagTopK(int v) {
        sp.edit().putInt("rag_top_k", clamp(v, 1, 10)).commit();
    }''',
'''    /** How many moonseek-ranked chunks are injected into the prompt.
        v0.12.11: the WebUI offered 12 while this clamped to 10, so picking
        12 silently stored 10. The option array is now the SINGLE SOURCE OF
        TRUTH: state().ragTopKOptions renders exactly these values and the
        clamp accepts all of them. Pure helper -> JVM-testable. */
    public static final int[] RAG_TOP_K_OPTIONS = {3, 5, 8, 12};
    public static final int RAG_TOP_K_MIN = 1;
    public static final int RAG_TOP_K_MAX =
            RAG_TOP_K_OPTIONS[RAG_TOP_K_OPTIONS.length - 1];

    public static int clampRagTopK(int v) {
        return Math.max(RAG_TOP_K_MIN, Math.min(RAG_TOP_K_MAX, v));
    }

    public int getRagTopK() {
        return clampRagTopK(sp.getInt("rag_top_k", 5));
    }
    public void setRagTopK(int v) {
        sp.edit().putInt("rag_top_k", clampRagTopK(v)).commit();
    }''', "ragTopK clamp")
    open(QP, "w", encoding="utf-8").write(q)
    print("QuizPrefs: ragTopK option array is now the single source of truth")

    h = open(HB, encoding="utf-8").read()

    # ---------------------------------------------------- fields + version
    h = rep(h,
'''    private final Callback callback;
    private final ExecutorService io = Executors.newSingleThreadExecutor();''',
'''    private final Callback callback;
    private final ExecutorService io = Executors.newSingleThreadExecutor();

    /** A parsed document waiting for the HTML form's Save. `preview` is what
        the user saw; if they leave it unchanged we persist the FULL staged
        file (streaming) instead of the 8000-char preview. */
    private static final class PendingImport {
        java.io.File file;
        String preview = "";
        long chars;
    }
    private final java.util.Map<String, PendingImport> pendingImports =
            java.util.Collections.synchronizedMap(
                    new java.util.LinkedHashMap<String, PendingImport>());''',
            "PendingImport fields")
    h = rep(h, 'put(o, "version", "0.12.10");',
            'put(o, "version", "0.12.11");', "version")

    # ------------------------------------------------------------- state()
    h = rep(h,
'''            put(o, "ragTopK", p.getRagTopK());''',
'''            put(o, "ragTopK", p.getRagTopK());
            JSONArray topKOpts = new JSONArray();
            for (int v : QuizPrefs.RAG_TOP_K_OPTIONS) topKOpts.put(v);
            put(o, "ragTopKOptions", topKOpts);''',
            "ragTopKOptions in state")

    # after rulesList is built, expose rule types + REAL suggestions
    h = rep(h,
'''            put(o, "rules", new JSONObject().put("count", rules.size()).put("enabled", ren));
            put(o, "rulesList", rl);''',
'''            put(o, "rules", new JSONObject().put("count", rules.size()).put("enabled", ren));
            put(o, "rulesList", rl);

            // v0.12.11: the editor's type list comes from the SAME enum the
            // engine matches on. No second hardcoded list in JS.
            String[] typeHints = {
                "匹配界面文字，支持正则表达式",
                "文字完全相同才跳过",
                "按控件资源 ID 匹配（正则）",
                "按控件类名匹配（正则）",
                "按 App 包名匹配（正则）"};
            JSONArray types = new JSONArray();
            for (int i = 0; i < FilterRule.TYPES.length; i++) {
                JSONObject t = new JSONObject();
                put(t, "value", FilterRule.TYPES[i]);
                put(t, "label", FilterRule.TYPE_LABELS[i]);
                put(t, "hint", typeHints[i]);
                types.put(t);
            }
            put(o, "ruleTypes", types);

            // The "推荐/建议屏蔽" card is driven by REAL accumulated stats,
            // not by the prototype's fake "底部广告条" copy.
            JSONArray sug = new JSONArray();
            for (ScreenFilter.Advice a : currentAdvices()) {
                if (a == null || a.rule == null || a.seen == null) continue;
                boolean dup = false;
                for (FilterRule r : rules) {
                    if (r.type.equals(a.rule.type)
                            && r.scopePkg.equals(a.rule.scopePkg)
                            && r.pattern.equals(a.rule.pattern)) { dup = true; break; }
                }
                if (dup) continue;
                JSONObject so = new JSONObject();
                put(so, "id", ScreenFilter.ignoredKey(a.seen.pkg, a.seen.key));
                put(so, "pattern", a.rule.pattern);
                put(so, "typeLabel", FilterRule.typeLabel(a.rule.type));
                put(so, "reason", a.reason == null ? "" : a.reason);
                sug.put(so);
            }
            put(o, "suggestions", sug);''',
            "ruleTypes + suggestions in state")

    # --------------------------------------------------------- rule actions
    h = rep(h,
'''            case "rule_add": {
                String pkg = str(p, "scopePkg", "");
                String pattern = str(p, "pattern", "");
                if (pattern.trim().isEmpty()) return result(false, "匹配文字不能为空");
                FilterRule r = FilterRule.create(FilterRule.TEXT_REGEX, pkg, pattern, pattern);
                FilterRuleStore.upsert(app, r);
                return result(true, "已添加");
            }''',
'''            case "rule_add": {
                // v0.12.11: all five rule types, a note and regex validation
                // are back. The HTML migration had reduced every rule to a
                // hardcoded TEXT_REGEX with pattern == label.
                String type = str(p, "type", FilterRule.TEXT_REGEX);
                String pkg = str(p, "scopePkg", "");
                String pattern = str(p, "pattern", "");
                String label = str(p, "label", "");
                if (pattern.trim().isEmpty()) return result(false, "匹配内容不能为空");
                if (pkg.trim().length() > 256) return result(false, "App 包名过长");
                FilterRule r = FilterRule.create(type, pkg, pattern,
                        label.trim().isEmpty() ? pattern : label);
                String err = r.validate();
                if (err != null) return result(false, err);
                FilterRuleStore.upsert(app, r);
                return result(true, "已添加规则");
            }
            case "rule_accept": case "rule_ignore": {
                String id = str(p, "id", "");
                ScreenFilter.Advice found = null;
                for (ScreenFilter.Advice a : currentAdvices()) {
                    if (a != null && a.seen != null
                            && ScreenFilter.ignoredKey(a.seen.pkg, a.seen.key).equals(id)) {
                        found = a;
                        break;
                    }
                }
                if (found == null) return result(false, "建议已失效，请刷新后重试");
                if ("rule_accept".equals(name)) {
                    String err = found.rule.validate();
                    if (err != null) return result(false, err);
                    FilterRuleStore.upsert(app, found.rule);
                }
                FilterStatsStore st = null;
                try {
                    st = new FilterStatsStore(app);
                    st.ignore(found.seen.pkg, found.seen.key);
                } catch (Throwable t) {
                    return result(false, "忽略记录写入失败：" + t.getMessage());
                } finally {
                    if (st != null) { try { st.close(); } catch (Throwable ignored) {} }
                }
                return result(true, "rule_accept".equals(name)
                        ? "已添加规则" : "已忽略建议");
            }''',
            "rule_add/rule_accept/rule_ignore")

    # --------------------------------------------- currentAdvices helper
    anchor = '''    private static long idOf(JSONObject p) {'''
    h = rep(h, anchor,
'''    /** Real, accumulated "repeated control" suggestions. Purely local. */
    private List<ScreenFilter.Advice> currentAdvices() {
        FilterStatsStore st = null;
        try {
            st = new FilterStatsStore(app);
            return ScreenFilter.advice(st.candidates(), st.ignoredKeys());
        } catch (Throwable t) {
            return new ArrayList<>();
        } finally {
            if (st != null) { try { st.close(); } catch (Throwable ignored) {} }
        }
    }

''' + anchor, "currentAdvices helper")

    # --------------------------------------------------- kb_add streaming
    h = rep(h,
'''                    String text = str(p, "content", "");
                    if (text.trim().isEmpty()) return result(false, "资料内容不能为空");
                    if (ks.count() >= KnowledgeStore.MAX_LIBS && id <= 0) {
                        return result(false, "资料已达 " + KnowledgeStore.MAX_LIBS + " 条上限");
                    }
                    long newId = ks.upsert(e, text);''',
'''                    String text = str(p, "content", "");
                    if (text.trim().isEmpty()) return result(false, "资料内容不能为空");
                    if (ks.count() >= KnowledgeStore.MAX_LIBS && id <= 0) {
                        return result(false, "资料已达 " + KnowledgeStore.MAX_LIBS + " 条上限");
                    }
                    // v0.12.11: an unedited import preview means the FULL
                    // staged text file is authoritative. If the user edited
                    // the textarea, their edit wins and the staged file dies.
                    PendingImport pi = takePendingImport(str(p, "importId", ""));
                    long newId;
                    if (pi != null && pi.file != null && pi.file.isFile()
                            && text.equals(pi.preview)) {
                        newId = ks.upsert(e, pi.file);
                        deleteQuietly(pi.file);
                        if (newId < 0) return result(false, "完整文本写入失败");
                    } else {
                        if (pi != null) deleteQuietly(pi.file);
                        newId = ks.upsert(e, text);
                    }''',
            "kb_add streaming full text")

    # ----------------------------------------------------- handleFile swap
    start = h.index("    private JSONObject handleFile(String kind, android.net.Uri uri) {")
    end = h.index("    private static byte[] readUri(", start)
    new_handle = '''    private JSONObject handleFile(String kind, android.net.Uri uri) {
        if (uri == null) return result(false, "已取消选择");
        android.content.ContentResolver cr = app.getContentResolver();
        String name = displayName(cr, uri);
        if ("kb_export_snapshot".equals(kind)) {
            java.io.File src = MoonseekIndex.get(app).currentSnapshotFile();
            if (!src.isFile()) return result(false, "还没有可导出的索引，先重建一次");
            try (InputStream in = new java.io.FileInputStream(src);
                 java.io.OutputStream out = cr.openOutputStream(uri)) {
                if (out == null) throw new java.io.IOException("no output stream");
                byte[] buf = new byte[8192];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                out.flush();
                return result(true, "快照已导出");
            } catch (Throwable t) {
                return result(false, "导出失败：" + t.getMessage());
            }
        }
        if ("kb_import_snapshot".equals(kind)) {
            byte[] bytes = readUri(cr, uri, 64 * 1024 * 1024);
            if (bytes.length == 0) return result(false, "文件为空或无法读取");
            try {
                MoonseekIndex.Status st = MoonseekIndex.get(app).loadSnapshot(bytes);
                return st.ready
                        ? result(true, "快照已载入：" + st.docs + " 个片段")
                        : result(false, "快照载入失败：" + st.message);
            } catch (Throwable t) {
                return result(false, "快照载入失败：" + t.getMessage());
            }
        }
        // kb_import_file: v0.12.11 restores the enhanced-parser chain that
        // the HTML migration dropped. Stage the SAF URI once, then try
        //   Rust parseToFile (streaming) -> legacy parse() -> built-in JDK,
        // sanitise the result, and keep the FULL text staged until Save.
        long maxBytes = EnhancedParser.enabled(app)
                ? 64L * 1024 * 1024 : (long) DocumentParser.MAX_FILE_BYTES;
        long stamp = System.nanoTime();
        java.io.File raw = new java.io.File(app.getFilesDir(),
                "import_raw_" + stamp + ".bin");
        java.io.File txt = new java.io.File(app.getFilesDir(),
                "import_text_" + stamp + ".txt");
        long staged = stageUri(cr, uri, raw, maxBytes);
        if (staged <= 0) {
            deleteQuietly(raw);
            return result(false, staged < 0
                    ? "文件超过 " + (maxBytes / 1024 / 1024) + " MB 上限"
                    : "文件为空或无法读取");
        }
        try {
            return parseImport(name, raw, txt);
        } finally {
            deleteQuietly(raw);
        }
    }

    /** Stream a content:// URI to a private file. Never builds a giant byte[]. */
    private long stageUri(android.content.ContentResolver cr, android.net.Uri uri,
                          java.io.File dst, long maxBytes) {
        try (InputStream in = cr.openInputStream(uri);
             java.io.FileOutputStream out = new java.io.FileOutputStream(dst)) {
            if (in == null) return 0;
            byte[] buf = new byte[32768];
            long total = 0;
            int n;
            while ((n = in.read(buf)) > 0) {
                out.write(buf, 0, n);
                total += n;
                if (total > maxBytes) { out.flush(); return -1; }
            }
            out.flush();
            return total;
        } catch (Throwable t) {
            return 0;
        }
    }

    /** Three-tier parse. The plugin is actually USED when installed+enabled. */
    private JSONObject parseImport(String name, java.io.File raw, java.io.File txt) {
        boolean enhanced = false;
        String detected = "", note = "";

        if (EnhancedParser.enabled(app)) {
            EnhancedParser.FileResult fr =
                    EnhancedParser.parseToFile(app, name, raw, txt);
            if (fr.supported && fr.ok && txt.isFile() && txt.length() > 0) {
                enhanced = true;
                detected = "增强解析";
                note = "增强解析插件（xberg 1.5.5，流式）：完整正文"
                        + (fr.tables > 0 ? "与 " + fr.tables + " 张表格" : "")
                        + "；全文未进 Java 内存";
            }
        }
        if (!enhanced) {
            byte[] bytes = readAll(raw, DocumentParser.MAX_FILE_BYTES);
            if (bytes.length == 0) {
                deleteQuietly(txt);
                return result(false, "文件超过 12 MB，内置解析无法处理；请安装并启用增强解析插件");
            }
            String pluginText = EnhancedParser.enabled(app)
                    ? EnhancedParser.parse(app, name, bytes) : null;
            if (pluginText != null && !pluginText.trim().isEmpty()) {
                enhanced = true;
                detected = "增强解析";
                note = "增强解析插件（xberg 1.5.5）：完整提取正文与表格";
                try { writeUtf8(txt, pluginText); }
                catch (Throwable t) {
                    deleteQuietly(txt);
                    return result(false, "解析结果写入失败：" + t.getMessage());
                }
            } else {
                DocumentParser.Result parsed = DocumentParser.parse(name, bytes);
                if (!parsed.usable()) {
                    deleteQuietly(txt);
                    return result(false, "无法提取文字：" + (parsed.note == null
                            ? "不支持的格式或扫描件" : parsed.note));
                }
                String text = parsed.fullText == null || parsed.fullText.isEmpty()
                        ? parsed.text : parsed.fullText;
                detected = parsed.detected == null ? "" : parsed.detected;
                note = parsed.note == null ? "" : parsed.note;
                try { writeUtf8(txt, text); }
                catch (Throwable t) {
                    deleteQuietly(txt);
                    return result(false, "解析结果写入失败：" + t.getMessage());
                }
            }
        }

        java.io.File clean;
        try { clean = sanitiseTextFile(txt); }
        catch (Throwable t) {
            deleteQuietly(txt);
            return result(false, "文本清洗失败：" + t.getMessage());
        }
        deleteQuietly(txt);
        String preview = readPreview(clean, KnowledgeStore.MAX_CONTENT_CHARS);
        if (preview.trim().isEmpty()) {
            deleteQuietly(clean);
            return result(false, "解析结果为空，未写入知识库");
        }
        long chars = countChars(clean);
        String importId = registerPendingImport(clean, preview, chars);

        JSONObject o = result(true, "已解析：" + name);
        put(o, "name", name);
        put(o, "text", preview);
        put(o, "detected", detected);
        put(o, "quality", "GOOD");
        put(o, "note", note);
        put(o, "engine", enhanced ? "enhanced" : "builtin");
        put(o, "importId", importId);
        put(o, "fullChars", chars);
        put(o, "truncated", chars > preview.length());
        return o;
    }

    private static BufferedReader utf8Reader(java.io.File f) throws Exception {
        return new BufferedReader(new java.io.InputStreamReader(
                new java.io.FileInputStream(f), StandardCharsets.UTF_8));
    }

    private byte[] readAll(java.io.File f, int max) {
        try (InputStream in = new java.io.FileInputStream(f);
             ByteArrayOutputStream bos = new ByteArrayOutputStream()) {
            byte[] buf = new byte[32768];
            int n;
            while ((n = in.read(buf)) > 0) {
                bos.write(buf, 0, n);
                if (bos.size() > max) break;
            }
            return bos.toByteArray();
        } catch (Throwable t) {
            return new byte[0];
        }
    }

    private static void writeUtf8(java.io.File f, String text) throws Exception {
        try (java.io.Writer w = new java.io.OutputStreamWriter(
                new java.io.FileOutputStream(f), StandardCharsets.UTF_8)) {
            w.write(text == null ? "" : text);
        }
    }

    /** Strip BOM / control chars / U+FFFD and the debug tokens the legacy
        OOXML reader used to leak, line by line, without loading the document. */
    private java.io.File sanitiseTextFile(java.io.File src) throws Exception {
        java.io.File out = new java.io.File(app.getFilesDir(),
                "import_clean_" + System.nanoTime() + ".txt");
        try (BufferedReader r = utf8Reader(src);
             java.io.Writer w = new java.io.OutputStreamWriter(
                     new java.io.FileOutputStream(out), StandardCharsets.UTF_8)) {
            String line;
            boolean first = true;
            while ((line = r.readLine()) != null) {
                if (!first) w.write('\\n');
                w.write(DocumentParser.sanitize(line));
                first = false;
            }
        }
        return out;
    }

    private String readPreview(java.io.File f, int limit) {
        StringBuilder b = new StringBuilder();
        try (BufferedReader r = utf8Reader(f)) {
            String line;
            boolean first = true;
            while ((line = r.readLine()) != null && b.length() < limit) {
                if (!first) b.append('\\n');
                int room = limit - b.length();
                b.append(line, 0, Math.min(line.length(), room));
                first = false;
            }
        } catch (Throwable ignored) {}
        return b.toString();
    }

    private long countChars(java.io.File f) {
        long n = 0;
        try (BufferedReader r = utf8Reader(f)) {
            char[] buf = new char[4096];
            int k;
            while ((k = r.read(buf)) > 0) n += k;
        } catch (Throwable ignored) {}
        return n;
    }

    private String registerPendingImport(java.io.File file, String preview, long chars) {
        String id = "imp" + System.nanoTime();
        synchronized (pendingImports) {
            while (pendingImports.size() >= 3) {
                java.util.Iterator<java.util.Map.Entry<String, PendingImport>> it =
                        pendingImports.entrySet().iterator();
                if (!it.hasNext()) break;
                java.util.Map.Entry<String, PendingImport> e = it.next();
                deleteQuietly(e.getValue().file);
                it.remove();
            }
            PendingImport pi = new PendingImport();
            pi.file = file;
            pi.preview = preview;
            pi.chars = chars;
            pendingImports.put(id, pi);
        }
        return id;
    }

    private PendingImport takePendingImport(String id) {
        if (id == null || id.isEmpty()) return null;
        synchronized (pendingImports) { return pendingImports.remove(id); }
    }

    private static void deleteQuietly(java.io.File f) {
        if (f != null && f.isFile() && !f.delete()) {
            Log.w(TAG, "temp file delete failed: " + f.getName());
        }
    }

'''
    h = h[:start] + new_handle + h[end:]
    open(HB, "w", encoding="utf-8").write(h)
    print("HybridBridge: state/actions/import chain patched")
    print("PATCH_V01211_JAVA_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
