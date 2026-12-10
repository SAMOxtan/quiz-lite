package com.samo.quizlite;

import android.content.Context;
import android.content.SharedPreferences;

/**
 * All settings live in one private SharedPreferences file. No DataStore, no Room, no KTX,
 * no crypto library -- the key stays in app-private storage only.
 */
public class QuizPrefs {
    private static final String FILE = "quiz_lite_prefs";

    public static final String DEFAULT_BASE_URL = LlmProfile.DEFAULT_BASE_URL;
    public static final String DEFAULT_MODEL = LlmProfile.DEFAULT_MODEL;

    private static final String KEY_PROFILES = "llm_profiles";
    private static final String KEY_ACTIVE_ID = "llm_active_id";

    /** name, baseUrl, model -- used by the configuration list in the WebUI. */
    public static final String[][] PRESETS = {
            {"DeepSeek", "https://api.deepseek.com/v1", "deepseek-chat"},
            {"OpenAI", "https://api.openai.com/v1", "gpt-4o-mini"},
            {"OpenRouter", "https://openrouter.ai/api/v1", "openai/gpt-4o-mini"},
            {"Moonshot / Kimi", "https://api.moonshot.cn/v1", "moonshot-v1-8k"},
            {"智谱 GLM", "https://open.bigmodel.cn/api/paas/v4", "glm-4-flash"},
            {"本地 Ollama (局域网)", "http://192.168.1.100:11434/v1", "qwen2.5:7b"},
            {"LM Studio (局域网)", "http://192.168.1.100:1234/v1", "local-model"},
            {"自定义", "", ""},
    };

    private final SharedPreferences sp;

    public QuizPrefs(Context context) {
        sp = context.getApplicationContext().getSharedPreferences(FILE, Context.MODE_PRIVATE);
    }

    // commit() (not apply()): the accessibility service / notification receiver can trigger
    // a run from a different component right after the user leaves Settings. A synchronous
    // disk write guarantees they never read a stale or half-written configuration.
    public boolean isEnabled() { return safeBoolean("enabled", true); }
    public void setEnabled(boolean v) { sp.edit().putBoolean("enabled", v).commit(); }

    // ---- multiple LLM profiles --------------------------------------------------
    //
    // All the "which model / which endpoint" getters below now resolve against the
    // ACTIVE profile, so QuizController / QuizClient / 401 diagnostics / history rows
    // automatically follow the selection without touching any call site.

    /** One-time migration from the old flat keys into a single "默认配置" profile. */
    private void migrateIfNeeded() {
        if (!sp.getString(KEY_PROFILES, "").isEmpty()) return;
        LlmProfile p = LlmProfile.defaults(LlmProfile.newId(), "默认配置");
        p.baseUrl = sp.getString("base_url", DEFAULT_BASE_URL);
        p.apiKey = sp.getString("api_key", "");
        p.model = sp.getString("model", DEFAULT_MODEL);
        p.systemPrompt = sp.getString("system_prompt", TextAggregator.DEFAULT_SYSTEM_PROMPT);
        p.fullEndpoint = sp.getBoolean("full_endpoint", false);
        p.timeoutSeconds = clamp(safeInt("timeout", 30),
                LlmProfile.TIMEOUT_MIN, LlmProfile.TIMEOUT_MAX);
        java.util.List<LlmProfile> one = new java.util.ArrayList<>();
        one.add(p);
        sp.edit().putString(KEY_PROFILES, ProfileCodec.encode(one))
                .putString(KEY_ACTIVE_ID, p.id).commit();
    }

    public java.util.List<LlmProfile> listProfiles() {
        migrateIfNeeded();
        java.util.List<LlmProfile> list = ProfileCodec.decode(sp.getString(KEY_PROFILES, ""));
        if (list.isEmpty()) {
            LlmProfile p = LlmProfile.defaults(LlmProfile.newId(), "默认配置");
            list.add(p);
            sp.edit().putString(KEY_PROFILES, ProfileCodec.encode(list))
                    .putString(KEY_ACTIVE_ID, p.id).commit();
        }
        return list;
    }

