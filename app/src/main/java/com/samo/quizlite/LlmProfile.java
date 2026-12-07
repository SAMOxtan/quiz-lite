package com.samo.quizlite;

/**
 * One saved LLM configuration. Pure JDK (no Android imports) so the whole multi-profile
 * layer is actually unit-testable on the JVM.
 *
 * Only the fields that belong to "which model / which endpoint" live here. Global
 * behaviour (triggers, overlay look, knowledge base, read-screen cap) stays in QuizPrefs
 * and is shared by every profile.
 */
public final class LlmProfile {
    public String id;
    public String name;
    public String baseUrl;
    public String apiKey;
    public String model;
    public String systemPrompt;
    public boolean fullEndpoint;
    public int timeoutSeconds;

    public static final int TIMEOUT_MIN = 5;
    public static final int TIMEOUT_MAX = 180;

    /** Single source of truth: QuizPrefs re-exports these for the legacy single-config getters. */
    public static final String DEFAULT_BASE_URL = "https://api.deepseek.com/v1";
    public static final String DEFAULT_MODEL = "deepseek-chat";

    public LlmProfile() {
        id = "";
        name = "未命名";
        baseUrl = DEFAULT_BASE_URL;
        apiKey = "";
        model = DEFAULT_MODEL;
        systemPrompt = TextAggregator.DEFAULT_SYSTEM_PROMPT;
        fullEndpoint = false;
        timeoutSeconds = 30;
    }

    public static LlmProfile defaults(String id, String name) {
        LlmProfile p = new LlmProfile();
        p.id = id;
        p.name = name;
        return p;
    }

    public LlmProfile copy() {
        LlmProfile p = new LlmProfile();
        p.id = id;
        p.name = name;
        p.baseUrl = baseUrl;
        p.apiKey = apiKey;
        p.model = model;
        p.systemPrompt = systemPrompt;
        p.fullEndpoint = fullEndpoint;
        p.timeoutSeconds = timeoutSeconds;
        return p;
    }

    /** Fill in anything missing / out of range so a corrupt stored record can never crash a call. */
    public LlmProfile normalise() {
        if (id == null || id.trim().isEmpty()) id = newId();
        if (name == null || name.trim().isEmpty()) name = "未命名";
        name = name.trim();
        if (baseUrl == null) baseUrl = DEFAULT_BASE_URL;
        if (apiKey == null) apiKey = "";
        if (model == null) model = DEFAULT_MODEL;
        if (systemPrompt == null || systemPrompt.trim().isEmpty()) {
            systemPrompt = TextAggregator.DEFAULT_SYSTEM_PROMPT;
        }
        timeoutSeconds = Math.max(TIMEOUT_MIN, Math.min(TIMEOUT_MAX, timeoutSeconds));
        return this;
    }

    /** Copy just the LLM fields (keep id/name of the destination). */
    public void adoptFrom(LlmProfile src) {
        baseUrl = src.baseUrl;
        apiKey = src.apiKey;
        model = src.model;
        systemPrompt = src.systemPrompt;
        fullEndpoint = src.fullEndpoint;
        timeoutSeconds = src.timeoutSeconds;
    }

    public static String newId() {
        return java.util.UUID.randomUUID().toString().replace("-", "").substring(0, 16);
    }

    /** Short safe label for the spinner / status line. */
    public String displayName() {
        String n = name == null || name.trim().isEmpty() ? "未命名" : name.trim();
        return n.length() > 24 ? n.substring(0, 24) + "…" : n;
    }
}
