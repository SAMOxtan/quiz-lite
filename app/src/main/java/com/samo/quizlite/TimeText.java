package com.samo.quizlite;

import java.util.Locale;

/** Human-friendly relative timestamps. Pure Java so it can be unit-tested. */
public final class TimeText {
    private TimeText() {}

    public static String relative(long timestamp, long now) {
        long delta = now - timestamp;
        if (delta < 0) return "刚刚";
        if (delta < 60_000L) return "刚刚";
        if (delta < 3_600_000L) return (delta / 60_000L) + " 分钟前";
        if (delta < 24 * 3_600_000L) return (delta / 3_600_000L) + " 小时前";
        if (delta < 48 * 3_600_000L) return "昨天";
        if (delta < 7 * 24 * 3_600_000L) return (delta / (24 * 3_600_000L)) + " 天前";
        return String.format(Locale.getDefault(), "%tY-%<tm-%<td", timestamp);
    }
}
