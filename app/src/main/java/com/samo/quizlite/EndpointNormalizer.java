package com.samo.quizlite;

/**
 * Turns whatever the user typed into a usable OpenAI-compatible chat-completions URL.
 *
 * Examples (fullEndpoint = false):
 *   api.deepseek.com            -> https://api.deepseek.com/v1/chat/completions
 *   https://host/v1             -> https://host/v1/chat/completions
 *   http://192.168.1.5:11434    -> http://192.168.1.5:11434/v1/chat/completions
 *   https://host/v1/chat/completions -> unchanged
 *
 * With fullEndpoint = true the address is used exactly as written (for gateways with a
 * non-standard path, e.g. /api/generate).
 */
public final class EndpointNormalizer {
    private EndpointNormalizer() {}

    public static String normalize(String raw, boolean fullEndpoint) {
        if (raw == null) throw new IllegalArgumentException("接口地址不能为空");
        String s = raw.trim();
        if (s.isEmpty()) throw new IllegalArgumentException("接口地址不能为空");
        if (!s.startsWith("http://") && !s.startsWith("https://")) {
            s = "https://" + s;
        }
        while (s.endsWith("/")) s = s.substring(0, s.length() - 1);
        if (fullEndpoint) return s;
        if (s.endsWith("/chat/completions")) return s;
        if (s.endsWith("/v1")) return s + "/chat/completions";
        return s + "/v1/chat/completions";
    }
}
