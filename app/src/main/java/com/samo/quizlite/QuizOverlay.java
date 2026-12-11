package com.samo.quizlite;

import android.content.Context;
import android.content.Intent;
import android.graphics.PixelFormat;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

/**
 * Two independent overlay windows, both small and both NOT_TOUCH_MODAL:
 *
 *  1. A persistent round trigger button in the bottom-right corner (tap = answer now).
 *  2. The translucent answer card, bottom-centred. While the card is visible the trigger
 *     button is lifted above it so the two never overlap.
 *
 * Neither covers the whole UI; taps outside them still reach the app underneath and
 * FLAG_NOT_FOCUSABLE means the keyboard is never stolen.
 */
public class QuizOverlay {
    public interface Actions {
        void onCopy(String text);
        void onRetry();
        void onClose();
        void onToggle();
        void onSettings();
        void onHistory();
        void onPermission();
    }

    private static final int MATCH = LinearLayout.LayoutParams.MATCH_PARENT;
    private static final int WRAP = LinearLayout.LayoutParams.WRAP_CONTENT;

    private final Context context;
    private final WindowManager wm;
    private final Handler main = new Handler(Looper.getMainLooper());

    private LinearLayout root;
    private WindowManager.LayoutParams params;
    private ScrollView scroller;
    private TextView body;
    private TextView title;
    private LinearLayout sourcesRow;
    private String sources = "";
    private TextView permissionButton;
    private Actions actions;
    private Runnable autoDismiss;
    private int alpha = 0xD9;
    private int autoDismissSeconds = 20;
    private int maxBodyHeight;
    private int cardWidth;
    private int screenH;
    private int screenWCache = 0;
    private boolean anchoredBottom = true;

    // Persistent bottom-right trigger ("answer now"), independent of the answer card.
    private View triggerRoot;
    private WindowManager.LayoutParams triggerParams;
    private boolean triggerEnabled = false;
    private Runnable onTriggerClick;
    private int triggerDefaultY = -1;
    private OverlayPreview.Style triggerStyle;
    private String triggerStyleKey = "";
    /** v0.12.16: user-dragged BOTTOM|END offsets, persisted in QuizPrefs. */
    private int triggerUserX = -1;
    private int triggerUserY = -1;
    /** R4: once dragged, the card must not drag the button back. */
    private boolean triggerMovedByUser = false;
    private boolean showingLoading = false;
    private Runnable loadingWatchdog;
    private int cardButtonTextSp = TriggerStyle.CARD_TEXT_DEFAULT;

    public QuizOverlay(Context context) {
        Context app = context.getApplicationContext();
        this.context = ThemeAppearance.wrap(app == null ? context : app);
        this.wm = (WindowManager) this.context.getSystemService(Context.WINDOW_SERVICE);
        QuizPrefs saved = new QuizPrefs(this.context);
        triggerUserX = saved.triggerPosX();
        triggerUserY = saved.triggerPosY();
        triggerMovedByUser = triggerUserX >= 0 && triggerUserY >= 0;
    }

    public boolean canDraw() {
        // P8: minSdk is 26, so the SDK_INT < M branch was unreachable.
        return Settings.canDrawOverlays(context);
    }