    public String activeProfileId() {
        migrateIfNeeded();
        LlmProfile a = ProfileCodec.pickActive(listProfiles(), sp.getString(KEY_ACTIVE_ID, ""));
        return a == null ? "" : a.id;
    }

    public LlmProfile activeProfile() {
        migrateIfNeeded();
        LlmProfile a = ProfileCodec.pickActive(listProfiles(), sp.getString(KEY_ACTIVE_ID, ""));
        return a == null ? LlmProfile.defaults(LlmProfile.newId(), "默认配置") : a.copy();
    }

    public void setActiveProfileId(String id) {
        java.util.List<LlmProfile> list = listProfiles();
        int idx = ProfileCodec.indexOfId(list, id);
        if (idx < 0) return;
        sp.edit().putString(KEY_ACTIVE_ID, list.get(idx).id).commit();
    }

    /** Insert or replace by id. Keeps the list bounded to avoid an unbounded prefs string. */
    public void upsertProfile(LlmProfile p) {
        if (p == null) return;
        LlmProfile q = p.copy().normalise();
        java.util.List<LlmProfile> list = listProfiles();
        int idx = ProfileCodec.indexOfId(list, q.id);
        if (idx >= 0) list.set(idx, q);
        else {
            if (list.size() >= 30) list.remove(list.size() - 1);
            list.add(q);
        }
        sp.edit().putString(KEY_PROFILES, ProfileCodec.encode(list)).commit();
    }

    /** Never leaves zero profiles: the last one cannot be deleted. */
    public boolean deleteProfile(String id) {
        java.util.List<LlmProfile> list = listProfiles();
        if (list.size() <= 1) return false;
        int idx = ProfileCodec.indexOfId(list, id);
        if (idx < 0) return false;
        list.remove(idx);
        sp.edit().putString(KEY_PROFILES, ProfileCodec.encode(list)).commit();
        if (id.equals(sp.getString(KEY_ACTIVE_ID, ""))) {
            sp.edit().putString(KEY_ACTIVE_ID, list.get(0).id).commit();
        }
        return true;
    }

    public int profileCount() { return listProfiles().size(); }

    /** Replace all LLM fields of the active profile in one synchronous write. */
    public void saveActiveLlmFields(LlmProfile src) {
        LlmProfile a = activeProfile();
        a.adoptFrom(src.copy().normalise());
        upsertProfile(a);
    }

    // Legacy single-config setters are kept as thin delegates: every other screen still
    // compiles, and anything that writes them updates the active profile, not a stale root key.
    public String getBaseUrl() { return activeProfile().baseUrl; }
    public void setBaseUrl(String v) { LlmProfile p = activeProfile(); p.baseUrl = v; upsertProfile(p); }

    public String getApiKey() { return activeProfile().apiKey; }
    public void setApiKey(String v) { LlmProfile p = activeProfile(); p.apiKey = v; upsertProfile(p); }

    public String getModel() { return activeProfile().model; }
    public void setModel(String v) { LlmProfile p = activeProfile(); p.model = v; upsertProfile(p); }

    public String getSystemPrompt() { return activeProfile().systemPrompt; }
    public void setSystemPrompt(String v) { LlmProfile p = activeProfile(); p.systemPrompt = v; upsertProfile(p); }

    /** When true the typed address is used verbatim instead of appending /v1/chat/completions. */
    public boolean isFullEndpoint() { return activeProfile().fullEndpoint; }
    public void setFullEndpoint(boolean v) { LlmProfile p = activeProfile(); p.fullEndpoint = v; upsertProfile(p); }

    public int getTimeoutSeconds() { return activeProfile().timeoutSeconds; }
    public void setTimeoutSeconds(int v) {
        LlmProfile p = activeProfile();
        p.timeoutSeconds = clamp(v, LlmProfile.TIMEOUT_MIN, LlmProfile.TIMEOUT_MAX);
        upsertProfile(p);
    }

    public int getMaxChars() { return clamp(sp.getInt("max_chars", TextAggregator.DEFAULT_MAX_CHARS), 500, 20000); }
    public void setMaxChars(int v) { sp.edit().putInt("max_chars", clamp(v, 500, 20000)).commit(); }

