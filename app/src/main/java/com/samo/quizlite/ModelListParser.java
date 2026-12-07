package com.samo.quizlite;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;

/**
 * Extracts model ids from an OpenAI-compatible GET /models response, without org.json.
 *
 * Why hand-rolled: Android Gradle Plugin puts android.jar on the JVM unit-test
 * bootclasspath, where org.json methods are stubs. Keeping this class pure JDK means
 * the parsing logic is actually testable in CI (and it is ~100 lines, not a dependency).
 *
 * Accepted shapes:
 *   {"data":[{"id":"gpt-4o-mini","object":"model"}, ...]}
 *   {"models":[{"id":"..."}]}   (Ollama / some gateways)
 *   ["model-a","model-b"]       (bare array)
 *   {"data":["model-a"]}        (array of strings)
 *
 * Order is preserved (server order is usually meaningful); duplicates are removed.
 */
public final class ModelListParser {
    private ModelListParser() {}

    public static final int MAX_ID_LENGTH = 200;
    public static final int MAX_MODELS = 500;

    public static List<String> parse(String json) {
        List<String> out = new ArrayList<>();
        if (json == null || json.trim().isEmpty()) return out;

        int[] range = findArray(json);
        if (range == null) return out;
        int i = range[0], end = range[1];
        LinkedHashSet<String> seen = new LinkedHashSet<>();

        while (i < end && seen.size() < MAX_MODELS) {
            char c = json.charAt(i);
            if (c == '{') {
                int close = matchingBrace(json, i, end);
                if (close < 0) break;
                String id = idInObject(json, i + 1, close);
                add(seen, out, id);
                i = close + 1;
            } else if (c == '"') {
                String[] d = decodeString(json, i, end);
                if (d == null) break;
                add(seen, out, d[0]);
                i = Integer.parseInt(d[1]);
            } else {
                i++;
            }
        }
        return out;
    }

    private static void add(LinkedHashSet<String> seen, List<String> out, String id) {
        if (id == null) return;
        String v = id.trim();
        if (v.isEmpty() || v.length() > MAX_ID_LENGTH) return;
        // Guard against picking up a JSON field that is not really a model id.
        if ("object".equals(v) || "model".equals(v) || "data".equals(v)) return;
        if (seen.add(v)) out.add(v);
    }

    /** Prefer "data", then "models", else treat the whole document as a bare array. */
    private static int[] findArray(String s) {
        for (String key : new String[]{"data", "models"}) {
            int k = indexOfKey(s, key);
            if (k >= 0) {
                int bracket = nextNonSpace(s, k, s.length());
                if (bracket < s.length() && s.charAt(bracket) == '[') {
                    int close = matchingBracket(s, bracket, s.length());
                    if (close > bracket) return new int[]{bracket + 1, close};
                }
            }
        }
        int first = nextNonSpace(s, 0, s.length());
        if (first < s.length() && s.charAt(first) == '[') {
            int close = matchingBracket(s, first, s.length());
            if (close > first) return new int[]{first + 1, close};
        }
        return null;
    }

    private static int indexOfKey(String s, String key) {
        int from = 0;
        while (true) {
            int q = s.indexOf('"' + key + '"', from);
            if (q < 0) return -1;
            int after = nextNonSpace(s, q + key.length() + 2, s.length());
            if (after < s.length() && s.charAt(after) == ':') return after + 1;
            from = q + key.length() + 2;
        }
    }

    private static int nextNonSpace(String s, int i, int end) {
        while (i < end && Character.isWhitespace(s.charAt(i))) i++;
        return i;
    }

    private static int matchingBracket(String s, int open, int end) {
        int depth = 0;
        boolean inStr = false, esc = false;
        for (int i = open; i < end; i++) {
            char c = s.charAt(i);
            if (inStr) {
                if (esc) esc = false;
                else if (c == '\\') esc = true;
                else if (c == '"') inStr = false;
                continue;
            }
            if (c == '"') inStr = true;
            else if (c == '[') depth++;
            else if (c == ']' && --depth == 0) return i;
        }
        return -1;
    }

    private static int matchingBrace(String s, int open, int end) {
        int depth = 0;
        boolean inStr = false, esc = false;
        for (int i = open; i < end; i++) {
            char c = s.charAt(i);
            if (inStr) {
                if (esc) esc = false;
                else if (c == '\\') esc = true;
                else if (c == '"') inStr = false;
                continue;
            }
            if (c == '"') inStr = true;
            else if (c == '{') depth++;
            else if (c == '}' && --depth == 0) return i;
        }
        return -1;
    }

    /** Decode a JSON string value starting at `quote`; returns [text, nextIndex]. */
    private static String[] decodeString(String s, int quote, int end) {
        StringBuilder b = new StringBuilder();
        int i = quote + 1;
        while (i < end) {
            char c = s.charAt(i);
            if (c == '\\' && i + 1 < end) {
                char n = s.charAt(++i);
                switch (n) {
                    case 'n': b.append('\n'); break;
                    case 'r': b.append('\r'); break;
                    case 't': b.append('\t'); break;
                    case 'b': b.append('\b'); break;
                    case 'f': b.append('\f'); break;
                    case 'u':
                        if (i + 4 < end) {
                            try {
                                b.append((char) Integer.parseInt(s.substring(i + 1, i + 5), 16));
                                i += 4;
                            } catch (Exception ignored) { b.append(n); }
                        } else b.append(n);
                        break;
                    default: b.append(n);
                }
                i++;
                continue;
            }
            if (c == '"') return new String[]{b.toString(), String.valueOf(i + 1)};
            b.append(c);
            i++;
        }
        return null;
    }

    private static String idInObject(String s, int from, int end) {
        int k = indexOfKey(s.substring(from, end), "id");
        if (k < 0) return null;
        int abs = from + k;
        int v = nextNonSpace(s, abs, end);
        if (v >= end || s.charAt(v) != '"') return null;
        String[] d = decodeString(s, v, end);
        return d == null ? null : d[0];
    }
}
