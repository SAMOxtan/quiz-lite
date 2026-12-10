package com.samo.quizlite;

import android.content.Context;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.View;
import android.widget.EditText;
import android.widget.Button;
import android.view.ViewGroup;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ImageView;
import android.widget.TextView;

/**
 * Shared view factory for every screen built in code. This is the ONLY place
 * that is allowed to create a shape drawable or apply a type size: screens
 * reference a style/token, never a literal radius, colour or sp value.
 *
 * Pure platform widgets, zero dependencies. tools/ui_contract.py asserts the
 * tokens against the v5 prototype, and preflight forbids hand-written styling
 * in the Activity files.
 */
public final class Ui {
    private Ui() {}

    public static int dp(Context c, int v) {
        return (int) (v * c.getResources().getDisplayMetrics().density);
    }

    public static int dimen(Context c, int res) {
        return c.getResources().getDimensionPixelSize(res);
    }

    /** Convert an sp dimen resource into setTextSize() units. */
    public static float sp(Context c, int res) {
        return c.getResources().getDimension(res)
                / c.getResources().getDisplayMetrics().scaledDensity;
    }

    @SuppressWarnings("deprecation")
    public static int color(Context c, int res) {
        return c.getResources().getColor(res);
    }

    /**
     * The ONE answer-card surface. bg_answer (white/dark token) plus the
     * user's opacity. Both the appearance-page preview and the real
     * SYSTEM_ALERT_WINDOW card MUST call this: in v0.11.3 only the real card
     * was fixed, so the preview stayed dark and the opacity slider went dead.
     */
    public static Drawable answerCardSurface(Context c, int alpha) {
        Drawable d = c.getDrawable(R.drawable.bg_answer);
        if (d == null) return new ColorDrawable(color(c, R.color.answer_bg));
        d = d.mutate();
        d.setAlpha(Math.max(0, Math.min(255, alpha)));
        return d;
    }

    /**
     * OEM font metrics (notably HarmonyOS compatibility layers) can give a
     * TextView a taller ascent/descent than AOSP. Two stacked TextViews with
     * zero gap then visibly overlap -- exactly the "many texts overlap" bug.
     *
     * Called once after the whole view tree is built. It:
     *   - removes the extra font padding that differs per font;
     *   - normalises any >1 line-spacing multiplier back to 1.0 while keeping
     *     the explicit extra spacing;
     *   - gives every consecutive title/subtitle pair a DETERMINISTIC gap.
     * Idempotent: a non-zero topMargin is never overwritten.
     */
    public static void normalizeTextMetrics(View v) {
        if (v == null) return;
        try {
            if (v instanceof TextView) {
                TextView t = (TextView) v;
                t.setIncludeFontPadding(false);
                if (t.getLineSpacingMultiplier() > 1.001f) {
                    t.setLineSpacing(t.getLineSpacingExtra(), 1f);
                }
            }
        } catch (Throwable ignored) {}
        if (!(v instanceof ViewGroup)) return;
        ViewGroup g = (ViewGroup) v;
        boolean vertical = v instanceof LinearLayout
                && ((LinearLayout) v).getOrientation() == LinearLayout.VERTICAL;
        View prev = null;
        for (int i = 0; i < g.getChildCount(); i++) {
            View c = g.getChildAt(i);
            try {
                if (vertical && plainText(prev) && plainText(c)) {
                    ViewGroup.LayoutParams lp = c.getLayoutParams();
                    if (lp instanceof LinearLayout.LayoutParams) {
                        LinearLayout.LayoutParams p = (LinearLayout.LayoutParams) lp;
                        if (p.topMargin <= 0) {
                            p.topMargin = dimen(v.getContext(), R.dimen.subtitle_gap);
                            c.setLayoutParams(p);
                        }
                    }
                }
            } catch (Throwable ignored) {}
            normalizeTextMetrics(c);
            prev = c;
        }
    }

    private static boolean plainText(View v) {
        return v instanceof TextView
                && !(v instanceof Button)
                && !(v instanceof EditText)
                && !(v instanceof android.widget.CompoundButton)
                && !(v instanceof android.widget.CheckedTextView);
    }

    public static TextView pageTitle(Context c, String s) {
        TextView t = new TextView(c);
        t.setIncludeFontPadding(false);
        t.setText(s);
        t.setTextColor(color(c, R.color.text_primary));
        t.setTextSize(sp(c, R.dimen.text_display));
        t.setTypeface(t.getTypeface(), Typeface.BOLD);
        t.setPadding(0, 0, 0, dimen(c, R.dimen.space_1));
        return t;
    }

