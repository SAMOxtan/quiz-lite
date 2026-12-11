package com.samo.quizlite;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.database.Cursor;
import android.provider.OpenableColumns;
import android.net.Uri;
import android.os.Looper;
import android.provider.Settings;
import android.util.Log;
import android.webkit.JavascriptInterface;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/**
 * The ONLY bridge object exposed to the WebUI. Four exposed bridge
 * methods, no reflection-friendly helpers, no Context/Runtime/System exposure.
 *
 * All state comes from the real stores (QuizPrefs / KnowledgeStore /
 * HistoryStore / FilterRuleStore / EnhancedParser / MoonseekIndex); nothing
 * here is demo data. Slow work runs on a single background executor and is
 * delivered back through Callback.deliver -> window.__ql_cb.
 */
public final class HybridBridge {

    public interface Callback {
        void deliver(String cbId, String json);
    }

    private static final String TAG = "QuizLite.WebUI";
    private final Activity activity;
    private final Context app;
    private final Callback callback;
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    /** v0.12.13: ONE index job at a time. A save during a rebuild sets
        indexDirty; the worker loops instead of starting concurrent rebuilds
        (two rebuilds used to race and could tear down the Wasm/JS engine). */
    private final java.util.concurrent.atomic.AtomicBoolean indexRunning =
            new java.util.concurrent.atomic.AtomicBoolean(false);
    private final java.util.concurrent.atomic.AtomicBoolean indexDirty =
            new java.util.concurrent.atomic.AtomicBoolean(false);
    private volatile long usableCacheTs = 0L;
    private volatile boolean usableCacheVal = false;
    /** Drag / slider writes used to tear down and recreate the long-lived
        SYSTEM_ALERT_WINDOW on every tick. Coalesce to one rebuild per 120 ms. */
    private final android.os.Handler uiHandler =
            new android.os.Handler(Looper.getMainLooper());
    private Runnable pendingOverlayRebuild = null;
    /** P1: a pending 120 ms rebuild used to outlive the Activity and re-show
        the trigger after the settings screen was destroyed. */
    private volatile boolean destroyed = false;