    /** 0x60..0xF2, lower = more transparent. */
    public int getOverlayAlpha() { return clamp(sp.getInt("alpha", 0xD9), 0x60, 0xF2); }
    public void setOverlayAlpha(int v) { sp.edit().putInt("alpha", clamp(v, 0x60, 0xF2)).commit(); }

    /** Seconds before the card folds away; 0 = stay until closed. */
    public int getAutoDismissSeconds() { return clamp(sp.getInt("auto_dismiss", 20), 0, 300); }
    public void setAutoDismissSeconds(int v) { sp.edit().putInt("auto_dismiss", clamp(v, 0, 300)).commit(); }

    public boolean isVolumeTriggerEnabled() { return sp.getBoolean("volume_trigger", true); }
    public void setVolumeTriggerEnabled(boolean v) { sp.edit().putBoolean("volume_trigger", v).commit(); }

    /** Some ROMs swallow VOLUME_DOWN before the accessibility service sees it. */
    public boolean isVolumeUpTrigger() { return sp.getBoolean("volume_up_trigger", false); }
    public void setVolumeUpTrigger(boolean v) { sp.edit().putBoolean("volume_up_trigger", v).commit(); }

    /** Persistent bottom-right "answer now" bubble. On by default: it is the most reliable
     *  trigger on HarmonyOS / MIUI, where hardware key events are often swallowed. */
    public boolean isFloatingTriggerEnabled() { return sp.getBoolean("floating_trigger", true); }
    public void setFloatingTriggerEnabled(boolean v) {
        sp.edit().putBoolean("floating_trigger", v).commit();
    }

    /** Set when the floating button was forced off ONLY because overlay permission
     *  was missing. Once granted, state() auto-enables it exactly once. A manual
     *  user toggle clears the flag, so we never override an explicit choice. */
    public boolean isTriggerPendingAutoEnable() {
        return safeBoolean("trigger_pending_auto_enable", false);
    }
    public void setTriggerPendingAutoEnable(boolean v) {
        sp.edit().putBoolean("trigger_pending_auto_enable", v).commit();
    }

    /** wallpaper / indigo / teal / coral / violet : the colour SEED, not light/dark. */
    public String getThemeMode() { return safeString("theme_mode", ThemeColors.WALLPAPER); }
    public void setThemeMode(String v) { sp.edit().putString("theme_mode", v).commit(); }

    /** system / light / dark : the light-dark appearance. Default follows the OS. */
    public String getAppearance() { return safeString("theme_appearance", ThemeAppearance.SYSTEM); }
    public void setAppearance(String v) {
        String m = ThemeAppearance.LIGHT.equals(v) || ThemeAppearance.DARK.equals(v)
                ? v : ThemeAppearance.SYSTEM;
        sp.edit().putString("theme_appearance", m).commit();
    }

    /** Master switch for the read-screen filter rules (v5 "读屏过滤" row). */
    public boolean isFilterEnabled() { return sp.getBoolean("filter_enabled", true); }
    public void setFilterEnabled(boolean v) {
        sp.edit().putBoolean("filter_enabled", v).commit();
    }

    /** Master switch for injecting the knowledge base matched to the foreground app. */
    public boolean isKnowledgeEnabled() { return sp.getBoolean("knowledge_enabled", true); }
    public void setKnowledgeEnabled(boolean v) {
        sp.edit().putBoolean("knowledge_enabled", v).commit();
    }

    /** Cap on the injected knowledge block; protects the context window and the bill. */
    public int getKnowledgeMaxChars() {
        return clamp(sp.getInt("knowledge_max_chars", KnowledgeMatcher.DEFAULT_BLOCK_CHARS),
                500, 12000);
    }
    public void setKnowledgeMaxChars(int v) {
        sp.edit().putInt("knowledge_max_chars", clamp(v, 500, 12000)).commit();
    }

