package com.samo.quizlite;

import android.animation.ValueAnimator;
import android.content.Context;
import android.content.res.TypedArray;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.drawable.Drawable;
import android.graphics.Paint;
import android.graphics.RectF;
import android.text.TextPaint;
import android.text.TextUtils;
import android.util.AttributeSet;
import android.widget.CompoundButton;

/**
 * The one pill switch of the app. Replaces every platform CheckBox so the
 * service page matches design/ui-v5.html (.row + .ricon + .body + .sw).
 *
 * It extends CompoundButton purely for its Checkable contract: isChecked,
 * setChecked, toggle and setOnCheckedChangeListener keep working unchanged for
 * every call site, and TalkBack still announces the checked state. The whole
 * row is drawn here: a 34dp icon tile, a bold title, an optional one-line
 * summary, and the 46x28 track on the right. No XML layout has to restructure
 * its rows and no third-party widget is needed.
 *
 * Geometry and colours come only from R.dimen / R.color. See UI_RULES.md.
 */
public class UiSwitch extends CompoundButton {

    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF track = new RectF();
    private final RectF icon = new RectF();
    private float progress = 0f;
    private boolean userInitiated = false;
    private ValueAnimator animator;
    private String summary = null;
    private Drawable iconDrawable = null;

    public UiSwitch(Context c) { super(c); init(c, null); }
    public UiSwitch(Context c, AttributeSet a) { super(c, a); init(c, a); }

    private void init(Context c, AttributeSet attrs) {
        if (attrs != null) {
            TypedArray a = c.obtainStyledAttributes(attrs, R.styleable.UiSwitch, 0, 0);
            try {
                summary = a.getString(R.styleable.UiSwitch_summary);
                int iconRes = a.getResourceId(R.styleable.UiSwitch_iconDrawable, 0);
                if (iconRes != 0) {
                    iconDrawable = c.getDrawable(iconRes);
                    if (iconDrawable != null) {
                        iconDrawable.setTint(Ui.color(c, R.color.ricon_tint));
                    }
                }
            } finally {
                a.recycle();
            }
        }
        setMinHeight(Ui.dimen(c, R.dimen.row_min_height));
        setMinimumHeight(Ui.dimen(c, R.dimen.row_min_height));
        setClickable(true);
        setFocusable(true);
        if (iconDrawable != null) {
            setContentDescription(getText() + "，" + summary);
        }
    }

    public void setSummary(String s) { summary = s; invalidate(); }

    @Override
    public boolean performClick() {
        Motion.press(this);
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
        int tile = Ui.dimen(c, R.dimen.ricon_size);
        int rowGap = Ui.dimen(c, R.dimen.row_gap);
        int shadow = Ui.dimen(c, R.dimen.switch_shadow);

        float trackLeft = w - getPaddingEnd() - trackW;
        float trackTop = (h - trackH) / 2f;
        track.set(trackLeft, trackTop, trackLeft + trackW, trackTop + trackH);

        // .ricon: 34dp rounded tile + an OFFICIAL Lucide VectorDrawable.
        // The drawable's pathData is copied verbatim from design/lucide/*.svg;
        // only the tint is applied at runtime (same colour as the old glyph).
        float left = getPaddingStart();
        boolean hasIcon = iconDrawable != null;
        if (hasIcon) {
            float top = (h - tile) / 2f;
            icon.set(left, top, left + tile, top + tile);
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(Ui.color(c, R.color.ricon_bg));
            canvas.drawRoundRect(icon, Ui.dimen(c, R.dimen.ricon_radius),
                    Ui.dimen(c, R.dimen.ricon_radius), paint);
            int pad = Ui.dp(c, 8);
            iconDrawable.setBounds((int) (left + pad), (int) (top + pad),
                    (int) (left + tile - pad), (int) (top + tile - pad));
            iconDrawable.draw(canvas);
            left += tile + rowGap;
        }

        // .body: title (14sp/600) + one-line summary (12sp, readable hint ink).
        float avail = trackLeft - gap - left;
        CharSequence label = getText();
        if (label != null && label.length() > 0 && avail > 0) {
            TextPaint tp = getPaint();
            CharSequence shown = TextUtils.ellipsize(label, tp, avail,
                    TextUtils.TruncateAt.END);
            Paint.FontMetrics fm = tp.getFontMetrics();
            boolean twoLines = summary != null && !summary.isEmpty();
            float baseline = twoLines
                    ? h / 2f + (fm.ascent + fm.descent) / 2f
                    : h / 2f - (fm.ascent + fm.descent) / 2f;
            canvas.drawText(shown, 0, shown.length(), left, baseline, tp);
            if (twoLines) {
                TextPaint sp = new TextPaint(Paint.ANTI_ALIAS_FLAG);
                sp.setColor(Ui.color(c, R.color.text_hint));
                sp.setTextSize(Ui.dimen(c, R.dimen.text_caption));
                CharSequence ss = TextUtils.ellipsize(summary, sp, avail,
                        TextUtils.TruncateAt.END);
                Paint.FontMetrics sm = sp.getFontMetrics();
                canvas.drawText(ss, 0, ss.length(), left,
                        baseline - (fm.ascent + fm.descent) - sm.descent + sm.ascent, sp);
            }
        }

        // Track: off surface to accent, blended while the thumb travels.
        int off = Ui.color(c, R.color.switch_track_off);
        int on = Ui.color(c, R.color.accent);
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(blend(off, on, progress));
        float r = trackH / 2f;
        canvas.drawRoundRect(track, r, r, paint);

        // .sw::after: neutral thumb with a 1dp/3dp soft shadow (a translucent
        // offset disc, because setShadowLayer is text-only under HW accel).
        float cx = track.left + inset + thumb / 2f + travel * progress;
        float cy = track.top + trackH / 2f;
        paint.setColor(Color.argb(0x33, 0, 0, 0));
        canvas.drawCircle(cx, cy + shadow / 2f, thumb / 2f, paint);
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
