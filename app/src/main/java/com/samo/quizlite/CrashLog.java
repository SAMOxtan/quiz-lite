package com.samo.quizlite;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.os.Build;
import android.widget.Toast;

import java.io.FileOutputStream;
import java.io.PrintWriter;
import java.io.StringWriter;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/**
 * Last-resort diagnostics for devices we cannot attach a debugger to (notably
 * HarmonyOS compatibility layers). Installed as the very first thing in
 * Application.onCreate, so anything that blows up afterwards is written to an
 * app-private file and offered to the user on the next launch.
 */
public final class CrashLog {
    private static final String FILE = "crash.log";
    private static final int MAX_CHARS = 12000;

    private CrashLog() {}

    public static void install(final Context app) {
        final Thread.UncaughtExceptionHandler previous =
                Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((thread, error) -> {
            try {
                StringWriter sw = new StringWriter();
                error.printStackTrace(new PrintWriter(sw));
                StringBuilder b = new StringBuilder();
                b.append("QuizLite crash log\n")
                 .append("time=").append(new SimpleDateFormat(
                         "yyyy-MM-dd HH:mm:ss", Locale.CHINA).format(new Date())).append('\n')
                 .append("version=").append(versionName(app)).append('\n')
                 .append("device=").append(Build.MANUFACTURER).append(' ')
                 .append(Build.MODEL).append("  Android ").append(Build.VERSION.RELEASE)
                 .append(" (API ").append(Build.VERSION.SDK_INT).append(")\n")
                 .append("thread=").append(thread.getName()).append("\n\n")
                 .append(sw.toString());
                String text = b.toString();
                if (text.length() > MAX_CHARS) text = text.substring(0, MAX_CHARS);
                FileOutputStream out = app.openFileOutput(FILE, Context.MODE_PRIVATE);
                out.write(text.getBytes(StandardCharsets.UTF_8));
                out.close();
            } catch (Throwable ignored) {
                // Never let diagnostics make the crash worse.
            }
            if (previous != null) {
                try { previous.uncaughtException(thread, error); }
                catch (Throwable ignored) { android.os.Process.killProcess(android.os.Process.myPid()); }
            }
        });
    }

    /** Show the previous crash once, then let the user clear or copy it. */
    public static void showIfAny(final Activity activity) {
        final String text;
        try {
            java.io.FileInputStream in = activity.openFileInput(FILE);
            java.io.ByteArrayOutputStream buf = new java.io.ByteArrayOutputStream();
            byte[] chunk = new byte[4096];
            int n;
            while ((n = in.read(chunk)) > 0) buf.write(chunk, 0, n);
            in.close();
            text = new String(buf.toByteArray(), StandardCharsets.UTF_8);
        } catch (Exception e) {
            return; // no previous crash
        }
        if (text.isEmpty()) return;

        String preview = text.length() > 1400 ? text.substring(0, 1400) + "\n…（已截断，复制可看全文）" : text;
        new AlertDialog.Builder(activity)
                .setTitle("上次启动崩溃了")
                .setMessage("已记录崩溃信息，把全文发给开发者即可精准定位。\n\n" + preview)
                .setPositiveButton("复制全文", (d, w) -> {
                    ClipboardManager cm = (ClipboardManager) activity
                            .getSystemService(Context.CLIPBOARD_SERVICE);
                    if (cm != null) {
                        cm.setPrimaryClip(ClipData.newPlainText("QuizLite crash", text));
                        Toast.makeText(activity, "已复制崩溃日志", Toast.LENGTH_SHORT).show();
                    }
                })
                .setNegativeButton("清除并不再提示", (d, w) -> activity.deleteFile(FILE))
                .setNeutralButton("稍后", null)
                .setCancelable(true)
                .show();
    }

    public static void clear(Activity activity) {
        try { activity.deleteFile(FILE); } catch (Throwable ignored) {}
    }

    private static String versionName(Context app) {
        try {
            PackageInfo pi = app.getPackageManager().getPackageInfo(app.getPackageName(), 0);
            return pi.versionName + " (" + pi.versionCode + ")";
        } catch (PackageManager.NameNotFoundException e) {
            return "unknown";
        }
    }
}
