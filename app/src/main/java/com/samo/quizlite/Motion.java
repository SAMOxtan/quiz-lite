package com.samo.quizlite;

import android.content.Context;
import android.provider.Settings;
import android.view.View;
import android.view.animation.DecelerateInterpolator;
import android.view.animation.OvershootInterpolator;

import java.util.List;

/**
 * Material-3-style motion, expressed with platform ViewPropertyAnimator only.
 *
 * Durations follow the M3 motion system: 50-100ms micro feedback, 200-300ms transitions,
 * 20-40ms stagger between siblings. Everything collapses to an instant change when the
 * system "reduce motion" / animator scale setting is off.
 */
public final class Motion {
    private Motion() {}

    public static boolean reduced(Context c) {
        try {
            float scale = Settings.Global.getFloat(c.getContentResolver(),
                    Settings.Global.ANIMATOR_DURATION_SCALE, 1f);
            return scale == 0f;
        } catch (Throwable t) {
            return false;
        }
    }

    private static DecelerateInterpolator decelerate() {
        return new DecelerateInterpolator(1.7f); // approximates emphasized/decelerate curve
    }

    public static void popIn(View v, int startDelay) {
        if (v == null || reduced(v.getContext())) {
            if (v != null) { v.setAlpha(1f); v.setScaleX(1f); v.setScaleY(1f); v.setTranslationY(0f); }
            return;
        }
        v.setAlpha(0f);
        v.setScaleX(0.96f);
        v.setScaleY(0.96f);
        v.setTranslationY(dp(v, 16));
        v.animate()
                .alpha(1f).scaleX(1f).scaleY(1f).translationY(0f)
                .setStartDelay(startDelay)
                .setDuration(260)
                .setInterpolator(decelerate())
                .start();
    }

    /** Sequential reveal of sibling cards (20-40ms stagger). */
    public static void stagger(List<View> views) {
        if (views == null || views.isEmpty()) return;
        if (reduced(views.get(0).getContext())) return;
        for (int i = 0; i < views.size(); i++) {
            popIn(views.get(i), Math.min(i * 32, 200));
        }
    }

    /** Springy feedback for a FAB / round trigger button press. */
    public static void press(View v) {
        if (v == null || reduced(v.getContext())) return;
        v.animate().cancel();
        v.animate()
                .scaleX(0.86f).scaleY(0.86f)
                .setDuration(70)
                .setInterpolator(new DecelerateInterpolator())
                .withEndAction(() -> v.animate()
                        .scaleX(1f).scaleY(1f)
                        .setDuration(220)
                        .setInterpolator(new OvershootInterpolator(1.6f))
                        .start())
                .start();
    }

    public static void appear(View v) {
        if (v == null) return;
        if (reduced(v.getContext())) { v.setAlpha(1f); v.setScaleX(1f); v.setScaleY(1f); return; }
        v.setAlpha(0f);
        v.setScaleX(0.8f);
        v.setScaleY(0.8f);
        v.animate().alpha(1f).scaleX(1f).scaleY(1f)
                .setDuration(220).setInterpolator(decelerate()).start();
    }

    public static int dp(View v, int value) {
        return (int) (value * v.getContext().getResources().getDisplayMetrics().density);
    }
}
