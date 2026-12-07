package com.samo.quizlite;

import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

/**
 * A small translucent card pinned near the top of the screen.
 *
 * It deliberately does NOT cover the whole UI: capped width, capped body height,
 * FLAG_NOT_FOCUSABLE (no keyboard steal) and FLAG_NOT_TOUCH_MODAL (taps outside still
 * reach the app underneath).
 */
public class QuizOverlay {
    public interface Actions {
        void onCopy(String text);
        void onRetry();
        void onClose();
        void onToggle();
        void onSettings();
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
    private TextView permissionButton;
    private Actions actions;
    private Runnable autoDismiss;
    private int alpha = 0xD9;
    private int autoDismissSeconds = 20;
    private int maxBodyHeight;
    private int cardWidth;
    private int screenH;
    private boolean anchoredBottom = true;

    public QuizOverlay(Context context) {
        this.context = context.getApplicationContext();
        this.wm = (WindowManager) this.context.getSystemService(Context.WINDOW_SERVICE);
    }

    public boolean canDraw() {
        return Build.VERSION.SDK_INT < Build.VERSION_CODES.M || Settings.canDrawOverlays(context);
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

    public String currentText() {
        return body == null ? "" : body.getText().toString();
    }

    public void toast(String message) {
        main.post(() -> Toast.makeText(context, message, Toast.LENGTH_LONG).show());
    }

    public void show(String text, boolean loading, QuizPrefs.Snapshot prefs, Actions a) {
        this.actions = a;
        this.alpha = prefs.overlayAlpha;
        this.autoDismissSeconds = prefs.autoDismissSeconds;
        main.post(() -> {
            cancelAutoDismiss();
            if (root == null) buildWindow();
            if (permissionButton != null) {
                permissionButton.setVisibility(canDraw() ? View.GONE : View.VISIBLE);
            }
            if (body != null) body.setText(text);
            if (title != null) title.setText(loading ? "轻答 · 答题中…" : "轻答 · 答题模式");
            fitBodyHeight();
            scheduleAutoDismiss(loading);
        });
    }

    public void update(String text, boolean loading) {
        main.post(() -> {
            if (root == null) return;
            if (body != null) body.setText(text);
            if (title != null) title.setText(loading ? "轻答 · 答题中…" : "轻答 · 答题模式");
            fitBodyHeight();
            scheduleAutoDismiss(loading);
        });
    }

    public void hide() {
        main.post(() -> {
            cancelAutoDismiss();
            if (root != null) {
                try { wm.removeViewImmediate(root); } catch (Throwable ignored) {}
            }
            root = null;
            params = null;
            scroller = null;
            body = null;
            title = null;
            permissionButton = null;
        });
    }

    private int dp(int v) {
        return (int) (v * context.getResources().getDisplayMetrics().density);
    }

    private int navigationBarHeight() {
        int id = context.getResources().getIdentifier("navigation_bar_height", "dimen", "android");
        return id > 0 ? context.getResources().getDimensionPixelSize(id) : dp(48);
    }

    private GradientDrawable rounded(int color, int radiusDp) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(dp(radiusDp));
        d.setStroke(dp(1), Color.argb(0x55, 255, 255, 255));
        return d;
    }

    private TextView button(String label, Runnable onClick) {
        TextView t = new TextView(context);
        t.setText(label);
        t.setTextColor(Color.argb(0xEE, 255, 255, 255));
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        t.setPadding(dp(10), dp(5), dp(10), dp(5));
        t.setBackground(rounded(Color.argb(0x33, 255, 255, 255), 10));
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
                    case MotionEvent.ACTION_MOVE:
                        params.x = startX + (int) (e.getRawX() - touchX);
                        // With BOTTOM gravity, params.y is the distance from the bottom edge:
                        // drag the finger UP (rawY decreases) and the card must move UP, i.e. y grows.
                        int dy = (int) (e.getRawY() - touchY);
                        int nextY = anchoredBottom ? startY - dy : startY + dy;
                        params.y = Math.max(dp(8), Math.min(nextY, Math.max(screenH - dp(100), dp(8))));
                        try { wm.updateViewLayout(root, params); } catch (Throwable ignored) {}
                        return true;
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

        LinearLayout card = new LinearLayout(context);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(rounded(Color.argb(alpha, 16, 18, 26), 16));
        card.setPadding(dp(14), dp(10), dp(14), dp(8));
        card.setElevation(dp(8));

        TextView titleView = new TextView(context);
        titleView.setText("轻答 · 答题模式");
        titleView.setTextColor(Color.WHITE);
        titleView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        titleView.setShadowLayer(2, 0, 1, Color.BLACK);
        titleView.setPadding(0, 0, 0, dp(8));
        titleView.setOnTouchListener(dragListener());
        card.addView(titleView, new LinearLayout.LayoutParams(MATCH, WRAP));

        ScrollView scroll = new ScrollView(context);
        scroll.setLayoutParams(new LinearLayout.LayoutParams(MATCH, dp(56)));
        scroll.setVerticalScrollBarEnabled(true);
        TextView bodyView = new TextView(context);
        bodyView.setTextColor(Color.argb(0xF5, 255, 255, 255));
        bodyView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        bodyView.setShadowLayer(1.5f, 0, 1, Color.BLACK);
        bodyView.setLineSpacing(dp(3), 1f);
        scroll.addView(bodyView, new LinearLayout.LayoutParams(MATCH, WRAP));
        card.addView(scroll);

        LinearLayout row = new LinearLayout(context);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(0, dp(8), 0, 0);
        row.addView(button("复制", () -> { if (actions != null) actions.onCopy(currentText()); }));
        row.addView(button("重答", () -> { if (actions != null) actions.onRetry(); }));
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

    private void scheduleAutoDismiss(boolean loading) {
        cancelAutoDismiss();
        if (loading || autoDismissSeconds <= 0) return;
        autoDismiss = this::hide;
        main.postDelayed(autoDismiss, autoDismissSeconds * 1000L);
    }

    private void cancelAutoDismiss() {
        if (autoDismiss != null) main.removeCallbacks(autoDismiss);
        autoDismiss = null;
    }
}
