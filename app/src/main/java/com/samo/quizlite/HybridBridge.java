package com.samo.quizlite;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.Intent;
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
    /** Separate file so a corrupt/legacy value can never poison QuizPrefs. */
    private static final String CONN_FILE = "quiz_lite_conn";
    private final Activity activity;
    private final Context app;
    private final Callback callback;
    private final ExecutorService io = Executors.newSingleThreadExecutor();

    public HybridBridge(Activity activity, Callback callback) {
        this.activity = activity;
        this.app = activity.getApplicationContext();
        this.callback = callback;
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

            put(o, "version", "0.12.3");
            put(o, "configComplete", configComplete(a));
            put(o, "connOk", connVerified(a));
            put(o, "connTested", connPrefs().getBoolean("tested", false));
            put(o, "appearance", ThemeAppearance.mode(app));
            put(o, "effectiveDark", ThemeAppearance.isDark(app));
            put(o, "accent", p.getThemeMode());
            // The "配色" chips live under the TRIGGER BUTTON group, so their
            // labels come from TriggerStyle, not ThemeColors. Previously the
            // chip labels were a different set entirely and never highlighted.
            put(o, "accentLabel", TriggerStyle.COLOR_LABELS[
                    TriggerStyle.indexOfColor(p.getTriggerColorMode())]);
            put(o, "shapeLabel", TriggerStyle.shapeLabel(p.getTriggerShape()));
            put(o, "alpha", p.getOverlayAlpha());
            put(o, "autoDismiss", p.getAutoDismissSeconds());
            put(o, "triggerSize", p.getTriggerSizeDp());
            put(o, "timeout", a.timeoutSeconds);
            put(o, "enabled", p.isEnabled());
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
                Log.i(TAG, "overlay permission missing -> floating trigger forced off");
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
            put(o, "volumeTrigger", p.isVolumeTriggerEnabled());
            put(o, "a11y", accessibilityEnabled());
            put(o, "overlay", overlayGranted);

            JSONObject engine = new JSONObject();
            try {
                MoonseekIndex.Status s = MoonseekIndex.get(app).status();
                put(engine, "ready", s.ready);
                put(engine, "docs", s.docs);
                put(engine, "terms", s.terms);
                put(engine, "restored", s.restored);
                put(engine, "message", s.message);
            } catch (Throwable t) {
                put(engine, "ready", false);
                put(engine, "message", "引擎状态不可读");
            }
            put(o, "engine", engine);

            int chunks = 0;
            try { chunks = MoonseekIndex.get(app).status().docs; } catch (Throwable ignored) {}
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
            int ren = 0;
            JSONArray rl = new JSONArray();
            for (FilterRule r : rules) {
                if (r.enabled) ren++;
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
                    .put("enabled", EnhancedParser.enabled(app)));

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
        put(o, "apiKey", p.apiKey);
        put(o, "model", p.model);
        put(o, "systemPrompt", p.systemPrompt);
        put(o, "timeoutSeconds", p.timeoutSeconds);
        put(o, "fullEndpoint", p.fullEndpoint);
        put(o, "active", active);
        return o;
    }

    private SharedPreferences connPrefs() {
        return app.getSharedPreferences(CONN_FILE, Context.MODE_PRIVATE);
    }

    /** Any edit to these fields invalidates a previous "verified" result. */
    private static String connKey(LlmProfile a) {
        return a.id + "|" + a.baseUrl + "|" + a.model + "|" + a.apiKey + "|" +
                (a.fullEndpoint ? "1" : "0");
    }

    private void markConn(boolean ok, LlmProfile a) {
        try {
            connPrefs().edit()
                    .putBoolean("ok", ok)
                    .putString("key", ok ? connKey(a) : "")
                    .commit();
        } catch (Throwable t) {
            Log.w(TAG, "markConn failed", t);
        }
    }

    private boolean connVerified(LlmProfile a) {
        try {
            SharedPreferences sp = connPrefs();
            return sp.getBoolean("ok", false) && connKey(a).equals(sp.getString("key", ""));
        } catch (Throwable t) {
            return false;
        }
    }

    private static boolean configComplete(LlmProfile a) {
        return a != null && a.baseUrl != null && !a.baseUrl.trim().isEmpty()
                && a.model != null && !a.model.trim().isEmpty();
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
            // addJavascriptInterface methods run on the WebView "JavaBridge"
            // thread, NOT the UI thread. startActivity, window appearance and
            // QuizController all require main. Hop over and wait synchronously
            // (bridge.js expects a return value); the main thread never waits
            // on JavaBridge, so this cannot deadlock. Timeout is a safety net.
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
        } catch (Throwable t) {
            Log.e(TAG, "act " + name + " failed", t);
            return err(t);
        }
    }

    /** Settings written by the WebUI must reach the NATIVE floating windows too. */
    private JSONObject dispatchAndApply(String name, JSONObject p) {
        JSONObject r = dispatch(name, p);
        if (r.optBoolean("ok", false)) applySideEffects(name);
        return r;
    }

    private void applySideEffects(String name) {
        try {
            switch (name) {
                case "appearance":
                    // Rebuild the cross-app card/trigger with the new wrapped
                    // Context, and keep the status-bar icons readable.
                    QuizController.rebuildOverlay(app);
                    ThemeColors.applySystemBarAppearance(activity.getWindow(),
                            ThemeAppearance.isDark(app));
                    break;
                case "alpha": case "setting": case "accent":
                    // These change the bubble's geometry/colour: rebuilding is
                    // stronger than onSettingsChanged (which only re-applies
                    // the trigger button on the existing window).
                    QuizController.rebuildOverlay(app);
                    QuizController.onSettingsChanged(app);
                    break;
                case "toggle":
                case "config_save": case "config_active": case "config_delete":
                case "config_new": case "kb_toggle": case "rule_add":
                case "rule_delete": case "rule_toggle":
                    QuizController.onSettingsChanged(app);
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
            case "open_native": {
                String target = str(p, "activity", "knowledge");
                try {
                    Class<?> cls = "filter".equals(target) ? FilterActivity.class
                            : "history".equals(target) ? HistoryActivity.class
                            : "main".equals(target) ? MainActivity.class
                            : KnowledgeActivity.class;
                    Intent i = new Intent(app, cls);
                    String action = str(p, "action", "");
                    if (!action.isEmpty()) i.putExtra("ql_action", action);
                    activity.startActivity(i);
                    return result(true, action.isEmpty()
                            ? "已打开原生页面" : "已执行：" + action);
                } catch (Throwable t) {
                    return result(false, "无法打开：" + t.getMessage());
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
                String label = str(p, "value", "");
                // One chip drives BOTH the app accent ramp and the floating
                // trigger colour. Writing only theme_mode was the reason the
                // real bubble never changed colour.
                for (int i = 0; i < TriggerStyle.COLOR_LABELS.length; i++) {
                    if (TriggerStyle.COLOR_LABELS[i].equals(label)) {
                        prefs.setTriggerColorMode(TriggerStyle.COLOR_MODES[i]);
                        if (i < ThemeColors.MODES.length) {
                            prefs.setThemeMode(ThemeColors.MODES[i]);
                        }
                        return result(true, "");
                    }
                }
                return result(false, "该配色暂未在本机启用");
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
                connPrefs().edit().putBoolean("tested", true).commit();
                return result(true, "");
            }
            case "config_save": {
                markConn(false, new QuizPrefs(app).activeProfile());
                String id = str(p, "id", "");
                LlmProfile profile = null;
                for (LlmProfile c : prefs.listProfiles()) {
                    if (c.id.equals(id)) { profile = c.copy(); break; }
                }
                if (profile == null) profile = LlmProfile.defaults(LlmProfile.newId(), "新配置");
                profile.name = str(p, "name", profile.name);
                profile.baseUrl = str(p, "baseUrl", profile.baseUrl);
                profile.apiKey = str(p, "apiKey", profile.apiKey);
                profile.model = str(p, "model", profile.model);
                profile.systemPrompt = str(p, "systemPrompt", profile.systemPrompt);
                profile.normalise();
                prefs.upsertProfile(profile);
                prefs.setActiveProfileId(profile.id);
                return result(true, "已保存");
            }
            case "config_new": {
                LlmProfile c = LlmProfile.defaults(LlmProfile.newId(), "新配置");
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
                String pkg = str(p, "scopePkg", "");
                String pattern = str(p, "pattern", "");
                if (pattern.trim().isEmpty()) return result(false, "匹配文字不能为空");
                FilterRule r = FilterRule.create(FilterRule.TEXT_REGEX, pkg, pattern, pattern);
                FilterRuleStore.upsert(app, r);
                return result(true, "已添加");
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
                        FilterRuleStore.upsert(app, r);
                        return result(true, "");
                    }
                }
                return result(false, "规则不存在");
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
            case "test_connection": return testConnection();
            case "rebuild": return rebuildIndex();
            case "plugin_install": case "plugin_update": {
                try {
                    Log.i(TAG, "plugin install start (download + sha256 verify)");
                    EnhancedParser.InstallResult r = EnhancedParser.install(app);
                    return result(r.ok, r.ok
                            ? ("已安装并校验 v" + EnhancedParser.installedVersion(app))
                            : r.message);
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

    private JSONObject testConnection() {
        HttpURLConnection conn = null;
        try {
            LlmProfile a = new QuizPrefs(app).activeProfile();
            String base = a.baseUrl.endsWith("/") ? a.baseUrl : a.baseUrl + "/";
            URL url = new URL(a.fullEndpoint ? base : base + "models");
            conn = (HttpURLConnection) url.openConnection();
            conn.setConnectTimeout(8000);
            conn.setReadTimeout(8000);
            conn.setRequestMethod("GET");
            conn.setRequestProperty("Accept", "application/json");
            if (!a.apiKey.isEmpty()) {
                conn.setRequestProperty("Authorization", "Bearer " + a.apiKey);
            }
            int code = conn.getResponseCode();
            if (code < 200 || code >= 300) {
                markConn(false, a);
                connPrefs().edit().putBoolean("tested", true).commit();
                return result(false, "HTTP " + code + "，可手动填写模型名");
            }
            String body = readAll(conn.getInputStream());
            markConn(true, a);
            connPrefs().edit().putBoolean("tested", true).commit();
            JSONObject o = result(true, "网关可达");
            try {
                JSONObject parsed = new JSONObject(body);
                JSONArray data = parsed.optJSONArray("data");
                JSONArray models = new JSONArray();
                if (data != null) {
                    for (int i = 0; i < data.length() && i < 40; i++) {
                        JSONObject m = data.optJSONObject(i);
                        if (m != null && m.optString("id") != null) models.put(m.optString("id"));
                    }
                }
                put(o, "models", models);
            } catch (Throwable ignored) {
                // Non-JSON gateway: still reachable, just no model list.
            }
            return o;
        } catch (Throwable t) {
            LlmProfile a2 = new QuizPrefs(app).activeProfile();
            markConn(false, a2);
            connPrefs().edit().putBoolean("tested", true).commit();
            return result(false, "连接失败：" + (t.getMessage() == null
                    ? t.getClass().getSimpleName() : t.getMessage()));
        } finally {
            if (conn != null) conn.disconnect();
        }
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
            return result(false, "重建失败：" + (t.getMessage() == null
                    ? t.getClass().getSimpleName() : t.getMessage()));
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

    public void shutdown() { io.shutdownNow(); }
}
