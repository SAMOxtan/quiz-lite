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
        String s = sanitise(raw);
        if (fullEndpoint) return s;
        if (s.endsWith("/chat/completions")) return s;
        if (s.endsWith("/v1")) return s + "/chat/completions";
        return s + "/v1/chat/completions";
    }

    /**
     * Derive the OpenAI-compatible GET /models URL from the same address the user typed.
     *
     * Examples (fullEndpoint = false):
     *   https://api.deepseek.com/v1            -> https://api.deepseek.com/v1/models
     *   https://host/v1/chat/completions      -> https://host/v1/models
     *
     * With fullEndpoint = true the chat path is used verbatim except that a trailing
     * /chat/completions is replaced by /models (and any other final path segment is
     * replaced too, so /api/generate -> /api/models). If the address already ends in
     * /models it is left alone -- some gateways expose only that.
     */
    public static String modelsEndpoint(String raw, boolean fullEndpoint) {
        String s = sanitise(raw);
        if (s.endsWith("/models")) return s;
        if (s.endsWith("/chat/completions")) {
            return s.substring(0, s.length() - "/chat/completions".length()) + "/models";
        }
        if (!fullEndpoint) {
            // normalize() would append /chat/completions; derive its /models sibling.
            return normalize(s, false)
                    .substring(0, normalize(s, false).length() - "/chat/completions".length())
                    + "/models";
        }
        // Custom full endpoint: swap the last path segment, keep the host + parent path.
        int slash = s.lastIndexOf('/');
        int scheme = s.indexOf("://");
        if (slash > scheme + 2) return s.substring(0, slash) + "/models";
        return s + "/models";
    }

    private static String sanitise(String raw) {
        if (raw == null) throw new IllegalArgumentException("接口地址不能为空");
        String s = raw.trim();
        if (s.isEmpty()) throw new IllegalArgumentException("接口地址不能为空");
        if (!s.startsWith("http://") && !s.startsWith("https://")) {
            s = "https://" + s;
        }
        while (s.endsWith("/")) s = s.substring(0, s.length() - 1);
        return s;
    }
}