    public static TextView sectionTitle(Context c, String s) {
        TextView t = new TextView(c);
        t.setIncludeFontPadding(false);
        t.setText(s);
        t.setTextColor(color(c, R.color.accent));
        t.setTextSize(sp(c, R.dimen.text_title));
        t.setTypeface(t.getTypeface(), Typeface.BOLD);
        t.setPadding(0, dimen(c, R.dimen.space_3), 0, dimen(c, R.dimen.space_1));
        return t;
    }

    public static TextView note(Context c, String s) {
        TextView t = new TextView(c);
        t.setIncludeFontPadding(false);
        t.setText(s);
        t.setTextColor(color(c, R.color.text_secondary));
        t.setTextSize(sp(c, R.dimen.text_label));
        t.setLineSpacing(dimen(c, R.dimen.badge_pad_v), 1f);
        t.setPadding(0, dimen(c, R.dimen.space_1), 0, dimen(c, R.dimen.space_2));
        return t;
    }

    public static TextView caption(Context c, String s) {
        TextView t = new TextView(c);
        t.setIncludeFontPadding(false);
        t.setText(s);
        t.setTextColor(color(c, R.color.text_hint));
        t.setTextSize(sp(c, R.dimen.text_caption));
        t.setLineSpacing(dimen(c, R.dimen.badge_pad_v), 1f);
        t.setPadding(0, dimen(c, R.dimen.space_1), 0, dimen(c, R.dimen.space_1));
        return t;
    }

    public static LinearLayout card(Context c, View... children) {
        LinearLayout box = new LinearLayout(c);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setBackgroundResource(R.drawable.bg_card);
        box.setElevation(dimen(c, R.dimen.card_elevation));
        int p = dimen(c, R.dimen.space_2);
        box.setPadding(p, p, p, p);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dimen(c, R.dimen.space_2);
        lp.setMargins(1, lp.topMargin, 1, 0);
        box.setLayoutParams(lp);
        for (View v : children) if (v != null) box.addView(v);
        return box;
    }

