package com.samo.quizlite;

import android.content.Context;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.util.TypedValue;
import android.view.Gravity;
import android.widget.TextView;

/**
 * Shared drawing primitives for the floating answer card.
 *
 * v0.12.14 P8: this class USED TO own a second, complete overlay window
 * implementation (constructor + show/hide + its own window manager + drag +
 * auto-dismiss). Nothing ever called `new OverlayPreview(...)` --
 * QuizOverlay is the ONLY real window. Keeping a dead second window made the
 * two implementations drift and misled readers into fixing the wrong one.
 * Only the pieces QuizOverlay actually uses remain: the immutable Style
 * snapshot and the ONE "答" trigger factory.
 * Zero dependencies, pure platform widgets.
 */
public final class OverlayPreview {

    /** Snapshot of the trigger-button knobs + card button text size. Shared by
     *  the WebUI preview (form values) and QuizOverlay (saved values). */
    public static final class Style {
        public int sizeDp = TriggerStyle.SIZE_DEFAULT;
        public String shape = TriggerStyle.SHAPE_CIRCLE;
        public String colorMode = TriggerStyle.COLOR_BRAND;
        public int customRgb = TriggerStyle.CUSTOM_DEFAULT;
        public int alpha = TriggerStyle.ALPHA_DEFAULT;
        public int cardTextSp = TriggerStyle.CARD_TEXT_DEFAULT;

        public static Style from(QuizPrefs.Snapshot s) {
            Style t = new Style();
            t.sizeDp = s.triggerSizeDp;
            t.shape = s.triggerShape;
            t.colorMode = s.triggerColorMode;
            t.customRgb = s.triggerCustomRgb;
            t.alpha = s.triggerAlpha;
            t.cardTextSp = s.cardButtonTextSp;
            return t;
        }

        public String key() {
            return TriggerStyle.key(sizeDp, shape, colorMode, customRgb, alpha)
                    + "|" + cardTextSp;
        }
    }

    /**
     * The ONE place the round "答" button is drawn. QuizOverlay's persistent
     * trigger calls this, so a size / shape / colour change can never look
     * different from the preview.
     */
    public static TextView createTrigger(Context c, Style style, int brandRgb,
                                         Runnable onClick) {
        int size = (int) (TriggerStyle.clampSize(style.sizeDp)
                * c.getResources().getDisplayMetrics().density);
        int alpha = TriggerStyle.clampAlpha(style.alpha);
        int fill = TriggerStyle.argb(style.colorMode, brandRgb,
                style.customRgb, alpha);

        GradientDrawable bg = new GradientDrawable();
        if (TriggerStyle.SHAPE_ROUNDED.equals(TriggerStyle.normaliseShape(style.shape))) {
            bg.setShape(GradientDrawable.RECTANGLE);
            bg.setCornerRadius(size * 0.28f);
        } else {
            bg.setShape(GradientDrawable.OVAL);
        }
        bg.setColor(fill);
        bg.setStroke((int) (2 * c.getResources().getDisplayMetrics().density),
                Color.argb(0xDD, 0xFF, 0xFF, 0xFF));

        TextView b = new TextView(c);
        b.setText("答");
        b.setTextColor(Color.WHITE);
        int textSp = Math.round(18f * TriggerStyle.clampSize(style.sizeDp)
                / TriggerStyle.SIZE_DEFAULT);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, Math.max(13, Math.min(textSp, 26)));
        b.setGravity(Gravity.CENTER);
        b.setBackground(bg);
        b.setElevation(6 * c.getResources().getDisplayMetrics().density);
        b.setShadowLayer(3, 0, 2, Color.argb(0x88, 0, 0, 0));
        b.setContentDescription("立即答题");
        if (onClick != null) b.setOnClickListener(v -> onClick.run());
        return b;
    }
}
