package com.samo.quizlite;

import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;

/** trigger -> read foreground screen -> ask the configured endpoint -> show a small card. */
public final class QuizController {
    private static final String TAG = "QuizLite";

    private static volatile QuizAccessibilityService service;
    private static volatile QuizOverlay overlay;
    private static volatile QuizPrefs prefs;
    private static final ExecutorService executor = Executors.newSingleThreadExecutor();
    private static final AtomicReference<Future<?>> running = new AtomicReference<>();
    /** P5: one throttle for ALL trigger sources (floating button + volume key
        + notification + receiver). A double tap used to start two runOnce()
        jobs that raced over the same answer card and duplicated the request. */
    private static final AtomicLong lastTriggerAt = new AtomicLong(0L);
    private static final long TRIGGER_THROTTLE_MS = 600L;

    private QuizController() {}

    static synchronized void attach(QuizAccessibilityService s) {
        service = s;
        Context app = s.getApplicationContext();
        QuizPrefs q = ensurePrefs(app);
        ensureOverlay(app);
        QuizNotifier.refresh(app, q.isEnabled());
        applyTriggerButton(app);
    }

    /** Bottom-right bubble lives in the app process, so it survives ROMs that
     *  silently unbind the accessibility service. P4: attach / trigger /
     *  onSettingsChanged / onServiceReady / rebuildOverlay
        can all reach here concurrently. ONE class lock makes the lazy init a
        single check-then-act instead of a possible two QuizOverlay windows. */
    private static synchronized QuizOverlay ensureOverlay(Context app) {
        if (overlay == null) overlay = new QuizOverlay(app);
        return overlay;
    }

    private static synchronized QuizPrefs ensurePrefs(Context app) {
        if (prefs == null) prefs = new QuizPrefs(app);
        return prefs;
    }

    /** P4: always read the CURRENT instance. rebuildOverlay() swaps `overlay`
        while a network answer is in flight; writing into the retired instance
        used to silently drop the answer (its window had been removed). */
    private static QuizOverlay currentCard() { return overlay; }

    private static synchronized void applyTriggerButton(Context app) {
        QuizOverlay o = ensureOverlay(app);
        QuizPrefs q = ensurePrefs(app);
        boolean visible = q.isEnabled() && q.isFloatingTriggerEnabled();
        o.setTriggerButton(visible,
                () -> QuizController.trigger(app, "floating_button"),
                OverlayPreview.Style.from(q.snapshot()));
    }

    static void detach(QuizAccessibilityService s) {
        if (service == s) service = null;
    }

    /** Called once the accessibility binding is live; keeps notification + bubble in sync. */
    public static void onServiceReady(Context context) {
        Context app = context.getApplicationContext();
        QuizPrefs q = ensurePrefs(app);
        QuizNotifier.refresh(app, q.isEnabled());
        applyTriggerButton(app);
        Log.i(TAG, "accessibility service ready, volumeTrigger="
                + prefs.isVolumeTriggerEnabled() + ", floatingTrigger="
                + prefs.isFloatingTriggerEnabled());
    }

    public static void trigger(Context context, String source) {
        final Context app = context.getApplicationContext();
        // P5: throttle BEFORE any work, across every trigger source.
        long now = android.os.SystemClock.elapsedRealtime();
        long prev = lastTriggerAt.get();
        if (prev != 0L && now - prev < TRIGGER_THROTTLE_MS) {
            Log.d(TAG, "trigger throttled from " + source);
            return;
        }
        if (!lastTriggerAt.compareAndSet(prev, now)) return;
        Log.d(TAG, "trigger from " + source);
        // P4: synchronized lazy init, safe when called from a receiver before
        // the accessibility service was ever bound.
        QuizOverlay o = ensureOverlay(app);
        ensurePrefs(app);
        // Immediate, observable feedback: if this toast appears, the shortcut was received.
        o.toast("已触发答题（" + source + "）");
        // P5: ATOMIC swap. The old getAndSet(null)+set() pair had a window
        // where two callers both saw null and neither cancelled the other.
        Future<?> task = executor.submit(() -> runOnce(app));
        Future<?> old = running.getAndSet(task);
        if (old != null) old.cancel(true);
    }

    public static void dismiss() {
        if (overlay != null) overlay.hide();
    }

