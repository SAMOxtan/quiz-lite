package com.samo.quizlite;

import android.app.WallpaperColors;
import android.app.WallpaperManager;
import android.content.Context;
import android.graphics.Color;

/** Isolated so that API 26 devices never have to resolve WallpaperColors at class load. */
final class WallpaperSeed {
    private WallpaperSeed() {}

    /** @return an ARGB seed, or 0 when the OEM/wallpaper provides nothing. */
    static int get(Context c) {
        try {
            WallpaperManager wm = WallpaperManager.getInstance(c);
            WallpaperColors wc = wm.getWallpaperColors(WallpaperManager.FLAG_SYSTEM);
            if (wc == null) return 0;
            Color primary = wc.getPrimaryColor();
            if (primary == null) return 0;
            // Different platform revisions expose different component accessors on Color.
            // Reflection keeps this compileable everywhere; failure simply falls back to a preset.
            Object value = primary.getClass().getMethod("toArgb").invoke(primary);
            if (!(value instanceof Integer)) return 0;
            return ((Integer) value) | 0xFF000000;
        } catch (Throwable ignored) {
            // Some ROMs require READ_WALLPAPER or simply return nothing. Fall back quietly.
            return 0;
        }
    }
}