    /** .chip: pill, 40dp high, 13sp. Selected state uses bg_chip_on. */
    public static TextView chip(Context c, String s, boolean selected) {
        TextView t = new TextView(c);
        t.setIncludeFontPadding(false);
        t.setText(s);
        t.setTextColor(color(c, selected ? R.color.accent : R.color.text_secondary));
        t.setTextSize(sp(c, R.dimen.text_label));
        t.setTypeface(t.getTypeface(), Typeface.BOLD);
        t.setGravity(Gravity.CENTER);
        t.setBackgroundResource(selected ? R.drawable.bg_chip_on : R.drawable.bg_chip);
        int h = dimen(c, R.dimen.space_2);
        t.setPadding(h, 0, h, 0);
        t.setMinHeight(dimen(c, R.dimen.chip_height));
        t.setMinimumHeight(dimen(c, R.dimen.chip_height));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, dimen(c, R.dimen.chip_height));
        lp.setMargins(0, 0, dimen(c, R.dimen.space_1), 0);
        t.setLayoutParams(lp);
        return t;
    }

    /** Backwards-compatible wrapper for callers that do not track selection. */
    public static View chip(Context c, String s) {
        return chip(c, s, false);
    }

    /** .pill: 11sp bold, 4dp/9dp padding, ok/err surfaces. */
    public static TextView pillBadge(Context c, String s, boolean warn) {
        TextView t = new TextView(c);
        t.setIncludeFontPadding(false);
        t.setText(s);
        t.setTextColor(color(c, warn ? R.color.fail_text : R.color.success_text));
        t.setTextSize(sp(c, R.dimen.text_mini));
        t.setTypeface(t.getTypeface(), Typeface.BOLD);
        t.setBackgroundResource(warn ? R.drawable.bg_pill_warn : R.drawable.bg_pill_ok);
        t.setPadding(dimen(c, R.dimen.badge_pad_h), dimen(c, R.dimen.badge_pad_v), dimen(c, R.dimen.badge_pad_h), dimen(c, R.dimen.badge_pad_v));
        return t;
    }

    /**
     * The one place a dynamic-colour shape is created (theme dots, trigger
     * colour swatches). Geometry is uniform; only the fill is data-driven.
     */
    /** Attach an OFFICIAL Lucide chevron as a TextView's end compound drawable.
     *  Replaces the old Unicode arrow glyphs; one library, one tint. */
    public static void endChevron(android.widget.TextView t, boolean expanded) {
        android.content.Context c = t.getContext();
        android.graphics.drawable.Drawable d = c.getDrawable(expanded
                ? R.drawable.ic_lucide_chevron_up
                : R.drawable.ic_lucide_chevron_down);
        if (d != null) {
            d.setTint(color(c, R.color.text_hint));
            int sz = dp(c, 14);
            d.setBounds(0, 0, sz, sz);
        }
        t.setCompoundDrawables(null, null, d, null);
        t.setCompoundDrawablePadding(dp(c, 8));
    }

    public static View dot(Context c, int argb, boolean selected, String description) {
        ImageView t = new ImageView(c);
        int size = dimen(c, R.dimen.touch_target);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(size, size);
        lp.setMargins(0, 0, dimen(c, R.dimen.dot_gap), 0);
        t.setLayoutParams(lp);
        t.setScaleType(ImageView.ScaleType.CENTER_INSIDE);
        int pad = size / 4;
        t.setPadding(pad, pad, pad, pad);
        t.setContentDescription(description);
        if (selected) {
            // Lucide `check` (official pathData in ic_lucide_check.xml).
            t.setImageResource(R.drawable.ic_lucide_check);
            t.setImageTintList(android.content.res.ColorStateList.valueOf(
                    color(c, R.color.on_brand)));
        }
        GradientDrawable g = new GradientDrawable();
        g.setShape(GradientDrawable.OVAL);
        g.setColor(argb);
        g.setStroke(selected ? dimen(c, R.dimen.dot_stroke) : 0,
                selected ? color(c, R.color.on_brand) : 0);
        t.setBackground(g);
        return t;
    }

    /** .permbar : the two-required-permissions progress bar. */
    public static ProgressBar permBar(Context c, int granted, int total) {
        ProgressBar p = new ProgressBar(c, null, android.R.attr.progressBarStyleHorizontal);
        p.setMax(total);
        p.setProgress(granted);
        p.setProgressDrawable(c.getDrawable(granted == total
                ? R.drawable.progress_permbar : R.drawable.progress_permbar_miss));
        return p;
    }

    /** .status .dot : one state dot, colour is the state and nothing else. */
    public static View statusDot(Context c, boolean ok) {
        View v = new View(c);
        v.setBackgroundResource(ok ? R.drawable.bg_dot_ok : R.drawable.bg_dot_off);
        int size = dimen(c, R.dimen.dot_size);
        v.setLayoutParams(new LinearLayout.LayoutParams(size, size));
        return v;
    }

    /** .src : a provenance pill, never a prose sentence. */
    public static TextView srcChip(Context c, String s) {
        TextView t = new TextView(c);
        t.setIncludeFontPadding(false);
        t.setText(s);
        t.setTextColor(color(c, R.color.text_secondary));
        t.setTextSize(sp(c, R.dimen.text_mini));
        t.setBackgroundResource(R.drawable.bg_src);
        int ph = dimen(c, R.dimen.src_pad_h);
        int pv = dimen(c, R.dimen.src_pad_v);
        t.setPadding(ph, pv, ph, pv);
        t.setSingleLine(true);
        t.setEllipsize(android.text.TextUtils.TruncateAt.END);
        return t;
    }

    /** .toast : the one dark pill used for every visible screen. */
    public static void toast(Context c, CharSequence s) {
        UiToast.show(c, s);
    }

    /** A row of equal-width 48dp tonal pill actions. */
    public static View actionRow(Context c, String[] labels, Runnable[] actions) {
        LinearLayout row = new LinearLayout(c);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setPadding(0, dimen(c, R.dimen.badge_pad_v), 0, dimen(c, R.dimen.space_1));
        for (int i = 0; i < labels.length; i++) {
            TextView b = new TextView(c);
            b.setText(labels[i]);
            b.setTextColor(color(c, R.color.accent));
            b.setTextSize(sp(c, R.dimen.text_label));
            b.setGravity(Gravity.CENTER);
            b.setBackgroundResource(R.drawable.bg_btn_tonal_ripple);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    0, dimen(c, R.dimen.touch_target), 1f);
            lp.setMargins(dimen(c, R.dimen.badge_pad_v), 0, dimen(c, R.dimen.badge_pad_v), 0);
            b.setLayoutParams(lp);
            final Runnable a = actions[i];
            b.setOnClickListener(v -> { Motion.press(v); if (a != null) a.run(); });
            row.addView(b);
        }
        return row;
    }
}
