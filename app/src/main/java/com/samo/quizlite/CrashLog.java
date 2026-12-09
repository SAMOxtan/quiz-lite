package com.samo.quizlite;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Build;
import android.os.Process;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.io.FileInputStream;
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
 * Application.onCreate. A crash is written to an app-private file; on the next
 * launch the Activity shows a FULL-SCREEN programmatic safe-mode view instead
 * of an AlertDialog, because a dialog shown before onResume can itself throw
 * BadTokenException on vendor ROMs and create a crash loop.
 */
public final class CrashLog {
    private static final String FILE = "crash.log";
    private static final int MAX_CHARS = 16000;

    private CrashLog() {}

    public static void install(final Context app) {
        final Thread.UncaughtExceptionHandler previous =
                Thread.getDefaultUncaughtExceptionHandler();
        // Explicit anonymous class: no lambda / invokedynamic desugaring on the
        // very first code path that runs at process start.
        Thread.setDefaultUncaughtExceptionHandler(new Thread.UncaughtExceptionHandler() {
            @Override public void uncaughtException(Thread thread, Throwable error) {
                try { record(app, thread, error); } catch (Throwable ignored) {}
                if (previous != null) {
                    try { previous.uncaughtException(thread, error); }
                    catch (Throwable ignored) { kill(); }
                } else {
                    kill();
                }
            }
        });
    }

    private static void kill() {
        try { Process.killProcess(Process.myPid()); } catch (Throwable ignored) {}
        try { System.exit(10); } catch (Throwable ignored) {}
    }

    /** Record a Throwable caught inside Activity startup (not via the handler). */
    public static void record(Context app, Throwable error) {
        record(app, Thread.currentThread(), error, true);
    }

    private static void record(Context app, Thread thread, Throwable error) {
        record(app, thread, error, false);
    }

    private static void record(Context app, Thread thread, Throwable error, boolean caught) {
        FileOutputStream out = null;
        try {
            StringWriter sw = new StringWriter();
            error.printStackTrace(new PrintWriter(sw));
            StringBuilder b = new StringBuilder();
            b.append(caught
                    ? "QuizLite startup failure (CAUGHT by safe shell)\n"
                    : "QuizLite crash log (UNCAUGHT)\n")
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
            out = app.openFileOutput(FILE, Context.MODE_PRIVATE);
            out.write(text.getBytes(StandardCharsets.UTF_8));
        } catch (Throwable ignored) {
            // Diagnostics must never become the crash.
        } finally {
            if (out != null) { try { out.close(); } catch (Throwable ignored) {} }
        }
    }

    /** Returns the previous crash text, or null when there is none. */
    public static String read(Context app) {
        try {
            FileInputStream in = app.openFileInput(FILE);
            java.io.ByteArrayOutputStream buf = new java.io.ByteArrayOutputStream();
            byte[] chunk = new byte[4096];
            int n;
            while ((n = in.read(chunk)) > 0) buf.write(chunk, 0, n);
            in.close();
            String s = new String(buf.toByteArray(), StandardCharsets.UTF_8);
            return s.isEmpty() ? null : s;
        } catch (Throwable e) {
            return null;
        }
    }

    /**
     * Like read(), but discards a log written by an older versionCode.
     * After an over-the-air fix the stale crash must not keep trapping the
     * user in safe mode forever -- otherwise every upgrade still looks broken.
     */
    public static String readIfCurrent(Context app) {
        String s = read(app);
        if (s == null) return null;
        int logged = -1;
        try {
            java.util.regex.Matcher m = java.util.regex.Pattern
                    .compile("version=\\S+ \\((\\d+)\\)").matcher(s);
            if (m.find()) logged = Integer.parseInt(m.group(1));
        } catch (Throwable ignored) {}
        int now = versionCode(app);
        if (logged > 0 && now > 0 && logged != now) {
            clear(app);
            return null;
        }
        return s;
    }

    public static boolean hasCrash(Context app) {
        return read(app) != null;
    }

