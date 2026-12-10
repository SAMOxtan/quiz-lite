package com.samo.quizlite;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Typeface;
import android.text.InputType;
import android.util.DisplayMetrics;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.widget.ScrollView;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ImageView;
import android.widget.TextView;

/**
 * The single sheet/dialog factory. Two surfaces only, both from the shared
 * component layer, both matching the v5 prototype:
 *
 *   select()  -> bottom sheet: bg_sheet (28dp TOP corners), handle, 12/24/26
 *                padding, 52dp option rows.
 *   confirm/prompt/form()
 *             -> centred dialog: bg_dialog (28dp ALL corners), 24dp padding,
 *                right-aligned actions, one filled primary pill.
 *
 * No literal radius, colour, sp value or padding lives here: everything comes
 * from dimens.xml / colors.xml / a shared drawable. Plain platform
 * AlertDialogs elsewhere inherit @style/QuizDialogTheme from AppTheme, so they
 * look identical too. If a vendor ROM rejects the custom window background we
 * fall back to the platform dialog rather than crashing.
 */
public final class UiSheet {
    private UiSheet() {}

    public interface Pick { void onPick(int index); }
    public interface TextPick { void onText(String value); }
    public interface FormOk { boolean onSubmit(); }

    /** Single-select list. checked &lt; 0 means nothing is selected. */
    public static void select(Activity a, String title, CharSequence[] labels,
                              int checked, Pick cb) {
        select(a, title, labels, null, checked, cb);
    }

