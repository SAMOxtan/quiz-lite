package com.samo.quizlite;

import android.content.Context;
import android.content.SharedPreferences;

import java.util.ArrayList;
import java.util.List;

/** Persistence for user-authored screen-filter rules. Plain SharedPreferences, commit(). */
public final class FilterRuleStore {
    private static final String FILE = "quiz_lite_filters";
    private static final String KEY = "rules";
    /** F3: a hard cap, but reaching it must REPORT, never silently drop. */
    public static final int MAX_RULES = 100;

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

    /** F3: returns false when a NEW rule would exceed MAX_RULES. The old
        implementation deleted list[last] -- the most recently saved rule --
        and returned void, so the user saw "已添加规则" while a rule vanished.
        Updating an existing rule is always allowed. */
    public static boolean upsert(Context c, FilterRule rule) {
        if (rule == null) return false;
        List<FilterRule> list = load(c);
        int idx = -1;
        for (int i = 0; i < list.size(); i++) {
            if (rule.id.equals(list.get(i).id)) { idx = i; break; }
        }
        if (idx >= 0) {
            list.set(idx, rule);
        } else {
            if (list.size() >= MAX_RULES) return false;
            list.add(rule);
        }
        save(c, list);
        return true;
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
}
