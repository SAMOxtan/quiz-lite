package com.samo.quizlite;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.List;

/**
 * One small OpenAI-compatible Chat Completions call. Uses only the Android platform's
 * HttpURLConnection + org.json -- no OkHttp, no Retrofit, no Kotlin, no extra APK weight.
 *
 * Must be called from a background thread.
 */
public final class QuizClient {
    private QuizClient() {}

    public static String ask(QuizPrefs.Snapshot p, String userPrompt) throws Exception {
        return complete(p, p.systemPrompt, userPrompt);
    }

    /** Sends a tiny request so the user can verify endpoint / key / model from Settings. */
    public static String test(QuizPrefs.Snapshot p) throws Exception {
        return complete(p, "You are a connectivity test.", "Reply with the single word: OK");
    }

    /**
     * GET the OpenAI-compatible /models list for the currently typed address.
     * Must run on a background thread. Returns ids in server order, de-duplicated.
     * Some self-hosted gateways do not implement /models; the caller shows a clear hint
     * and the user can still type the model name by hand.
     */
    public static List<String> listModels(QuizPrefs.Snapshot p) throws Exception {
        final String endpoint = EndpointNormalizer.modelsEndpoint(p.baseUrl, p.fullEndpoint);
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(endpoint).openConnection();
            conn.setRequestMethod("GET");
            conn.setConnectTimeout(p.timeoutSeconds * 1000);
            conn.setReadTimeout(p.timeoutSeconds * 1000);
            conn.setUseCaches(false);
            conn.setRequestProperty("Accept", "application/json");
            if (p.apiKey != null && !p.apiKey.trim().isEmpty()) {
                conn.setRequestProperty("Authorization", "Bearer " + p.apiKey.trim());
            }
            int code = conn.getResponseCode();
            String response = readAll(code >= 200 && code < 300
                    ? conn.getInputStream() : conn.getErrorStream());
            if (code < 200 || code >= 300) {
                throw new RuntimeException("HTTP " + code + "：" + friendlyError(response));
            }
            List<String> models = ModelListParser.parse(response);
            if (models.isEmpty()) {
                throw new RuntimeException("请求成功，但返回里没有模型 id（" + endpoint
                        + "）。该网关可能不提供 /models，请手动填写模型名。");
            }
            return models;
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    private static String complete(QuizPrefs.Snapshot p, String system, String user) throws Exception {
        final String endpoint = EndpointNormalizer.normalize(p.baseUrl, p.fullEndpoint);
        if (p.model == null || p.model.trim().isEmpty()) {
            throw new IllegalArgumentException("模型名称不能为空");
        }

        JSONObject body = new JSONObject();
        body.put("model", p.model.trim());
        body.put("stream", false);
        body.put("temperature", 0);
        JSONArray messages = new JSONArray();
        messages.put(new JSONObject().put("role", "system").put("content", system));
        messages.put(new JSONObject().put("role", "user").put("content", user));
        body.put("messages", messages);

        byte[] payload = body.toString().getBytes(StandardCharsets.UTF_8);
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(endpoint).openConnection();
            conn.setRequestMethod("POST");
            conn.setConnectTimeout(p.timeoutSeconds * 1000);
            conn.setReadTimeout(p.timeoutSeconds * 1000);
            conn.setDoOutput(true);
            conn.setUseCaches(false);
            conn.setRequestProperty("Content-Type", "application/json; charset=utf-8");
            conn.setRequestProperty("Accept", "application/json");
            if (p.apiKey != null && !p.apiKey.trim().isEmpty()) {
                conn.setRequestProperty("Authorization", "Bearer " + p.apiKey.trim());
            }
            OutputStream os = conn.getOutputStream();
            os.write(payload);
            os.flush();
            os.close();

            int code = conn.getResponseCode();
            String response = readAll(code >= 200 && code < 300
                    ? conn.getInputStream() : conn.getErrorStream());
            if (code < 200 || code >= 300) {
                throw new RuntimeException("HTTP " + code + "：" + friendlyError(response));
            }
            return parseContent(response);
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    private static String parseContent(String response) throws Exception {
        JSONObject root = new JSONObject(response);
        JSONArray choices = root.optJSONArray("choices");
        if (choices == null || choices.length() == 0) {
            throw new RuntimeException("返回里没有 choices：" + friendlyError(response));
        }
        JSONObject message = choices.getJSONObject(0).optJSONObject("message");
        if (message == null) throw new RuntimeException("返回里没有 message 字段");
        String content = message.optString("content", "");
        if (content.trim().isEmpty()) {
            // Some reasoning models put the text here when content is empty.
            content = message.optString("reasoning_content", "");
        }
        return content;
    }

    private static String friendlyError(String response) {
        if (response == null || response.isEmpty()) return "响应为空";
        try {
            JSONObject root = new JSONObject(response);
            Object err = root.opt("error");
            if (err instanceof JSONObject) {
                String msg = ((JSONObject) err).optString("message", "");
                if (!msg.isEmpty()) return msg;
            } else if (err != null) {
                return err.toString();
            }
        } catch (Exception ignored) {
            // Not JSON: return the raw body, trimmed.
        }
        return response.length() > 400 ? response.substring(0, 400) : response;
    }

    private static String readAll(InputStream in) throws Exception {
        if (in == null) return "";
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[4096];
        int n;
        while ((n = in.read(buf)) != -1) out.write(buf, 0, n);
        in.close();
        return new String(out.toByteArray(), StandardCharsets.UTF_8);
    }
}