    public void openPermissionSettings() {
        try {
            Intent i = new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                    Uri.parse("package:" + context.getPackageName()));
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            context.startActivity(i);
        } catch (Throwable ignored) {
        }
    }

    /** Names of the knowledge bases used for this answer (.sources in v5). */
    public void setSources(String names) {
        this.sources = names == null ? "" : names;
        main.post(this::renderSources);
    }

    private void renderSources() {
        if (sourcesRow == null) return;
        sourcesRow.removeAllViews();
        if (sources.isEmpty()) { sourcesRow.setVisibility(View.GONE); return; }
        sourcesRow.setVisibility(View.VISIBLE);
        for (String part : sources.split("[,、;；]")) {
            String n = part.trim();
            if (n.isEmpty()) continue;
            TextView chip = Ui.srcChip(context, n);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(WRAP, WRAP);
            lp.setMargins(0, 0, Ui.dimen(context, R.dimen.space_1), 0);
            sourcesRow.addView(chip, lp);
        }
    }

    public String currentText() {
        return body == null ? "" : body.getText().toString();
    }

    public void toast(String message) {
        main.post(() -> UiToast.show(context, message));
    }

    /**
     * Show/hide the persistent bottom-right trigger button. It stays on screen even when
     * no answer card is open, so it works on ROMs that swallow hardware volume keys.
     */
    public void setTriggerButton(boolean enabled, Runnable onClick, OverlayPreview.Style style) {
        this.onTriggerClick = onClick;
        this.triggerStyle = style == null ? new OverlayPreview.Style() : style;
        final String key = this.triggerStyle.key();
        main.post(() -> {
            triggerEnabled = enabled;
            if (!enabled) {
                removeTrigger();
                return;
            }
            if (!canDraw()) {
                toast("需要「显示在其他应用上层」权限才能显示悬浮按钮");
                return;
            }
            // Rebuild only when the appearance actually changed: saving unrelated settings
            // must not flicker the button.
            if (triggerRoot != null && !key.equals(triggerStyleKey)) removeTrigger();
            if (triggerRoot == null) {
                buildTriggerWindow();
                triggerStyleKey = key;
                Motion.appear(triggerRoot);   // FAB-style scale + fade
            } else {
                // A rotation / density change may have invalidated saved offsets.
                clampTriggerPosition();
            }
            if (root != null) liftTriggerAboveCard();
            else resetTriggerPosition();
        });
    }

    private void buildTriggerWindow() {
        OverlayPreview.Style style = triggerStyle == null
                ? new OverlayPreview.Style() : triggerStyle;
        int size = (int) (TriggerStyle.clampSize(style.sizeDp)
                * context.getResources().getDisplayMetrics().density);
        int brand = ThemeColors.resolve(context).center;

        TextView button = OverlayPreview.createTrigger(context, style, brand, null);
        button.setOnClickListener(v -> {
            Motion.press(v);
            if (onTriggerClick != null) onTriggerClick.run();
        });
        // v0.12.16 #1: the trigger is draggable. A tap still performs the
        // click; only a gesture beyond the platform touch slop moves it.
        button.setOnTouchListener(triggerDragListener());
        // P5: QuizController.trigger() owns the global 600 ms throttle; no
        // second, divergent throttle is needed here.

        triggerDefaultY = navigationBarHeight() + dp(12);
        WindowManager.LayoutParams lp = new WindowManager.LayoutParams(
                size,
                size,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
                PixelFormat.TRANSLUCENT);
        lp.gravity = Gravity.BOTTOM | Gravity.END;
        // R5: TriggerGeometry.defaultPosition() had a JVM test but ZERO
        // production callers. Use it; no second hand-written default corner.
        if (triggerUserX >= 0 && triggerUserY >= 0) {
            lp.x = triggerUserX;
            lp.y = triggerUserY;
        } else {
            int[] d = TriggerGeometry.defaultPosition(
                    context.getResources().getDisplayMetrics().widthPixels,
                    context.getResources().getDisplayMetrics().heightPixels,
                    size, dp(12), navigationBarHeight());
            lp.x = d[0];
            lp.y = d[1];
        }
        int[] c = TriggerGeometry.clamp(lp.x, lp.y,
                context.getResources().getDisplayMetrics().widthPixels,
                context.getResources().getDisplayMetrics().heightPixels,
                size, dp(8));
        lp.x = c[0];
        lp.y = c[1];

        try {
            wm.addView(button, lp);
            triggerRoot = button;
            triggerParams = lp;
        } catch (Throwable t) {
            toast("悬浮按钮添加失败：请检查「显示在其他应用上层」权限");
        }
    }

    /** v0.12.16 #1: drag the persistent "答" button. Coordinates are
        BOTTOM|END offsets, so a rightward gesture DECREASES x and an upward
        gesture INCREASES y (same convention as the answer card). */
    private View.OnTouchListener triggerDragListener() {
        return new View.OnTouchListener() {
            int startX, startY;
            float downRawX, downRawY;
            boolean dragging = false;
            int slop = ViewConfiguration.get(context).getScaledTouchSlop();

            @Override public boolean onTouch(View v, MotionEvent e) {
                if (triggerParams == null) return false;
                switch (e.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN:
                        startX = triggerParams.x;
                        startY = triggerParams.y;
                        downRawX = e.getRawX();
                        downRawY = e.getRawY();
                        dragging = false;
                        return true;               // own the gesture, issue click on UP
                    case MotionEvent.ACTION_MOVE: {
                        float dx = e.getRawX() - downRawX;
                        float dy = e.getRawY() - downRawY;
                        if (!dragging && Math.abs(dx) < slop && Math.abs(dy) < slop) {
                            return true;
                        }
                        dragging = true;
                        v.setAlpha(0.88f);
                        int[] c = TriggerGeometry.clamp(
                                (int) (startX - dx), (int) (startY - dy),
                                context.getResources().getDisplayMetrics().widthPixels,
                                context.getResources().getDisplayMetrics().heightPixels,
                                v.getWidth() > 0 ? v.getWidth() : triggerParams.width,
                                dp(8));
                        triggerParams.x = c[0];
                        triggerParams.y = c[1];
                        try { wm.updateViewLayout(v, triggerParams); }
                        catch (Throwable ignored) {}
                        return true;
                    }
                    case MotionEvent.ACTION_UP:
                    case MotionEvent.ACTION_CANCEL: {
                        v.setAlpha(1f);
                        if (dragging) {
                            // Remember where the user put it, across restarts.
                            triggerUserX = triggerParams.x;
                            triggerUserY = triggerParams.y;
                            triggerMovedByUser = true;
                            new QuizPrefs(context).setTriggerPos(triggerUserX, triggerUserY);
                        } else if (e.getActionMasked() == MotionEvent.ACTION_UP) {
                            v.performClick();      // preserves the tap-to-answer path
                        }
                        dragging = false;
                        return true;
                    }
                    default:
                        return false;
                }
            }
        };
    }

    /** Re-clamp saved offsets after a rotation / density change. */
    private void clampTriggerPosition() {
        if (triggerRoot == null || triggerParams == null) return;
        int[] c = TriggerGeometry.clamp(triggerParams.x, triggerParams.y,
                context.getResources().getDisplayMetrics().widthPixels,
                context.getResources().getDisplayMetrics().heightPixels,
                triggerParams.width, dp(8));
        if (c[0] != triggerParams.x || c[1] != triggerParams.y) {
            triggerParams.x = c[0];
            triggerParams.y = c[1];
            try { wm.updateViewLayout(triggerRoot, triggerParams); }
            catch (Throwable ignored) {}
        }
    }

    private void removeTrigger() {
        if (triggerRoot != null) {
            try { wm.removeViewImmediate(triggerRoot); } catch (Throwable ignored) {}
        }
        triggerRoot = null;
        triggerParams = null;
    }

    /** Keep the round button above the answer card instead of overlapping it. */
    private void liftTriggerAboveCard() {
        if (triggerRoot == null || root == null || params == null || triggerParams == null) return;
        // R4: respect a position the user chose by dragging.
        if (triggerMovedByUser) return;
        root.post(() -> {
            if (triggerRoot == null || root == null || triggerParams == null
                    || params == null) return;
            int height = root.getHeight();
            if (height <= 0) height = root.getMeasuredHeight();
            int target = params.y + height + dp(8);
            int[] c = TriggerGeometry.clamp(triggerParams.x, target,
                    context.getResources().getDisplayMetrics().widthPixels,
                    context.getResources().getDisplayMetrics().heightPixels,
                    triggerParams.width, dp(8));
            if (triggerParams.x != c[0] || triggerParams.y != c[1]) {
                triggerParams.x = c[0];
                triggerParams.y = c[1];
                try { wm.updateViewLayout(triggerRoot, triggerParams); } catch (Throwable ignored) {}
            }
        });
    }

    /** R12: rotation / density / foldable changes invalidate every cached
        pixel geometry. Recompute on the next show() instead of keeping the
        old width / 38% body cap / navigation-bar height forever. */
    private void refreshGeometry() {
        android.util.DisplayMetrics dm = context.getResources().getDisplayMetrics();
        int sw = dm.widthPixels, sh = dm.heightPixels;
        if (sh == screenH && sw == screenWCache && cardWidth > 0) return;
        screenWCache = sw;
        screenH = sh;
        int margin = dp(12);
        cardWidth = Math.min(Math.max(sw - margin * 2, dp(160)), dp(520));
        maxBodyHeight = (int) (sh * 0.38f);
        triggerDefaultY = navigationBarHeight() + dp(12);
        if (params != null && root != null && params.width > 0) {
            params.width = cardWidth;
            try { wm.updateViewLayout(root, params); } catch (Throwable ignored) {}
        }
        clampTriggerPosition();
    }

    private void resetTriggerPosition() {
        if (triggerRoot == null || triggerParams == null) return;
        if (triggerDefaultY < 0) triggerDefaultY = navigationBarHeight() + dp(12);
        // v0.12.16 #1: after the answer card closes, go back to where the USER
        // put the button -- not the factory bottom-right corner.
        int targetX, targetY;
        if (triggerUserX >= 0 && triggerUserY >= 0) {
            targetX = triggerUserX; targetY = triggerUserY;
        } else {
            int[] d = TriggerGeometry.defaultPosition(
                    context.getResources().getDisplayMetrics().widthPixels,
                    context.getResources().getDisplayMetrics().heightPixels,
                    triggerParams.width, dp(12), navigationBarHeight());
            targetX = d[0]; targetY = d[1];
        }
        int[] c = TriggerGeometry.clamp(targetX, targetY,
                context.getResources().getDisplayMetrics().widthPixels,
                context.getResources().getDisplayMetrics().heightPixels,
                triggerParams.width, dp(8));
        if (triggerParams.x != c[0] || triggerParams.y != c[1]) {
            triggerParams.x = c[0];
            triggerParams.y = c[1];
            try { wm.updateViewLayout(triggerRoot, triggerParams); } catch (Throwable ignored) {}
        }
    }

    public void show(String text, boolean loading, QuizPrefs.Snapshot prefs, Actions a) {
        this.actions = a;
        this.alpha = prefs.overlayAlpha;
        this.autoDismissSeconds = prefs.autoDismissSeconds;
        this.cardButtonTextSp = TriggerStyle.clampCardText(prefs.cardButtonTextSp);
        main.post(() -> {
            cancelAutoDismiss();
            refreshGeometry();          // R12
            showingLoading = loading;
            boolean justBuilt = root == null;
            if (justBuilt) buildWindow();
            // Live opacity: the user's slider must change the REAL card too.
            if (root != null) root.setBackground(Ui.answerCardSurface(context, alpha));
            if (permissionButton != null) {
                permissionButton.setVisibility(canDraw() ? View.GONE : View.VISIBLE);
            }
            if (body != null) body.setText(text);
            if (title != null) title.setText(loading ? "正在作答…" : "答案");
            renderSources();
            fitBodyHeight();
            if (justBuilt && root != null) Motion.popIn(root, 0);
            if (triggerEnabled) liftTriggerAboveCard();
            if (!loading) scheduleAutoDismiss(false);
            else startLoadingWatchdog();
        });
    }

    public void update(String text, boolean loading) {
        main.post(() -> {
            // F: root == null means the card was closed or this instance was
            // retired by rebuildOverlay(). QuizController.currentCard() always
            // writes to the CURRENT instance, so caching a stale result here
            // would only leak it into the NEXT answer -- drop it deliberately.
            if (root == null) return;
            showingLoading = loading;
            if (body != null) body.setText(text);
            if (title != null) title.setText(loading ? "正在作答…" : "答案");
            renderSources();
            fitBodyHeight();
            if (triggerEnabled) liftTriggerAboveCard();
            if (!loading) scheduleAutoDismiss(false);
            else startLoadingWatchdog();
        });
    }

    public void hide() {
        main.post(() -> {
            cancelAutoDismiss();
            showingLoading = false;
            if (loadingWatchdog != null) {
                main.removeCallbacks(loadingWatchdog);
                loadingWatchdog = null;
            }
            resetTriggerPosition();
            if (root != null) {
                try { wm.removeViewImmediate(root); } catch (Throwable ignored) {}
            }
            root = null;
            params = null;
            scroller = null;
            body = null;
            title = null;
            permissionButton = null;
            sourcesRow = null;
            sources = "";
        });
    }

    private int dp(int v) {
        return (int) (v * context.getResources().getDisplayMetrics().density);
    }

    private int navigationBarHeight() {
        int id = context.getResources().getIdentifier("navigation_bar_height", "dimen", "android");
        return id > 0 ? context.getResources().getDimensionPixelSize(id) : dp(48);
    }

    private TextView button(String label, Runnable onClick) {
        TextView t = new TextView(context);
        t.setText(label);
        t.setTextColor(Ui.color(context, R.color.accent));
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, cardButtonTextSp);
        t.setPadding(dp(10), dp(5), dp(10), dp(5));
        t.setBackgroundResource(R.drawable.bg_chip);
        t.setOnClickListener(v -> onClick.run());
        return t;
    }

    private View.OnTouchListener dragListener() {
        return new View.OnTouchListener() {
            int startX, startY;
            float touchX, touchY;

            @Override
            public boolean onTouch(View v, MotionEvent e) {
                if (params == null) return false;
                switch (e.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN:
                        startX = params.x;
                        startY = params.y;
                        touchX = e.getRawX();
                        touchY = e.getRawY();
                        return true;
                    case MotionEvent.ACTION_MOVE: {
                        int dx = (int) (e.getRawX() - touchX);
                        int dy = (int) (e.getRawY() - touchY);
                        android.util.DisplayMetrics dm =
                                context.getResources().getDisplayMetrics();
                        int w = params.width > 0 ? params.width : cardWidth;
                        int h = root != null && root.getHeight() > 0
                                ? root.getHeight() : dp(200);
                        // R11: the card used hand-written bounds while the
                        // trigger used TriggerGeometry. One helper for both.
                        params.x = TriggerGeometry.clampCenterX(startX + dx,
                                dm.widthPixels, w, dp(8));
                        // BOTTOM gravity: dragging UP grows y.
                        int nextY = anchoredBottom ? startY - dy : startY + dy;
                        params.y = TriggerGeometry.clampY(nextY,
                                dm.heightPixels, h, dp(8));
                        try { wm.updateViewLayout(root, params); } catch (Throwable ignored) {}
                        return true;
                    }
                    case MotionEvent.ACTION_UP:
                    case MotionEvent.ACTION_CANCEL:
                        return true;
                    default:
                        return false;
                }
            }
        };
    }

    private void buildWindow() {
        int margin = dp(12);
        int screenW = context.getResources().getDisplayMetrics().widthPixels;
        screenH = context.getResources().getDisplayMetrics().heightPixels;
        cardWidth = Math.min(screenW - margin * 2, dp(520));
        maxBodyHeight = (int) (screenH * 0.38f);

        // .answer: WHITE surface, dark ink, brand-coloured answer title and
        // .sources chips. Same tokens as the appearance-page preview stage.
        LinearLayout card = new LinearLayout(context);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(Ui.answerCardSurface(context, alpha));
        int padH = Ui.dimen(context, R.dimen.answer_pad_h);
        int padV = Ui.dimen(context, R.dimen.answer_pad_v);
        card.setPadding(padH, padV, padH, padV);
        card.setElevation(Ui.dimen(context, R.dimen.answer_elevation));

        TextView titleView = new TextView(context);
        titleView.setText("答案");
        titleView.setTextColor(Ui.color(context, R.color.answer_title));
        titleView.setTextSize(Ui.sp(context, R.dimen.text_label));
        titleView.setTypeface(titleView.getTypeface(), android.graphics.Typeface.BOLD);
        titleView.setPadding(0, 0, 0, Ui.dimen(context, R.dimen.space_1));
        titleView.setOnTouchListener(dragListener());
        card.addView(titleView, new LinearLayout.LayoutParams(MATCH, WRAP));

        ScrollView scroll = new ScrollView(context);
        scroll.setLayoutParams(new LinearLayout.LayoutParams(MATCH, WRAP));
        scroll.setVerticalScrollBarEnabled(true);
        TextView bodyView = new TextView(context);
        bodyView.setTextColor(Ui.color(context, R.color.answer_text));
        bodyView.setTextSize(Ui.sp(context, R.dimen.answer_body_size));
        bodyView.setLineSpacing(Ui.dimen(context, R.dimen.badge_pad_v), 1f);
        scroll.addView(bodyView, new LinearLayout.LayoutParams(MATCH, WRAP));
        card.addView(scroll);

        sourcesRow = new LinearLayout(context);
        sourcesRow.setOrientation(LinearLayout.HORIZONTAL);
        sourcesRow.setPadding(0, Ui.dimen(context, R.dimen.space_1), 0,
                Ui.dimen(context, R.dimen.space_1));
        card.addView(sourcesRow, new LinearLayout.LayoutParams(MATCH, WRAP));
        renderSources();

        LinearLayout row = new LinearLayout(context);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(0, Ui.dimen(context, R.dimen.space_1), 0, 0);
        row.addView(button("复制", () -> { if (actions != null) actions.onCopy(currentText()); }));
        row.addView(button("重答", () -> { if (actions != null) actions.onRetry(); }));
        row.addView(button("历史", () -> { if (actions != null) actions.onHistory(); }));
        View spacer = new View(context);
        spacer.setLayoutParams(new LinearLayout.LayoutParams(0, 1, 1f));
        row.addView(spacer);
        TextView perm = button("去授权", () -> { if (actions != null) actions.onPermission(); });
        row.addView(perm);
        row.addView(button("设置", () -> { if (actions != null) actions.onSettings(); }));
        row.addView(button("停用", () -> { if (actions != null) actions.onToggle(); }));
        row.addView(button("×", () -> { if (actions != null) actions.onClose(); }));
        card.addView(row, new LinearLayout.LayoutParams(MATCH, WRAP));

        WindowManager.LayoutParams lp = new WindowManager.LayoutParams(
                cardWidth,
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
                PixelFormat.TRANSLUCENT);
        // Bottom-centered: keeps the foreground app's top area (the question itself) clear.
        // Because the card is WRAP_CONTENT tall and anchored at the bottom, a longer answer
        // grows upward instead of covering the navigation bar.
        lp.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL;
        anchoredBottom = true;
        lp.x = 0;
        lp.y = navigationBarHeight() + dp(12);

        try {
            Ui.normalizeTextMetrics(card);
            wm.addView(card, lp);
            root = card;
            params = lp;
            title = titleView;
            scroller = scroll;
            body = bodyView;
            permissionButton = perm;
        } catch (Throwable t) {
            toast("悬浮窗添加失败：请检查「显示在其他应用上层」权限");
        }
    }

    /** Keeps the card small for short answers and scrollable for long ones. */
    private void fitBodyHeight() {
        if (scroller == null || body == null) return;
        int widthSpec = View.MeasureSpec.makeMeasureSpec(
                Math.max(cardWidth - dp(28), dp(120)), View.MeasureSpec.EXACTLY);
        body.measure(widthSpec, View.MeasureSpec.UNSPECIFIED);
        int wanted = body.getMeasuredHeight() + dp(4);
        int height = Math.max(dp(48), Math.min(wanted, Math.max(maxBodyHeight, dp(48))));
        LinearLayout.LayoutParams lp = (LinearLayout.LayoutParams) scroller.getLayoutParams();
        if (lp.height != height) {
            lp.height = height;
            scroller.setLayoutParams(lp);
        }
    }

    /** F: a request can hang or its result can be lost. Never leave the card
        stuck in the non-dismissing "正在作答…" state forever. */
    private void startLoadingWatchdog() {
        if (loadingWatchdog != null) main.removeCallbacks(loadingWatchdog);
        loadingWatchdog = () -> {
            loadingWatchdog = null;
            if (!showingLoading) return;
            showingLoading = false;
            if (title != null) title.setText("答案");
            if (body != null) body.setText("请求未完成，请重试或检查网络与模型配置。");
            // Even with "常驻" selected, an unfinished request must not pin a
            // loading card over the foreground app indefinitely.
            if (autoDismissSeconds > 0) scheduleAutoDismiss(false);
        };
        main.postDelayed(loadingWatchdog, 95_000L);
    }

    private void scheduleAutoDismiss(boolean loading) {
        cancelAutoDismiss();
        if (loadingWatchdog != null && !loading) {
            main.removeCallbacks(loadingWatchdog);
            loadingWatchdog = null;
        }
        if (loading || autoDismissSeconds <= 0) return;
        autoDismiss = this::hide;
        main.postDelayed(autoDismiss, autoDismissSeconds * 1000L);
    }

    private void cancelAutoDismiss() {
        if (autoDismiss != null) main.removeCallbacks(autoDismiss);
        autoDismiss = null;
    }
}