    /** Single-select list with an optional one-line description under each label. */
    public static void select(Activity a, String title, CharSequence[] labels,
                              CharSequence[] descriptions, int checked, Pick cb) {
        try {
            LinearLayout box = sheetBox(a);
            box.addView(handle(a));
            box.addView(sheetTitle(a, title));
            LinearLayout list = new LinearLayout(a);
            list.setOrientation(LinearLayout.VERTICAL);
            ScrollView scroll = new ScrollView(a);
            scroll.setVerticalScrollBarEnabled(false);
            scroll.addView(list);
            box.addView(scroll, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT));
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
                list.addView(row);
            }
            AlertDialog dlg = new AlertDialog.Builder(a).setView(box).create();
            holder[0] = dlg;
            style(a, dlg, true);
            dlg.show();
            try { Ui.normalizeTextMetrics(dlg.getWindow() == null ? null
                    : dlg.getWindow().getDecorView()); } catch (Throwable ignored) {}
        } catch (Throwable t) {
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
            LinearLayout box = dialogBox(a);
            box.addView(dialogTitle(a, title));
            if (message != null && !message.isEmpty()) box.addView(body(a, message));
            final AlertDialog[] holder = new AlertDialog[1];
            box.addView(actions(a, "取消", okText,
                    () -> dismiss(holder[0]),
                    () -> { dismiss(holder[0]); if (onOk != null) onOk.run(); }));
            AlertDialog dlg = new AlertDialog.Builder(a).setView(box).create();
            holder[0] = dlg;
            style(a, dlg, false);
            dlg.show();
            try { Ui.normalizeTextMetrics(dlg.getWindow() == null ? null
                    : dlg.getWindow().getDecorView()); } catch (Throwable ignored) {}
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
            LinearLayout box = dialogBox(a);
            box.addView(dialogTitle(a, title));
            final EditText input = new EditText(a);
            input.setHint(hint);
            input.setText(initial == null ? "" : initial);
            input.setInputType(InputType.TYPE_CLASS_TEXT);
            input.setBackgroundResource(R.drawable.bg_input);
            int ph = Ui.dimen(a, R.dimen.input_pad_h);
            int pv = Ui.dimen(a, R.dimen.input_pad_v);
            input.setPadding(ph, pv, ph, pv);
            input.setMinHeight(Ui.dimen(a, R.dimen.touch_target));
            input.setTextColor(Ui.color(a, R.color.text_primary));
            input.setHintTextColor(Ui.color(a, R.color.text_hint));
            input.setTextSize(Ui.sp(a, R.dimen.text_body));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT);
            lp.bottomMargin = Ui.dimen(a, R.dimen.space_3);
            input.setLayoutParams(lp);
            box.addView(input);
            final AlertDialog[] holder = new AlertDialog[1];
            box.addView(actions(a, "取消", "确定",
                    () -> dismiss(holder[0]),
                    () -> {
                        dismiss(holder[0]);
                        if (cb != null) cb.onText(input.getText() == null
                                ? "" : input.getText().toString().trim());
                    }));
            AlertDialog dlg = new AlertDialog.Builder(a).setView(box).create();
            holder[0] = dlg;
            style(a, dlg, false);
            dlg.show();
            try { Ui.normalizeTextMetrics(dlg.getWindow() == null ? null
                    : dlg.getWindow().getDecorView()); } catch (Throwable ignored) {}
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

    /** Uniform surface for a short custom form (rule editor, URL editor). */
    public static void form(Activity a, String title, View content,
                            String okText, FormOk onOk) {
        try {
            LinearLayout box = dialogBox(a);
            box.addView(dialogTitle(a, title));
            box.addView(content);
            final AlertDialog[] holder = new AlertDialog[1];
            box.addView(actions(a, "取消", okText,
                    () -> dismiss(holder[0]),
                    () -> {
                        boolean close = onOk == null || onOk.onSubmit();
                        if (close) dismiss(holder[0]);
                    }));
            AlertDialog dlg = new AlertDialog.Builder(a).setView(box).create();
            holder[0] = dlg;
            style(a, dlg, false);
            dlg.show();
            try { Ui.normalizeTextMetrics(dlg.getWindow() == null ? null
                    : dlg.getWindow().getDecorView()); } catch (Throwable ignored) {}
        } catch (Throwable t) {
            try {
                new AlertDialog.Builder(a).setTitle(title).setView(content)
                        .setPositiveButton(okText, (d, w) -> {
                            if (onOk != null) onOk.onSubmit();
                        }).setNegativeButton("取消", null).show();
            } catch (Throwable ignored) {}
        }
    }

    /** .rule-scope / .badge: 10.5sp bold, 8dp radius, one-line ellipsis. */
    public static TextView scopeBadge(Activity a, String text, boolean appScoped) {
        TextView t = new TextView(a);
        t.setText(text);
        t.setSingleLine(true);
        t.setEllipsize(android.text.TextUtils.TruncateAt.END);
        t.setMaxWidth(Ui.dimen(a, R.dimen.scope_max_width));
        t.setBackgroundResource(appScoped ? R.drawable.bg_scope_app : R.drawable.bg_scope);
        t.setTextColor(Ui.color(a, appScoped ? R.color.accent : R.color.text_secondary));
        t.setTextSize(Ui.sp(a, R.dimen.text_badge));
        t.setTypeface(t.getTypeface(), Typeface.BOLD);
        int ph = Ui.dimen(a, R.dimen.badge_pad_h);
        int pv = Ui.dimen(a, R.dimen.badge_pad_v);
        t.setPadding(ph, pv, ph, pv);   // left, top, right, bottom
        return t;
    }

    /** .radio: a 40dp hit area containing a 20dp circle from the shared layer.
     *  No unicode glyphs: OEM fonts used to render symbol "icons" at wildly different sizes. */
    public static TextView radio(Activity a, boolean on) {
        TextView t = new TextView(a);
        int s = Ui.dimen(a, R.dimen.radio_hit);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(s, s);
        lp.setMargins(0, 0, Ui.dimen(a, R.dimen.badge_pad_v), 0);
        t.setLayoutParams(lp);
        t.setGravity(Gravity.CENTER);
        t.setBackgroundResource(on ? R.drawable.bg_radio_on : R.drawable.bg_radio_off);
        t.setClickable(true);
        return t;
    }

    // ---------------------------------------------------------------- internals

    /** .sheet { padding:12px 24px 26px; bg: bg_sheet top-rounded }. */
    private static LinearLayout sheetBox(Activity a) {
        DisplayMetrics dm = a.getResources().getDisplayMetrics();
        LinearLayout box = new MaxHeightLinearLayout(a, (int) (dm.heightPixels * 0.72f));
        box.setOrientation(LinearLayout.VERTICAL);
        // The WINDOW owns bg_sheet; duplicating it here caused a double
        // rounded edge. See style().
        box.setPadding(Ui.dimen(a, R.dimen.sheet_pad_h),
                Ui.dimen(a, R.dimen.sheet_pad_top),
                Ui.dimen(a, R.dimen.sheet_pad_h),
                Ui.dimen(a, R.dimen.sheet_pad_bottom));
        return box;
    }

    /** .dialog { padding:24px; bg: bg_dialog all-rounded }. */
    private static LinearLayout dialogBox(Activity a) {
        LinearLayout box = new LinearLayout(a);
        box.setOrientation(LinearLayout.VERTICAL);
        // The WINDOW owns bg_dialog; no second rounded layer.
        int p = Ui.dimen(a, R.dimen.dialog_pad);
        box.setPadding(p, p, p, p);
        return box;
    }

    private static View handle(Activity a) {
        View v = new View(a);
        v.setBackgroundResource(R.drawable.bg_handle);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                Ui.dimen(a, R.dimen.handle_width), Ui.dimen(a, R.dimen.handle_height));
        lp.gravity = Gravity.CENTER_HORIZONTAL;
        lp.bottomMargin = Ui.dimen(a, R.dimen.space_2);
        v.setLayoutParams(lp);
        return v;
    }

    private static TextView sheetTitle(Activity a, String s) {
        TextView t = new TextView(a);
        t.setText(s);
        t.setTextColor(Ui.color(a, R.color.text_primary));
        t.setTextSize(Ui.sp(a, R.dimen.text_sheet_title));   // prototype h3 = 17sp
        t.setTypeface(t.getTypeface(), Typeface.BOLD);
        t.setPadding(0, 0, 0, Ui.dimen(a, R.dimen.badge_pad_v));
        return t;
    }

    private static TextView dialogTitle(Activity a, String s) {
        TextView t = new TextView(a);
        t.setText(s);
        t.setTextColor(Ui.color(a, R.color.text_primary));
        t.setTextSize(Ui.sp(a, R.dimen.text_dialog_title));   // prototype h3 = 18sp
        t.setTypeface(t.getTypeface(), Typeface.BOLD);
        t.setPadding(0, 0, 0, Ui.dimen(a, R.dimen.space_2));
        return t;
    }

    private static TextView body(Activity a, String s) {
        TextView t = new TextView(a);
        t.setText(s);
        t.setTextColor(Ui.color(a, R.color.text_secondary));
        t.setTextSize(Ui.sp(a, R.dimen.text_body));
        t.setLineSpacing(Ui.dimen(a, R.dimen.badge_pad_v), 1f);
        t.setPadding(0, 0, 0, Ui.dimen(a, R.dimen.space_3));
        return t;
    }

    /** .opt { min-height:52px; radius:14px; 14sp title / 12sp caption }. */
    private static View option(Activity a, String label, String desc, boolean selected) {
        LinearLayout row = new LinearLayout(a);
        row.setOrientation(LinearLayout.VERTICAL);
        row.setBackgroundResource(R.drawable.bg_option);
        row.setMinimumHeight(Ui.dimen(a, R.dimen.row_min_height));
        // .opt { padding:6px 10px }
        int ph = Ui.dimen(a, R.dimen.option_pad_h);
        int pv = Ui.dimen(a, R.dimen.option_pad_v);
        row.setPadding(ph, pv, ph, pv);

        LinearLayout top = new LinearLayout(a);
        top.setOrientation(LinearLayout.HORIZONTAL);
        top.setGravity(Gravity.CENTER_VERTICAL);
        TextView t = new TextView(a);
        t.setText(label);
        t.setTextColor(Ui.color(a, R.color.text_primary));
        t.setTextSize(Ui.sp(a, R.dimen.text_body));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        t.setLayoutParams(lp);
        top.addView(t);
        if (selected) {
            // Lucide `check` (official pathData in ic_lucide_check.xml).
            ImageView check = new ImageView(a);
            int sz = Ui.dp(a, 18);
            check.setLayoutParams(new LinearLayout.LayoutParams(sz, sz));
            check.setScaleType(ImageView.ScaleType.CENTER_INSIDE);
            check.setImageResource(R.drawable.ic_lucide_check);
            check.setImageTintList(android.content.res.ColorStateList.valueOf(
                    Ui.color(a, R.color.accent)));
            check.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            top.addView(check);
        }
        row.addView(top);
        if (desc != null && !desc.isEmpty()) {
            TextView d = new TextView(a);
            d.setText(desc);
            d.setTextColor(Ui.color(a, R.color.text_hint));
            d.setTextSize(Ui.sp(a, R.dimen.text_caption));
            row.addView(d);
        }
        return row;
    }

    /** .dialog .actions: right-aligned, 8dp gap, 42dp tall buttons. */
    private static View actions(Activity a, String cancelText, String okText,
                                Runnable onCancel, Runnable onOk) {
        LinearLayout actions = new LinearLayout(a);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.setGravity(Gravity.END);
        TextView cancel = flatButton(a, cancelText);
        TextView ok = new TextView(a);
        ok.setText(okText);
        ok.setGravity(Gravity.CENTER);
        ok.setMinHeight(Ui.dimen(a, R.dimen.dialog_button_height));
        ok.setMinimumHeight(Ui.dimen(a, R.dimen.dialog_button_height));
        ok.setPadding(Ui.dimen(a, R.dimen.dialog_button_pad_h), 0, Ui.dimen(a, R.dimen.dialog_button_pad_h), 0);
        ok.setTextColor(Ui.color(a, R.color.on_brand));
        ok.setTextSize(Ui.sp(a, R.dimen.text_label));
        ok.setTypeface(ok.getTypeface(), Typeface.BOLD);
        ok.setBackgroundResource(R.drawable.bg_btn_primary_ripple);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, Ui.dimen(a, R.dimen.dialog_button_height));
        lp.setMargins(Ui.dimen(a, R.dimen.space_1), 0, 0, 0);
        ok.setLayoutParams(lp);
        cancel.setOnClickListener(v -> onCancel.run());
        ok.setOnClickListener(v -> onOk.run());
        actions.addView(cancel);
        actions.addView(ok);
        return actions;
    }

    private static TextView flatButton(Activity a, String text) {
        TextView t = new TextView(a);
        t.setText(text);
        t.setGravity(Gravity.CENTER);
        t.setMinHeight(Ui.dimen(a, R.dimen.dialog_button_height));
        t.setMinimumHeight(Ui.dimen(a, R.dimen.dialog_button_height));
        t.setPadding(Ui.dimen(a, R.dimen.dialog_button_pad_h), 0, Ui.dimen(a, R.dimen.dialog_button_pad_h), 0);
        t.setTextColor(Ui.color(a, R.color.text_secondary));
        t.setTextSize(Ui.sp(a, R.dimen.text_label));
        t.setBackgroundResource(R.drawable.bg_btn_text_pill);
        return t;
    }

    private static void style(Activity a, AlertDialog dlg, boolean bottom) {
        Window w = dlg.getWindow();
        if (w == null) return;
        if (bottom) {
            // Keep this exact line: UiV5Test asserts the single sheet surface.
            w.setBackgroundDrawableResource(R.drawable.bg_sheet);
            w.setGravity(Gravity.BOTTOM);
            // .sheet { left:0; right:0; bottom:0; max-height:72% }
            w.setLayout(WindowManager.LayoutParams.MATCH_PARENT,
                    WindowManager.LayoutParams.WRAP_CONTENT);
            w.setWindowAnimations(R.style.SheetAnimation);
        } else {
            w.setBackgroundDrawableResource(R.drawable.bg_dialog);
            w.setGravity(Gravity.CENTER);
            w.setWindowAnimations(R.style.DialogAnimation);
        }
        // .scrim { background:rgba(12,16,32,.45) }
        w.setDimAmount(0.45f);
        w.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
    }

    /** Caps the sheet at 72% of the screen, matching .sheet { max-height:72% }. */
    private static final class MaxHeightLinearLayout extends LinearLayout {
        private final int cap;
        MaxHeightLinearLayout(android.content.Context c, int cap) {
            super(c);
            this.cap = cap;
            setOrientation(LinearLayout.VERTICAL);
        }
        @Override protected void onMeasure(int w, int h) {
            super.onMeasure(w, h);
            if (getMeasuredHeight() > cap) {
                super.onMeasure(w, View.MeasureSpec.makeMeasureSpec(cap,
                        View.MeasureSpec.EXACTLY));
            }
        }
    }

    private static void dismiss(AlertDialog dlg) {
        try { if (dlg != null && dlg.isShowing()) dlg.dismiss(); }
        catch (Throwable ignored) {}
    }
}
