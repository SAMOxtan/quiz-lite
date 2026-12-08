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
    private static final int INIT_TIMEOUT_S = 25;
    private static final int BATCH = 40;

    private static volatile MoonseekIndex sInstance;

    private final Context app;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final AtomicLong seq = new AtomicLong();
    private final Map<String, Pending> pending = new ConcurrentHashMap<>();

    private volatile WebView web;
    private volatile CountDownLatch initLatch;
    private volatile boolean ready;
    private volatile String fatal = "";
    private volatile int docCount;
    private volatile int termCount;
    private volatile boolean restored;
    private String wasmB64;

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
    }

    public Status status() {
        Status s = new Status();
        s.ready = ready;
        s.docs = docCount;
        s.terms = termCount;
        s.restored = restored;
        s.message = ready ? "" : (fatal.isEmpty() ? "检索引擎尚未就绪" : fatal);
        return s;
    }

    // ------------------------------------------------------------------ boot

    /** Idempotent. Safe to call from a background thread. */
    public synchronized Status ensureReady() {
        if (ready || !fatal.isEmpty()) return status();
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
                    fail("WebView 创建失败：" + t);
                }
            });
        }
        try {
            if (!initLatch.await(INIT_TIMEOUT_S, TimeUnit.SECONDS)) {
                fail("检索引擎启动超时（" + INIT_TIMEOUT_S + "s），系统 WebView 可能不支持 WasmGC");
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
        return status();
    }

    private void fail(String msg) {
        fatal = msg;
        Log.e(TAG, msg);
        CountDownLatch l = initLatch;
        if (l != null) l.countDown();
    }

    private final class Host {
        @JavascriptInterface
        public String wasmBase64() {
            synchronized (MoonseekIndex.this) {
                if (wasmB64 == null) {
                    try {
                        wasmB64 = Base64.encodeToString(readAsset(WASM_ASSET), Base64.NO_WRAP);
                    } catch (Throwable t) {
                        Log.e(TAG, "wasm asset read failed", t);
                        wasmB64 = "";
                    }
                }
                return wasmB64;
            }
        }

        @JavascriptInterface
        public String snapshotBase64() { return readSnapshot(); }

        @JavascriptInterface
        public void onReady(String json) {
            try {
                JSONObject o = new JSONObject(json);
                docCount = o.optInt("count");
                termCount = o.optInt("terms");
                restored = o.optBoolean("restored");
            } catch (Throwable ignored) {}
            ready = true;
            CountDownLatch l = initLatch;
            if (l != null) l.countDown();
        }

        @JavascriptInterface
        public void onFatal(String msg) { fail(msg); }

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

    public static final class Source {
        public long id;
        public String name = "";
        public String packages = "";
        public String content = "";
    }

    public interface Progress { void on(int indexedChunks, String currentSource); }

    /** Full rebuild from the local knowledge bases. Returns indexed chunk count. */
    public int rebuild(List<Source> sources, Progress progress) throws Exception {
        exec("init", new JSONObject(), 30);
        int total = 0;
        JSONArray batch = new JSONArray();
        for (Source s : sources) {
            if (s == null || s.content == null || s.content.trim().isEmpty()) continue;
            Set<String> labels = new LinkedHashSet<>(RagLabels.labelsFor(s.packages));
            if (labels.isEmpty()) labels.add(RagLabels.GLOBAL);
            JSONArray labelArr = new JSONArray();
            for (String l : labels) labelArr.put(l);
            String docId = "kb" + s.id;
            List<RagChunker.Chunk> chunks = RagChunker.split(
                    docId, s.name, s.content,
                    RagChunker.DEFAULT_SIZE, RagChunker.DEFAULT_OVERLAP);
            for (RagChunker.Chunk c : chunks) {
                JSONObject o = new JSONObject()
                        .put("id", c.id)
                        .put("title", c.title)
                        .put("body", c.body)
                        .put("labels", labelArr);
                batch.put(o);
                if (batch.length() >= BATCH) {
                    exec("add", new JSONObject().put("docs", batch), 90);
                    total += batch.length();
                    batch = new JSONArray();
                    if (progress != null) progress.on(total, s.name);
                }
            }
        }
        if (batch.length() > 0) {
            exec("add", new JSONObject().put("docs", batch), 90);
            total += batch.length();
        }
        JSONObject saved = exec("save", new JSONObject(), 180);
        writeSnapshot(saved.optString("b64", ""));
        docCount = saved.optInt("count", total);
        if (progress != null) progress.on(total, "完成");
        return total;
    }

    /**
     * Import a pre-built MSK3 snapshot (binary or base64 text). This is the
     * path for hundreds of large documents: build the index on a PC with
     * moonseek's native binary, copy the file over, load it read-only here.
     */
    public Status loadSnapshot(byte[] fileBytes) throws Exception {
        if (fileBytes == null || fileBytes.length == 0) {
            throw new IllegalArgumentException("快照文件为空");
        }
        String candidate = new String(fileBytes, StandardCharsets.UTF_8).trim();
        boolean looksB64 = candidate.length() > 32
                && candidate.matches("^[A-Za-z0-9+/=\\r\\n]+$");
        String b64 = looksB64 ? candidate.replaceAll("\\s", "")
                : Base64.encodeToString(fileBytes, Base64.NO_WRAP);

        JSONObject data = exec("load", new JSONObject().put("b64", b64), 180);
        writeSnapshot(b64);
        docCount = data.optInt("count", 0);
        JSONObject p = exec("ping", new JSONObject(), 20);
        termCount = p.optInt("terms", 0);
        return status();
    }

    public File snapshotFile() { return new File(app.getFilesDir(), SNAPSHOT); }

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

    private String readSnapshot() {
        File f = snapshotFile();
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
        File f = snapshotFile();
        File tmp = new File(app.getFilesDir(), SNAPSHOT + ".tmp");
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
        File f = snapshotFile();
        if (f.isFile()) { if (!f.delete()) Log.w(TAG, "snapshot delete failed"); }
        docCount = 0;
        termCount = 0;
    }
}
