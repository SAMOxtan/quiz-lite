#!/usr/bin/env python3
"""v0.12.10: (1) plugin update version gate, (2) WasmGC-free JS engine fallback."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rep(s, a, b, label):
    if a not in s:
        raise SystemExit("PATCH_MISSING " + label)
    return s.replace(a, b, 1)


def rw(rel, fn):
    p = os.path.join(ROOT, rel)
    s = open(p, encoding="utf-8").read()
    s2 = fn(s)
    if s2 != s:
        open(p, "w", encoding="utf-8").write(s2)
    return s2


# ============================================================ EnhancedParser
def enhanced(s):
    if "v0.12.10" in s:
        return s
    s = rep(s,
'''    private static final String HASH_NAME = "QuizLite-enhanced-parser.apk.sha256";''',
'''    private static final String HASH_NAME = "QuizLite-enhanced-parser.apk.sha256";
    /** Lightweight version manifest published next to the plugin APK. */
    private static final String VERSION_NAME = "QuizLite-enhanced-parser.version";
    /** Fallback when a mirror has not published the manifest yet. */
    public static final String DEFAULT_PLUGIN_VERSION = "1.5.5";''', "constants")

    s = rep(s,
'''        public boolean ok;
        public String message = "";
        public long bytes;''',
'''        public boolean ok;
        public String message = "";
        public long bytes;
        /** v0.12.10: remote version == local version, nothing was downloaded. */
        public boolean alreadyLatest;''', "InstallResult")

    s = rep(s,
'''    public static InstallResult install(Context c, Progress cb) throws Exception {
        List<String> bases = candidateBases(c);
        InstallResult r = new InstallResult();
        StringBuilder failures = new StringBuilder();
        for (int i = 0; i < bases.size(); i++) {
            String base = bases.get(i);''',
'''    public static InstallResult install(Context c, Progress cb) throws Exception {
        List<String> bases = candidateBases(c);
        InstallResult r = new InstallResult();
        StringBuilder failures = new StringBuilder();
        // v0.12.10 VERSION GATE: check the tiny manifest BEFORE touching the
        // 9 MB APK. If the published version equals the installed one, tell
        // the user "已是最新版" and return without any download / sha256 work.
        String primaryVersion = bases.isEmpty() ? null : remoteVersion(bases.get(0));
        if (installed(c) && primaryVersion != null
                && primaryVersion.equals(installedVersion(c))) {
            InstallResult same = new InstallResult();
            same.ok = true;
            same.alreadyLatest = true;
            same.message = "已是最新版 v" + primaryVersion + "，无需更新";
            emit(cb, "版本检查完成", 100, "本地与服务器同为 v" + primaryVersion);
            return same;
        }
        for (int i = 0; i < bases.size(); i++) {
            String base = bases.get(i);
            String version = primary ? primaryVersion : remoteVersion(base);
            if (version == null) version = DEFAULT_PLUGIN_VERSION;''', "install gate")

    s = rep(s,
'''                InstallResult one = installFrom(c, base, p);''',
'''                InstallResult one = installFrom(c, base, p, version);''', "installFrom call")

    s = rep(s,
'''    private static InstallResult installFrom(Context c, String base, Progress cb)
            throws Exception {''',
'''    private static InstallResult installFrom(Context c, String base, Progress cb,
                                             String version) throws Exception {''', "installFrom sig")

    s = rep(s,
'''        sp(c).edit().putString("version", "1.5.5")
                .putString("sha256", actual).commit();''',
'''        sp(c).edit().putString("version", version == null ? DEFAULT_PLUGIN_VERSION : version)
                .putString("sha256", actual).commit();''', "version persist")

    s = rep(s,
'''    private static byte[] fetch(URL url, int max) throws Exception {''',
'''    /** Read the tiny version manifest with SHORT timeouts. A mirror that has
        not published it must never stall the install for 60 seconds. */
    public static String remoteVersion(String base) {
        if (base == null || base.isEmpty()) return null;
        try {
            String url = base.endsWith("/") ? base + VERSION_NAME : base + "/" + VERSION_NAME;
            HttpURLConnection conn = (HttpURLConnection) new URL(url).openConnection();
            conn.setInstanceFollowRedirects(true);
            conn.setConnectTimeout(4000);
            conn.setReadTimeout(6000);
            conn.setRequestMethod("GET");
            try {
                if (conn.getResponseCode() < 200 || conn.getResponseCode() >= 300) return null;
                try (InputStream in = conn.getInputStream();
                     ByteArrayOutputStream bos = new ByteArrayOutputStream()) {
                    byte[] buf = new byte[256];
                    int n;
                    while ((n = in.read(buf)) > 0) {
                        bos.write(buf, 0, n);
                        if (bos.size() > 256) return null;
                    }
                    String v = new String(bos.toByteArray(), StandardCharsets.UTF_8).trim();
                    return v.matches("^[0-9]+(\\\\.[0-9]+)+([-A-Za-z0-9.]*)?$") ? v : null;
                }
            } finally { conn.disconnect(); }
        } catch (Throwable t) {
            Log.w(TAG, "version manifest unavailable: " + t);
            return null;
        }
    }

    /** Pure version comparison, unit-testable without Android/network. */
    public static boolean isSameVersion(String local, String remote) {
        return local != null && remote != null && !local.trim().isEmpty()
                && local.trim().equals(remote.trim());
    }

    private static byte[] fetch(URL url, int max) throws Exception {''', "remoteVersion")
    return s.replace("/* v0.12.10", "/* v0.12.10") if "/* v0.12.10" in s else s.replace(
        "public final class EnhancedParser", "/* v0.12.10: version gate + manifest */\npublic final class EnhancedParser", 1)


# ============================================================ MoonseekIndex
def moonseek(s):
    if "SNAPSHOT_JS" in s:
        return s
    s = rep(s,
'''    private static final String SNAPSHOT = "moonseek_index.msk";''',
'''    private static final String SNAPSHOT = "moonseek_index.msk";
    /** The JS fallback engine uses QLJS1, NOT MSK3. Keep them in separate
        files so switching backends never feeds one format to the other. */
    private static final String SNAPSHOT_JS = "moonseek_index.js.msk";''', "snapshot const")

    s = rep(s,
'''        public boolean restored;
        public String message = "";''',
'''        public boolean restored;
        public String message = "";
        /** "wasm" (WasmGC + js-string) or "js" (WasmGC-free fallback). */
        public String backend = "";''', "Status backend")

    s = rep(s,
'''    private volatile boolean restored;
    private volatile String wasmB64;''',
'''    private volatile boolean restored;
    private volatile String backend = "";
    private volatile String wasmB64;''', "field backend")

    s = rep(s,
'''        s.restored = restored;
        // A real failure always wins over a speculative timeout note.''',
'''        s.restored = restored;
        s.backend = backend;
        // A real failure always wins over a speculative timeout note.''', "status() backend")

    s = rep(s,
'''        public String snapshotBase64() { return readSnapshot(); }''',
'''        /** Called from bridge.html AFTER the backend is known. */
        @JavascriptInterface
        public String snapshotBase64(String which) { return readSnapshot(which); }''', "snapshotBase64")

    s = rep(s,
'''                restored = o.optBoolean("restored");
            } catch (Throwable ignored) {}''',
'''                restored = o.optBoolean("restored");
                backend = o.optString("backend", "wasm");
            } catch (Throwable ignored) {}
            if (backend == null || backend.isEmpty()) backend = "wasm";''', "onReady backend")

    s = rep(s,
'''    public Status loadSnapshot(byte[] fileBytes) throws Exception {
        if (fileBytes == null || fileBytes.length == 0) {
            throw new IllegalArgumentException("快照文件为空");
        }''',
'''    public Status loadSnapshot(byte[] fileBytes) throws Exception {
        if (fileBytes == null || fileBytes.length == 0) {
            throw new IllegalArgumentException("快照文件为空");
        }
        if ("js".equals(backend)) {
            // Be explicit instead of silently failing inside ms_load_b64.
            throw new IllegalStateException(
                "当前设备使用 JS 兼容引擎（QLJS1），无法导入 PC 构建的 MSK3 快照；"
                + "请直接在本设备「重建索引」，或在支持 WasmGC 的设备导入");
        }''', "loadSnapshot guard")

    s = rep(s,
'''    public File snapshotFile() { return new File(app.getFilesDir(), SNAPSHOT); }

    // ------------------------------------------------------------------ storage''',
'''    public File snapshotFile() { return new File(app.getFilesDir(), SNAPSHOT); }

    /** The file the ACTIVE backend reads/writes. Export uses this one. */
    public File currentSnapshotFile() { return snapshotFileFor(backend); }

    private File snapshotFileFor(String which) {
        return new File(app.getFilesDir(), "js".equals(which) ? SNAPSHOT_JS : SNAPSHOT);
    }

    // ------------------------------------------------------------------ storage''', "snapshotFileFor")

    s = rep(s,
'''    private String readSnapshot() {
        File f = snapshotFile();''',
'''    private String readSnapshot(String which) {
        File f = snapshotFileFor(which);''', "readSnapshot")

    s = rep(s,
'''    private void writeSnapshot(String b64) {
        if (b64 == null || b64.isEmpty()) return;
        File f = snapshotFile();
        File tmp = new File(app.getFilesDir(), SNAPSHOT + ".tmp");''',
'''    private void writeSnapshot(String b64) {
        if (b64 == null || b64.isEmpty()) return;
        File f = snapshotFileFor(backend);
        File tmp = new File(app.getFilesDir(), f.getName() + ".tmp");''', "writeSnapshot")

    s = rep(s,
'''        File f = snapshotFile();
        if (f.isFile()) { if (!f.delete()) Log.w(TAG, "snapshot delete failed"); }
        deleteMeta();''',
'''        File f = snapshotFileFor(backend);
        if (f.isFile()) { if (!f.delete()) Log.w(TAG, "snapshot delete failed"); }
        File other = snapshotFileFor("js".equals(backend) ? "wasm" : "js");
        if (other.isFile() && !other.delete()) Log.w(TAG, "other snapshot delete failed");
        deleteMeta();''', "clear")
    return s


# ============================================================ HybridBridge
def hybrid(s):
    if 'put(engine, "backend"' in s:
        return s
    s = rep(s,
'''                put(engine, "restored", s.restored);
                put(engine, "message", s.message);''',
'''                put(engine, "restored", s.restored);
                put(engine, "backend", s.backend);
                put(engine, "message", s.message);''', "state backend")

    s = rep(s,
'''                    return result(r.ok, r.ok
                            ? ("已安装并校验 v" + EnhancedParser.installedVersion(app))
                            : r.message);''',
'''                    JSONObject out = result(r.ok, r.ok
                            ? ("已安装并校验 v" + EnhancedParser.installedVersion(app))
                            : r.message);
                    if (r.alreadyLatest) {
                        out = result(true, r.message);
                        try { out.put("alreadyLatest", true); } catch (Throwable ignored) {}
                    }
                    return out;''', "plugin result")

    s = rep(s,
'''        } catch (Throwable t) {
            return result(false, "重建失败：" + (t.getMessage() == null
                    ? t.getClass().getSimpleName() : t.getMessage()));
        } finally {''',
'''        } catch (Throwable t) {
            String why = t.getMessage() == null
                    ? t.getClass().getSimpleName() : t.getMessage();
            // v0.12.10: this is no longer the expected WasmGC failure. Give an
            // actionable reason rather than a raw engine exception.
            return result(false, "重建失败：" + why
                    + "（可在知识库页重试；若持续失败请清空知识库后重新导入）");
        } finally {''', "rebuild msg")

    s = rep(s,
'''            java.io.File src = MoonseekIndex.get(app).snapshotFile();''',
'''            java.io.File src = MoonseekIndex.get(app).currentSnapshotFile();''', "export file")
    return s


# ============================================================ WebUiActivity probe
def activity(s):
    if 'backend=" + st.backend' in s:
        return s
    s = rep(s,
'''                Log.i(TAG, "MS_ENGINE_BOOT ready=" + st.ready + " ms=" + ms
                        + " msg=" + msg);''',
'''                Log.i(TAG, "MS_ENGINE_BOOT ready=" + st.ready + " ms=" + ms
                        + " backend=" + (st.backend == null ? "" : st.backend)
                        + " msg=" + msg);''', "probe log")
    return s


# ============================================================ bridge.js UI
def bridgejs(s):
    if "alreadyLatest" in s:
        return s
    s = rep(s,
'''      if (installing) {
        installRunning = false;   // close the gate BEFORE writing the result
        if (main) { delete main.dataset.busy; main.disabled = false; }
        if (en) { en.disabled = false; }
        // Result stays on screen, with NO percentage in the final state.
        taskProgress('kbPluginProgress', {
          state: r.ok ? 'ok' : 'err',
          label: r.msg || (r.ok ? '插件已安装' : '未知原因，请检查网络后重试'),
          detail: r.ok ? '已校验 SHA256 并解包 native 库' : '下载或校验未完成，插件未改动'
        });
      }''',
'''      if (installing) {
        installRunning = false;   // close the gate BEFORE writing the result
        if (main) { delete main.dataset.busy; main.disabled = false; }
        if (en) { en.disabled = false; }
        // v0.12.10: a version check that found no update is NOT a download.
        // Show the exact "已是最新版" wording instead of faking a 100% install.
        var latest = !!r.alreadyLatest;
        taskProgress('kbPluginProgress', {
          state: r.ok ? 'ok' : 'err',
          label: r.msg || (r.ok ? '插件已安装' : '未知原因，请检查网络后重试'),
          detail: latest ? '版本号与服务器一致，未下载任何文件'
            : (r.ok ? '已校验 SHA256 并解包 native 库' : '下载或校验未完成，插件未改动')
        });
        mirrorTask({
          state: r.ok ? 'ok' : 'err',
          label: r.msg || (r.ok ? '插件已安装' : '操作失败'),
          detail: latest ? '版本号与服务器一致，未下载任何文件' : ''
        });
      }''', "plugin callback")
    return s


def main():
    rw("app/src/main/java/com/samo/quizlite/EnhancedParser.java", enhanced)
    rw("app/src/main/java/com/samo/quizlite/MoonseekIndex.java", moonseek)
    rw("app/src/main/java/com/samo/quizlite/HybridBridge.java", hybrid)
    rw("app/src/main/java/com/samo/quizlite/WebUiActivity.java", activity)
    rw("app/src/main/assets/webui/bridge.js", bridgejs)
    print("PATCH_ENGINE_V01210_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