    /** How many moonseek-ranked chunks are injected into the prompt.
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
    }

    /**
     * When the WasmGC engine cannot start (e.g. a HarmonyOS WebView without
     * WasmGC / js-string builtins), fall back to whole-library injection rather
     * than answering with no context at all. On by default: correctness of the
     * question matters more than a slightly larger prompt.
     */
    public boolean isRagFallbackWholeLibrary() {
        return sp.getBoolean("rag_fallback_whole_library", true);
    }
    public void setRagFallbackWholeLibrary(boolean v) {
        sp.edit().putBoolean("rag_fallback_whole_library", v).commit();
    }

    // ---- floating trigger button appearance ------------------------------------

    public int getTriggerSizeDp() {
        return clamp(sp.getInt("trigger_size", TriggerStyle.SIZE_DEFAULT),
                TriggerStyle.SIZE_MIN, TriggerStyle.SIZE_MAX);
    }
    public void setTriggerSizeDp(int v) {
        sp.edit().putInt("trigger_size", clamp(v, TriggerStyle.SIZE_MIN, TriggerStyle.SIZE_MAX)).commit();
    }

    public String getTriggerShape() {
        return TriggerStyle.normaliseShape(sp.getString("trigger_shape", TriggerStyle.SHAPE_CIRCLE));
    }
    public void setTriggerShape(String v) {
        sp.edit().putString("trigger_shape", TriggerStyle.normaliseShape(v)).commit();
    }

    public String getTriggerColorMode() {
        return TriggerStyle.normaliseColor(sp.getString("trigger_color", TriggerStyle.COLOR_BRAND));
    }
    public void setTriggerColorMode(String v) {
        sp.edit().putString("trigger_color", TriggerStyle.normaliseColor(v)).commit();
    }

    public int getTriggerCustomRgb() {
        return TriggerStyle.normaliseCustom(sp.getInt("trigger_custom_rgb",
                TriggerStyle.CUSTOM_DEFAULT));
    }
    public void setTriggerCustomRgb(int rgb) {
        sp.edit().putInt("trigger_custom_rgb", TriggerStyle.normaliseCustom(rgb)).commit();
    }

    public int getTriggerAlpha() {
        return clamp(sp.getInt("trigger_alpha", TriggerStyle.ALPHA_DEFAULT),
                TriggerStyle.ALPHA_MIN, TriggerStyle.ALPHA_MAX);
    }
    public void setTriggerAlpha(int v) {
        sp.edit().putInt("trigger_alpha", clamp(v, TriggerStyle.ALPHA_MIN, TriggerStyle.ALPHA_MAX)).commit();
    }

    /** Text size of the small action buttons inside the answer card (sp). */
    public int getCardButtonTextSp() {
        return clamp(sp.getInt("card_button_text", TriggerStyle.CARD_TEXT_DEFAULT),
                TriggerStyle.CARD_TEXT_MIN, TriggerStyle.CARD_TEXT_MAX);
    }
    public void setCardButtonTextSp(int v) {
        sp.edit().putInt("card_button_text", clamp(v,
                TriggerStyle.CARD_TEXT_MIN, TriggerStyle.CARD_TEXT_MAX)).commit();
    }

    /** Local-only counters: how often users hit a scan, and how often they ask for OCR.
     *  No network, no analytics SDK -- just a decision signal for shipping an optional
     *  on-device OCR pack later. */
    public int getScanDetections() { return Math.max(0, sp.getInt("scan_detections", 0)); }
    public void bumpScanDetection() {
        sp.edit().putInt("scan_detections", getScanDetections() + 1).commit();
    }

    public int getScanDeepTaps() { return Math.max(0, sp.getInt("scan_deep_taps", 0)); }
    public void bumpScanDeepTap() {
        sp.edit().putInt("scan_deep_taps", getScanDeepTaps() + 1).commit();
    }

    /** Never prints the full key: only a length + last-4 hint for 401 diagnostics. */
    public String keyFingerprint() {
        String k = getApiKey().trim();
        if (k.isEmpty()) return "未配置（请求不带 Authorization 头）";
        if (k.length() <= 8) return "已配置，长度仅 " + k.length() + "（疑似不完整）";
        return "已配置 …" + k.substring(k.length() - 4) + "（长度 " + k.length() + "）";
    }

