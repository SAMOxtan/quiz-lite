package com.samo.quizlite;

import android.content.Context;
import android.provider.Settings;
import android.view.View;
import android.view.animation.DecelerateInterpolator;

import java.util.List;

/**
 * Restrained motion. Only three jobs:
 *   - micro feedback on press (60ms, no spring/bounce),
 *   - a short vertical fade for content entering (220ms, decelerate),
 *   - a faster fade for content leaving (180ms).
 *
 * M3 transitions guidance: simple style, one unified direction, no cross-faded
 * overlapping frames, no bouncy springs on common transitions. All of it collapses
 * to an instant change when the system's animation scale is off.
 */
public final class Motion {
    private Motion() {}

    public static final int MICRO_MS = 60;
    public static final int ENTER_MS = 220;
    public static final int EXIT_MS = 180;
    public static final int STAGGER_MS = 24;
    /** Thumb travel for UiSwitch, one shared easing with the rest of the app. */
    public static final int SWITCH_MS = 200;

    public static boolean reduced(Context c) {
        try {
            float a = Settings.Global.getFloat(c.getContentResolver(),
                    Settings.Global.ANIMATOR_DURATION_SCALE, 1f);
            float t = Settings.Global.getFloat(c.getContentResolver(),
                    Settings.Global.TRANSITION_ANIMATION_SCALE, 1f);
            return a == 0f || t == 0f;
        } catch (Throwable e) {
            return false;
        }
    }

    private static DecelerateInterpolator decelerate() {
        return new DecelerateInterpolator(1.2f);
    }

    private static void reset(View v) {
        v.setAlpha(1f);
        v.setScaleX(1f);
        v.setScaleY(1f);
        v.setTranslationY(0f);
    }

    /** Content entering: a small unified vertical move + clean fade-in. */
    public static void popIn(View v, int startDelay) {
        if (v == null) return;
        if (reduced(v.getContext())) { reset(v); return; }
        v.setAlpha(0f);
        v.setScaleX(1f);
        v.setScaleY(1f);
        v.setTranslationY(dp(v, 8));
        v.animate().cancel();
        v.animate()
                .alpha(1f).translationY(0f)
                .setStartDelay(startDelay)
                .setDuration(ENTER_MS)
                .setInterpolator(decelerate())
                .start();
    }

    /** Sequential reveal of sibling cards (24ms stagger, capped). */
    public static void stagger(List<View> views) {
        if (views == null || views.isEmpty()) return;
        if (reduced(views.get(0).getContext())) return;
        for (int i = 0; i < views.size(); i++) {
            popIn(views.get(i), Math.min(i * STAGGER_MS, 160));
        }
    }

    /** Quiet micro feedback. No overshoot: common transitions should not bounce. */
    public static void press(View v) {
        if (v == null || reduced(v.getContext())) return;
        v.animate().cancel();
        v.animate().scaleX(0.985f).scaleY(0.985f)
                .setDuration(MICRO_MS)
                .setInterpolator(decelerate())
                .withEndAction(() -> v.animate().scaleX(1f).scaleY(1f)
                        .setDuration(120)
                        .setInterpolator(decelerate())
                        .start())
                .start();
    }

    /** Small FAB-style reveal for the floating trigger button. */
    public static void appear(View v) {
        if (v == null) return;
        if (reduced(v.getContext())) { reset(v); return; }
        v.setAlpha(0f);
        v.setScaleX(0.94f);
        v.setScaleY(0.94f);
        v.animate().cancel();
        v.animate().alpha(1f).scaleX(1f).scaleY(1f)
                .setDuration(ENTER_MS).setInterpolator(decelerate()).start();
    }

    /** Fade a group out before switching; never cross-fade two visible groups. */
    public static void fadeOut(View v, Runnable after) {
        if (v == null) { if (after != null) after.run(); return; }
        if (reduced(v.getContext())) {
            v.setAlpha(1f);
            if (after != null) after.run();
            return;
        }
        v.animate().cancel();
        v.animate().alpha(0f)
                .setDuration(EXIT_MS)
                .setInterpolator(decelerate())
                .withEndAction(() -> {
                    v.setAlpha(1f);
                    if (after != null) after.run();
                })
                .start();
    }

    public static int dp(View v, int value) {
        return (int) (value * v.getContext().getResources().getDisplayMetrics().density);
    }
}
