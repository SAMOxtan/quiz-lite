package com.samo.quizlite;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.Build;

/** Silent ongoing notification: a reliable trigger on every ROM, no gesture hacks needed. */
public final class QuizNotifier {
    private static final String CHANNEL_ID = "quiz_lite_trigger";
    private static final int NOTIFICATION_ID = 0x51A8;

    private QuizNotifier() {}

    public static void refresh(Context context, boolean enabled) {
        Context app = context.getApplicationContext();
        NotificationManager nm =
                (NotificationManager) app.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            // Some vendor ROMs reject a channel with a null sound or throw
            // SecurityException; this is a background nicety, never fatal.
            try {
                NotificationChannel ch = new NotificationChannel(
                        CHANNEL_ID, app.getString(R.string.channel_name),
                        NotificationManager.IMPORTANCE_LOW);
                try { ch.setDescription(app.getString(R.string.channel_desc)); }
                catch (Throwable ignored) {}
                try { ch.setSound(null, null); } catch (Throwable ignored) {}
                try { ch.enableVibration(false); } catch (Throwable ignored) {}
                nm.createNotificationChannel(ch);
            } catch (Throwable ignored) {}
        }

        PendingIntent trigger = pending(app, QuizActionReceiver.ACTION_TRIGGER, 1);
        PendingIntent toggle = pending(app, QuizActionReceiver.ACTION_TOGGLE, 2);
        Notification.Builder b = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                ? new Notification.Builder(app, CHANNEL_ID)
                : new Notification.Builder(app);
        String keyHint = new QuizPrefs(app).isVolumeUpTrigger() ? "音量上键" : "音量下键";
        b.setSmallIcon(android.R.drawable.ic_menu_help)
                .setContentTitle("轻答 · 答题模式")
                .setContentText(enabled ? "点此答题，或连按 3 下" + keyHint : "已停用，点「启用」恢复")
                .setContentIntent(enabled ? trigger : toggle)
                .setOngoing(true)
                .setAutoCancel(false)
                .setOnlyAlertOnce(true);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
            b.setVisibility(Notification.VISIBILITY_SECRET);
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.JELLY_BEAN_MR1) {
            b.setPriority(Notification.PRIORITY_LOW);
            b.addAction(android.R.drawable.ic_menu_help, "立即答题", trigger);
            b.addAction(android.R.drawable.ic_menu_help, enabled ? "停用" : "启用", toggle);
        }
        try {
            nm.notify(NOTIFICATION_ID, b.build());
        } catch (Throwable ignored) {
            // Missing POST_NOTIFICATIONS on Android 13+: Settings page asks for it.
        }
    }

    private static PendingIntent pending(Context app, String action, int requestCode) {
        Intent i = new Intent(app, QuizActionReceiver.class).setAction(action);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) flags |= PendingIntent.FLAG_IMMUTABLE;
        return PendingIntent.getBroadcast(app, requestCode, i, flags);
    }
}
