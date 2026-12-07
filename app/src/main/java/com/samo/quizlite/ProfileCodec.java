package com.samo.quizlite;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

/**
 * Serialises the list of LLM profiles into one SharedPreferences string.
 *
 * Why hand-rolled hex instead of org.json / java.util.Base64: the Android Gradle Plugin
 * puts android.jar on the JVM unit-test bootclasspath, where both org.json and much of
 * java.* are stubs. UTF-8 -> hex is ~25 lines of pure JDK, produces only [0-9A-F],
 * so it can never collide with the record/field separators and is fully testable in CI.
 *
 * Format:
 *   profiles := record (\u0002 record)*
 *   record   := field (\u0001 field)*
 *   field    := key "=" hex(utf8(value))
 *
 * Keys (fixed short ids): i=id n=name b=baseUrl k=apiKey m=model s=systemPrompt
 *                         f=fullEndpoint(0/1) t=timeoutSeconds
 * Unknown keys and broken hex are skipped, so a partially corrupt / older string still
 * yields usable profiles instead of crashing Settings.
 */
public final class ProfileCodec {
    private ProfileCodec() {}

    private static final char REC = '\u0002';
    private static final char FLD = '\u0001';
    private static final String[] KEYS = {"i", "n", "b", "k", "m", "s", "f", "t"};

    public static String encode(List<LlmProfile> profiles) {
        if (profiles == null || profiles.isEmpty()) return "";
        StringBuilder out = new StringBuilder();
        for (LlmProfile p : profiles) {
            if (p == null) continue;
            LlmProfile q = p.copy().normalise();
            if (out.length() > 0) out.append(REC);
            String[] vals = {
                    q.id, q.name, q.baseUrl, q.apiKey, q.model, q.systemPrompt,
                    q.fullEndpoint ? "1" : "0", String.valueOf(q.timeoutSeconds)
            };
            for (int j = 0; j < KEYS.length; j++) {
                if (j > 0) out.append(FLD);
                out.append(KEYS[j]).append('=').append(hex(vals[j]));
            }
        }
        return out.toString();
    }

    public static List<LlmProfile> decode(String blob) {
        List<LlmProfile> out = new ArrayList<>();
        if (blob == null || blob.trim().isEmpty()) return out;
        String[] records = blob.split(String.valueOf(REC), -1);
        for (String rec : records) {
            if (rec == null || rec.trim().isEmpty()) continue;
            LlmProfile p = new LlmProfile();
            boolean any = false;
            String[] fields = rec.split(String.valueOf(FLD), -1);
            for (String f : fields) {
                int eq = f.indexOf('=');
                if (eq < 0) continue;
                String key = f.substring(0, eq);
                String val = unhex(f.substring(eq + 1));
                if (val == null) continue;   // corrupt hex -> use field default
                any = true;
                switch (key) {
                    case "i": p.id = val; break;
                    case "n": p.name = val; break;
                    case "b": p.baseUrl = val; break;
                    case "k": p.apiKey = val; break;
                    case "m": p.model = val; break;
                    case "s": p.systemPrompt = val; break;
                    case "f": p.fullEndpoint = "1".equals(val); break;
                    case "t":
                        try { p.timeoutSeconds = Integer.parseInt(val); }
                        catch (Exception ignored) { /* keep default */ }
                        break;
                    default: break; // forward-compatible: ignore unknown keys
                }
            }
            if (any) out.add(p.normalise());
        }
        return out;
    }

    /** Resolve the active id; falls back to the first profile (or null when list is empty). */
    public static LlmProfile pickActive(List<LlmProfile> profiles, String activeId) {
        if (profiles == null || profiles.isEmpty()) return null;
        if (activeId != null && !activeId.trim().isEmpty()) {
            for (LlmProfile p : profiles) {
                if (p != null && activeId.equals(p.id)) return p;
            }
        }
        return profiles.get(0);
    }

    public static int indexOfId(List<LlmProfile> profiles, String id) {
        if (profiles == null || id == null) return -1;
        for (int i = 0; i < profiles.size(); i++) {
            LlmProfile p = profiles.get(i);
            if (p != null && id.equals(p.id)) return i;
        }
        return -1;
    }

    public static List<LlmProfile> without(List<LlmProfile> profiles, String id) {
        List<LlmProfile> out = new ArrayList<>();
        if (profiles == null) return out;
        for (LlmProfile p : profiles) if (p != null && !id.equals(p.id)) out.add(p);
        return out;
    }

    public static List<String> names(List<LlmProfile> profiles) {
        List<String> out = new ArrayList<>();
        if (profiles == null) return out;
        for (LlmProfile p : profiles) out.add(p == null ? "未命名" : p.displayName());
        return out;
    }

    /** Public so the screen-filter rule codec can reuse the same pure-JDK escaping. */
    public static String hex(String s) {
        if (s == null) s = "";
        byte[] bytes = s.getBytes(StandardCharsets.UTF_8);
        StringBuilder b = new StringBuilder(bytes.length * 2);
        final char[] H = "0123456789ABCDEF".toCharArray();
        for (byte x : bytes) {
            int v = x & 0xFF;
            b.append(H[v >>> 4]).append(H[v & 0x0F]);
        }
        return b.toString();
    }

    public static String unhex(String s) {
        if (s == null || (s.length() & 1) != 0) return null;
        byte[] bytes = new byte[s.length() / 2];
        for (int i = 0; i < bytes.length; i++) {
            int hi = digit(s.charAt(i * 2)), lo = digit(s.charAt(i * 2 + 1));
            if (hi < 0 || lo < 0) return null;
            bytes[i] = (byte) ((hi << 4) | lo);
        }
        return new String(bytes, StandardCharsets.UTF_8);
    }

    private static int digit(char c) {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'A' && c <= 'F') return c - 'A' + 10;
        if (c >= 'a' && c <= 'f') return c - 'a' + 10;
        return -1;
    }
}
