package com.samo.quizlite;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Typeface;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * The single sheet/dialog factory. Before v5 the app mixed system Spinner,
 * AlertDialog.setItems and unstyled default dialogs, so three different surfaces
 * appeared for the same "pick one" interaction. Every single-select and every
 * confirmation now comes through here: one 28dp surface, 24dp padding,
 * 48dp targets, one type scale, one accent.
 *
 * Pure platform widgets. If a vendor ROM rejects the custom window background
 * we fall back to the platform dialog rather than crashing.
 */
public final class UiSheet {
    private UiSheet() {}

    public interface Pick {
        void onPick(int index);
    }

    public interface TextPick {
        void onText(String value);
    }

    /** Single-select list. checked &lt; 0 means nothing is selected. */
    public static void select(Activity a, String title, CharSequence[] labels,
                              int checked, Pick cb) {
        select(a, title, labels, null, checked, cb);
    }

    /** Single-select list with an optional one-line description under each label. */
    public static void select(Activity a, String title, CharSequence[] labels,
                              CharSequence[] descriptions, int checked, Pick cb) {
        try {
            LinearLayout box = box(a);
            box.addView(heading(a, title));
            final AlertDialog[] holder = new AlertDialog[1];
            for (int i = 0; i < labels.length; i++) {
                final int idx = i;
                View row = option(a, labels[i].toString(),
                        descriptions == null || i >= descriptions.length
                                ? null : descriptions[i].toString(),
                        i == checked);
                row.setOnClickListener(v -> {
                    dismiss(holder[0]);
                    if (cb != null) cb.onPick(idx);
                });
                box.addView(row);
            }
            AlertDialog dlg = new AlertDialog.Builder(a).setView(box).create();
            holder[0] = dlg;
            style(a, dlg);
            dlg.show();
        } catch (Throwable t) {
            // Compatibility fallback: still functional, just platform styled.
            try {
                new AlertDialog.Builder(a).setTitle(title)
                        .setItems(labels, (d, w) -> { if (cb != null) cb.onPick(w); })
                        .setNegativeButton("取消", null).show();
            } catch (Throwable ignored) {}
        }
    }

    /** Confirmation with a single primary action. */
    public static void confirm(Activity a, String title, String message,
                               String okText, Runnable onOk) {
        try {
            LinearLayout box = box(a);
            box.addView(heading(a, title));
            if (message != null && !message.isEmpty()) box.addView(body(a, message));
            LinearLayout actions = new LinearLayout(a);
            actions.setOrientation(LinearLayout.HORIZONTAL);
            actions.setGravity(Gravity.END);
            actions.addView(flatButton(a, "取消", false));
            actions.addView(flatButton(a, okText, true));
            final AlertDialog[] holder = new AlertDialog[1];
            ((View) actions.getChildAt(0)).setOnClickListener(v -> dismiss(holder[0]));
            ((View) actions.getChildAt(1)).setOnClickListener(v -> {
                dismiss(holder[0]);
                if (onOk != null) onOk.run();
            });
            box.addView(actions);
            AlertDialog dlg = new AlertDialog.Builder(a).setView(box).create();
            holder[0] = dlg;
            style(a, dlg);
            dlg.show();
        } catch (Throwable t) {
            try {
                new AlertDialog.Builder(a).setTitle(title).setMessage(message)
                        .setPositiveButton(okText, (d, w) -> { if (onOk != null) onOk.run(); })
                        .setNegativeButton("取消", null).show();
            } catch (Throwable ignored) {}
        }
    }

