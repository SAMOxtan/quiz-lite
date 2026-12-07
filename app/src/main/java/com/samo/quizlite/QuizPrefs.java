package com.samo.quizlite;

import android.content.Context;
import android.content.SharedPreferences;

/**
 * All settings live in one private SharedPreferences file. No DataStore, no Room, no KTX,
 * no crypto library -- the key stays in app-private storage only.
 */
public class QuizPrefs {
    private static final String FILE = "quiz_lite_prefs";

    public static final String DEFAULT_BASE_URL = "https://api.deepseek.com/v1";
    public static final String DEFAULT_MODEL = "deepseek-chat";

    /** name, baseUrl, model -- used by the preset spinner in MainActivity. */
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

    public boolean isEnabled() { return sp.getBoolean("enabled", true); }
    public void setEnabled(boolean v) { sp.edit().putBoolean("enabled", v).apply(); }

    public String getBaseUrl() { return sp.getString("base_url", DEFAULT_BASE_URL); }
    public void setBaseUrl(String v) { sp.edit().putString("base_url", v).apply(); }

    public String getApiKey() { return sp.getString("api_key", ""); }
    public void setApiKey(String v) { sp.edit().putString("api_key", v).apply(); }

    public String getModel() { return sp.getString("model", DEFAULT_MODEL); }
    public void setModel(String v) { sp.edit().putString("model", v).apply(); }

    public String getSystemPrompt() {
        return sp.getString("system_prompt", TextAggregator.DEFAULT_SYSTEM_PROMPT);
    }
    public void setSystemPrompt(String v) { sp.edit().putString("system_prompt", v).apply(); }

    /** When true the typed address is used verbatim instead of appending /v1/chat/completions. */
    public boolean isFullEndpoint() { return sp.getBoolean("full_endpoint", false); }
    public void setFullEndpoint(boolean v) { sp.edit().putBoolean("full_endpoint", v).apply(); }

    public int getTimeoutSeconds() { return clamp(sp.getInt("timeout", 30), 5, 180); }
    public void setTimeoutSeconds(int v) { sp.edit().putInt("timeout", clamp(v, 5, 180)).apply(); }

    public int getMaxChars() { return clamp(sp.getInt("max_chars", TextAggregator.DEFAULT_MAX_CHARS), 500, 20000); }
    public void setMaxChars(int v) { sp.edit().putInt("max_chars", clamp(v, 500, 20000)).apply(); }

    /** 0x60..0xF2, lower = more transparent. */
    public int getOverlayAlpha() { return clamp(sp.getInt("alpha", 0xD9), 0x60, 0xF2); }
    public void setOverlayAlpha(int v) { sp.edit().putInt("alpha", clamp(v, 0x60, 0xF2)).apply(); }

    /** Seconds before the card folds away; 0 = stay until closed. */
    public int getAutoDismissSeconds() { return clamp(sp.getInt("auto_dismiss", 20), 0, 300); }
    public void setAutoDismissSeconds(int v) { sp.edit().putInt("auto_dismiss", clamp(v, 0, 300)).apply(); }

    public boolean isVolumeTriggerEnabled() { return sp.getBoolean("volume_trigger", true); }
    public void setVolumeTriggerEnabled(boolean v) { sp.edit().putBoolean("volume_trigger", v).apply(); }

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
        return s;
    }
}
