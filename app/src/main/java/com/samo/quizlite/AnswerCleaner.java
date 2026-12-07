package com.samo.quizlite;

/** Pure string cleanup for whatever the model returned. */
public final class AnswerCleaner {
    public static final int MAX_ANSWER_CHARS = 1500;

    private AnswerCleaner() {}

    public static String clean(String raw) {
        if (raw == null) return "";
        String text = raw.trim();
        if (text.startsWith("```")) {
            int firstNewline = text.indexOf('\n');
            String body = firstNewline >= 0 ? text.substring(firstNewline + 1) : "";
            int lastFence = body.lastIndexOf("```");
            String stripped = (lastFence >= 0 ? body.substring(0, lastFence) : body).trim();
            if (!stripped.isEmpty()) text = stripped;
        }
        text = text.replaceAll("(?is)<think>.*?</think>", "").trim();
        if (text.isEmpty()) text = raw.trim();
        if (text.length() > MAX_ANSWER_CHARS) text = text.substring(0, MAX_ANSWER_CHARS);
        return text;
    }
}
