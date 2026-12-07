package com.samo.quizlite;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.widget.ArrayAdapter;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;

/**
 * Screen-reading filter settings.
 *
 *  - Manual rules: text regex / exact text / control id / class name / package,
 *    optionally scoped to one foreground app. Invalid regex is rejected at edit time
 *    (and never silently drops content at read time).
 *  - Suggestions: a control seen >=3 times with unchanged short text is offered as a
 *    one-tap rule, or can be ignored permanently.
 *
 * Pure platform widgets, no XML layout, no third-party dependency.
 */
public class FilterActivity extends Activity {
    private LinearLayout adviceBox, rulesBox;
    private TextView summary;
    private List<FilterRule> rules = new ArrayList<>();
    private List<ScreenFilter.Advice> advices = new ArrayList<>();

    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        ThemeColors.apply(this, 0);
        setTitle("读屏过滤器");

        ScrollView scroll = new ScrollView(this);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(16), dp(16) + ThemeColors.statusBarHeight(this), dp(16), dp(24));
        scroll.addView(root, new ScrollView.LayoutParams(
                ScrollView.LayoutParams.MATCH_PARENT, ScrollView.LayoutParams.WRAP_CONTENT));

        root.addView(title("读屏过滤器"));
        summary = hint("");
        root.addView(summary);
        root.addView(hint("规则在每次读屏时生效：命中的控件不会进入发给模型的界面文字。"
                + "统计只存本机 SQLite，用来发现「每次都一样」的固定控件，不联网、不上传。"));

        root.addView(section("智能建议（同一控件多次出现且内容不变）"));
        adviceBox = new LinearLayout(this);
        adviceBox.setOrientation(LinearLayout.VERTICAL);
        root.addView(adviceBox);
        root.addView(actionRow(new String[]{"清空统计与忽略记录"}, new Runnable[]{this::clearStats}));

        root.addView(section("我的过滤规则"));
        rulesBox = new LinearLayout(this);
        rulesBox.setOrientation(LinearLayout.VERTICAL);
        root.addView(rulesBox);
        root.addView(actionRow(new String[]{"＋ 新增规则", "恢复示例规则"},
                new Runnable[]{this::showAddDialog, this::addExamples}));

        setContentView(scroll);
        reload();
    }

    @Override protected void onResume() { super.onResume(); reload(); }

    private void reload() {
        rules = FilterRuleStore.load(this);
        FilterStatsStore st = null;
        try {
            st = new FilterStatsStore(this);
            advices = ScreenFilter.advice(st.candidates(), st.ignoredKeys());
        } catch (Throwable t) {
            advices = new ArrayList<>();
        } finally {
            if (st != null) { try { st.close(); } catch (Throwable ignored) {} }
        }
        render();
    }

    private void render() {
        summary.setText("启用规则 " + ScreenFilterAdviceCount()
                + " / " + rules.size() + " 条　·　待处理建议 " + advices.size()
                + " 条　·　每次读屏自动应用");
        adviceBox.removeAllViews();
        if (advices.isEmpty()) {
            adviceBox.addView(hint("暂无建议。同一个 App 里某个固定控件（如底部导航、广告条）"
                    + "连续 3 次读屏内容都一样时，会自动出现在这里。"));
        } else {
            for (ScreenFilter.Advice a : advices) {
                View card = chip(a.reason);
                adviceBox.addView(card);
                adviceBox.addView(actionRow(
                        new String[]{"一键过滤", "忽略"},
                        new Runnable[]{
                                () -> acceptAdvice(a),
                                () -> ignoreAdvice(a)
                        }));
            }
        }
        rulesBox.removeAllViews();
        if (rules.isEmpty()) {
            rulesBox.addView(hint("还没有规则。点「＋ 新增规则」按控件 ID / 类名 / 文本正则过滤，"
                    + "或先点「恢复示例规则」试试效果。"));
        } else {
            for (FilterRule r : rules) {
                View card = chip(r.describe()
                        + (r.label.isEmpty() ? "" : "\n备注：" + r.label));
                rulesBox.addView(card);
                final String id = r.id;
                final boolean enabled = r.enabled;
                rulesBox.addView(actionRow(
                        new String[]{enabled ? "停用" : "启用", "删除"},
                        new Runnable[]{
                                () -> toggleRule(id),
                                () -> confirmDelete(id)
                        }));
            }
        }
    }

    private int ScreenFilterAdviceCount() {
        int n = 0;
        for (FilterRule r : rules) if (r.enabled) n++;
        return n;
    }

    private void acceptAdvice(ScreenFilter.Advice a) {
        FilterRuleStore.upsert(this, a.rule);
        ignoreAdvice(a);   // also mark the suggestion as handled
        toast("已添加规则：" + a.rule.describe());
        reload();
    }

    private void ignoreAdvice(ScreenFilter.Advice a) {
        FilterStatsStore st = null;
        try {
            st = new FilterStatsStore(this);
            st.ignore(a.seen.pkg, a.seen.key);
        } catch (Throwable ignored) {
        } finally {
            if (st != null) { try { st.close(); } catch (Throwable ignored) {} }
        }
        reload();
    }

    private void clearStats() {
        new AlertDialog.Builder(this)
                .setTitle("清空统计？")
                .setMessage("会删除所有「重复控件」统计与忽略记录，规则本身保留。")
                .setPositiveButton("清空", (d, w) -> {
                    FilterStatsStore st = null;
                    try { st = new FilterStatsStore(this); st.clear(); }
                    catch (Throwable ignored) {}
                    finally { if (st != null) { try { st.close(); } catch (Throwable ignored) {} } }
                    toast("统计已清空");
                    reload();
                })
                .setNegativeButton("取消", null).show();
    }

    private void toggleRule(String id) {
        for (FilterRule r : rules) {
            if (r.id.equals(id)) { r.enabled = !r.enabled; FilterRuleStore.upsert(this, r); break; }
        }
        reload();
    }

    private void confirmDelete(String id) {
        new AlertDialog.Builder(this).setTitle("删除这条规则？")
                .setPositiveButton("删除", (d, w) -> {
                    FilterRuleStore.remove(this, id);
                    reload();
                }).setNegativeButton("取消", null).show();
    }

    /** A compact editor: type spinner + optional package scope + pattern + note. */
    private void showAddDialog() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(20), dp(12), dp(20), dp(4));

        box.addView(hint("类型"));
        Spinner type = new Spinner(this);
        ArrayAdapter<String> ad = new ArrayAdapter<>(this,
                android.R.layout.simple_spinner_item, FilterRule.TYPE_LABELS);
        ad.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        type.setAdapter(ad);
        box.addView(type);

        box.addView(hint("作用域包名（留空 = 所有 App）"));
        EditText scope = new EditText(this);
        scope.setHint("例如 com.tencent.mm，留空全局生效");
        scope.setInputType(InputType.TYPE_CLASS_TEXT);
        box.addView(scope);

        box.addView(hint("内容（正则 / 精确文本 / 控件 ID / 类名 / 包名）"));
        EditText pattern = new EditText(this);
        pattern.setHint("例如 ^(首页|消息|我的)$ 或 com.foo:id/btn_ad");
        pattern.setInputType(InputType.TYPE_CLASS_TEXT);
        box.addView(pattern);

        box.addView(hint("备注（可选）"));
        EditText note = new EditText(this);
        note.setHint("底部导航 / 广告条…");
        box.addView(note);

        new AlertDialog.Builder(this)
                .setTitle("新增过滤规则")
                .setView(box)
                .setPositiveButton("保存", (d, w) -> {
                    String t = FilterRule.TYPES[type.getSelectedItemPosition()];
                    FilterRule r = FilterRule.create(t, text(scope), text(pattern), text(note));
                    String err = r.validate();
                    if (err != null) { toast(err); return; }
                    FilterRuleStore.upsert(this, r);
                    toast("规则已添加");
                    reload();
                })
                .setNegativeButton("取消", null).show();
    }

    private void addExamples() {
        String[][] ex = {
                {FilterRule.EXACT_TEXT, "", "首页", "底部导航"},
                {FilterRule.EXACT_TEXT, "", "消息", "底部导航"},
                {FilterRule.EXACT_TEXT, "", "我的", "底部导航"},
                {FilterRule.TEXT_REGEX, "", "^广告|推广|赞助$", "广告文案"},
                {FilterRule.TEXT_REGEX, "", "^\\s*(搜索|返回|更多)\\s*$", "通用按钮"},
        };
        for (String[] e : ex) {
            FilterRule r = FilterRule.create(e[0], e[1], e[2], e[3]);
            if (r.validate() == null) FilterRuleStore.upsert(this, r);
        }
        toast("已加入 5 条示例规则，可逐条停用或删除");
        reload();
    }

    // ---------------------------------------------------------------- view helpers

    private TextView title(String s) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextColor(getColorCompat(R.color.text_primary));
        t.setTextSize(22f);
        t.setPadding(0, 0, 0, dp(6));
        return t;
    }

    private TextView section(String s) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextColor(getColorCompat(R.color.accent));
        t.setTextSize(15f);
        t.setPadding(0, dp(20), 0, dp(8));
        return t;
    }

    private TextView hint(String s) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextColor(getColorCompat(R.color.text_hint));
        t.setTextSize(11f);
        t.setLineSpacing(dp(3), 1f);
        t.setPadding(0, dp(4), 0, dp(4));
        return t;
    }

    private View chip(String s) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextColor(getColorCompat(R.color.text_on_variant));
        t.setTextSize(12f);
        t.setPadding(dp(12), dp(10), dp(12), dp(10));
        GradientDrawable g = new GradientDrawable();
        g.setColor(getColorCompat(R.color.surface_variant));
        g.setCornerRadius(dp(12));
        t.setBackground(g);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.setMargins(0, 0, 0, dp(4));
        t.setLayoutParams(lp);
        return t;
    }

    private View actionRow(String[] labels, Runnable[] actions) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setPadding(0, dp(2), 0, dp(6));
        for (int i = 0; i < labels.length; i++) {
            TextView b = new TextView(this);
            b.setText(labels[i]);
            b.setTextColor(getColorCompat(R.color.accent));
            b.setTextSize(12f);
            b.setGravity(Gravity.CENTER);
            GradientDrawable g = new GradientDrawable();
            g.setColor(Color.argb(0x18, 0x88, 0x88, 0x88));
            g.setCornerRadius(dp(10));
            b.setBackground(g);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, dp(40), 1f);
            lp.setMargins(dp(2), 0, dp(2), 0);
            b.setLayoutParams(lp);
            final Runnable a = actions[i];
            b.setOnClickListener(v -> { Motion.press(v); if (a != null) a.run(); });
            row.addView(b);
        }
        return row;
    }

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density);
    }

    private int getColorCompat(int res) {
        return getResources().getColor(res);
    }

    private static String text(EditText e) {
        return e.getText() == null ? "" : e.getText().toString().trim();
    }

    private void toast(String s) { Toast.makeText(this, s, Toast.LENGTH_SHORT).show(); }
}