    /** A single-line text input, used by profile creation and rename. */
    public static void prompt(Activity a, String title, String hint,
                              String initial, TextPick cb) {
        try {
            LinearLayout box = box(a);
            box.addView(heading(a, title));
            final EditText input = new EditText(a);
            input.setHint(hint);
            input.setText(initial == null ? "" : initial);
            input.setInputType(InputType.TYPE_CLASS_TEXT);
            input.setBackgroundResource(R.drawable.bg_input);
            int p = Ui.dimen(a, R.dimen.space_2);
            input.setPadding(p, p, p, p);
            input.setTextColor(Ui.color(a, R.color.text_primary));
            input.setTextSize(14f);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT);
            lp.bottomMargin = Ui.dimen(a, R.dimen.space_2);
            input.setLayoutParams(lp);
            box.addView(input);
            LinearLayout actions = new LinearLayout(a);
            actions.setOrientation(LinearLayout.HORIZONTAL);
            actions.setGravity(Gravity.END);
            actions.addView(flatButton(a, "取消", false));
            actions.addView(flatButton(a, "确定", true));
            final AlertDialog[] holder = new AlertDialog[1];
            ((View) actions.getChildAt(0)).setOnClickListener(v -> dismiss(holder[0]));
            ((View) actions.getChildAt(1)).setOnClickListener(v -> {
                dismiss(holder[0]);
                if (cb != null) cb.onText(input.getText() == null
                        ? "" : input.getText().toString().trim());
            });
            box.addView(actions);
            AlertDialog dlg = new AlertDialog.Builder(a).setView(box).create();
            holder[0] = dlg;
            style(a, dlg);
            dlg.show();
        } catch (Throwable t) {
            try {
                final EditText input = new EditText(a);
                input.setHint(hint);
                input.setText(initial == null ? "" : initial);
                new AlertDialog.Builder(a).setTitle(title).setView(input)
                        .setPositiveButton("确定", (d, w) -> {
                            if (cb != null) cb.onText(input.getText() == null
                                    ? "" : input.getText().toString().trim());
                        }).setNegativeButton("取消", null).show();
            } catch (Throwable ignored) {}
        }
    }

    public interface FormOk {
        /** Return false to keep the sheet open (for example on validation failure). */
        boolean onSubmit();
    }

    /** Uniform surface for a short custom form (rule editor, URL editor). */
    public static void form(Activity a, String title, View content,
                            String okText, FormOk onOk) {
        try {
            LinearLayout box = box(a);
            box.addView(heading(a, title));
            box.addView(content);
            LinearLayout actions = new LinearLayout(a);
            actions.setOrientation(LinearLayout.HORIZONTAL);
            actions.setGravity(Gravity.END);
            actions.addView(flatButton(a, "取消", false));
            actions.addView(flatButton(a, okText, true));
            final AlertDialog[] holder = new AlertDialog[1];
            ((View) actions.getChildAt(0)).setOnClickListener(v -> dismiss(holder[0]));
            ((View) actions.getChildAt(1)).setOnClickListener(v -> {
                boolean close = onOk == null || onOk.onSubmit();
                if (close) dismiss(holder[0]);
            });
            box.addView(actions);
            AlertDialog dlg = new AlertDialog.Builder(a).setView(box).create();
            holder[0] = dlg;
            style(a, dlg);
            dlg.show();
        } catch (Throwable t) {
            try {
                new AlertDialog.Builder(a).setTitle(title).setView(content)
                        .setPositiveButton(okText, (d, w) -> {
                            if (onOk != null) onOk.onSubmit();
                        }).setNegativeButton("取消", null).show();
            } catch (Throwable ignored) {}
        }
    }

    /** Small labelled chip used for rule scope and status badges. */
    public static TextView scopeBadge(Activity a, String text, boolean appScoped) {
        TextView t = new TextView(a);
        t.setText(text);
        t.setSingleLine(true);
        t.setEllipsize(android.text.TextUtils.TruncateAt.END);
        t.setMaxWidth(Ui.dp(a, 132));
        t.setBackgroundResource(appScoped ? R.drawable.bg_scope_app : R.drawable.bg_scope);
        t.setTextColor(Ui.color(a, appScoped ? R.color.accent : R.color.text_secondary));
        t.setTextSize(11f);
        t.setTypeface(t.getTypeface(), Typeface.BOLD);
        int h = Ui.dp(a, 4), v = Ui.dp(a, 8);
        t.setPadding(v, h, v, h);
        return t;
    }

    /** Circular radio indicator for the profile list. Text glyphs keep it
     *  dependency-free and avoid any parent-view assumption. */
    public static TextView radio(Activity a, boolean on) {
        TextView t = new TextView(a);
        t.setText(on ? "◉" : "○");
        t.setGravity(Gravity.CENTER);
        t.setTextColor(Ui.color(a, on ? R.color.accent : R.color.text_hint));
        t.setTextSize(20f);
        int s = Ui.dp(a, 40);
        t.setMinWidth(s);
        t.setMinHeight(Ui.dimen(a, R.dimen.touch_target));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                s, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.setMargins(0, 0, Ui.dp(a, 4), 0);
        t.setLayoutParams(lp);
        return t;
    }

    // ---------------------------------------------------------------- internals

    private static LinearLayout box(Activity a) {
        LinearLayout box = new LinearLayout(a);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setBackgroundResource(R.drawable.bg_sheet);
        int p = Ui.dimen(a, R.dimen.space_3);
        box.setPadding(p, p, p, Ui.dimen(a, R.dimen.space_2));
        return box;
    }

    private static TextView heading(Activity a, String s) {
        TextView t = new TextView(a);
        t.setText(s);
        t.setTextColor(Ui.color(a, R.color.text_primary));
        t.setTextSize(16f);
        t.setTypeface(t.getTypeface(), Typeface.BOLD);
        t.setPadding(0, 0, 0, Ui.dimen(a, R.dimen.space_2));
        return t;
    }

    private static TextView body(Activity a, String s) {
        TextView t = new TextView(a);
        t.setText(s);
        t.setTextColor(Ui.color(a, R.color.text_secondary));
        t.setTextSize(13f);
        t.setLineSpacing(Ui.dp(a, 4), 1f);
        t.setPadding(0, 0, 0, Ui.dimen(a, R.dimen.space_2));
        return t;
    }

    private static View option(Activity a, String label, String desc, boolean selected) {
        LinearLayout row = new LinearLayout(a);
        row.setOrientation(LinearLayout.VERTICAL);
        row.setBackgroundResource(R.drawable.bg_row_ripple);
        row.setMinimumHeight(Ui.dimen(a, R.dimen.touch_target));
        int p = Ui.dp(a, 8);
        row.setPadding(p, p, p, p);

        LinearLayout top = new LinearLayout(a);
        top.setOrientation(LinearLayout.HORIZONTAL);
        top.setGravity(Gravity.CENTER_VERTICAL);
        TextView t = new TextView(a);
        t.setText(label);
        t.setTextColor(Ui.color(a, R.color.text_primary));
        t.setTextSize(14f);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        t.setLayoutParams(lp);
        top.addView(t);
        if (selected) {
            TextView check = new TextView(a);
            check.setText("✓");
            check.setTextColor(Ui.color(a, R.color.accent));
            check.setTextSize(16f);
            top.addView(check);
        }
        row.addView(top);
        if (desc != null && !desc.isEmpty()) {
            TextView d = new TextView(a);
            d.setText(desc);
            d.setTextColor(Ui.color(a, R.color.text_hint));
            d.setTextSize(12f);
            row.addView(d);
        }
        return row;
    }

    private static View flatButton(Activity a, String text, boolean primary) {
        TextView t = new TextView(a);
        t.setText(text);
        t.setGravity(Gravity.CENTER);
        t.setMinHeight(Ui.dimen(a, R.dimen.touch_target));
        t.setPadding(Ui.dp(a, 20), 0, Ui.dp(a, 20), 0);
        t.setTextColor(Ui.color(a, primary ? R.color.accent : R.color.text_hint));
        t.setTextSize(14f);
        t.setTypeface(t.getTypeface(), primary ? Typeface.BOLD : Typeface.NORMAL);
        t.setBackgroundResource(R.drawable.bg_row_ripple);
        return t;
    }

    private static void style(Activity a, AlertDialog dlg) {
        Window w = dlg.getWindow();
        if (w == null) return;
        w.setBackgroundDrawableResource(R.drawable.bg_sheet);
        w.setGravity(Gravity.CENTER);
    }

    private static void dismiss(AlertDialog dlg) {
        try { if (dlg != null && dlg.isShowing()) dlg.dismiss(); }
        catch (Throwable ignored) {}
    }
}
