package com.samo.quizlite;

import android.app.Activity;
import android.content.Context;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;

/**
 * Screen-reading filter rules.
 *
 * v5: rules are grouped exactly like the knowledge base. Two chips only
 * ("全部" and "按 App"), and every app-scoped rule shows its package name in
 * the FIRST column instead of a vague "按 App" label. New rules pick their
 * group and, when app-scoped, must supply a package name.
 *
 * Pure platform widgets, no XML layout, no third-party dependency.
 */
public class FilterActivity extends Activity {

    /** Apply the user's light/dark override BEFORE any resource is resolved. */
    @Override
    protected void attachBaseContext(Context base) {
        super.attachBaseContext(ThemeAppearance.wrap(base));
    }

    private static final int FILTER_ALL = 0;
    private static final int FILTER_APP = 1;

    private LinearLayout adviceBox, rulesBox;
    private TextView summary, chipAll, chipApp;
    private List<FilterRule> rules = new ArrayList<>();
    private List<ScreenFilter.Advice> advices = new ArrayList<>();
    private int scopeFilter = FILTER_ALL;

    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        ThemeColors.apply(this, 0);
        setTitle("读屏过滤规则");

        ScrollView scroll = new ScrollView(this);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        int gutter = Ui.dimen(this, R.dimen.space_2);
        root.setPadding(gutter, gutter + ThemeColors.statusBarHeight(this),
                gutter, Ui.dimen(this, R.dimen.space_3));
        scroll.addView(root, new ScrollView.LayoutParams(
                ScrollView.LayoutParams.MATCH_PARENT, ScrollView.LayoutParams.WRAP_CONTENT));

        root.addView(backBar("读屏过滤规则"));
        summary = hint("");
        root.addView(summary);

        root.addView(section("智能建议"));
        adviceBox = new LinearLayout(this);
        adviceBox.setOrientation(LinearLayout.VERTICAL);
        root.addView(adviceBox);
        root.addView(actionRow(new String[]{"清空统计"}, new Runnable[]{this::clearStats}));

        root.addView(section("我的过滤规则"));
        root.addView(scopeChips());
        rulesBox = new LinearLayout(this);
        rulesBox.setOrientation(LinearLayout.VERTICAL);
        root.addView(rulesBox);
        root.addView(actionRow(new String[]{"＋ 新增规则", "恢复示例规则"},
                new Runnable[]{this::showAddDialog, this::addExamples}));

