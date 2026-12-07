package com.samo.quizlite;

import android.content.Context;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * Shared view factory for the screens that are built in code (FilterActivity,
 * KnowledgeActivity editor, HistoryActivity detail). One place for type scale,
 * spacing, radii and colours -- so a "clean UI" is a system, not a per-screen habit.
 *
 * Pure platform widgets, zero dependencies. All sizes come from dimens.xml and all
 * colours from colors.xml, so dark mode and the wallpaper theme apply automatically.
 */
public final class Ui {
    private Ui() {}

    public static int dp(Context c, int v) {
        return (int) (v * c.getResources().getDisplayMetrics().density);
    }

    public static int dimen(Context c, int res) {
        return c.getResources().getDimensionPixelSize(res);
    }

    @SuppressWarnings("deprecation")
    public static int color(Context c, int res) {
        return c.getResources().getColor(res);
    }

    public static TextView pageTitle(Context c, String s) {
        TextView t = new TextView(c);
        t.setText(s);
        t.setTextColor(color(c, R.color.text_primary));
        t.setTextSize(sp(c, R.dimen.text_display));
        t.setTypeface(t.getTypeface(), android.graphics.Typeface.BOLD);
        t.setPadding(0, 0, 0, dp(c, 8));
        return t;
    }

    public static TextView sectionTitle(Context c, String s) {
        TextView t = new TextView(c);
        t.setText(s);
        t.setTextColor(color(c, R.color.accent));
        t.setTextSize(sp(c, R.dimen.text_title));
        t.setTypeface(t.getTypeface(), android.graphics.Typeface.BOLD);
        t.setPadding(0, dp(c, 24), 0, dp(c, 8));
        return t;
    }

    public static TextView note(Context c, String s) {
        TextView t = new TextView(c);
        t.setText(s);
        t.setTextColor(color(c, R.color.text_secondary));
        t.setTextSize(sp(c, R.dimen.text_label));
        t.setLineSpacing(dp(c, 4), 1f);
        t.setPadding(0, dp(c, 8), 0, dp(c, 16));
        return t;
    }

    public static TextView caption(Context c, String s) {
        TextView t = new TextView(c);
        t.setText(s);
        t.setTextColor(color(c, R.color.text_hint));
        t.setTextSize(sp(c, R.dimen.text_caption));
        t.setLineSpacing(dp(c, 4), 1f);
        t.setPadding(0, dp(c, 8), 0, dp(c, 8));
        return t;
    }

    public static LinearLayout card(Context c, View... children) {
        LinearLayout box = new LinearLayout(c);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setBackgroundResource(R.drawable.bg_card);
        int p = dimen(c, R.dimen.space_2);
        box.setPadding(p, p, p, p);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dimen(c, R.dimen.space_2);
        box.setLayoutParams(lp);
        for (View v : children) if (v != null) box.addView(v);
        return box;
    }

    public static View chip(Context c, String s) {
        TextView t = new TextView(c);
        t.setText(s);
        t.setTextColor(color(c, R.color.text_on_variant));
        t.setTextSize(sp(c, R.dimen.text_label));
        t.setLineSpacing(dp(c, 4), 1f);
        int p = dp(c, 12);
        t.setPadding(p, p, p, p);
        GradientDrawable g = new GradientDrawable();
        g.setColor(color(c, R.color.chip_bg));
        g.setCornerRadius(dimen(c, R.dimen.radius_chip));
        t.setBackground(g);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(c, 8);
        t.setLayoutParams(lp);
        return t;
    }

    /** A row of equal-width 48dp tonal actions. */
    public static View actionRow(Context c, String[] labels, Runnable[] actions) {
        LinearLayout row = new LinearLayout(c);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setPadding(0, dp(c, 4), 0, dp(c, 8));
        for (int i = 0; i < labels.length; i++) {
            TextView b = new TextView(c);
            b.setText(labels[i]);
            b.setTextColor(color(c, R.color.accent));
            b.setTextSize(sp(c, R.dimen.text_label));
            b.setGravity(Gravity.CENTER);
            b.setBackgroundResource(R.drawable.bg_btn_tonal_ripple);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    0, dimen(c, R.dimen.touch_target), 1f);
            lp.setMargins(dp(c, 4), 0, dp(c, 4), 0);
            b.setLayoutParams(lp);
            final Runnable a = actions[i];
            b.setOnClickListener(v -> { Motion.press(v); if (a != null) a.run(); });
            row.addView(b);
        }
        return row;
    }

    private static float sp(Context c, int res) {
        // getDimension() returns pixels for sp resources; convert back to sp so
        // TextView honours the user's font-size setting.
        return c.getResources().getDimension(res) / c.getResources().getDisplayMetrics().scaledDensity;
    }
}