    private static void runOnce(Context app) {
        final long started = System.currentTimeMillis();
        QuizPrefs.Snapshot p = ensurePrefs(app).snapshot();
        if (!p.enabled) {
            currentCard().toast("答题模式已停用，请到设置里勾选「启用答题模式」");
            return;
        }
        if (!currentCard().canDraw()) {
            currentCard().toast("答题需要「显示在其他应用上层」权限");
            currentCard().openPermissionSettings();
            return;
        }
        QuizAccessibilityService s = service;
        if (s == null) {
            currentCard().toast("未连接无障碍服务，请到系统设置里开启「轻答 · 屏幕读取」");
            currentCard().setSources("");
            currentCard().show("未连接到无障碍服务。请到 系统设置 → 无障碍 → 开启「轻答 · 屏幕读取」后重试。\n"
                            + "注意：部分 ROM 在重启或省电优化后会关掉无障碍服务，需重新开启。",
                    false, p, actions(app));
            return;
        }

        ScreenReader.ScreenText screen;
        try {
            // The service page owns a real "读屏过滤" switch: off = no rules.
            java.util.List<FilterRule> rules = p.filterEnabled
                    ? FilterRuleStore.load(app)
                    : new java.util.ArrayList<FilterRule>();
            screen = ScreenReader.read(s, p.maxChars, app.getPackageName(), rules);
        } catch (Throwable t) {
            String reason = "读屏失败：" + t.getMessage();
            currentCard().setSources("");
            currentCard().show(reason, false, p, actions(app));
            record(app, p, "", "", "", false, reason, "", started);
            return;
        }
        if (screen.text.isEmpty()) {
            String reason = "这块屏幕没读到文字：可能是游戏 / 自绘界面 / 纯图片题，或该 App 屏蔽了无障碍读取。"
                    + "换个页面再试。";
            currentCard().setSources("");
            currentCard().show(reason, false, p, actions(app));
            record(app, p, screen.packageName, "", "", false, "未读到界面文字", "", started);
            return;
        }

        // F2: turning "读屏过滤" OFF must stop accumulating repeat statistics.
        // Otherwise the suggestion card kept appearing while none of its rules
        // could ever fire, and stats from disabled filtering polluted later
        // suggestions. Only controls that SURVIVED filtering are counted.
        if (p.filterEnabled) {
            try {
                FilterStatsStore stats = new FilterStatsStore(app);
                try {
                    stats.record(screen.packageName,
                            ScreenFilter.sessionKeys(screen.keptNodes),
                            System.currentTimeMillis());
                } finally { stats.close(); }
            } catch (Throwable ignored) {}
        }

        final KnowledgeMatcher.Result kb = resolveKnowledge(app, p, screen.text,
                screen.packageName);
        String loading = "已读取 " + screen.nodeCount + " 条界面文字";
        if (screen.filteredCount > 0) loading += " · 已过滤 " + screen.filteredCount + " 条";
        if (kb.matched) loading += " · 检索到 " + kb.chunks + " 个片段「" + kb.names + "」";
        else if (!kb.error.isEmpty()) loading += kb.fallback
                ? " · 检索引擎不可用，改用整段注入" : " · 检索引擎不可用";
        else if (p.knowledgeEnabled) loading += " · 未检索到相关资料";
        currentCard().setSources(kb.names);
        currentCard().show(loading + "，正在识别题目…", true, p, actions(app));

        final String userPrompt = TextAggregator.buildUserPrompt(
                screen.text, screen.packageName, screen.nodeCount, screen.truncated, kb.block);
        try {
            String raw = QuizClient.ask(p, userPrompt);
            String answer = AnswerCleaner.clean(raw);
            if (answer.isEmpty()) answer = "模型返回为空，请检查模型名称与接口地址。";
            if (!kb.error.isEmpty()) {
                answer = (kb.fallback
                        ? "⚠ 检索引擎不可用，已改用知识库整段注入："
                        : "⚠ 本次未带资料作答（检索引擎不可用）：")
                        + kb.error + "\n\n" + answer;
            }
            currentCard().update(answer, false);
            record(app, p, screen.packageName, screen.text, answer, true, "", kb.names, started);
        } catch (Throwable t) {
            String reason = t.getMessage() == null ? t.getClass().getSimpleName() : t.getMessage();
            StringBuilder diagnosis = new StringBuilder("答题失败：").append(reason);
            // 401 almost always means "the saved config differs from what the Test button used".
            if (reason.contains("401") || reason.contains("nvalid") || reason.contains("ncorrect")) {
                String endpoint;
                try {
                    endpoint = EndpointNormalizer.normalize(p.baseUrl, p.fullEndpoint);
                } catch (Exception e) {
                    endpoint = "(地址不合法：" + p.baseUrl + ")";
                }
                diagnosis.append("\n\n当前生效配置（答题用的是已保存的值）：")
                        .append("\n端点：").append(endpoint)
                        .append("\n模型：").append(p.model)
                        .append("\nKey：").append(p.keyFingerprint)
                        .append("\n\n若「测试连接」成功而这里 401，多半是改完没点「保存」——"
                                + "测试用的是表单当前值，答题用的是已落盘的值。");
            }
            String finalText = diagnosis.toString();
            currentCard().update(finalText, false);
            record(app, p, screen.packageName, screen.text, "", false, finalText,
                    kb.names, started);
        }
    }