        setContentView(scroll);
        reload();
    }

    @Override protected void onResume() {
        super.onResume();
        reload();
        try { Ui.normalizeTextMetrics(getWindow().getDecorView()); }
        catch (Throwable ignored) {}
    }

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
        int enabled = 0;
        for (FilterRule r : rules) if (r.enabled) enabled++;
        summary.setText(enabled + " / " + rules.size() + " 条启用 · "
                + advices.size() + " 条建议");
        updateChips();

        adviceBox.removeAllViews();
        if (advices.isEmpty()) {
            adviceBox.addView(hint("暂无建议"));
        } else {
            for (ScreenFilter.Advice a : advices) {
                adviceBox.addView(chip(a.reason));
                adviceBox.addView(actionRow(
                        new String[]{"添加规则", "忽略"},
                        new Runnable[]{() -> acceptAdvice(a), () -> ignoreAdvice(a)}));
            }
        }

        rulesBox.removeAllViews();
        int shown = 0;
        for (FilterRule r : rules) {
            if (scopeFilter == FILTER_APP && r.scopePkg.isEmpty()) continue;
            shown++;
            rulesBox.addView(ruleRow(r));
            final String id = r.id;
            final boolean en = r.enabled;
            rulesBox.addView(actionRow(
                    new String[]{en ? "停用" : "启用", "删除"},
                    new Runnable[]{() -> toggleRule(id), () -> confirmDelete(id)}));
        }
        if (shown == 0) {
            rulesBox.addView(hint(scopeFilter == FILTER_APP
                    ? "暂无按 App 的规则" : "还没有规则"));
        }
    }

    /** Scope badge in the first column: full package name for app rules. */
    private View ruleRow(FilterRule r) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setBackgroundResource(R.drawable.bg_card);
        int p = Ui.dimen(this, R.dimen.space_2);
        row.setPadding(p, p, p, p);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = Ui.dimen(this, R.dimen.space_1);
        row.setLayoutParams(lp);

        boolean app = r.scopePkg != null && !r.scopePkg.isEmpty();
        row.addView(UiSheet.scopeBadge(this, app ? r.scopePkg : "全部 App", app));

        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(Ui.dimen(this, R.dimen.option_pad), 0, 0, 0);
        TextView main = new TextView(this);
        main.setText(r.pattern == null || r.pattern.isEmpty() ? "(空)" : r.pattern);
        main.setTextColor(Ui.color(this, R.color.text_primary));
        main.setTextSize(Ui.sp(this, R.dimen.text_body));
        main.setSingleLine(true);
        main.setEllipsize(android.text.TextUtils.TruncateAt.END);
        TextView sub = new TextView(this);
        sub.setText((r.enabled ? "已启用" : "已停用") + " · " + FilterRule.typeLabel(r.type)
                + (r.label == null || r.label.isEmpty() ? "" : " · " + r.label));
        sub.setTextColor(Ui.color(this, R.color.text_hint));
        sub.setTextSize(Ui.sp(this, R.dimen.text_caption));
        body.addView(main);
        body.addView(sub);
        row.addView(body, new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        return row;
    }

    private View scopeChips() {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setPadding(0, 0, 0, Ui.dimen(this, R.dimen.row_gap));
        chipAll = chipView("全部");
        chipApp = chipView("按 App");
        chipAll.setOnClickListener(v -> { Motion.press(v); scopeFilter = FILTER_ALL; render(); });
        chipApp.setOnClickListener(v -> { Motion.press(v); scopeFilter = FILTER_APP; render(); });
        row.addView(chipAll);
        row.addView(chipApp);
        return row;
    }

    private void updateChips() {
        if (chipAll == null || chipApp == null) return;
        applyChip(chipAll, scopeFilter == FILTER_ALL);
        applyChip(chipApp, scopeFilter == FILTER_APP);
    }

    /** .chip / .chip.on, identical to the knowledge base grouping chips. */
    private void applyChip(TextView v, boolean on) {
        v.setBackgroundResource(on ? R.drawable.bg_chip_on : R.drawable.bg_chip);
        v.setTextColor(Ui.color(this, on ? R.color.accent : R.color.text_secondary));
    }

    private TextView chipView(String text) {
        return Ui.chip(this, text, false);
    }

    /** .backbar: same 48dp row as the XML sub-pages, no branding bar. */
    private View backBar(String titleText) {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setMinimumHeight(Ui.dimen(this, R.dimen.touch_target));
        TextView back = new TextView(this);
        back.setText("‹ 返回");
        back.setTextColor(Ui.color(this, R.color.accent));
        back.setTextSize(Ui.sp(this, R.dimen.text_body));
        back.setTypeface(back.getTypeface(), android.graphics.Typeface.BOLD);
        back.setGravity(Gravity.CENTER_VERTICAL);
        back.setMinWidth(Ui.dimen(this, R.dimen.detail_back_min_width));
        back.setMinHeight(Ui.dimen(this, R.dimen.touch_target));
        back.setBackgroundResource(R.drawable.bg_row_ripple);
        back.setOnClickListener(v -> { Motion.press(v); finish(); });
        bar.addView(back);
        TextView title = new TextView(this);
        title.setText(titleText);
        title.setTextColor(Ui.color(this, R.color.text_primary));
        title.setTextSize(Ui.sp(this, R.dimen.text_title));
        title.setTypeface(title.getTypeface(), android.graphics.Typeface.BOLD);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        lp.setMargins(Ui.dimen(this, R.dimen.space_1), 0, 0, 0);
        title.setLayoutParams(lp);
        bar.addView(title);
        return bar;
    }

    private void acceptAdvice(ScreenFilter.Advice a) {
        FilterRuleStore.upsert(this, a.rule);
        ignoreAdvice(a);
        toast("已添加规则");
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
        UiSheet.confirm(this, "清空统计？", "重复控件统计与忽略记录会删除，规则保留。",
                "清空", () -> {
                    FilterStatsStore st = null;
                    try { st = new FilterStatsStore(this); st.clear(); }
                    catch (Throwable ignored) {}
                    finally { if (st != null) { try { st.close(); } catch (Throwable ignored) {} } }
                    toast("已清空");
                    reload();
                });
    }

    private void toggleRule(String id) {
        for (FilterRule r : rules) {
            if (r.id.equals(id)) { r.enabled = !r.enabled; FilterRuleStore.upsert(this, r); break; }
        }
        reload();
    }

    private void confirmDelete(String id) {
        UiSheet.confirm(this, "删除这条规则？", "", "删除", () -> {
            FilterRuleStore.remove(this, id);
            reload();
        });
    }

    /** Compact editor with a unified select row instead of a system Spinner. */
    private void showAddDialog() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(0, Ui.dimen(this, R.dimen.space_1), 0, Ui.dimen(this, R.dimen.space_1));

        final int[] typeIdx = {0};
        TextView typeRow = selectRow("类型：" + FilterRule.TYPE_LABELS[0]);
        typeRow.setOnClickListener(v -> {
            Motion.press(v);
            UiSheet.select(this, "规则类型",
                FilterRule.TYPE_LABELS, typeIdx[0], i -> {
                    typeIdx[0] = i;
                    typeRow.setText("类型：" + FilterRule.TYPE_LABELS[i]);
                });
        });
        box.addView(typeRow);

        final boolean[] appScoped = {false};
        final EditText scope = edit("App 包名，例如 com.tencent.mm");
        scope.setVisibility(View.GONE);
        TextView groupRow = selectRow("分组：全部 App");
        groupRow.setOnClickListener(v -> {
            Motion.press(v);
            UiSheet.select(this, "分组",
                new CharSequence[]{"全部 App", "按 App"}, appScoped[0] ? 1 : 0, i -> {
                    appScoped[0] = i == 1;
                    groupRow.setText("分组：" + (i == 1 ? "按 App" : "全部 App"));
                    scope.setVisibility(i == 1 ? View.VISIBLE : View.GONE);
                });
        });
        box.addView(groupRow);
        box.addView(scope);

        box.addView(label("内容"));
        final EditText pattern = edit("例如 ^广告.*$ 或 com.foo:id/btn_ad");
        box.addView(pattern);
        box.addView(label("备注（可选）"));
        final EditText note = edit("底部导航 / 广告条…");
        box.addView(note);

        UiSheet.form(this, "新增规则", box, "添加", () -> {
            String pkg = appScoped[0] ? text(scope) : "";
            if (appScoped[0] && pkg.isEmpty()) { toast("请填写 App 包名"); return false; }
            FilterRule r = FilterRule.create(FilterRule.TYPES[typeIdx[0]], pkg,
                    text(pattern), text(note));
            String err = r.validate();
            if (err != null) { toast(err); return false; }
            FilterRuleStore.upsert(this, r);
            toast("已添加规则");
            scopeFilter = appScoped[0] ? FILTER_APP : FILTER_ALL;
            reload();
            return true;
        });
    }

    private void addExamples() {
        String[][] ex = {
                {FilterRule.EXACT_TEXT, "", "首页", "底部导航"},
                {FilterRule.EXACT_TEXT, "", "消息", "底部导航"},
                {FilterRule.EXACT_TEXT, "", "我的", "底部导航"},
                {FilterRule.TEXT_REGEX, "", "^广告|推广|赞助$", "广告文案"},
                {FilterRule.TEXT_REGEX, "", "^(搜索|返回|更多)$", "通用按钮"},
                {FilterRule.VIEW_ID, "com.tencent.mm", "com.tencent.mm:id/banner", "微信广告条"},
                {FilterRule.EXACT_TEXT, "com.other.app", "升级到专业版", "其它 App 推广"},
        };
        for (String[] e : ex) {
            FilterRule r = FilterRule.create(e[0], e[1], e[2], e[3]);
            if (r.validate() == null) FilterRuleStore.upsert(this, r);
        }
        toast("已加入示例规则");
        reload();
    }

    // ---------------------------------------------------------------- view helpers

    private TextView selectRow(String text) {
        TextView t = new TextView(this);
        t.setText(text);
        Ui.endChevron(t, false);
        t.setGravity(Gravity.CENTER_VERTICAL);
        t.setMinHeight(Ui.dimen(this, R.dimen.touch_target));
        t.setBackgroundResource(R.drawable.bg_input);
        t.setTextColor(Ui.color(this, R.color.text_primary));
        t.setTextSize(Ui.sp(this, R.dimen.text_body));
        int p = Ui.dimen(this, R.dimen.row_gap);
        t.setPadding(p, p, p, p);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = Ui.dimen(this, R.dimen.space_1);
        t.setLayoutParams(lp);
        return t;
    }

    private TextView label(String s) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextColor(Ui.color(this, R.color.text_secondary));
        t.setTextSize(Ui.sp(this, R.dimen.text_caption));
        t.setPadding(0, Ui.dimen(this, R.dimen.space_1), 0, Ui.dimen(this, R.dimen.badge_pad_v));
        return t;
    }

    private EditText edit(String hint) {
        EditText e = new EditText(this);
        e.setHint(hint);
        e.setInputType(InputType.TYPE_CLASS_TEXT);
        e.setBackgroundResource(R.drawable.bg_input);
        e.setTextColor(Ui.color(this, R.color.text_primary));
        e.setTextSize(Ui.sp(this, R.dimen.text_body));
        int p = Ui.dimen(this, R.dimen.row_gap);
        e.setPadding(p, p, p, p);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = Ui.dimen(this, R.dimen.space_1);
        e.setLayoutParams(lp);
        return e;
    }

    private TextView title(String s) { return Ui.pageTitle(this, s); }
    private TextView section(String s) { return Ui.sectionTitle(this, s); }
    private TextView hint(String s) { return Ui.caption(this, s); }
    private View chip(String s) { return Ui.chip(this, s); }
    private View actionRow(String[] labels, Runnable[] actions) {
        return Ui.actionRow(this, labels, actions);
    }

    private static String text(EditText e) {
        return e.getText() == null ? "" : e.getText().toString().trim();
    }

    private void toast(String s) { UiToast.show(this, s); }
}
