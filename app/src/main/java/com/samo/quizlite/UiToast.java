package com.samo.quizlite;

import android.animation.ObjectAnimator;
import android.content.Context;
import android.view.Gravity;
import android.widget.TextView;
import android.widget.Toast;

/**
 * One toast for the whole app: a dark pill, bottom centred, one type scale.
 * Replaces the platform Toast.makeText calls in every visible Activity.
 *
 * A custom toast view is still valid while the app is in the foreground; if a
 * ROM rejects it we fall back to the platform text toast so feedback is never
 * lost. See UI_RULES.md.
 */
public final class UiToast {
    private UiToast() {}

    public static void show(Context c, CharSequence message) {
        if (c == null || message == null) return;
        try {
            TextView t = new TextView(c);
            t.setText(message);
            t.setTextColor(Ui.color(c, R.color.toast_text));
            t.setTextSize(Ui.sp(c, R.dimen.text_toast));
            t.setGravity(Gravity.CENTER);
            t.setBackgroundResource(R.drawable.bg_toast);
            int padH = Ui.dimen(c, R.dimen.toast_pad_h);
            int padV = Ui.dimen(c, R.dimen.toast_pad_v);
            t.setPadding(padH, padV, padH, padV);
            t.setSingleLine(true);
            t.setEllipsize(android.text.TextUtils.TruncateAt.END);

            Toast toast = new Toast(c);
            toast.setDuration(Toast.LENGTH_SHORT);
            toast.setView(t);
            toast.setGravity(Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL,
                    0, Ui.dimen(c, R.dimen.toast_bottom));
            toast.show();
            // .toast.show: translateY(10px -> 0) + opacity .2s
            if (!Motion.reduced(c)) {
                t.setAlpha(0f);
                t.setTranslationY(Ui.dimen(c, R.dimen.toast_slide));
                ObjectAnimator.ofFloat(t, "alpha", 0f, 1f)
                        .setDuration(Motion.ENTER_MS).start();
                ObjectAnimator.ofFloat(t, "translationY",
                        Ui.dimen(c, R.dimen.toast_slide), 0f)
                        .setDuration(Motion.ENTER_MS).start();
            }
        } catch (Throwable ignored) {
            Toast.makeText(c, message, Toast.LENGTH_SHORT).show();
        }
    }
}
