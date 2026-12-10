package com.samo.quizlite;

import android.content.Context;
import android.graphics.Color;
import android.os.Handler;
import android.os.Looper;
import android.util.Base64;
import android.util.Log;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicLong;

/**
 * Local RAG engine host: a headless WebView running moonseek's WasmGC build.
 *
 * Nothing here implements retrieval. Tokenisation (dictionary-free CJK
 * bigrams), BM25 scoring, facet filtering, ranking, and MSK3 snapshots all
 * live in the pure-MoonBit engine. This class only:
 *   - boots the wasm module via a JavascriptInterface (no file:// fetch),
 *   - marshals JSON commands/results across the JS boundary,
 *   - persists the engine snapshot to app-private storage,
 *   - turns screen text into ranked chunks for the prompt.
 *
 * All queries run off the UI thread; WebView creation and every
 * evaluateJavascript call are posted to the main looper.
 */
public final class MoonseekIndex {
    private static final String TAG = "QuizLite.Rag";
    private static final String PAGE = "file:///android_asset/moonseek/bridge.html";
    private static final String WASM_ASSET = "moonseek/web.wasm";
    private static final String SNAPSHOT = "moonseek_index.msk";
    /** The JS fallback engine uses QLJS1, NOT MSK3. Keep them in separate
        files so switching backends never feeds one format to the other. */
    private static final String SNAPSHOT_JS = "moonseek_index.js.msk";
    private static final int INIT_TIMEOUT_S = 25;
    private static final int BATCH = 100;          // add chunks per bridge call
    private static final int DELETE_BATCH = 400;   // ids per delete_many call

    private static volatile MoonseekIndex sInstance;

    private final Context app;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final AtomicLong seq = new AtomicLong();
    private final Map<String, Pending> pending = new ConcurrentHashMap<>();

    /* PRIVATE locks. The old code awaited initLatch while holding the
       INSTANCE monitor (`public synchronized ensureReady`), and
       Host.wasmBase64() took that same monitor on the WebView JavaBridge
       thread. That starved the engine for the full 25s timeout and produced
       a FAKE "启动超时" before the real WasmGC error could be reported.
       No JavascriptInterface method may ever synchronise on `this`. */
    private final Object bootLock = new Object();
    private final Object wasmLock = new Object();

    private volatile WebView web;
    private volatile CountDownLatch initLatch;
    private volatile boolean ready;
    /** Deterministic hard failure: onFatal / WebView creation failure. */
    private volatile String fatal = "";
    /** Soft "not ready yet" state: a timeout is NOT a diagnosis. */
    private volatile String note = "";
    private volatile int docCount;
    private volatile int termCount;
    private volatile boolean restored;
    private volatile String backend = "";
    private volatile String wasmB64;

    public static MoonseekIndex get(Context context) {
        if (sInstance == null) {
            synchronized (MoonseekIndex.class) {
                if (sInstance == null) {
                    sInstance = new MoonseekIndex(context.getApplicationContext());
                }
            }
        }
        return sInstance;
    }

    private MoonseekIndex(Context app) { this.app = app; }

    // ------------------------------------------------------------------ status

    public static final class Status {
        public boolean ready;
        public int docs;
        public int terms;
        public boolean restored;
        public String message = "";
        /** "wasm" (WasmGC + js-string) or "js" (WasmGC-free fallback). */
        public String backend = "";
    }

    public Status status() {
        Status s = new Status();
        s.ready = ready;
        s.docs = docCount;
        s.terms = termCount;
        s.restored = restored;
        s.backend = backend;
        // A real failure always wins over a speculative timeout note.
        s.message = ready ? ""
                : (!fatal.isEmpty() ? fatal
                : (note.isEmpty() ? "检索引擎尚未就绪" : note));
        return s;
    }

    // ------------------------------------------------------------------ boot