    public static void clear(Context app) {
        try { app.deleteFile(FILE); } catch (Throwable ignored) {}
    }

    /**
     * Replace the Activity content with a dependency-free diagnostics screen.
     * Never throws: if even this fails we fall back to a Toast so the process
     * stays alive long enough for the user to see something.
     */
    public static void showSafeScreen(final Activity a, String reason, final String log) {
        try {
            // Drop the custom theme entirely: a bad theme attribute must not be
            // able to break the fallback view as well.
            try { a.setTheme(android.R.style.Theme_Material_Light_NoActionBar); }
            catch (Throwable ignored) {}

            ScrollView scroll = new ScrollView(a);
            scroll.setBackgroundColor(Color.rgb(245, 246, 250));
            LinearLayout root = new LinearLayout(a);
            root.setOrientation(LinearLayout.VERTICAL);
            int pad = (int) (20 * a.getResources().getDisplayMetrics().density);
            root.setPadding(pad, pad * 2, pad, pad);
            scroll.addView(root, new ViewGroup.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT));

            TextView title = new TextView(a);
            title.setText("轻答 · 安全模式");
            title.setTextColor(Color.rgb(22, 27, 46));
            title.setTextSize(22f);
            title.setTypeface(null, Typeface.BOLD);
            root.addView(title);

            TextView why = new TextView(a);
            why.setText((reason == null ? "上次启动异常" : reason)
                    + "\n\n已跳过全部非必要初始化，避免再次闪退。请把下面的日志复制给开发者。");
            why.setTextColor(Color.rgb(82, 91, 118));
            why.setTextSize(15f);
            why.setPadding(0, pad, 0, pad);
            root.addView(why);

            final String full = log == null ? "(无崩溃日志)" : log;
            TextView body = new TextView(a);
            body.setText(full.length() > 9000 ? full.substring(0, 9000) + "\n…（复制可看全文）" : full);
            body.setTextColor(Color.rgb(22, 27, 46));
            body.setTextSize(12f);
            body.setTypeface(Typeface.MONOSPACE);
            body.setBackgroundColor(Color.WHITE);
            body.setPadding(pad / 2, pad / 2, pad / 2, pad / 2);
            root.addView(body);

            LinearLayout buttons = new LinearLayout(a);
            buttons.setOrientation(LinearLayout.HORIZONTAL);
            buttons.setGravity(Gravity.CENTER_VERTICAL);
            buttons.setPadding(0, pad, 0, 0);
            root.addView(buttons);

            Button copy = makeButton(a, "复制日志");
            copy.setOnClickListener(v -> {
                ClipboardManager cm = (ClipboardManager) a.getSystemService(Context.CLIPBOARD_SERVICE);
                if (cm != null) {
                    cm.setPrimaryClip(ClipData.newPlainText("QuizLite crash", full));
                    Toast.makeText(a, "已复制崩溃日志", Toast.LENGTH_SHORT).show();
                }
            });
            buttons.addView(copy);

            Button retry = makeButton(a, "清除日志并重试正常启动");
            retry.setOnClickListener(v -> {
                clear(a);
                a.recreate();
            });
            buttons.addView(retry);

            a.setContentView(scroll);
        } catch (Throwable t) {
            try {
                Toast.makeText(a.getApplicationContext(),
                        "启动异常，日志已保存；重装或联系开发者", Toast.LENGTH_LONG).show();
            } catch (Throwable ignored) {}
        }
    }

    private static Button makeButton(Context c, String text) {
        Button b = new Button(c);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextColor(Color.WHITE);
        b.setBackgroundColor(Color.rgb(59, 84, 196));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        lp.setMargins(0, 0, 8, 0);
        b.setLayoutParams(lp);
        return b;
    }

    private static int versionCode(Context app) {
        try {
            PackageInfo pi = app.getPackageManager().getPackageInfo(app.getPackageName(), 0);
            return pi.versionCode;
        } catch (PackageManager.NameNotFoundException e) {
            return -1;
        }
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
