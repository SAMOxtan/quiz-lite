package com.samo.quizlite;

import android.content.Context;
import android.content.SharedPreferences;

import java.util.ArrayList;
import java.util.List;

/** Persistence for user-authored screen-filter rules. Plain SharedPreferences, commit(). */
public final class FilterRuleStore {
    private static final String FILE = "quiz_lite_filters";
    private static final String KEY = "rules";

    private FilterRuleStore() {}

    private static SharedPreferences sp(Context c) {
        return c.getApplicationContext().getSharedPreferences(FILE, Context.MODE_PRIVATE);
    }

    public static List<FilterRule> load(Context c) {
        return FilterRule.decode(sp(c).getString(KEY, ""));
    }

    public static void save(Context c, List<FilterRule> rules) {
        sp(c).edit().putString(KEY, FilterRule.encode(rules)).commit();
    }

    public static void upsert(Context c, FilterRule rule) {
        if (rule == null) return;
        List<FilterRule> list = load(c);
        int idx = -1;
        for (int i = 0; i < list.size(); i++) {
            if (rule.id.equals(list.get(i).id)) { idx = i; break; }
        }
        if (idx >= 0) list.set(idx, rule);
        else {
            if (list.size() >= 100) list.remove(list.size() - 1);
            list.add(rule);
        }
        save(c, list);
    }

    public static void remove(Context c, String id) {
        List<FilterRule> list = load(c);
        List<FilterRule> out = new ArrayList<>();
        for (FilterRule r : list) if (!r.id.equals(id)) out.add(r);
        save(c, out);
    }

    public static int enabledCount(Context c) {
        int n = 0;
        for (FilterRule r : load(c)) if (r.enabled) n++;
        return n;
    }

    /** Load a ready-to-use filter for a foreground package. Never throws. */
    public static ScreenFilter forForeground(Context c, String pkg) {
        try { return new ScreenFilter(load(c), pkg); }
        catch (Throwable t) { return new ScreenFilter(new ArrayList<>(), pkg); }
    }
}
