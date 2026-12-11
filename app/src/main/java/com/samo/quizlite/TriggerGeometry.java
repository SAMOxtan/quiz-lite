package com.samo.quizlite;

/**
 * Pure-JDK geometry for the draggable floating trigger. Kept out of
 * QuizOverlay so the bounds rules are JVM-testable without android.jar.
 *
 * Coordinates are BOTTOM|END offsets: x = distance from the right edge,
 * y = distance from the bottom edge. Both are clamped so a rotation or a
 * density change can never push the button off-screen.
 */
public final class TriggerGeometry {
    private TriggerGeometry() {}

    /** Returns {x, y}, clamped to the visible screen for a `size` square. */
    public static int[] clamp(int x, int y, int screenW, int screenH, int size, int margin) {
        int maxX = Math.max(0, screenW - size - margin);
        int maxY = Math.max(0, screenH - size - margin);
        return new int[]{
                Math.max(0, Math.min(x, maxX)),
                Math.max(0, Math.min(y, maxY))
        };
    }

    /** Clamp a bottom-anchored y offset so a tall card cannot push a window
        off the top of the screen (R4/R11). */
    public static int clampY(int y, int screenH, int height, int margin) {
        int max = Math.max(0, screenH - Math.max(0, height) - margin);
        return Math.max(margin, Math.min(y, max));
    }

    /** Clamp a CENTER_HORIZONTAL x offset (the answer card uses this gravity). */
    public static int clampCenterX(int x, int screenW, int width, int margin) {
        int lim = Math.max(0, (screenW - Math.max(0, width)) / 2 - margin);
        return Math.max(-lim, Math.min(x, lim));
    }

    /** Default bottom-right placement in BOTTOM|END coordinates. */
    public static int[] defaultPosition(int screenW, int screenH, int size,
                                        int margin, int navBar) {
        return clamp(margin, navBar + margin, screenW, screenH, size, margin);
    }
}
