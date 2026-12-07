package com.samo.quizlite;

import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.atomic.AtomicReference;

/** trigger -> read foreground screen -> ask the configured endpoint -> show a small card. */
public final class QuizController {
    private static final String TAG = "QuizLite";

    private static volatile QuizAccessibilityService service;
    private static volatile QuizOverlay overlay;
    private static volatile QuizPrefs prefs;
    private static final ExecutorService executor = Executors.newSingleThreadExecutor();
    private static final AtomicReference<Future<?>> running = new AtomicReference<>();

    private QuizController() {}

    static synchronized void attach(QuizAccessibilityService s) {
        service = s;
        Context app = s.getApplicationContext();
        if (overlay == null) overlay = new QuizOverlay(app);
        if (prefs == null) prefs = new QuizPrefs(app);
        QuizNotifier.refresh(app, prefs.isEnabled());
    }

    static void detach(QuizAccessibilityService s) {
        if (service == s) service = null;
    }

    public static void trigger(Context context, String source) {
        final Context app = context.getApplicationContext();
        Log.d(TAG, "trigger from " + source);
        if (overlay == null || prefs == null) {
            // Called before the accessibility service was ever bound (e.g. from a receiver).
            if (overlay == null) overlay = new QuizOverlay(app);
            if (prefs == null) prefs = new QuizPrefs(app);
        }
        Future<?> old = running.getAndSet(null);
        if (old != null) old.cancel(true);
        running.set(executor.submit(() -> runOnce(app)));
    }

    public static void dismiss() {
        if (overlay != null) overlay.hide();
    }

    private static void runOnce(Context app) {
        QuizPrefs.Snapshot p = prefs.snapshot();
        if (!p.enabled) return;
        QuizOverlay card = overlay;
        if (!card.canDraw()) {
            card.toast("答题需要「显示在其他应用上层」权限");
            card.openPermissionSettings();
            return;
        }
        QuizAccessibilityService s = service;
        if (s == null) {
            card.show("未连接到无障碍服务。请到 系统设置 → 无障碍 → 开启「轻答 · 屏幕读取」后重试。",
                    false, p, actions(app));
            return;
        }

        ScreenReader.ScreenText screen;
        try {
            screen = ScreenReader.read(s, p.maxChars, app.getPackageName());
        } catch (Throwable t) {
            card.show("读屏失败：" + t.getMessage(), false, p, actions(app));
            return;
        }
        if (screen.text.isEmpty()) {
            card.show("这块屏幕没读到文字：可能是游戏 / 自绘界面 / 纯图片题，或该 App 屏蔽了无障碍读取。"
                    + "换个页面再试。", false, p, actions(app));
            return;
        }

        card.show("已读取 " + screen.nodeCount + " 条界面文字，正在识别题目…", true, p, actions(app));
        final String userPrompt = TextAggregator.buildUserPrompt(
                screen.text, screen.packageName, screen.nodeCount, screen.truncated);
        try {
            String raw = QuizClient.ask(p, userPrompt);
            String answer = AnswerCleaner.clean(raw);
            if (answer.isEmpty()) answer = "模型返回为空，请检查模型名称与接口地址。";
            card.update(answer, false);
        } catch (Throwable t) {
            String reason = t.getMessage() == null ? t.getClass().getSimpleName() : t.getMessage();
            card.update("答题失败：" + reason, false);
        }
    }

    private static QuizOverlay.Actions actions(Context app) {
        return new QuizOverlay.Actions() {
            @Override public void onCopy(String text) {
                if (text == null || text.trim().isEmpty()) return;
                ClipboardManager cm =
                        (ClipboardManager) app.getSystemService(Context.CLIPBOARD_SERVICE);
                if (cm != null) cm.setPrimaryClip(ClipData.newPlainText("轻答答案", text));
                if (overlay != null) overlay.toast("答案已复制");
            }
            @Override public void onRetry() { trigger(app, "retry"); }
            @Override public void onClose() { dismiss(); }
            @Override public void onToggle() {
                prefs.setEnabled(false);
                QuizNotifier.refresh(app, false);
                dismiss();
            }
            @Override public void onSettings() {
                Intent i = new Intent(app, MainActivity.class);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                try { app.startActivity(i); } catch (Throwable ignored) {}
            }
            @Override public void onPermission() {
                if (overlay != null) overlay.openPermissionSettings();
            }
        };
    }

    /** Called by MainActivity after saving settings. */
    public static void onSettingsChanged(Context context) {
        Context app = context.getApplicationContext();
        if (prefs == null) prefs = new QuizPrefs(app);
        QuizNotifier.refresh(app, prefs.isEnabled());
    }
}