    /** P2/P6: the ONLY path that tears down + recreates the long-lived
        SYSTEM_ALERT_WINDOW. Coalesced to one rebuild per gesture and guarded
        by destroyed, so a late callback can never resurrect a dead window. */
    private void scheduleOverlayRebuild() {
        if (pendingOverlayRebuild != null) {
            uiHandler.removeCallbacks(pendingOverlayRebuild);
        }
        pendingOverlayRebuild = () -> {
            pendingOverlayRebuild = null;
            if (destroyed) return;
            try {
                QuizController.rebuildOverlay(app);
                QuizController.onSettingsChanged(app);
                if (!activity.isFinishing() && !activity.isDestroyed()) {
                    ThemeColors.applySystemBarAppearance(activity.getWindow(),
                            ThemeAppearance.isDark(app));
                }
            } catch (Throwable t) {
                Log.w(TAG, "overlay rebuild", t);
            }
        };
        uiHandler.postDelayed(pendingOverlayRebuild, 120);
    }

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
                    new java.util.LinkedHashMap<String, PendingImport>());
    private static final String PENDING_SP = "quizlite_pending_imports";
    private static final long PENDING_TTL_MS = 2 * 60 * 60 * 1000L;

    public HybridBridge(Activity activity, Callback callback) {
        this.activity = activity;
        this.app = activity.getApplicationContext();
        this.callback = callback;
        restorePendingImports();
    }

    /** A3: pending imports are persisted. A WebView recreate() (rotation,
        appearance change) used to construct a new bridge whose cleanup deleted
        the staged full text while the form still held its importId -- saving
        then silently stored the 8000-char preview instead of the document. */
    private android.content.SharedPreferences pendingSp() {
        return app.getSharedPreferences(PENDING_SP, Context.MODE_PRIVATE);
    }

    private void restorePendingImports() {
        android.content.SharedPreferences sp = pendingSp();
        java.util.Set<String> keep = new java.util.HashSet<>();
        for (java.util.Map.Entry<String, ?> e : sp.getAll().entrySet()) {
            String id = e.getKey();
            try {
                JSONObject j = new JSONObject(String.valueOf(e.getValue()));
                java.io.File f = new java.io.File(j.optString("file", ""));
                long ts = j.optLong("ts", 0L);
                if (!f.isFile() || System.currentTimeMillis() - ts > PENDING_TTL_MS) {
                    deleteQuietly(f);
                    sp.edit().remove(id).apply();
                    continue;
                }
                PendingImport pi = new PendingImport();
                pi.file = f;
                pi.preview = j.optString("preview", "");
                pi.chars = j.optLong("chars", 0L);
                pendingImports.put(id, pi);
                keep.add(f.getAbsolutePath());
            } catch (Throwable t) {
                sp.edit().remove(id).apply();
            }
        }
        java.io.File[] fs = app.getFilesDir().listFiles();
        if (fs == null) return;
        for (java.io.File f : fs) {
            String n = f.getName();
            if (n.startsWith("import_raw_") || n.startsWith("import_text_")
                    || n.startsWith("import_snap_")) deleteQuietly(f);
            else if (n.startsWith("import_clean_")
                    && !keep.contains(f.getAbsolutePath())) deleteQuietly(f);
        }
    }

    private static JSONObject result(boolean ok, String msg) {
        try {
            JSONObject o = new JSONObject();
            o.put("ok", ok);
            o.put("msg", msg == null ? "" : msg);
            return o;
        } catch (Throwable t) {
            return new JSONObject();
        }
    }

    private static String err(Throwable t) {
        return result(false, t.getMessage() == null
                ? t.getClass().getSimpleName() : t.getMessage()).toString();
    }

    private static String str(JSONObject o, String k, String dflt) {
        try { return o.optString(k, dflt); } catch (Throwable t) { return dflt; }
    }

    private static int integer(JSONObject o, String k, int dflt) {
        try { return o.optInt(k, dflt); } catch (Throwable t) { return dflt; }
    }

    private static JSONObject put(JSONObject o, String k, Object v) {
        try { o.put(k, v); } catch (Throwable ignored) {}
        return o;
    }

    // ------------------------------------------------------------------ state
    @JavascriptInterface
    public String state() {
        try {
            QuizPrefs p = new QuizPrefs(app);
            LlmProfile a = p.activeProfile();
            JSONObject o = new JSONObject();

            // C1: versionName comes from the APK manifest, which AGP derives
            // from build.gradle. A literal here used to be a SECOND source
            // that drifted every release. This module does not emit a
            // generated config class, so read the installed package instead.
            String versionName = "?";
            try {
                versionName = app.getPackageManager()
                        .getPackageInfo(app.getPackageName(), 0).versionName;
            } catch (Throwable ignored) {}
            put(o, "version", versionName == null ? "?" : versionName);
            put(o, "configComplete", ConnTrust.complete(a));
            put(o, "connOk", ConnTrust.verified(app, a));
            // D2: connTested / accent / enabled / volumeTrigger were written
            // on every state() call but never read by the WebUI. Dropped.
            put(o, "appearance", ThemeAppearance.mode(app));
            put(o, "effectiveDark", ThemeAppearance.isDark(app));
            // The "配色" chips live under the TRIGGER BUTTON group, so their
            // labels come from TriggerStyle, not ThemeColors. Previously the
            // chip labels were a different set entirely and never highlighted.
            put(o, "accentLabel", TriggerStyle.COLOR_LABELS[
                    TriggerStyle.indexOfColor(p.getTriggerColorMode())]);
            put(o, "accentIsCustom",
                    TriggerStyle.COLOR_CUSTOM.equals(p.getTriggerColorMode()));
            put(o, "accentCustom", TriggerStyle.customHex(p.getTriggerCustomRgb()));
            put(o, "ragTopK", p.getRagTopK());
            // A5: ONE predicate drives both the UI hint and the native stage
            // limit. `plugin.enabled` alone promised 64 MB even when the .so
            // was missing, so big files were accepted then refused.
            put(o, "importMaxMb", usableCached()
                    ? 64 : DocumentParser.MAX_FILE_BYTES / 1024 / 1024);
            JSONArray topKOpts = new JSONArray();
            for (int v : QuizPrefs.RAG_TOP_K_OPTIONS) topKOpts.put(v);
            put(o, "ragTopKOptions", topKOpts);
            put(o, "shapeLabel", TriggerStyle.shapeLabel(p.getTriggerShape()));
            put(o, "alpha", p.getOverlayAlpha());
            put(o, "autoDismiss", p.getAutoDismissSeconds());
            // R13: one shared label implementation (was JVM-tested, zero callers).
            put(o, "dismissLabel", OverlayStyle.dismissLabel(p.getAutoDismissSeconds()));
            // R2: a file result that survived a process recycle.
            put(o, "fileRecovery", p.fileRecovery());
            put(o, "triggerSize", p.getTriggerSizeDp());
            put(o, "timeout", a.timeoutSeconds);
            put(o, "knowledgeEnabled", p.isKnowledgeEnabled());
            put(o, "filterEnabled", p.isFilterEnabled());
            // SYSTEM_ALERT_WINDOW is a HARD prerequisite for the floating
            // "answer" button. Without it the button cannot be drawn at all:
            // force it off, remember the reason, and auto-enable exactly once
            // when the user returns from the system permission screen.
            boolean overlayGranted = Settings.canDrawOverlays(app);
            boolean floating = p.isFloatingTriggerEnabled();
            if (!overlayGranted && floating) {
                p.setFloatingTriggerEnabled(false);
                p.setTriggerPendingAutoEnable(true);
                floating = false;
                // P7: the GRANT branch called onSettingsChanged, the REVOKE
                // branch did not. A live button stayed on screen until the ROM
                // reclaimed it. Remove it through the same path.
                QuizController.onSettingsChanged(app);
                Log.i(TAG, "overlay permission missing -> floating trigger removed");
            } else if (overlayGranted && p.isTriggerPendingAutoEnable()) {
                p.setFloatingTriggerEnabled(true);
                p.setTriggerPendingAutoEnable(false);
                floating = true;
                QuizController.onSettingsChanged(app);
                Log.i(TAG, "overlay permission granted -> floating trigger auto-enabled");
            } else if (!overlayGranted) {
                floating = false;   // stale pref must not claim otherwise
            }
            put(o, "floatingTrigger", floating);
            put(o, "a11y", accessibilityEnabled());
            put(o, "overlay", overlayGranted);

            JSONObject engine = new JSONObject();
            int chunks = 0;
            try {
                // v0.12.13: status() used to be called TWICE per refresh.
                MoonseekIndex.Status s = MoonseekIndex.get(app).status();
                chunks = s.docs;
                put(engine, "ready", s.ready);
                put(engine, "docs", s.docs);
                put(engine, "terms", s.terms);
                put(engine, "restored", s.restored);
                put(engine, "backend", s.backend);
                put(engine, "message", s.message);
                put(engine, "indexing", indexRunning.get());
            } catch (Throwable t) {
                put(engine, "ready", false);
                put(engine, "message", "引擎状态不可读");
                put(engine, "indexing", indexRunning.get());
            }
            put(o, "engine", engine);
            KnowledgeStore ks = new KnowledgeStore(app);
            try {
                put(o, "kb", new JSONObject()
                        .put("count", ks.count())
                        .put("enabled", ks.listEnabled().size())
                        .put("chunks", chunks));
                JSONArray kl = new JSONArray();
                for (KnowledgeStore.Entry e : ks.list()) {
                    kl.put(new JSONObject()
                            .put("id", e.id)
                            .put("name", e.name)
                            .put("packages", e.packages)
                            .put("chars", e.charCount())
                            .put("enabled", e.enabled));
                }
                put(o, "knowledgeList", kl);
            } finally {
                ks.close();
            }

            List<FilterRule> rules = FilterRuleStore.load(app);
            // R13: ScreenFilter.ruleCount() had a JVM test but no production
            // caller; state() counted enabled rules a SECOND time.
            int ren = new ScreenFilter(rules, "").ruleCount();
            JSONArray rl = new JSONArray();
            for (FilterRule r : rules) {
                rl.put(new JSONObject()
                        .put("id", r.id)
                        .put("type", r.type)
                        .put("typeLabel", FilterRule.typeLabel(r.type))
                        .put("scopePkg", r.scopePkg)
                        .put("pattern", r.pattern)
                        .put("label", r.label)
                        .put("enabled", r.enabled));
            }
            put(o, "rules", new JSONObject().put("count", rules.size()).put("enabled", ren));
            put(o, "rulesList", rl);

            // v0.12.11: the editor's type list comes from the SAME enum the
            // engine matches on. No second hardcoded list in JS.
            // C3: hints live in FilterRule next to TYPES. The old local array
            // was indexed by TYPES.length, so adding a type crashed state().
            JSONArray types = new JSONArray();
            for (int i = 0; i < FilterRule.TYPES.length; i++) {
                JSONObject t = new JSONObject();
                put(t, "value", FilterRule.TYPES[i]);
                put(t, "label", FilterRule.TYPE_LABELS[i]);
                put(t, "hint", FilterRule.typeHint(FilterRule.TYPES[i]));
                types.put(t);
            }
            put(o, "ruleTypes", types);

            // The "推荐/建议屏蔽" card is driven by REAL accumulated stats,
            // not by the prototype's fake "底部广告条" copy.
            JSONArray sug = new JSONArray();
            // F2: with the filter switch OFF no rule can fire, so showing
            // "添加规则" suggestions would be a lie. Hide the whole card.
            // `a` is already taken by the active LlmProfile above; real javac
            // (unlike the syntax-only checker) rejects a redeclaration here.
            if (p.isFilterEnabled()) {
                for (ScreenFilter.Advice ad : currentAdvices()) {
                    if (ad == null || ad.rule == null || ad.seen == null) continue;
                    if (adviceAlreadyRule(ad, rules)) continue;
                    JSONObject so = new JSONObject();
                    put(so, "id", ScreenFilter.ignoredKey(ad.seen.pkg, ad.seen.key));
                    put(so, "pattern", ad.rule.pattern);
                    put(so, "typeLabel", FilterRule.typeLabel(ad.rule.type));
                    put(so, "reason", ad.reason == null ? "" : ad.reason);
                    sug.put(so);
                }
            }
            put(o, "suggestions", sug);

            HistoryStore hs = new HistoryStore(app);
            try {
                put(o, "history", new JSONObject().put("count", hs.count()));
                JSONArray hl = new JSONArray();
                for (HistoryStore.Entry e : hs.list("", 60)) {
                    hl.put(new JSONObject()
                            .put("id", e.id)
                            .put("question", e.questionPreview())
                            .put("answer", e.answerPreview())
                            .put("ok", e.ok)
                            .put("knowledge", e.knowledge));
                }
                put(o, "historyList", hl);
            } finally {
                hs.close();
            }

            put(o, "plugin", new JSONObject()
                    .put("installed", EnhancedParser.installed(app))
                    .put("version", EnhancedParser.installedVersion(app))
                    .put("enabled", EnhancedParser.enabled(app))
                    .put("usable", EnhancedParser.usable(app))
                    // C2: the displayed size is the REAL apk size, not "9.0 MB"
                    .put("sizeLabel", EnhancedParser.pluginSizeLabel(app))
                    .put("source", EnhancedParser.source(app))
                    .put("sourceLabel", EnhancedParser.sourceLabel(app))
                    .put("baseUrl", EnhancedParser.baseUrl(app)));

            put(o, "active", profileJson(a, p.activeProfileId().equals(a.id)));
            JSONArray cfgs = new JSONArray();
            for (LlmProfile c : p.listProfiles()) {
                cfgs.put(profileJson(c, p.activeProfileId().equals(c.id)));
            }
            put(o, "configs", cfgs);
            return o.toString();
        } catch (Throwable t) {
            Log.e(TAG, "state failed", t);
            return err(t);
        }
    }

    private static JSONObject profileJson(LlmProfile p, boolean active) {
        JSONObject o = new JSONObject();
        put(o, "id", p.id);
        put(o, "name", p.name);
        put(o, "baseUrl", p.baseUrl);
        // SECURITY: the plaintext key must not enter the WebView JS heap/DOM.
        // config_save() falls back to the stored key when the field is empty.
        put(o, "hasApiKey", p.apiKey != null && !p.apiKey.isEmpty());
        put(o, "model", p.model);
        put(o, "systemPrompt", p.systemPrompt);
        put(o, "timeoutSeconds", p.timeoutSeconds);
        put(o, "fullEndpoint", p.fullEndpoint);
        put(o, "active", active);
        return o;
    }

    private static String labelForMode(String mode) {
        for (int i = 0; i < ThemeColors.MODES.length; i++) {
            if (ThemeColors.MODES[i].equals(mode)) return ThemeColors.LABELS[i];
        }
        return ThemeColors.LABELS[0];
    }

    private boolean accessibilityEnabled() {
        try {
            String s = Settings.Secure.getString(app.getContentResolver(),
                    Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
            return s != null && s.contains(app.getPackageName());
        } catch (Throwable t) {
            return false;
        }
    }

    // ------------------------------------------------------------- sync actions
    @JavascriptInterface
    public String act(String name, String payloadJson) {
        try {
            final JSONObject p = payloadJson == null ? new JSONObject()
                    : new JSONObject(payloadJson);
            // Android docs: addJavascriptInterface is SYNCHRONOUS -- the JS
            // execution environment blocks until this method returns.
            // v0.12.13: the old code ALWAYS hopped to the UI thread and waited
            // on a CountDownLatch, so every click paid a thread hop + waited
            // behind whatever the main thread was doing (up to 6 s). Only
            // actions that touch an Activity/Window still need that hop.
            if (needsMain(name)) {
                if (Looper.myLooper() == Looper.getMainLooper()) {
                    return dispatchAndApply(name, p).toString();
                }
                final AtomicReference<String> out = new AtomicReference<>();
                final CountDownLatch latch = new CountDownLatch(1);
                activity.runOnUiThread(() -> {
                    try { out.set(dispatchAndApply(name, p).toString()); }
                    catch (Throwable t) { out.set(err(t)); }
                    finally { latch.countDown(); }
                });
                if (!latch.await(6, TimeUnit.SECONDS)) {
                    return result(false, "主线程响应超时").toString();
                }
                String v = out.get();
                return v == null ? result(false, "无响应").toString() : v;
            }
            return dispatchAndApply(name, p).toString();
        } catch (Throwable t) {
            Log.e(TAG, "act " + name + " failed", t);
            return err(t);
        }
    }

    /** Only these dispatch paths call startActivity / touch the Activity window. */
    private static boolean needsMain(String name) {
        // P2: appearance no longer hops here -- its window work goes through
        // the debounced main-looper Runnable above. Only startActivity needs
        // the Activity on the calling side.
        return "open_permission".equals(name);
    }

    /** Settings written by the WebUI must reach the NATIVE floating windows too.
        Window / notifier work is posted to main asynchronously: it no longer
        blocks the synchronous JS bridge call. */
    private JSONObject dispatchAndApply(String name, JSONObject p) {
        JSONObject r = dispatch(name, p);
        if (r.optBoolean("ok", false)) {
            // P6: side effects need the payload so `setting` can distinguish
            // a timeout change (no View involved) from a trigger style change.
            if (Looper.myLooper() == Looper.getMainLooper()) {
                applySideEffects(name, p);
            } else {
                activity.runOnUiThread(() -> {
                    try { applySideEffects(name, p); }
                    catch (Throwable t) { Log.w(TAG, "side effect " + name, t); }
                });
            }
        }
        return r;
    }

    /** v0.12.13: ONE source of truth for "is the plugin really loadable".
        state() is called on every refresh; listing the lib dir each time is
        wasteful, so cache for 600 ms. */
    private boolean usableCached() {
        long now = System.currentTimeMillis();
        if (now - usableCacheTs > 600L) {
            usableCacheVal = EnhancedParser.usable(app);
            usableCacheTs = now;
        }
        return usableCacheVal;
    }

    /** Single-flight, coalescing index rebuild with a REAL result delivered
        back to the WebUI. Previously the background rebuild had no callback
        at all, so S.engine.docs never changed and users had to press the
        manual "重建索引" button just to see the number update. */
    private void scheduleIndexRebuild() {
        indexDirty.set(true);
        if (!indexRunning.compareAndSet(false, true)) return;
        io.execute(() -> {
            try {
                while (indexDirty.compareAndSet(true, false)) {
                    JSONObject r = rebuildIndex();
                    JSONObject out = new JSONObject();
                    put(out, "ok", r.optBoolean("ok", false));
                    put(out, "msg", r.optString("msg", ""));
                    put(out, "chunks", chunksFromIndexResult(r));
                    put(out, "indexing", true);
                    try { callback.deliver("__index", out.toString()); }
                    catch (Throwable t) { Log.w(TAG, "index deliver", t); }
                }
            } finally {
                indexRunning.set(false);
                JSONObject out = new JSONObject();
                put(out, "ok", true);
                put(out, "indexing", false);
                put(out, "done", true);
                try { callback.deliver("__index", out.toString()); }
                catch (Throwable ignored) {}
                // A save that arrived exactly while we were flipping the flag.
                if (indexDirty.get()) scheduleIndexRebuild();
            }
        });
    }

    private static int chunksFromIndexResult(JSONObject r) {
        String m = r.optString("msg", "");
        java.util.regex.Matcher x = java.util.regex.Pattern
                .compile("(\\d+) 个片段").matcher(m);
        return x.find() ? Integer.parseInt(x.group(1)) : 0;
    }

    private void applySideEffects(String name, JSONObject p) {
        try {
            switch (name) {
                case "appearance":
                    // P2: SAME debounced path as every other appearance write.
                    scheduleOverlayRebuild();
                    break;
                case "alpha": case "setting": case "accent":
                case "accent_custom":
                    // P6: only a Context (dark/light) change needs a full
                    // window rebuild. QuizOverlay.setTriggerButton() already
                    // rebuilds the button on a genuine styleKey change, and
                    // show() already reapplies alpha. Tearing down the whole
                    // window for a timeout / auto-dismiss edit also deleted a
                    // visible answer card for no reason.
                    QuizController.onSettingsChanged(app);
                    break;
                case "toggle":
                case "config_save": case "config_active": case "config_delete":
                case "config_new": case "rule_add":
                case "rule_delete": case "rule_toggle":
                    QuizController.onSettingsChanged(app);
                    break;
                case "kb_toggle":
                case "kb_add": case "kb_update": case "kb_delete": case "kb_clear":
                    QuizController.onSettingsChanged(app);
                    // v0.12.13: coalesced + reported. No silent fire-and-forget,
                    // no concurrent rebuilds, no swallowed failures.
                    // v0.12.21: DISABLING a library changes the index corpus.
                    // rebuild() drops it as a stale doc via delete_many;
                    // re-enabling streams it back. Previously kb_toggle sat in
                    // the onSettingsChanged-only group, so disabled chunks
                    // stayed in moonseek and kept matching answers.
                    scheduleIndexRebuild();
                    break;
                default:
                    break;
            }
        } catch (Throwable t) {
            Log.w(TAG, "side effect " + name + " failed", t);
        }
    }

    private JSONObject dispatch(String name, JSONObject p) {
        QuizPrefs prefs = new QuizPrefs(app);
        switch (name) {
            case "open_permission": {
                String which = str(p, "which", "a11y");
                try {
                    Intent i;
                    if ("overlay".equals(which)) {
                        i = new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                                Uri.parse("package:" + app.getPackageName()));
                    } else {
                        i = new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS);
                    }
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    activity.startActivity(i);
                    return result(true, "已打开系统设置");
                } catch (Throwable t) {
                    return result(false, "无法打开系统设置：" + t.getMessage());
                }
            }
            case "copy": {
                try {
                    ClipboardManager cm = (ClipboardManager) app.getSystemService(Context.CLIPBOARD_SERVICE);
                    cm.setPrimaryClip(ClipData.newPlainText("QuizLite", str(p, "text", "")));
                    return result(true, "已复制");
                } catch (Throwable t) {
                    return result(false, "复制失败");
                }
            }
            case "appearance": {
                ThemeAppearance.setMode(app, str(p, "mode", ThemeAppearance.SYSTEM));
                return result(true, "");
            }
            case "apply_appearance": {
                // Rebuild the long-lived SYSTEM_ALERT_WINDOW so an already
                // visible bubble/card picks up the new size, shape, colour and
                // opacity immediately instead of only on the next trigger.
                QuizController.rebuildOverlay(app);
                QuizController.onSettingsChanged(app);
                return result(true, "已重建悬浮窗");
            }
            case "accent": {
                // "跟随主题" is the only non-custom choice; the custom colour
                // is written by accent_custom. Both write the SAME pref pair.
                prefs.setTriggerColorMode(TriggerStyle.COLOR_BRAND);
                prefs.setThemeMode(ThemeColors.WALLPAPER);
                return result(true, "");
            }
            case "accent_custom": {
                int rgb = TriggerStyle.parseHex(str(p, "hex", ""),
                        TriggerStyle.CUSTOM_DEFAULT);
                prefs.setTriggerCustomRgb(rgb);
                prefs.setTriggerColorMode(TriggerStyle.COLOR_CUSTOM);
                return result(true, TriggerStyle.customHex(rgb));
            }
            case "rag_topk": {
                prefs.setRagTopK(integer(p, "value", prefs.getRagTopK()));
                return result(true, "");
            }
            case "plugin_source": {
                String v = str(p, "value", EnhancedParser.SOURCE_AUTO);
                if (!EnhancedParser.validSource(v)) {
                    return result(false, "未知的下载源：" + v);
                }
                EnhancedParser.setSource(app, v);
                return result(true, EnhancedParser.sourceLabel(app));
            }
            case "alpha": {
                int v = integer(p, "value", prefs.getOverlayAlpha());
                prefs.setOverlayAlpha(v);
                // The trigger bubble reads triggerAlpha, the answer card reads
                // overlayAlpha. Keep them in sync so the preview matches both.
                prefs.setTriggerAlpha(v);
                return result(true, "");
            }
            case "setting": {
                if (p.has("trigger_size")) {
                    prefs.setTriggerSizeDp(integer(p, "trigger_size", prefs.getTriggerSizeDp()));
                }
                if (p.has("auto_dismiss")) {
                    prefs.setAutoDismissSeconds(integer(p, "auto_dismiss", prefs.getAutoDismissSeconds()));
                }
                if (p.has("timeout")) {
                    LlmProfile a = prefs.activeProfile();
                    a.timeoutSeconds = integer(p, "timeout", a.timeoutSeconds);
                    if (a.timeoutSeconds < LlmProfile.TIMEOUT_MIN) a.timeoutSeconds = LlmProfile.TIMEOUT_MIN;
                    if (a.timeoutSeconds > LlmProfile.TIMEOUT_MAX) a.timeoutSeconds = LlmProfile.TIMEOUT_MAX;
                    prefs.upsertProfile(a);
                }
                if (p.has("trigger_shape")) {
                    String v = str(p, "trigger_shape", "");
                    if (!v.isEmpty()) {
                        prefs.setTriggerShape("圆角方形".equals(v)
                                ? TriggerStyle.SHAPE_ROUNDED : TriggerStyle.SHAPE_CIRCLE);
                    }
                }
                return result(true, "");
            }
            case "toggle": {
                String key = str(p, "key", "");
                switch (key) {
                    case "enabled": prefs.setEnabled(!prefs.isEnabled()); break;
                    case "knowledge": prefs.setKnowledgeEnabled(!prefs.isKnowledgeEnabled()); break;
                    case "filter": prefs.setFilterEnabled(!prefs.isFilterEnabled()); break;
                    case "floatingTrigger":
                        if (!Settings.canDrawOverlays(app)) {
                            return result(false, "请先开启「悬浮窗权限」");
                        }
                        prefs.setFloatingTriggerEnabled(!prefs.isFloatingTriggerEnabled());
                        // A manual toggle is an explicit choice: cancel any
                        // pending auto-enable so we never switch it back on.
                        prefs.setTriggerPendingAutoEnable(false);
                        break;
                    case "volumeTrigger": prefs.setVolumeTriggerEnabled(!prefs.isVolumeTriggerEnabled()); break;
                    default: return result(false, "未知开关：" + key);
                }
                return result(true, "");
            }
            case "config_active": {
                prefs.setActiveProfileId(str(p, "id", ""));
                // S8: a test of the PREVIOUS form must not linger.
                ConnTrust.clearProbe(app);
                return result(true, "");
            }
            case "file_recovery_clear": {
                prefs.clearFileRecovery();
                return result(true, "");
            }
            case "config_save": {
                // v0.12.19 #2: DO NOT invalidate here. v0.12.3's "editing
                // invalidates the old test" rule was written BEFORE the
                // test-the-form-then-save flow existed, and it destroyed the
                // very result the user had just obtained.
                String id = str(p, "id", "");
                LlmProfile base = null;
                for (LlmProfile c : prefs.listProfiles()) {
                    if (c.id.equals(id)) { base = c; break; }
                }
                LlmProfile profile = formProfile(p, base);
                profile.name = str(p, "name", profile.name);
                // A2/R7: fullEndpoint is persisted; an omitted key keeps the
                // stored value (formProfile already applied it when present).
                profile.fullEndpoint = p.has("fullEndpoint")
                        ? p.optBoolean("fullEndpoint", false) : profile.fullEndpoint;
                profile.normalise();
                prefs.upsertProfile(profile);
                prefs.setActiveProfileId(profile.id);
                // R8: saving really enables the service switch.
                prefs.setEnabled(true);
                // Adopt the successful test ONLY if the saved profile is
                // exactly the form that was tested; otherwise stay 待验证.
                boolean verified = ConnTrust.adopt(app, profile);
                return result(true, verified ? "已保存，配置已生效" : "已保存");
            }
            case "config_new": {
                LlmProfile c = LlmProfile.defaults(LlmProfile.newId(), "新配置");
                ConnTrust.clearProbe(app);
                prefs.upsertProfile(c);
                prefs.setActiveProfileId(c.id);
                JSONObject r = result(true, "");
                put(r, "id", c.id);
                put(r, "config", profileJson(c, true));
                return r;
            }
            case "config_delete": {
                String id = str(p, "id", "");
                if (prefs.profileCount() <= 1) return result(false, "至少保留一套配置");
                prefs.deleteProfile(id);
                ConnTrust.clearProbe(app);
                return result(true, "已删除");
            }
            case "kb_toggle": {
                long id = Long.parseLong(str(p, "id", "-1"));
                KnowledgeStore ks = new KnowledgeStore(app);
                try {
                    KnowledgeStore.Entry e = ks.get(id);
                    if (e == null) return result(false, "资料不存在");
                    e.enabled = !e.enabled;
                    // null fullText = metadata-only: never replaces the full text file.
                    ks.upsert(e, (String) null);
                    return result(true, "");
                } finally {
                    ks.close();
                }
            }
            case "rule_add": {
                // v0.12.11: all five rule types, a note and regex validation
                // are back. The HTML migration had reduced every rule to a
                // hardcoded TEXT_REGEX with pattern == label.
                String type = str(p, "type", FilterRule.TEXT_REGEX);
                String pkg = str(p, "scopePkg", "").trim();
                String pattern = str(p, "pattern", "");
                String label = str(p, "label", "");
                // F7: reject instead of silently downgrading to TEXT_REGEX.
                if (!FilterRule.isValidType(type)) {
                    return result(false, "未知规则类型：" + type);
                }
                if (pattern.trim().isEmpty()) return result(false, "匹配内容不能为空");
                // F5: a malformed package can never match anything.
                if (!pkg.isEmpty() && !FilterRule.validPackage(pkg)) {
                    return result(false, "App 包名格式不正确，应类似 com.tencent.mm");
                }
                FilterRule r = FilterRule.create(type, pkg, pattern,
                        label.trim().isEmpty() ? pattern : label);
                String err = r.validate();
                if (err != null) return result(false, err);
                // F3: full cap -> explicit refusal, no silent deletion.
                if (!FilterRuleStore.upsert(app, r)) {
                    return result(false, "规则已达上限（" + FilterRuleStore.MAX_RULES
                            + " 条），请先删除不用的规则");
                }
                // F5/F2: the success message must be honest about the rule not
                // being able to fire yet (JS now shows this msg).
                String note = "";
                if (!prefs.isFilterEnabled()) {
                    note = "规则已保存，但「读屏过滤」当前已关闭，开启后才会生效";
                } else if (!pkg.isEmpty() && !seenPackage(pkg)) {
                    note = "规则已保存；本机还没有该 App 的读屏记录，首次读取后生效";
                }
                return result(true, note.isEmpty() ? "已添加规则" : note);
            }
            case "rule_accept": case "rule_ignore": {
                String id = str(p, "id", "");
                ScreenFilter.Advice found = null;
                for (ScreenFilter.Advice cand : currentAdvices()) {
                    if (cand != null && cand.seen != null
                            && ScreenFilter.ignoredKey(cand.seen.pkg, cand.seen.key).equals(id)) {
                        found = cand;
                        break;
                    }
                }
                if (found == null) return result(false, "建议已失效，请刷新后重试");
                String note = "";
                if ("rule_accept".equals(name)) {
                    // G3: the master switch off means NO rule can fire. Match
                    // rule_add's honesty instead of silently storing one.
                    if (!prefs.isFilterEnabled()) {
                        return result(false, "「读屏过滤」当前已关闭，开启后才会生效");
                    }
                    String err = found.rule.validate();
                    if (err != null) return result(false, err);
                    FilterRule existing = matchingRule(found, FilterRuleStore.load(app));
                    if (existing == null) {
                        if (!FilterRuleStore.upsert(app, found.rule)) {
                            return result(false, "规则已达上限（" + FilterRuleStore.MAX_RULES
                                    + " 条），请先删除不用的规则");
                        }
                        note = "已添加规则";
                    } else if (!existing.enabled) {
                        // G1: re-enable the SAME rule. Inserting found.rule
                        // here would leave a disabled + an enabled duplicate
                        // with identical content.
                        existing.enabled = true;
                        FilterRuleStore.upsert(app, existing);
                        note = "已启用已有规则";
                    } else {
                        note = "规则已存在";
                    }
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
                return result(true, note.isEmpty()
                        ? "已忽略建议" : note);
            }
            case "rule_delete": {
                FilterRuleStore.remove(app, str(p, "id", ""));
                return result(true, "已删除");
            }
            case "rule_toggle": {
                String id = str(p, "id", "");
                for (FilterRule r : FilterRuleStore.load(app)) {
                    if (r.id.equals(id)) {
                        r.enabled = !r.enabled;
                        // Updating an existing rule can never exceed the cap.
                        FilterRuleStore.upsert(app, r);
                        return result(true, "");
                    }
                }
                return result(false, "规则不存在");
            }
            // ---- Knowledge base: 100% HTML, no native Activity ----------
            case "kb_get": {
                long id = idOf(p);
                KnowledgeStore ks = new KnowledgeStore(app);
                try {
                    KnowledgeStore.Entry e = ks.get(id);
                    if (e == null) return result(false, "资料不存在");
                    String text = readEntry(ks, e);
                    JSONObject o = result(true, "");
                    // JSONObject.put() declares a CHECKED JSONException. The
                    // chain form only compiles inside a method that throws;
                    // dispatch() does not. Use the safe helper, which catches.
                    JSONObject en = new JSONObject();
                    put(en, "id", e.id);
                    put(en, "name", e.name);
                    put(en, "packages", e.packages);
                    put(en, "content", text);
                    put(en, "enabled", e.enabled);
                    // A1: the textarea gets a PREVIEW, never the full private
                    // file. Say so explicitly so saving can preserve the file.
                    put(en, "hasFullText", e.hasFullTextFile());
                    put(en, "fullChars", e.charCount());
                    put(en, "previewTruncated", e.hasFullTextFile()
                            && e.charCount() > text.length());
                    put(o, "entry", en);
                    return o;
                } finally { ks.close(); }
            }
            case "kb_add": case "kb_update": {
                long id = idOf(p);
                KnowledgeStore ks = new KnowledgeStore(app);
                try {
                    KnowledgeStore.Entry e = id > 0 ? ks.get(id)
                            : new KnowledgeStore.Entry();
                    if (e == null) e = new KnowledgeStore.Entry();
                    e.name = str(p, "name", "未命名资料");
                    e.packages = str(p, "packages", "");
                    e.enabled = p.optBoolean("enabled", true);
                    String text = str(p, "content", "");
                    if (text.trim().isEmpty()) return result(false, "资料内容不能为空");
                    if (ks.count() >= KnowledgeStore.MAX_LIBS && id <= 0) {
                        return result(false, "资料已达 " + KnowledgeStore.MAX_LIBS + " 条上限");
                    }
                    // v0.12.11: an unedited import preview means the FULL
                    // staged text file is authoritative. If the user edited
                    // the textarea, their edit wins and the staged file dies.
                    PendingImport pi = takePendingImport(str(p, "importId", ""));
                    // A1: when editing an existing big document, an UNCHANGED
                    // preview must keep the private full-text file. Passing a
                    // null body to upsert() updates metadata only.
                    boolean keepFullText = id > 0 && pi == null
                            && p.optBoolean("contentUnchanged", false)
                            && p.optBoolean("hasFullText", false)
                            && e.hasFullTextFile();
                    long newId;
                    String msg;
                    if (pi != null && pi.file != null && pi.file.isFile()
                            && text.equals(pi.preview)) {
                        newId = ks.upsert(e, pi.file);
                        deleteQuietly(pi.file);
                        if (newId < 0) return result(false, "完整文本写入失败");
                        msg = id > 0 ? "已更新资料（保留全文）" : "已添加资料（全文已入库）";
                    } else if (keepFullText) {
                        if (pi != null) deleteQuietly(pi.file);
                        newId = ks.upsert(e, (String) null);
                        msg = "已更新资料（全文 " + e.charCount() + " 字保持不变）";
                    } else {
                        if (pi != null) deleteQuietly(pi.file);
                        newId = ks.upsert(e, text);
                        msg = (id > 0 ? "已更新资料" : "已添加资料")
                                + "（正文为编辑框内容，共 " + text.length() + " 字）";
                    }
                    JSONObject o = result(true, msg);
                    put(o, "id", newId);
                    return o;
                } finally { ks.close(); }
            }
            case "kb_delete": {
                long id = idOf(p);
                KnowledgeStore ks = new KnowledgeStore(app);
                try { ks.delete(id); } finally { ks.close(); }
                return result(true, "已删除资料");
            }
            case "kb_clear": {
                KnowledgeStore ks = new KnowledgeStore(app);
                try { ks.clear(); } finally { ks.close(); }
                try { MoonseekIndex.get(app).clear(); } catch (Throwable ignored) {}
                return result(true, "知识库与索引已清空");
            }
            case "history_delete": {
                long id = idOf(p);
                HistoryStore hs = new HistoryStore(app);
                try { hs.delete(id); } finally { hs.close(); }
                return result(true, "已删除记录");
            }
            /** SAF file pickers are launched by the WebUI host, not by a page. */
            case "kb_pick": {
                String kind = str(p, "kind", "");
                String cbId = str(p, "cbId", "");
                if (!(activity instanceof WebUiActivity)) {
                    return result(false, "文件选择器不可用");
                }
                try {
                    ((WebUiActivity) activity).openFilePicker(kind, cbId);
                    return result(true, "");
                } catch (Throwable t) {
                    return result(false, "打不开文件选择器：" + t.getMessage());
                }
            }
            case "history_clear": {
                HistoryStore hs = new HistoryStore(app);
                try { hs.clear(); } finally { hs.close(); }
                return result(true, "已清空");
            }
            default:
                return result(false, "未知动作：" + name);
        }
    }

    // ------------------------------------------------------------ async actions
    @JavascriptInterface
    public void actAsync(String name, String payloadJson, String cbId) {
        io.execute(() -> {
            String out;
            try {
                out = runAsync(name, payloadJson == null ? new JSONObject()
                        : new JSONObject(payloadJson)).toString();
            } catch (Throwable t) {
                Log.e(TAG, "actAsync " + name + " failed", t);
                out = err(t);
            }
            final String json = out;
            try { callback.deliver(cbId, json); }
            catch (Throwable t) { Log.e(TAG, "deliver failed", t); }
        });
    }

    private JSONObject runAsync(String name, JSONObject p) {
        switch (name) {
            case "test_connection": return testConnection(p);
            case "rebuild":
                // Manual rebuild uses the SAME single-flight scheduler, so it
                // cannot race with an automatic one. The result reaches WebUI
                // through the __index channel; this return value is a fallback
                // for older callers only.
                scheduleIndexRebuild();
                return result(true, "索引重建已开始");
            case "plugin_install": case "plugin_update": {
                // A freshly installed plugin must be usable immediately: the
                // old code left `enabled=false`, so the very next import
                // silently fell back to the built-in parser. Never re-enable
                // on an UPDATE -- that would override an explicit user choice.
                final boolean wasInstalled = EnhancedParser.installed(app);
                try {
                    Log.i(TAG, "plugin install start (download + sha256 verify)");
                    // Real byte-level progress on the SAME bridge channel.
                    // WebUiActivity.deliver() hops back to the main thread.
                    EnhancedParser.InstallResult r = EnhancedParser.install(app,
                            (stage, pct, detail) -> {
                                try {
                                    JSONObject o = new JSONObject();
                                    put(o, "stage", stage);
                                    put(o, "pct", pct);
                                    put(o, "detail", detail);
                                    callback.deliver("__progress", o.toString());
                                } catch (Throwable ignored) {}
                            });
                    if (r.ok && !wasInstalled && !r.alreadyLatest) {
                        EnhancedParser.setEnabled(app, true);
                        Log.i(TAG, "first plugin install -> auto-enabled");
                    }
                    JSONObject out = result(r.ok, r.ok
                            ? ("已安装并校验 v" + EnhancedParser.installedVersion(app))
                            : r.message);
                    if (r.alreadyLatest) {
                        out = result(true, r.message);
                        try { out.put("alreadyLatest", true); } catch (Throwable ignored) {}
                    }
                    return out;
                } catch (Throwable t) {
                    return result(false, "安装失败：" +
                            (t.getMessage() == null ? t.getClass().getSimpleName() : t.getMessage()));
                }
            }
            case "plugin_toggle": {
                EnhancedParser.setEnabled(app, !EnhancedParser.enabled(app));
                return result(true, EnhancedParser.enabled(app) ? "已启用" : "已停用");
            }
            case "plugin_uninstall": {
                EnhancedParser.uninstall(app);
                return result(true, "已卸载");
            }
            case "plugin_probe": {
                return result(true, EnhancedParser.probe(app));
            }
            default: return result(false, "未知异步动作：" + name);
        }
    }

    /** C4: ONE definition of "this advice is already a rule", used both when
        hiding suggestions in state() and when accepting one. Two copies of
        this predicate used to be able to drift apart. */
    /** v0.12.22 G1: the FIRST rule with the same content, enabled or not. */
    private static FilterRule matchingRule(ScreenFilter.Advice ad,
                                           List<FilterRule> rules) {
        if (ad == null || ad.rule == null || rules == null) return null;
        for (FilterRule r : rules) {
            if (r != null && ScreenFilter.sameContent(ad.rule, r)) return r;
        }
        return null;
    }

    /** G1: a DISABLED rule must NOT suppress the suggestion card -- the user
        may want it back. The old comparison ignored r.enabled entirely. */
    private static boolean adviceAlreadyRule(ScreenFilter.Advice ad,
                                             List<FilterRule> rules) {
        FilterRule r = matchingRule(ad, rules);
        return r != null && r.enabled;
    }

    /** F5: has the accessibility service ever read this foreground package? */
    private boolean seenPackage(String pkg) {
        FilterStatsStore st = null;
        try {
            st = new FilterStatsStore(app);
            for (String k : st.knownPackages()) {
                if (k != null && k.equals(pkg)) return true;
            }
        } catch (Throwable ignored) {
        } finally {
            if (st != null) { try { st.close(); } catch (Throwable ignored) {} }
        }
        return false;
    }

    /** Real, accumulated "repeated control" suggestions. Purely local. */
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

    private static long idOf(JSONObject p) {
        try { return Long.parseLong(str(p, "id", "0")); }
        catch (Throwable t) { return 0L; }
    }

    /** A1: an editor preview, NOT the full text. 4x the cap used to silently
        become "the content" on save -- the tail of a big document vanished. */
    private static String readEntry(KnowledgeStore ks, KnowledgeStore.Entry e) {
        if (!e.hasFullTextFile()) return e.content == null ? "" : e.content;
        StringBuilder sb = new StringBuilder();
        try (BufferedReader r = ks.openReader(e)) {
            char[] buf = new char[4096];
            int n;
            while ((n = r.read(buf)) > 0) {
                int room = KnowledgeStore.MAX_CONTENT_CHARS - sb.length();
                sb.append(buf, 0, Math.min(n, room));
                if (sb.length() >= KnowledgeStore.MAX_CONTENT_CHARS) break;
            }
        } catch (Throwable t) {
            return e.content == null ? "" : e.content;
        }
        return sb.toString();
    }

    /** Called by WebUiActivity.onActivityResult after the SAF picker closes. */
    public void onFileResult(String kind, String cbId, android.net.Uri uri) {
        io.execute(() -> {
            JSONObject r;
            try { r = handleFile(kind, uri); }
            catch (Throwable t) { r = result(false, "文件处理失败：" + t.getMessage()); }
            final String json = r.toString();
            // R2: persist FIRST. If the Activity/process was recycled while
            // the system picker was open, the WebView's pending-callback map
            // no longer exists; the rebuilt page consumes this via state().
            // On the normal path the live callback clears it immediately.
            new QuizPrefs(app).setFileRecovery(json);
            if (cbId == null || cbId.isEmpty()) return;
            try { callback.deliver(cbId, json); }
            catch (Throwable t) { Log.e(TAG, "file result deliver failed", t); }
        });
    }

    private JSONObject handleFile(String kind, android.net.Uri uri) {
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
            // C5: stage once and stream. The old path held a 64 MB byte[],
            // a 64 MB String AND a base64 String of the same file in the heap.
            java.io.File snap = new java.io.File(app.getFilesDir(),
                    "import_snap_" + System.nanoTime() + ".msk3");
            long staged = stageUri(cr, uri, snap, MoonseekIndex.MAX_SNAPSHOT_BYTES);
            if (staged <= 0) {
                deleteQuietly(snap);
                return result(false, staged < 0
                        ? "快照超过 " + (MoonseekIndex.MAX_SNAPSHOT_BYTES / 1024 / 1024)
                          + " MB 上限"
                        : "文件为空或无法读取");
            }
            try {
                MoonseekIndex.Status st = MoonseekIndex.get(app).loadSnapshot(snap);
                return st.ready
                        ? result(true, "快照已载入：" + st.docs + " 个片段")
                        : result(false, "快照载入失败：" + st.message);
            } catch (Throwable t) {
                return result(false, "快照载入失败：" + t.getMessage());
            } finally {
                deleteQuietly(snap);
            }
        }
        // kb_import_file: v0.12.11 restores the enhanced-parser chain that
        // the HTML migration dropped. Stage the SAF URI once, then try
        //   Rust parseToFile (streaming) -> legacy parse() -> built-in JDK,
        // sanitise the result, and keep the FULL text staged until Save.
        long maxBytes = EnhancedParser.usable(app)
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
        String detected = "", note = "", quality = "GOOD";
        int tables = 0;
        byte[] pdfBytes = null;
        // C2: never hardcode the plugin version in user-visible text.
        String pv = EnhancedParser.installedVersion(app);
        if (pv == null || pv.isEmpty()) pv = EnhancedParser.DEFAULT_PLUGIN_VERSION;

        if (EnhancedParser.usable(app)) {
            EnhancedParser.FileResult fr =
                    EnhancedParser.parseToFile(app, name, raw, txt);
            if (fr.supported && fr.ok && txt.isFile() && txt.length() > 0) {
                enhanced = true;
                detected = "增强解析";
                tables = fr.tables;
                note = "增强解析插件（v" + pv + "，流式）：完整正文"
                        + (tables > 0 ? "与 " + tables + " 张表格" : "")
                        + "；全文未进 Java 内存";
            }
        }
        if (!enhanced) {
            // parseToFile may have been handed a 64 MB file. Feeding the
            // first 12 MB of a broken ZIP to the built-in parser produces
            // garbage, so refuse loudly instead of silently truncating.
            if (raw.length() > DocumentParser.MAX_FILE_BYTES) {
                deleteQuietly(txt);
                return result(false, "增强解析未成功，且文件超过 "
                        + (DocumentParser.MAX_FILE_BYTES / 1024 / 1024)
                        + " MB 内置上限；请在「增强解析插件 → 自检」确认可用后重试");
            }
            byte[] bytes = readAll(raw, DocumentParser.MAX_FILE_BYTES);
            pdfBytes = bytes;
            if (bytes.length == 0) {
                deleteQuietly(txt);
                return result(false, "文件读取失败，未写入知识库");
            }
            String pluginText = EnhancedParser.enabled(app)
                    ? EnhancedParser.parse(app, name, bytes) : null;
            if (pluginText != null && !pluginText.trim().isEmpty()) {
                enhanced = true;
                detected = "增强解析";
                note = "增强解析插件（v" + pv + "）：完整提取正文与表格";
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
                quality = parsed.quality == null ? "GOOD" : parsed.quality.name();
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

        // A4: the enhanced path used to return quality="GOOD" unconditionally
        // and never ran ExtractionQuality, so garbled output or a scanned PDF
        // was stored with a success label. Stream the metrics, add the scan
        // probe on the BUILT-IN pdf path (the plugin already resolves PDFs),
        // and REFUSE unusable text instead of putting noise in the KB.
        ExtractionQuality.Metrics metrics;
        try (BufferedReader q = utf8Reader(clean)) {
            metrics = ExtractionQuality.ofReader(q);
        } catch (Throwable t) {
            deleteQuietly(clean);
            return result(false, "质量检查失败：" + t.getMessage());
        }
        if (!enhanced && pdfBytes != null && pdfBytes.length >= 5
                && pdfBytes[0] == '%' && pdfBytes[1] == 'P'
                && pdfBytes[2] == 'D' && pdfBytes[3] == 'F') {
            try {
                PdfScanProbe.Result scan =
                        PdfScanProbe.probe(app, pdfBytes, metrics.visibleChars);
                if (scan != null && scan.verdict != PdfScanProbe.Verdict.TEXT_OK) {
                    metrics.markNoTextLayer();
                }
            } catch (Throwable ignored) {}
        }
        if (!metrics.usable()) {
            deleteQuietly(clean);
            return result(false, "解析质量不合格，未写入知识库："
                    + metrics.verdictLabel() + " · " + metrics.advice());
        }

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
        put(o, "quality", quality);
        put(o, "qualityLabel", "GOOD".equals(quality)
                ? DocumentParser.qualityLabel(DocumentParser.Quality.GOOD)
                : DocumentParser.qualityLabel(DocumentParser.Quality.BEST_EFFORT));
        put(o, "metrics", metrics.shortLine());
        put(o, "verdict", metrics.verdictLabel());
        put(o, "tables", tables);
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

    /** C6: ONE reusable normaliser (pure JDK, unit-tested) instead of a
        private line loop. Beyond BOM/control chars it removes trailing
        whitespace, collapses blank runs and drops extractor debug tokens. */
    private java.io.File sanitiseTextFile(java.io.File src) throws Exception {
        java.io.File out = new java.io.File(app.getFilesDir(),
                "import_clean_" + System.nanoTime() + ".txt");
        try (BufferedReader r = utf8Reader(src);
             java.io.Writer w = new java.io.OutputStreamWriter(
                     new java.io.FileOutputStream(out), StandardCharsets.UTF_8)) {
            DocumentParser.normaliseText(r, w);
        }
        return out;
    }

    private String readPreview(java.io.File f, int limit) {
        StringBuilder b = new StringBuilder();
        try (BufferedReader r = utf8Reader(f)) {
            String line;
            boolean first = true;
            while ((line = r.readLine()) != null && b.length() < limit) {
                if (!first) b.append('\n');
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
                pendingSp().edit().remove(e.getKey()).apply();
                it.remove();
            }
            PendingImport pi = new PendingImport();
            pi.file = file;
            pi.preview = preview;
            pi.chars = chars;
            pendingImports.put(id, pi);
        }
        try {
            JSONObject j = new JSONObject();
            put(j, "file", file.getAbsolutePath());
            put(j, "preview", preview);
            put(j, "chars", chars);
            put(j, "ts", System.currentTimeMillis());
            pendingSp().edit().putString(id, j.toString()).commit();
        } catch (Throwable t) {
            Log.w(TAG, "pending import persist failed", t);
        }
        return id;
    }

    /** A3: memory-first, then recover from the persisted record. Both paths
        clear the record so a staged file is consumed exactly once. */
    private PendingImport takePendingImport(String id) {
        if (id == null || id.isEmpty()) return null;
        PendingImport pi;
        synchronized (pendingImports) { pi = pendingImports.remove(id); }
        android.content.SharedPreferences sp = pendingSp();
        if (pi == null) {
            String raw = sp.getString(id, "");
            if (!raw.isEmpty()) {
                try {
                    JSONObject j = new JSONObject(raw);
                    java.io.File f = new java.io.File(j.optString("file", ""));
                    long ts = j.optLong("ts", 0L);
                    if (f.isFile() && System.currentTimeMillis() - ts <= PENDING_TTL_MS) {
                        pi = new PendingImport();
                        pi.file = f;
                        pi.preview = j.optString("preview", "");
                        pi.chars = j.optLong("chars", 0L);
                    }
                } catch (Throwable ignored) {}
            }
        }
        sp.edit().remove(id).apply();
        if (pi != null && pi.file != null && !pi.file.isFile()) return null;
        return pi;
    }

    private static void deleteQuietly(java.io.File f) {
        if (f != null && f.isFile() && !f.delete()) {
            Log.w(TAG, "temp file delete failed: " + f.getName());
        }
    }

    private static byte[] readUri(android.content.ContentResolver cr,
                                  android.net.Uri uri, int max) {
        try (java.io.InputStream in = cr.openInputStream(uri)) {
            if (in == null) return new byte[0];
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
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

    private static final int MAX_NAME = 120;

    /** SAF DISPLAY_NAME comes from an untrusted OEM provider: it may contain
        BOM / control / replacement characters or be absurdly long. Same
        "untrusted filename" root cause as the xlsx mojibake -- clean it
        before it becomes a knowledge-base title. */
    private static String sanitizeName(String n) {
        String t = DocumentParser.sanitize(n);
        if (t == null) t = "";
        t = t.trim();
        if (t.length() > MAX_NAME) t = t.substring(0, MAX_NAME);
        return t.isEmpty() ? "导入的资料" : t;
    }

    private static String displayName(android.content.ContentResolver cr,
                                      android.net.Uri uri) {
        try (Cursor c = cr.query(uri, null, null, null, null)) {
            if (c != null && c.moveToFirst()) {
                int i = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (i >= 0) {
                    String n = c.getString(i);
                    if (n != null && !n.isEmpty()) return sanitizeName(n);
                }
            }
        } catch (Throwable ignored) {}
        return sanitizeName("导入的资料");
    }

    /** v0.12.16 #2: test the CONFIGURATION THE USER IS LOOKING AT, derive the
        /models URL from the SAME normaliser the chat client uses, and parse the
        reply with the shared parser. Previously all three were disconnected:
        saved profile only, hand-built `base + "models"`, org.json-data-only. */
    private JSONObject testConnection(JSONObject p) {
        HttpURLConnection conn = null;
        LlmProfile probe = null;
        String urlText = "";
        try {
            QuizPrefs prefs = new QuizPrefs(app);
            LlmProfile saved = prefs.activeProfile();
            // v0.12.19: the probe's base MUST be the profile being edited,
            // not the active one. config_save resolves `base` by payload id;
            // using activeProfile() here made "empty field => keep stored
            // value" resolve against a DIFFERENT config whenever the user
            // edited a non-active profile, so the two fingerprints diverged.
            String editingId = str(p, "id", "");
            if (!editingId.isEmpty()) {
                for (LlmProfile c : prefs.listProfiles()) {
                    if (c.id.equals(editingId)) { saved = c; break; }
                }
            }
            probe = probeFromForm(p, saved);
            // B: EndpointNormalizer.modelsEndpoint() had JVM tests but ZERO
            // callers. Use it; chat/completions -> /models, /v1 -> /v1/models,
            // custom full endpoints keep their parent path.
            urlText = EndpointNormalizer.modelsEndpoint(probe.baseUrl, probe.fullEndpoint);
            URL url = new URL(urlText);
            conn = (HttpURLConnection) url.openConnection();
            // R6: honour the configured request timeout (5..180 s) instead of
            // a hidden hard-coded 8 s that made the setting meaningless here.
            int ms = Math.max(4000, probe.timeoutSeconds * 1000);
            conn.setConnectTimeout(ms);
            conn.setReadTimeout(ms);
            conn.setRequestMethod("GET");
            conn.setRequestProperty("Accept", "application/json");
            if (probe.apiKey != null && !probe.apiKey.isEmpty()) {
                conn.setRequestProperty("Authorization", "Bearer " + probe.apiKey);
            }
            int code = conn.getResponseCode();
            if (code < 200 || code >= 300) {
                ConnTrust.mark(app, false, saved);
                return result(false, diagnoseHttp(code, probe, urlText));
            }
            String body = readAll(conn.getInputStream());
            // ConnTrust is bound to the EXACT probe fingerprint. If the user
            // tested unsaved form values, the saved profile deliberately does
            // NOT turn green (it was never tested) -- no lying status strip.
            ConnTrust.mark(app, true, probe);
            ConnTrust.rememberProbe(app, probe);
            JSONObject o = result(true, unsavedProbe(p, saved)
                    ? "当前表单可连通；点「保存」后生效"
                    : "网关可达");
            // C: ModelListParser accepts {"data":...}, {"models":...}, bare
            // arrays and string arrays. It too had tests but no caller.
            JSONArray models = new JSONArray();
            for (String id : ModelListParser.parse(body)) models.put(id);
            put(o, "models", models);
            return o;
        } catch (Throwable t) {
            ConnTrust.mark(app, false, new QuizPrefs(app).activeProfile());
            String reason = t.getMessage() == null
                    ? t.getClass().getSimpleName() : t.getMessage();
            return result(false, "连接失败：" + reason
                    + (urlText.isEmpty() ? "" : "\n地址：" + urlText));
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    /** v0.12.19 #2: ONE form-application policy for BOTH test_connection and
        config_save. Previously the probe only overrode non-empty fields while
        save used str(p,k,old) (which could blank a field), so the two
        ConnTrust fingerprints drifted apart. An empty key means "keep the
        stored key"; an empty url/model means "keep the stored value". */
    private static LlmProfile formProfile(JSONObject p, LlmProfile base) {
        LlmProfile a = base == null
                ? LlmProfile.defaults(LlmProfile.newId(), "新配置") : base.copy();
        String id = str(p, "id", "");
        if (!id.isEmpty()) a.id = id;
        String url = str(p, "baseUrl", "").trim();
        if (!url.isEmpty()) a.baseUrl = url;
        String model = str(p, "model", "").trim();
        if (!model.isEmpty()) a.model = model;
        String prompt = str(p, "systemPrompt", "");
        if (!prompt.isEmpty()) a.systemPrompt = prompt;
        String typedKey = str(p, "apiKey", "");
        if (!typedKey.isEmpty()) a.apiKey = typedKey;
        if (p.has("fullEndpoint")) a.fullEndpoint = p.optBoolean("fullEndpoint", false);
        return a;
    }

    /** Form values are used for the probe but NEVER persisted: testing is not
        saving. The payload now carries the editing id, so the probe's
        fingerprint matches the profile config_save will write. */
    private static LlmProfile probeFromForm(JSONObject p, LlmProfile saved) {
        return formProfile(p, saved);
    }

    private static boolean unsavedProbe(JSONObject p, LlmProfile saved) {
        // v0.12.19: the JS now sends the editing id. Testing a non-active
        // profile is still an "unsaved form" even when its fields equal the
        // active one, because config_save will write a different id.
        String pid = str(p, "id", "");
        if (!pid.isEmpty() && !pid.equals(saved.id)) return true;
        if (!str(p, "apiKey", "").isEmpty()) return true;
        String url = str(p, "baseUrl", "").trim();
        if (!url.isEmpty() && !url.equals(saved.baseUrl)) return true;
        String model = str(p, "model", "").trim();
        if (!model.isEmpty() && !model.equals(saved.model)) return true;
        return p.has("fullEndpoint")
                && p.optBoolean("fullEndpoint", false) != saved.fullEndpoint;
    }

    /** Never print the full key: length + last-4 hint only. */
    private static String maskKey(String k) {
        if (k == null || k.trim().isEmpty()) return "否（请填写 API Key）";
        String v = k.trim();
        if (v.length() <= 8) return "是（长度仅 " + v.length() + "，疑似不完整）";
        return "是（…" + v.substring(v.length() - 4) + "，长度 " + v.length() + "）";
    }

    /** D: 401 used to say only "可手动填写模型名" with no way to self-check. */
    private static String diagnoseHttp(int code, LlmProfile a, String url) {
        StringBuilder b = new StringBuilder("HTTP ").append(code);
        if (code == 401 || code == 403) {
            b.append("：密钥未被接受");
        } else if (code == 404 || code == 405) {
            b.append("：该地址不支持 GET 模型列表，可手动填写模型名");
        } else {
            b.append("，可手动填写模型名");
        }
        b.append("\n地址：").append(url);
        b.append("\n携带 Key：").append(maskKey(a.apiKey));
        if (code == 401 || code == 403) {
            b.append("\n本次测试已使用当前表单里的 Key；若仍被拒绝，请核对密钥或该网关是否放行此地址");
        }
        return b.toString();
    }

    private static String readAll(InputStream in) throws Exception {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        return new String(out.toByteArray(), StandardCharsets.UTF_8);
    }

    private JSONObject rebuildIndex() {
        KnowledgeStore ks = new KnowledgeStore(app);
        List<BufferedReader> readers = new ArrayList<>();
        try {
            List<MoonseekIndex.Source> sources = new ArrayList<>();
            for (KnowledgeStore.Entry e : ks.listEnabled()) {
                MoonseekIndex.Source s = new MoonseekIndex.Source();
                s.id = e.id;
                s.name = e.name;
                s.packages = e.packages;
                s.content = e.content;
                s.hash = e.contentHash.isEmpty()
                        ? KnowledgeStore.sha256(e.content) : e.contentHash;
                try { s.reader = ks.openReader(e); }
                catch (Throwable ignored) { s.reader = null; }
                if (s.reader != null) readers.add(s.reader);
                sources.add(s);
            }
            int chunks = MoonseekIndex.get(app).rebuild(sources,
                    (n, name) -> { /* progress is not surfaced to the WebUI */ });
            return result(true, "索引重建完成，共 " + chunks + " 个片段");
        } catch (Throwable t) {
            String why = t.getMessage() == null
                    ? t.getClass().getSimpleName() : t.getMessage();
            // v0.12.10: this is no longer the expected WasmGC failure. Give an
            // actionable reason rather than a raw engine exception.
            return result(false, "重建失败：" + why
                    + "（可在知识库页重试；若持续失败请清空知识库后重新导入）");
        } finally {
            for (BufferedReader r : readers) {
                try { r.close(); } catch (Throwable ignored) {}
            }
            ks.close();
        }
    }

    @JavascriptInterface
    public void log(String msg) {
        Log.i(TAG, msg == null ? "" : msg);
    }

    public void shutdown() {
        // P1: cancel the delayed overlay rebuild AND mark the bridge dead so
        // an already-dispatched Runnable cannot rebuild a window after the
        // Activity is gone. Also stops holding the Activity reference.
        destroyed = true;
        uiHandler.removeCallbacksAndMessages(null);
        pendingOverlayRebuild = null;
        io.shutdownNow();
    }
}