    /**
     * Retrieve ranked chunks from the local moonseek WasmGC engine.
     *
     * Tokenisation, BM25, facet filtering and ranking all happen inside the
     * engine -- there is deliberately NO Java reimplementation of retrieval.
     * If the engine is unavailable we either inject the whole matching
     * libraries (user-configurable, on by default) or answer without context
     * with an explicit warning. Never silently.
     */
    private static KnowledgeMatcher.Result resolveKnowledge(Context app,
                                                              QuizPrefs.Snapshot p,
                                                              String screenText,
                                                              String foregroundPkg) {
        KnowledgeMatcher.Result r = new KnowledgeMatcher.Result();
        if (!p.knowledgeEnabled) return r;
        try {
            List<RagHit> hits = MoonseekIndex.get(app)
                    .search(screenText, foregroundPkg, p.ragTopK);
            // v0.12.21: never serve a chunk whose library was just disabled,
            // even if the asynchronous index rebuild has not finished yet.
            hits = KnowledgeGate.keepEnabled(hits, KnowledgeStore.enabledDocIds(app));
            RagPrompt.Result pr = RagPrompt.assemble(hits, p.knowledgeMaxChars);
            if (pr.chunks == 0) return r;
            r.matched = true;
            r.names = pr.names;
            r.block = pr.block;
            r.chunks = pr.chunks;
            r.tier = 3;
            return r;
        } catch (Throwable t) {
            String msg = t.getMessage() == null ? t.getClass().getSimpleName() : t.getMessage();
            Log.w(TAG, "moonseek retrieval failed: " + t);
            r.error = msg.length() > 220 ? msg.substring(0, 220) + "…" : msg;

            // WasmGC is the single point of failure on ROMs with an old System
            // WebView. Rather than answering with zero context, degrade to the
            // whole-library injection path (general + app-specific groups
            // STACKED, same semantics as the live retrieval path).
            if (p.ragFallbackWholeLibrary) {
                KnowledgeStore store = null;
                try {
                    store = new KnowledgeStore(app);
                    List<KnowledgeMatcher.Item> items = new ArrayList<>();
                    for (KnowledgeStore.Entry e : store.listEnabled()) {
                        items.add(new KnowledgeMatcher.Item(
                                e.name, e.packages, e.content, e.enabled));
                    }
                    KnowledgeMatcher.Result fb = KnowledgeMatcher.selectStacked(
                            items, foregroundPkg, p.knowledgeMaxChars);
                    if (fb.matched) {
                        fb.error = r.error;
                        return fb;
                    }
                } catch (Throwable fbErr) {
                    Log.w(TAG, "whole-library fallback failed: " + fbErr);
                } finally {
                    if (store != null) { try { store.close(); } catch (Throwable ignored) {} }
                }
            }
            return r;
        }
    }

    /** Write one local history row. Never stores the API key or the knowledge base text. */
    private static void record(Context app, QuizPrefs.Snapshot p, String pkg,
                               String question, String answer, boolean ok,
                               String error, String knowledge, long started) {
        HistoryStore store = null;
        try {
            HistoryStore.Entry e = new HistoryStore.Entry();
            e.ts = System.currentTimeMillis();
            e.pkg = pkg == null ? "" : pkg;
            e.question = question == null ? "" : question;
            e.answer = answer == null ? "" : answer;
            e.ok = ok;
            e.error = error == null ? "" : error;
            e.elapsedMs = System.currentTimeMillis() - started;
            e.model = p.model == null ? "" : p.model;
            e.knowledge = knowledge == null ? "" : knowledge;
            store = new HistoryStore(app);
            store.add(e);
        } catch (Throwable t) {
            Log.w(TAG, "history write failed: " + t);
        } finally {
            if (store != null) {
                try { store.close(); } catch (Throwable ignored) {}
            }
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
                onSettingsChanged(app);
                dismiss();
            }
            @Override public void onSettings() {
                Intent i = new Intent(app, WebUiActivity.class);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                try { app.startActivity(i); } catch (Throwable ignored) {}
            }
            @Override public void onHistory() {
                Intent i = new Intent(app, WebUiActivity.class);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                i.putExtra("ql_view", "history");
                try { app.startActivity(i); } catch (Throwable ignored) {}
            }
            @Override public void onPermission() {
                if (overlay != null) overlay.openPermissionSettings();
            }
        };
    }

    /**
     * The overlay is a long-lived static window, not an Activity: recreate() on
     * the settings screen does NOT rebuild it. Called only on an appearance
     * switch so the card, sources and trigger button use the new Context.
     */
    static synchronized void rebuildOverlay(Context context) {
        // P8: QuizOverlay's constructor already applies the theme Context.
        // Wrapping here too stacked two createConfigurationContext() layers.
        Context raw = context.getApplicationContext();
        Context app = raw == null ? context : raw;
        QuizOverlay old = overlay;
        if (old != null) {
            try { old.hide(); } catch (Throwable ignored) {}
            try { old.setTriggerButton(false, null, null); } catch (Throwable ignored) {}
        }
        overlay = new QuizOverlay(app);
        applyTriggerButton(app);
    }

    /** Called by the WebUI / notification toggle after saving or changing settings. */
    public static void onSettingsChanged(Context context) {
        Context app = context.getApplicationContext();
        QuizPrefs q = ensurePrefs(app);
        QuizNotifier.refresh(app, q.isEnabled());
        applyTriggerButton(app);
    }
}
