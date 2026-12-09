package com.samo.quizlite;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RectF;
import android.text.TextUtils;
import android.util.AttributeSet;
import android.widget.CompoundButton;

/**
 * The one pill switch of the app. Replaces every platform CheckBox so the
 * service page matches design/ui-v5.html (.row + .sw).
 *
 * It extends CompoundButton purely for its Checkable contract: isChecked,
 * setChecked, toggle and setOnCheckedChangeListener keep working unchanged for
 * every call site, and TalkBack still announces the checked state. The whole
 * row is drawn here (label on the left, 46x28 track on the right), so no XML
 * layout has to restructure its rows and no third-party widget is needed.
 *
 * Geometry and colours come only from R.dimen / R.color. tools/ui_contract.py
 * asserts those tokens against the prototype. See UI_RULES.md.
 */
public class UiSwitch extends CompoundButton {

    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF track = new RectF();
    private float progress = 0f;
    private boolean userInitiated = false;
    private ValueAnimator animator;

    public UiSwitch(Context c) { super(c); init(c); }
    public UiSwitch(Context c, AttributeSet a) { super(c, a); init(c); }

    private void init(Context c) {
        setMinHeight(Ui.dimen(c, R.dimen.row_min_height));
        setMinimumHeight(Ui.dimen(c, R.dimen.row_min_height));
        setClickable(true);
        setFocusable(true);
    }

    @Override
    public boolean performClick() {
        userInitiated = true;
        try {
            return super.performClick();
        } finally {
            userInitiated = false;
        }
    }

    @Override
    public void setChecked(boolean checked) {
        super.setChecked(checked);
        float target = checked ? 1f : 0f;
        if (!userInitiated || Motion.reduced(getContext())) {
            if (animator != null) animator.cancel();
            progress = target;
            invalidate();
            return;
        }
        if (animator != null) animator.cancel();
        animator = ValueAnimator.ofFloat(progress, target);
        animator.setDuration(Motion.SWITCH_MS);
        animator.addUpdateListener(a -> {
            progress = (Float) a.getAnimatedValue();
            invalidate();
        });
        animator.start();
    }

    @Override
    protected void onDraw(Canvas canvas) {
        Context c = getContext();
        int w = getWidth();
        int h = getHeight();
        if (w <= 0 || h <= 0) return;

        int trackW = Ui.dimen(c, R.dimen.switch_width);
        int trackH = Ui.dimen(c, R.dimen.switch_height);
        int inset = Ui.dimen(c, R.dimen.switch_inset);
        int thumb = Ui.dimen(c, R.dimen.switch_thumb);
        int travel = Ui.dimen(c, R.dimen.switch_travel);
        int gap = Ui.dimen(c, R.dimen.switch_gap);

        float trackLeft = w - getPaddingEnd() - trackW;
        float trackTop = (h - trackH) / 2f;
        track.set(trackLeft, trackTop, trackLeft + trackW, trackTop + trackH);

        // Label: same paint as the TextView style, ellipsised before the track.
        CharSequence label = getText();
        float avail = trackLeft - gap - getPaddingStart();
        if (label != null && label.length() > 0 && avail > 0) {
            CharSequence shown = TextUtils.ellipsize(label, getPaint(), avail,
                    TextUtils.TruncateAt.END);
            Paint.FontMetrics fm = getPaint().getFontMetrics();
            float baseline = h / 2f - (fm.ascent + fm.descent) / 2f;
            canvas.drawText(shown, 0, shown.length(), getPaddingStart(), baseline, getPaint());
        }

        // Track: off surface to accent, blended while the thumb travels.
        int off = Ui.color(c, R.color.switch_track_off);
        int on = Ui.color(c, R.color.accent);
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(blend(off, on, progress));
        float r = trackH / 2f;
        canvas.drawRoundRect(track, r, r, paint);

        // Thumb: neutral, never changes colour, 3dp inset and 18dp travel.
        float cx = track.left + inset + thumb / 2f + travel * progress;
        float cy = track.top + trackH / 2f;
        paint.setColor(Ui.color(c, R.color.switch_thumb));
        canvas.drawCircle(cx, cy, thumb / 2f, paint);
    }

    private static int blend(int from, int to, float t) {
        return Color.argb(
                (int) (Color.alpha(from) + (Color.alpha(to) - Color.alpha(from)) * t),
                (int) (Color.red(from) + (Color.red(to) - Color.red(from)) * t),
                (int) (Color.green(from) + (Color.green(to) - Color.green(from)) * t),
                (int) (Color.blue(from) + (Color.blue(to) - Color.blue(from)) * t));
    }
}