    /** Index of the preset whose URL matches the saved one; -1 means "自定义". */
    public int presetIndexFor(String savedUrl) {
        if (savedUrl == null) return PRESETS.length - 1;
        for (int i = 0; i < PRESETS.length - 1; i++) {
            if (PRESETS[i][1].equalsIgnoreCase(savedUrl.trim())) return i;
        }
        return PRESETS.length - 1;
    }

    /**
     * SharedPreferences throws ClassCastException (which is NOT caught by a
     * normal catch(Exception) here on some ROMs it is fatal at startup) when a
     * legacy build stored a different type under the same key. Reading through
     * getAll() avoids the typed getter entirely.
     */
    private int safeInt(String key, int fallback) {
        try {
            Object v = sp.getAll().get(key);
            if (v instanceof Number) return ((Number) v).intValue();
            if (v instanceof String) {
                try { return Integer.parseInt(((String) v).trim()); }
                catch (NumberFormatException ignored) { return fallback; }
            }
        } catch (Throwable ignored) {}
        return fallback;
    }

    private String safeString(String key, String fallback) {
        try {
            Object v = sp.getAll().get(key);
            if (v instanceof String) return (String) v;
        } catch (Throwable ignored) {}
        return fallback;
    }

    private boolean safeBoolean(String key, boolean fallback) {
        try {
            Object v = sp.getAll().get(key);
            if (v instanceof Boolean) return (Boolean) v;
        } catch (Throwable ignored) {}
        return fallback;
    }

    private static int clamp(int v, int lo, int hi) { return Math.max(lo, Math.min(hi, v)); }

    /** Snapshot so a background thread never reads half-updated settings. */
    public static class Snapshot {
        public boolean enabled;
        public String baseUrl;
        public String apiKey;
        public String model;
        public String systemPrompt;
        public boolean fullEndpoint;
        public int timeoutSeconds;
        public int maxChars;
        public int overlayAlpha;
        public int autoDismissSeconds;
        public boolean volumeTrigger;
        public boolean volumeUpTrigger;
        public boolean floatingTrigger;
        public boolean knowledgeEnabled;
        public int knowledgeMaxChars;
        public int ragTopK;
        public boolean ragFallbackWholeLibrary;
        public boolean filterEnabled;
        public int triggerSizeDp;
        public String triggerShape;
        public String triggerColorMode;
        public int triggerCustomRgb;
        public int triggerAlpha;
        public int cardButtonTextSp;
        public String keyFingerprint;
    }

    public Snapshot snapshot() {
        Snapshot s = new Snapshot();
        s.enabled = isEnabled();
        s.baseUrl = getBaseUrl();
        s.apiKey = getApiKey();
        s.model = getModel();
        s.systemPrompt = getSystemPrompt();
        s.fullEndpoint = isFullEndpoint();
        s.timeoutSeconds = getTimeoutSeconds();
        s.maxChars = getMaxChars();
        s.overlayAlpha = getOverlayAlpha();
        s.autoDismissSeconds = getAutoDismissSeconds();
        s.volumeTrigger = isVolumeTriggerEnabled();
        s.volumeUpTrigger = isVolumeUpTrigger();
        s.floatingTrigger = isFloatingTriggerEnabled();
        s.knowledgeEnabled = isKnowledgeEnabled();
        s.knowledgeMaxChars = getKnowledgeMaxChars();
        s.ragTopK = getRagTopK();
        s.ragFallbackWholeLibrary = isRagFallbackWholeLibrary();
        s.filterEnabled = isFilterEnabled();
        s.triggerSizeDp = getTriggerSizeDp();
        s.triggerShape = getTriggerShape();
        s.triggerColorMode = getTriggerColorMode();
        s.triggerCustomRgb = getTriggerCustomRgb();
        s.triggerAlpha = getTriggerAlpha();
        s.cardButtonTextSp = getCardButtonTextSp();
        s.keyFingerprint = keyFingerprint();
        return s;
    }
}