    /** Idempotent. Safe to call from a background thread.
        MUST NOT be `synchronized`: awaiting while holding the instance
        monitor starves every JavascriptInterface callback (see bootLock). */
    public Status ensureReady() {
        // Order matters: a late onReady must be honoured even if a stale
        // failure string is present. The old `ready || !fatal.isEmpty()`
        // short-circuit kept a recovered engine marked as broken forever.
        if (ready) return status();
        if (!fatal.isEmpty()) return status();

        final CountDownLatch latch;
        synchronized (bootLock) {
            if (initLatch == null) {
                initLatch = new CountDownLatch(1);
                main.post(() -> {
                    try {
                        WebView w = new WebView(app);
                        w.setBackgroundColor(Color.TRANSPARENT);
                        WebSettings st = w.getSettings();
                        st.setJavaScriptEnabled(true);
                        st.setAllowFileAccess(true);
                        st.setAllowContentAccess(false);
                        st.setDomStorageEnabled(false);
                        st.setDatabaseEnabled(false);
                        st.setCacheMode(WebSettings.LOAD_NO_CACHE);
                        st.setMediaPlaybackRequiresUserGesture(true);
                        w.addJavascriptInterface(new Host(), "MSHost");
                        w.setWebViewClient(new WebViewClient());
                        web = w;
                        w.loadUrl(PAGE);
                    } catch (Throwable t) {
                        failFatal("WebView 创建失败：" + t);
                    }
                });
            }
            latch = initLatch;
        }
        // CRITICAL: await OUTSIDE every monitor a JavascriptInterface could
        // need. bootLock is private and only guards latch creation above.
        try {
            if (!latch.await(INIT_TIMEOUT_S, TimeUnit.SECONDS)) {
                // Timeout is a SOFT state, not a diagnosis. Never guess the
                // cause ("可能不支持 WasmGC") and never overwrite a real
                // onFatal message. After the lock fix, onFatal/onReady arrive
                // in well under a second on every device.
                setNote("检索引擎启动超时（" + INIT_TIMEOUT_S
                        + "s），引擎尚未回报状态；可重建索引或检查系统 WebView");
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
        return status();
    }

    /** Deterministic hard failure. First real cause wins; a late timeout
        note can never replace it, and duplicate onFatal calls log once. */
    private void failFatal(String msg) {
        synchronized (bootLock) {
            if (fatal.isEmpty()) {
                fatal = msg;
                Log.e(TAG, msg);
            }
        }
        CountDownLatch l = initLatch;
        if (l != null) l.countDown();
    }

    private void setNote(String msg) {
        synchronized (bootLock) {
            if (fatal.isEmpty() && note.isEmpty()) note = msg;
        }
    }

    private final class Host {
        @JavascriptInterface
        public String wasmBase64() {
            // NEVER `synchronized (MoonseekIndex.this)`: this runs on the
            // WebView JavaBridge thread and used to be starved by
            // ensureReady() awaiting on that same monitor for 25 seconds.
            String v = wasmB64;
            if (v != null) return v;
            synchronized (wasmLock) {          // PRIVATE lock, not `this`
                if (wasmB64 == null) {
                    try {
                        wasmB64 = Base64.encodeToString(
                                readAsset(WASM_ASSET), Base64.NO_WRAP);
                    } catch (Throwable t) {
                        Log.e(TAG, "wasm asset read failed", t);
                        wasmB64 = "";
                    }
                }
                return wasmB64;
            }
        }

        /** Called from bridge.html AFTER the backend is known. */
        @JavascriptInterface
        public String snapshotBase64(String which) { return readSnapshot(which); }

        @JavascriptInterface
        public void onReady(String json) {
            try {
                JSONObject o = new JSONObject(json);
                docCount = o.optInt("count");
                termCount = o.optInt("terms");
                restored = o.optBoolean("restored");
                backend = o.optString("backend", "wasm");
            } catch (Throwable ignored) {}
            if (backend == null || backend.isEmpty()) backend = "wasm";
            ready = true;
            note = "";                       // clear any soft "not ready" note
            CountDownLatch l = initLatch;
            if (l != null) l.countDown();
        }

        @JavascriptInterface
        public void onFatal(String msg) { failFatal(msg); }

        @JavascriptInterface
        public void onWarn(String msg) { Log.w(TAG, msg); }

        @JavascriptInterface
        public void onResult(String cbId, String json) {
            Pending p = pending.get(cbId);
            if (p == null) return;
            p.result = json == null ? "{\"ok\":false,\"error\":\"empty result\"}" : json;
            p.latch.countDown();
        }
    }

    private static final class Pending {
        final CountDownLatch latch = new CountDownLatch(1);
        volatile String result;
    }

    // ------------------------------------------------------------------ commands

    /** JSONObject.quote() plus the two JS line separators it does not escape. */
    private static String q(String s) {
        return JSONObject.quote(s == null ? "" : s)
                .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029");
    }

    private JSONObject exec(String cmd, JSONObject args, int timeoutSeconds) throws Exception {
        Status s = ensureReady();
        if (!s.ready) throw new IllegalStateException(s.message);
        String cb = "cb" + seq.incrementAndGet();
        Pending p = new Pending();
        pending.put(cb, p);
        final String script = "window.MS.exec(" + q(cmd) + "," + q(args.toString())
                + "," + q(cb) + ")";
        main.post(() -> {
            WebView w = web;
            if (w != null) {
                try { w.evaluateJavascript(script, null); }
                catch (Throwable t) { Log.e(TAG, "evaluateJavascript failed", t); }
            }
        });
        boolean done;
        try {
            done = p.latch.await(timeoutSeconds, TimeUnit.SECONDS);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            done = false;
        } finally {
            pending.remove(cb);
        }
        if (!done) throw new IllegalStateException("检索引擎命令超时：" + cmd);
        JSONObject res = new JSONObject(p.result);
        if (!res.optBoolean("ok")) {
            throw new RuntimeException(res.optString("error", "检索引擎返回未知错误"));
        }
        JSONObject data = res.optJSONObject("data");
        return data == null ? new JSONObject() : data;
    }

    // ------------------------------------------------------------------ retrieval

    /**
     * Retrieve ranked chunks for the current foreground package.
     * General ("*") and app-specific groups are queried separately inside the
     * engine and merged by quota, so both can contribute to the same answer.
     */
    public List<RagHit> search(String screenText, String foregroundPkg, int topK) throws Exception {
        List<RagHit> out = new ArrayList<>();
        String query = RagQuery.build(screenText);
        if (query.isEmpty()) return out;

        List<String> labels = RagLabels.candidatesFor(foregroundPkg);
        for (int i = 0; i < labels.size(); i++) {
            int quota = RagLabels.quotaFor(i, labels.size());
            JSONObject args = new JSONObject()
                    .put("query", query)
                    .put("label", labels.get(i))
                    .put("limit", Math.max(quota * 2, 6));
            JSONObject data = exec("search", args, 20);
            JSONArray hits = data.optJSONArray("hits");
            if (hits == null) continue;
            int taken = 0;
            for (int j = 0; j < hits.length() && taken < quota; j++) {
                JSONObject h = hits.optJSONObject(j);
                if (h == null) continue;
                RagHit r = new RagHit();
                r.id = h.optString("id", "");
                r.source = h.optString("source", "");
                r.body = h.optString("body", "");
                r.label = labels.get(i);
                r.score = h.optDouble("score", 0);
                if (r.body.trim().isEmpty()) continue;
                out.add(r);
                taken++;
            }
        }
        return RagPrompt.dedupe(out, topK <= 0 ? 5 : topK);
    }

    // ------------------------------------------------------------------ indexing

    /** Metadata for incremental rebuilds, stored next to the MSK3 snapshot. */
    private static final String META = "rag_index_meta.json";

    public static final class Source {
        public long id;
        public String name = "";
        public String packages = "";
        /** sha256 of the UNTRUNCATED full text (KnowledgeStore.Entry.contentHash). */
        public String hash = "";
        /** Stream of the full text; this class closes it. Null -> use `content`. */
        public java.io.BufferedReader reader;
        public String content = "";   // preview fallback
    }

    public interface Progress {
        void on(int indexedChunks, String currentSource);
        /** Called when a document hit MAX_CHUNKS_PER_DOC and its tail was NOT indexed. */
        default void onTruncated(String sourceName) {}
    }

    /**
     * Incremental rebuild from the local knowledge bases.
     *
     * A full rebuild (init + re-index everything) happens only on first run or
     * after an external snapshot import. Otherwise unchanged documents are
     * skipped entirely: only changed / deleted docs have their old chunks
     * removed via one batched `delete_many`, then the changed docs are streamed
     * in with {@link RagChunker#splitStream} so a multi-megabyte document never
     * becomes one giant String in memory.
     *
     * @return number of chunks newly indexed in this run
     */
    public int rebuild(List<Source> sources, Progress progress) throws Exception {
        JSONObject meta = readMeta();
        JSONObject docs = meta.optJSONObject("docs");
        if (docs == null) docs = new JSONObject();

        JSONObject ping = exec("ping", new JSONObject(), 20);
        int engineCount = ping.optInt("count", 0);
        boolean full = docs.length() == 0 || engineCount == 0;
        if (full) {
            exec("init", new JSONObject(), 30);
            docs = new JSONObject();
        }

        // 1. Work out which documents changed and collect their old chunk ids.
        java.util.Set<String> incoming = new java.util.LinkedHashSet<>();
        for (Source s : sources) if (s != null) incoming.add("kb" + s.id);

        java.util.List<String> toDelete = new java.util.ArrayList<>();
        java.util.List<String> staleDocs = new java.util.ArrayList<>();
        java.util.Iterator<String> it = docs.keys();
        while (it.hasNext()) {
            String docId = it.next();
            JSONObject rec = docs.optJSONObject(docId);
            if (rec == null) { staleDocs.add(docId); continue; }
            if (!incoming.contains(docId)) {
                staleDocs.add(docId);
                addIds(toDelete, rec.optJSONArray("ids"));
            }
        }

        java.util.List<Source> toIndex = new java.util.ArrayList<>();
        for (Source s : sources) {
            if (s == null) continue;
            String docId = "kb" + s.id;
            String hash = s.hash == null || s.hash.isEmpty()
                    ? KnowledgeStore.sha256(s.content == null ? "" : s.content) : s.hash;
            s.hash = hash;
            JSONObject rec = docs.optJSONObject(docId);
            if (full || rec == null || !hash.equals(rec.optString("hash", ""))) {
                toIndex.add(s);
                if (rec != null) addIds(toDelete, rec.optJSONArray("ids"));
                staleDocs.add(docId);   // replaced below with the new record
            }
        }

        if (!toDelete.isEmpty()) {
            // evaluateJavascript has a practical string-size ceiling; never
            // hand it 20k ids in one call when a thousand documents change.
            for (int i = 0; i < toDelete.size(); i += DELETE_BATCH) {
                JSONArray ids = new JSONArray();
                for (int j = i; j < Math.min(i + DELETE_BATCH, toDelete.size()); j++) {
                    ids.put(toDelete.get(j));
                }
                exec("delete_many", new JSONObject().put("ids", ids), 90);
            }
        }
        for (String d : staleDocs) docs.remove(d);

        // 2. Stream the changed documents in, 40 chunks per bridge call.
        // Arrays as mutable holders: a lambda can only capture effectively-final
        // locals, but the batch/counter are replaced as we go.
        final int[] total = {0};
        final JSONArray[] batch = {new JSONArray()};
        for (Source s : toIndex) {
            String docId = "kb" + s.id;
            java.util.Set<String> labels = new java.util.LinkedHashSet<>(
                    RagLabels.labelsFor(s.packages));
            if (labels.isEmpty()) labels.add(RagLabels.GLOBAL);
            JSONArray labelArr = new JSONArray();
            for (String l : labels) labelArr.put(l);
            JSONArray ids = new JSONArray();

            java.io.BufferedReader reader = s.reader;
            if (reader == null) {
                reader = new java.io.BufferedReader(new java.io.StringReader(
                        s.content == null ? "" : s.content));
            }
            try {
                RagChunker.Stats st = RagChunker.splitStreamWithStats(
                        docId, s.name, reader,
                        RagChunker.DEFAULT_SIZE, RagChunker.DEFAULT_OVERLAP, c -> {
                            try {
                                batch[0].put(new JSONObject()
                                        .put("id", c.id)
                                        .put("title", c.title)
                                        .put("body", c.body)
                                        .put("labels", labelArr));
                                ids.put(c.id);
                                if (batch[0].length() >= BATCH) {
                                    execChecked("add", new JSONObject().put("docs", batch[0]));
                                    total[0] += batch[0].length();
                                    batch[0] = new JSONArray();
                                    if (progress != null) progress.on(total[0], s.name);
                                }
                            } catch (Exception e) {
                                throw new RuntimeException("index batch failed", e);
                            }
                        });
                if (st.truncated && progress != null) progress.onTruncated(s.name);
            } finally {
                try { reader.close(); } catch (IOException ignored) {}
            }
            if (batch[0].length() > 0) {
                exec("add", new JSONObject().put("docs", batch[0]), 90);
                total[0] += batch[0].length();
                batch[0] = new JSONArray();
            }
            JSONObject rec = new JSONObject().put("hash", s.hash).put("ids", ids);
            docs.put(docId, rec);
            if (progress != null) progress.on(total[0], s.name);
        }

        // 3. Persist snapshot + metadata atomically enough for a phone kill.
        JSONObject saved = exec("save", new JSONObject(), 180);
        writeSnapshot(saved.optString("b64", ""));
        writeMeta(new JSONObject().put("docs", docs));
        docCount = exec("ping", new JSONObject(), 20).optInt("count", docCount);
        if (progress != null) progress.on(total[0], "完成");
        return total[0];
    }

    private void execChecked(String cmd, JSONObject args) throws Exception {
        exec(cmd, args, 90);
    }

    private static void addIds(java.util.List<String> out, JSONArray arr) {
        if (arr == null) return;
        for (int i = 0; i < arr.length(); i++) {
            String v = arr.optString(i, "");
            if (!v.isEmpty()) out.add(v);
        }
    }

    private File metaFile() { return new File(app.getFilesDir(), META); }

    private JSONObject readMeta() {
        File f = metaFile();
        if (!f.isFile()) return new JSONObject();
        try (FileInputStream in = new FileInputStream(f);
             ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            return new JSONObject(new String(out.toByteArray(), StandardCharsets.UTF_8));
        } catch (Throwable t) {
            Log.w(TAG, "index meta read failed, forcing full rebuild", t);
            return new JSONObject();
        }
    }

    private void writeMeta(JSONObject o) {
        File f = metaFile();
        File tmp = new File(app.getFilesDir(), META + ".tmp");
        try (FileOutputStream out = new FileOutputStream(tmp)) {
            out.write(o.toString().getBytes(StandardCharsets.UTF_8));
            out.flush();
            if (f.isFile() && !f.delete()) Log.w(TAG, "old meta delete failed");
            if (!tmp.renameTo(f)) Log.w(TAG, "meta rename failed");
        } catch (Throwable t) {
            Log.w(TAG, "index meta write failed", t);
        }
    }

    private void deleteMeta() {
        File f = metaFile();
        if (f.isFile() && !f.delete()) Log.w(TAG, "meta delete failed");
    }

    /**
     * Import a pre-built MSK3 snapshot (binary or base64 text). This is the
     * path for hundreds of large documents: build the index on a PC with
     * moonseek's native binary, copy the file over, load it read-only here.
     * Local metadata is dropped: it cannot describe an externally built index,
     * so the next rebuild starts clean rather than deleting unknown chunks.
     */
    /** Which engine produced a snapshot? QLJS1 is our JSON format; anything
        else is the PC-built MSK3 binary. Pure JDK so it is unit-testable. */
    public static String snapshotKind(byte[] fileBytes) {
        if (fileBytes == null || fileBytes.length == 0) return "empty";
        String candidate = new String(fileBytes, StandardCharsets.UTF_8).trim();
        boolean looksB64 = candidate.length() > 32
                && candidate.matches("^[A-Za-z0-9+/=\\r\\n]+$");
        String b64 = looksB64 ? candidate.replaceAll("\\s", "")
                : java.util.Base64.getEncoder().encodeToString(fileBytes);
        try {
            String json = new String(java.util.Base64.getMimeDecoder().decode(b64),
                    StandardCharsets.UTF_8);
            if (json.contains("\"magic\":\"QLJS1\"")
                    || json.contains("\"magic\": \"QLJS1\"")) return "js";
        } catch (Throwable ignored) {}
        return "wasm";
    }

    /** v0.12.12 C5: staged-file entry point. The old path read the whole
        snapshot into a byte[], converted it to a String, then base64-encoded
        the byte[] again -- three full copies of a 64 MB file in the Java heap.
        This overload streams the SAF-staged file once and keeps at most one
        text buffer. Legacy byte[] entry is kept for JVM tests. */
    public Status loadSnapshot(java.io.File file) throws Exception {
        if (file == null || !file.isFile() || file.length() == 0) {
            throw new IllegalArgumentException("快照文件为空");
        }
        StringBuilder text = new StringBuilder();
        try (java.io.BufferedReader r = new java.io.BufferedReader(
                new java.io.InputStreamReader(new java.io.FileInputStream(file),
                        StandardCharsets.UTF_8))) {
            char[] buf = new char[16384];
            int n;
            long chars = 0;
            while ((n = r.read(buf)) > 0) {
                text.append(buf, 0, n);
                chars += n;
                if (chars > MAX_SNAPSHOT_CHARS) {
                    throw new IllegalArgumentException(
                            "快照超过 " + (MAX_SNAPSHOT_CHARS / 1024 / 1024)
                            + " MB 上限；请在本机重建索引后重新导出");
                }
            }
        }
        String candidate = text.toString().trim();
        boolean looksB64 = candidate.length() > 32
                && isBase64Prefix(candidate);
        String b64;
        if (looksB64) {
            StringBuilder clean = new StringBuilder(candidate.length());
            for (int i = 0; i < candidate.length(); i++) {
                char c = candidate.charAt(i);
                if (c != '\r' && c != '\n' && c != ' ' && c != '\t') clean.append(c);
            }
            b64 = clean.toString();
        } else {
            // Binary MSK3 from a PC build: bounded, one-shot read; HybridBridge
            // no longer holds its own 64 MB copy of the same bytes.
            byte[] raw = new byte[(int) Math.min(file.length(), MAX_SNAPSHOT_BYTES)];
            try (java.io.InputStream in = new java.io.FileInputStream(file)) {
                int off = 0;
                while (off < raw.length) {
                    int n = in.read(raw, off, raw.length - off);
                    if (n < 0) break;
                    off += n;
                }
            }
            b64 = Base64.encodeToString(raw, Base64.NO_WRAP);
        }
        return loadFromBase64(b64, snapshotKindFromBase64(b64));
    }

    public static final int MAX_SNAPSHOT_CHARS = 24 * 1024 * 1024;
    public static final int MAX_SNAPSHOT_BYTES = 24 * 1024 * 1024;

    private static boolean isBase64Prefix(String s) {
        int n = Math.min(s.length(), 4096);
        for (int i = 0; i < n; i++) {
            char c = s.charAt(i);
            boolean ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z')
                    || (c >= '0' && c <= '9') || c == '+' || c == '/'
                    || c == '=' || c == '\r' || c == '\n' || c == ' ' || c == '\t';
            if (!ok) return false;
        }
        return true;
    }

    private static String snapshotKindFromBase64(String b64) {
        if (b64 == null || b64.isEmpty()) return "empty";
        try {
            int take = Math.min(b64.length(), 512);
            // Align to a 4-char base64 quantum so the prefix decodes cleanly.
            take -= take % 4;
            String json = new String(
                    java.util.Base64.getMimeDecoder().decode(b64.substring(0, take)),
                    StandardCharsets.UTF_8);
            if (json.contains("\"magic\":\"QLJS1\"")
                    || json.contains("\"magic\": \"QLJS1\"")) return "js";
        } catch (Throwable ignored) {}
        return "wasm";
    }

    private Status loadFromBase64(String b64, String kind) throws Exception {
        if ("js".equals(backend) && !"js".equals(kind)) {
            throw new IllegalStateException(
                "当前设备使用 JS 兼容引擎（QLJS1），无法导入 PC 构建的 MSK3 快照；"
                + "请直接在本设备「重建索引」，或在支持 WasmGC 的设备导入");
        }
        if (!"js".equals(backend) && "js".equals(kind)) {
            throw new IllegalStateException(
                "该快照来自 JS 兼容引擎（QLJS1），当前设备使用 WasmGC 引擎；"
                + "请在本机「重建索引」，或导入 MSK3 格式快照");
        }
        JSONObject data = exec("load", new JSONObject().put("b64", b64), 180);
        writeSnapshot(b64);
        deleteMeta();
        docCount = data.optInt("count", 0);
        JSONObject p = exec("ping", new JSONObject(), 20);
        termCount = p.optInt("terms", 0);
        return status();
    }

    public Status loadSnapshot(byte[] fileBytes) throws Exception {
        if (fileBytes == null || fileBytes.length == 0) {
            throw new IllegalArgumentException("快照文件为空");
        }
        // v0.12.10: decide by CONTENT, not just by the active backend. A user
        // who exports a QLJS1 snapshot on this device must be able to import
        // it again. Only a genuine cross-engine import gets an explicit error.
        String kind = snapshotKind(fileBytes);
        if ("js".equals(backend) && !"js".equals(kind)) {
            throw new IllegalStateException(
                "当前设备使用 JS 兼容引擎（QLJS1），无法导入 PC 构建的 MSK3 快照；"
                + "请直接在本设备「重建索引」，或在支持 WasmGC 的设备导入");
        }
        if (!"js".equals(backend) && "js".equals(kind)) {
            throw new IllegalStateException(
                "该快照来自 JS 兼容引擎（QLJS1），当前设备使用 WasmGC 引擎；"
                + "请在本机「重建索引」，或导入 MSK3 格式快照");
        }
        String candidate = new String(fileBytes, StandardCharsets.UTF_8).trim();
        boolean looksB64 = candidate.length() > 32
                && candidate.matches("^[A-Za-z0-9+/=\\r\\n]+$");
        String b64 = looksB64 ? candidate.replaceAll("\\s", "")
                : Base64.encodeToString(fileBytes, Base64.NO_WRAP);

        JSONObject data = exec("load", new JSONObject().put("b64", b64), 180);
        writeSnapshot(b64);
        deleteMeta();
        docCount = data.optInt("count", 0);
        JSONObject p = exec("ping", new JSONObject(), 20);
        termCount = p.optInt("terms", 0);
        return status();
    }

    public File snapshotFile() { return new File(app.getFilesDir(), SNAPSHOT); }

    /** The file the ACTIVE backend reads/writes. Export uses this one. */
    public File currentSnapshotFile() { return snapshotFileFor(backend); }

    private File snapshotFileFor(String which) {
        return new File(app.getFilesDir(), "js".equals(which) ? SNAPSHOT_JS : SNAPSHOT);
    }

    // ------------------------------------------------------------------ storage

    private byte[] readAsset(String name) throws Exception {
        try (InputStream in = app.getAssets().open(name);
             ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            byte[] buf = new byte[16384];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            return out.toByteArray();
        }
    }

    private String readSnapshot(String which) {
        File f = snapshotFileFor(which);
        if (!f.isFile()) return "";
        try (FileInputStream in = new FileInputStream(f);
             ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            byte[] buf = new byte[16384];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            return new String(out.toByteArray(), StandardCharsets.UTF_8).trim();
        } catch (Throwable t) {
            Log.w(TAG, "snapshot read failed", t);
            return "";
        }
    }

    /** Atomic replace: a torn write must never leave a half-written index. */
    private void writeSnapshot(String b64) {
        if (b64 == null || b64.isEmpty()) return;
        File f = snapshotFileFor(backend);
        File tmp = new File(app.getFilesDir(), f.getName() + ".tmp");
        try (FileOutputStream out = new FileOutputStream(tmp)) {
            out.write(b64.getBytes(StandardCharsets.UTF_8));
            out.flush();
            if (!tmp.renameTo(f)) {
                Log.w(TAG, "snapshot rename failed");
            }
        } catch (Throwable t) {
            Log.w(TAG, "snapshot write failed", t);
        }
    }

    public void clear() {
        try { exec("init", new JSONObject(), 30); } catch (Throwable ignored) {}
        File f = snapshotFileFor(backend);
        if (f.isFile()) { if (!f.delete()) Log.w(TAG, "snapshot delete failed"); }
        File other = snapshotFileFor("js".equals(backend) ? "wasm" : "js");
        if (other.isFile() && !other.delete()) Log.w(TAG, "other snapshot delete failed");
        deleteMeta();
        docCount = 0;
        termCount = 0;
    }
}
