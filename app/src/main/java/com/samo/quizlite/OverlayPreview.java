package com.samo.quizlite;

import android.content.Context;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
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
 * What-you-see-is-what-you-get preview for the answer card, in two forms:
 *
 *  1. Embedded preview inside the Settings card -- always available, no permission needed.
 *     Alpha / auto-dismiss / answer length update it live while the user edits the values.
 *  2. A real TYPE_APPLICATION_OVERLAY window ("查看真实悬浮效果") -- same colour, same
 *     bottom anchoring, same drag behaviour, same auto-dismiss, plus a demo trigger button
 *     that lifts above the card exactly like the real one. Needs the overlay permission.
 *
 * Both cards are built by createCard() so the preview can never drift from QuizOverlay's
 * look (same argb(alpha,16,18,26), 16dp corners, 13sp title, 14sp body, button row).
 * Zero dependencies, pure platform widgets.
 */
public final class OverlayPreview {

    /** Snapshot of the four trigger-button knobs + card button text size. Shared by the
     *  settings preview (form values) and QuizOverlay (saved values). */
    public static final class Style {
        public int sizeDp = TriggerStyle.SIZE_DEFAULT;
        public String shape = TriggerStyle.SHAPE_CIRCLE;
        public String colorMode = TriggerStyle.COLOR_BRAND;
        public int alpha = TriggerStyle.ALPHA_DEFAULT;
        public int cardTextSp = TriggerStyle.CARD_TEXT_DEFAULT;

        public static Style from(QuizPrefs.Snapshot s) {
            Style t = new Style();
            t.sizeDp = s.triggerSizeDp;
            t.shape = s.triggerShape;
            t.colorMode = s.triggerColorMode;
            t.alpha = s.triggerAlpha;
            t.cardTextSp = s.cardButtonTextSp;
            return t;
        }

        public String key() {
            return TriggerStyle.key(sizeDp, shape, colorMode, alpha) + "|" + cardTextSp;
        }
    }

    private static final int MATCH = LinearLayout.LayoutParams.MATCH_PARENT;
    private static final int WRAP = LinearLayout.LayoutParams.WRAP_CONTENT;

    private final Context ctx;
    private final WindowManager wm;
    private final Handler main = new Handler(Looper.getMainLooper());

    private LinearLayout card;
    private WindowManager.LayoutParams cardParams;
    private ScrollView scroller;
    private TextView body;
    private View trigger;
    private WindowManager.LayoutParams triggerParams;
    private int triggerDefaultY = -1;
    private Runnable dismissTask;
    private Runnable onGone;
    private boolean longText = false;
    private int screenH;
    private Style style;

    public OverlayPreview(Context context) {
        ctx = context.getApplicationContext();
        wm = (WindowManager) ctx.getSystemService(Context.WINDOW_SERVICE);
    }

    public boolean canDraw() {
        return Build.VERSION.SDK_INT < Build.VERSION_CODES.M || Settings.canDrawOverlays(ctx);
    }

    private int dp(int v) {
        return (int) (v * ctx.getResources().getDisplayMetrics().density);
    }

    private int navBar() {
        int id = ctx.getResources().getIdentifier("navigation_bar_height", "dimen", "android");
        return id > 0 ? ctx.getResources().getDimensionPixelSize(id) : dp(48);
    }

    private static GradientDrawable rounded(int color, int radiusDp, Context c) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius((int) (radiusDp * c.getResources().getDisplayMetrics().density));
        d.setStroke((int) (1 * c.getResources().getDisplayMetrics().density),
                Color.argb(0x55, 255, 255, 255));
        return d;
    }

    private static int cardColor(int alpha) {
        return Color.argb(OverlayStyle.clampAlpha(alpha), 16, 18, 26);
    }

    private static TextView button(Context c, String label, Runnable onClick, boolean enabled,
                                   int textSp) {
        TextView t = new TextView(c);
        t.setText(label);
        t.setTextColor(Color.argb(enabled ? 0xEE : 0x99, 255, 255, 255));
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, TriggerStyle.clampCardText(textSp));
        int p = (int) (10 * c.getResources().getDisplayMetrics().density);
        int q = (int) (5 * c.getResources().getDisplayMetrics().density);
        t.setPadding(p, q, p, q);
        t.setBackground(rounded(Color.argb(0x33, 255, 255, 255), 10, c));
        t.setEnabled(enabled);
        if (enabled && onClick != null) t.setOnClickListener(v -> onClick.run());
        return t;
    }

    /**
     * The ONE place the round "答" button is drawn. QuizOverlay (real persistent button)
     * and OverlayPreview (embedded + real demo) both call this, so a size / shape / colour
     * change can never look different in the preview.
     */
    public static TextView createTrigger(Context c, Style style, int brandRgb,
                                         Runnable onClick) {
        int size = (int) (TriggerStyle.clampSize(style.sizeDp)
                * c.getResources().getDisplayMetrics().density);
        int alpha = TriggerStyle.clampAlpha(style.alpha);
        int fill = TriggerStyle.argb(style.colorMode, brandRgb, alpha);

        GradientDrawable bg = new GradientDrawable();
        if (TriggerStyle.SHAPE_ROUNDED.equals(TriggerStyle.normaliseShape(style.shape))) {
            bg.setShape(GradientDrawable.RECTANGLE);
            bg.setCornerRadius(size * 0.28f);
        } else {
            bg.setShape(GradientDrawable.OVAL);
        }
        bg.setColor(fill);
        bg.setStroke((int) (2 * c.getResources().getDisplayMetrics().density),
                Color.argb(0xDD, 0xFF, 0xFF, 0xFF));

        TextView b = new TextView(c);
        b.setText("答");
        b.setTextColor(Color.WHITE);
        int textSp = Math.round(18f * TriggerStyle.clampSize(style.sizeDp)
                / TriggerStyle.SIZE_DEFAULT);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, Math.max(13, Math.min(textSp, 26)));
        b.setGravity(Gravity.CENTER);
        b.setBackground(bg);
        b.setElevation(6 * c.getResources().getDisplayMetrics().density);
        b.setShadowLayer(3, 0, 2, Color.argb(0x88, 0, 0, 0));
        b.setContentDescription("立即答题");
        if (onClick != null) b.setOnClickListener(v -> onClick.run());
        return b;
    }

    /** Live-update an existing trigger view (background / text size) without rebuilding it. */
    public static void applyTriggerStyle(TextView b, Style style, int brandRgb) {
        if (b == null) return;
        Context c = b.getContext();
        int size = (int) (TriggerStyle.clampSize(style.sizeDp)
                * c.getResources().getDisplayMetrics().density);
        GradientDrawable bg = new GradientDrawable();
        if (TriggerStyle.SHAPE_ROUNDED.equals(TriggerStyle.normaliseShape(style.shape))) {
            bg.setShape(GradientDrawable.RECTANGLE);
            bg.setCornerRadius(size * 0.28f);
        } else {
            bg.setShape(GradientDrawable.OVAL);
        }
        bg.setColor(TriggerStyle.argb(style.colorMode, brandRgb, style.alpha));
        bg.setStroke((int) (2 * c.getResources().getDisplayMetrics().density),
                Color.argb(0xDD, 0xFF, 0xFF, 0xFF));
        b.setBackground(bg);
        int textSp = Math.round(18f * TriggerStyle.clampSize(style.sizeDp)
                / TriggerStyle.SIZE_DEFAULT);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, Math.max(13, Math.min(textSp, 26)));
    }

    /**
     * Build the card view shared by both preview modes.
     *
     * @param interactive false = embedded (buttons are illustrations); true = real window
     * @param onToggle    switches short/long sample answer (interactive only)
     * @param onClose     closes the real preview (interactive only)
     */
    public static LinearLayout createCard(Context c, int alpha, String titleText,
                                          String hintText, String bodyText,
                                          boolean interactive,
                                          Runnable onToggle, Runnable onClose,
                                          View.OnTouchListener drag, int buttonTextSp) {
        float density = c.getResources().getDisplayMetrics().density;
        int dp14 = (int) (14 * density), dp10 = (int) (10 * density);
        int dp8 = (int) (8 * density);

        LinearLayout card = new LinearLayout(c);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(rounded(cardColor(alpha), 16, c));
        card.setPadding(dp14, dp10, dp14, dp8);
        card.setElevation(8 * density);

        TextView title = new TextView(c);
        title.setText(titleText);
        title.setTextColor(Color.WHITE);
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        title.setShadowLayer(2, 0, 1, Color.BLACK);
        title.setPadding(0, 0, 0, (int) (2 * density));
        if (drag != null) title.setOnTouchListener(drag);
        card.addView(title, new LinearLayout.LayoutParams(MATCH, WRAP));

        TextView hint = new TextView(c);
        hint.setText(hintText);
        hint.setTextColor(Color.argb(0xB0, 255, 255, 255));
        hint.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        hint.setPadding(0, 0, 0, (int) (6 * density));
        card.addView(hint, new LinearLayout.LayoutParams(MATCH, WRAP));

        ScrollView scroll = new ScrollView(c);
        scroll.setLayoutParams(new LinearLayout.LayoutParams(MATCH, (int) (72 * density)));
        scroll.setVerticalScrollBarEnabled(true);
        TextView bodyView = new TextView(c);
        bodyView.setText(bodyText);
        bodyView.setTextColor(Color.argb(0xF5, 255, 255, 255));
        bodyView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        bodyView.setShadowLayer(1.5f, 0, 1, Color.BLACK);
        bodyView.setLineSpacing(3 * density, 1f);
        scroll.addView(bodyView, new LinearLayout.LayoutParams(MATCH, WRAP));
        card.addView(scroll);

        LinearLayout row = new LinearLayout(c);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(0, dp8, 0, 0);
        // Same button row as the real answer card, plus a length switch in the real preview.
        int ts = TriggerStyle.clampCardText(buttonTextSp);
        row.addView(button(c, "复制", null, interactive, ts));
        row.addView(button(c, "重答", null, interactive, ts));
        row.addView(button(c, "历史", null, interactive, ts));
        if (interactive) {
            row.addView(button(c, "短/长", onToggle, true, ts));
            row.addView(button(c, "关闭预览", onClose, true, ts));
        } else {
            row.addView(button(c, "设置", null, false, ts));
        }
        View spacer = new View(c);
        spacer.setLayoutParams(new LinearLayout.LayoutParams(0, 1, 1f));
        row.addView(spacer);
        row.addView(button(c, "×", interactive ? onClose : null, interactive, ts));
        card.addView(row, new LinearLayout.LayoutParams(MATCH, WRAP));

        return card;
    }

    /** Change the card background without rebuilding the window (live alpha slider). */
    public static void applyAlpha(View card, int alpha) {
        if (card == null) return;
        Context c = card.getContext();
        card.setBackground(rounded(cardColor(alpha), 16, c));
    }

    // ---------------------------------------------------------------- embedded preview

    /** Embedded card: no permission, no window, just a View for the settings page. */
    public static LinearLayout buildEmbedded(Context c, int alpha, int seconds,
                                             boolean longText, int buttonTextSp) {
        return createCard(c, alpha,
                OverlayStyle.CARD_TITLE_PREVIEW,
                OverlayStyle.dismissLabel(seconds) + " · 按钮为示意，正式答题时可点",
                OverlayStyle.sampleAnswer(longText),
                false, null, null, null, buttonTextSp);
    }

    // ---------------------------------------------------------------- real overlay preview

    public void show(int alpha, int seconds, boolean longText, Style style, Runnable onGone) {
        // Hide any previous window FIRST; hide() consumes the old onGone callback.
        hide();
        this.onGone = onGone;
        this.longText = longText;
        this.style = style == null ? new Style() : style;
        if (!canDraw()) return;

        int margin = dp(12);
        int screenW = ctx.getResources().getDisplayMetrics().widthPixels;
        screenH = ctx.getResources().getDisplayMetrics().heightPixels;
        int width = Math.min(screenW - margin * 2, dp(520));

        View.OnTouchListener drag = dragListener();
        card = createCard(ctx, alpha,
                OverlayStyle.CARD_TITLE_PREVIEW,
                OverlayStyle.dismissLabel(seconds) + " · 拖动标题栏可移动",
                OverlayStyle.sampleAnswer(longText),
                true,
                () -> toggleLength(seconds),
                this::hide,
                drag,
                style.cardTextSp);

        // Locate the body/scroller by position: title(0), hint(1), scroll(2), row(3).
        scroller = (ScrollView) card.getChildAt(2);
        body = (TextView) scroller.getChildAt(0);
        fitBody(width);

        WindowManager.LayoutParams lp = new WindowManager.LayoutParams(
                width, WRAP,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
                PixelFormat.TRANSLUCENT);
        lp.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL;
        lp.x = 0;
        lp.y = navBar() + dp(12);
        try {
            wm.addView(card, lp);
            cardParams = lp;
        } catch (Throwable t) {
            toast("悬浮预览添加失败：请检查「显示在其他应用上层」权限");
            card = null;
            return;
        }

        buildTrigger();
        liftTriggerAboveCard();
        Motion.popIn(card, 0);
        scheduleDismiss(seconds);
    }

    private void toggleLength(int seconds) {
        longText = !longText;
        if (body != null) {
            body.setText(OverlayStyle.sampleAnswer(longText));
            fitBody(cardParams == null ? dp(520) : cardParams.width);
        }
        Toast.makeText(ctx, longText ? "已切换成长答案（卡片向上生长 / 内部滚动）"
                : "已切换成短答案", Toast.LENGTH_SHORT).show();
        liftTriggerAboveCard();
        scheduleDismiss(seconds);
    }

    private void buildTrigger() {
        int sizePx = (int) (TriggerStyle.clampSize(style.sizeDp)
                * ctx.getResources().getDisplayMetrics().density);
        int brand = ThemeColors.resolve(ctx).center;

        TextView b = createTrigger(ctx, style, brand,
                () -> toast("这是预览：正式答题时点它会读取前台界面"));
        b.setContentDescription("预览用的触发按钮示意");

        triggerDefaultY = navBar() + dp(12);
        WindowManager.LayoutParams lp = new WindowManager.LayoutParams(
                sizePx, sizePx,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
                PixelFormat.TRANSLUCENT);
        lp.gravity = Gravity.BOTTOM | Gravity.END;
        lp.x = dp(12);
        lp.y = triggerDefaultY;
        try {
            wm.addView(b, lp);
            trigger = b;
            triggerParams = lp;
        } catch (Throwable ignored) {}
    }

    /** Exact same avoidance as QuizOverlay: the round button sits above the card. */
    private void liftTriggerAboveCard() {
        if (trigger == null || card == null || triggerParams == null || cardParams == null) return;
        card.post(() -> {
            if (trigger == null || card == null || triggerParams == null) return;
            int h = card.getHeight();
            if (h <= 0) h = card.getMeasuredHeight();
            int target = cardParams.y + h + dp(8);
            if (triggerParams.y != target) {
                triggerParams.y = target;
                try { wm.updateViewLayout(trigger, triggerParams); } catch (Throwable ignored) {}
            }
        });
    }

    private View.OnTouchListener dragListener() {
        return new View.OnTouchListener() {
            int startY;
            float touchY;

            @Override public boolean onTouch(View v, MotionEvent e) {
                if (cardParams == null || card == null) return false;
                switch (e.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN:
                        startY = cardParams.y;
                        touchY = e.getRawY();
                        return true;
                    case MotionEvent.ACTION_MOVE:
                        // BOTTOM gravity: y is the distance from the bottom edge.
                        int dy = (int) (e.getRawY() - touchY);
                        int next = startY - dy;
                        cardParams.y = Math.max(dp(8),
                                Math.min(next, Math.max(screenH - dp(100), dp(8))));
                        try { wm.updateViewLayout(card, cardParams); } catch (Throwable ignored) {}
                        liftTriggerAboveCard();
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

    private void fitBody(int width) {
        if (scroller == null || body == null) return;
        int spec = View.MeasureSpec.makeMeasureSpec(
                Math.max(width - dp(28), dp(120)), View.MeasureSpec.EXACTLY);
        body.measure(spec, View.MeasureSpec.UNSPECIFIED);
        int max = (int) (screenH * 0.38f);
        int wanted = body.getMeasuredHeight() + dp(4);
        int h = Math.max(dp(48), Math.min(wanted, Math.max(max, dp(48))));
        LinearLayout.LayoutParams lp = (LinearLayout.LayoutParams) scroller.getLayoutParams();
        if (lp.height != h) { lp.height = h; scroller.setLayoutParams(lp); }
    }

    /** Live update from the alpha slider while the real preview is open. */
    public void updateAlpha(int alpha) {
        if (card == null) return;
        applyAlpha(card, alpha);
    }

    /** Live update from the trigger-style controls while the real preview is open. */
    public void updateStyle(Style s) {
        this.style = s;
        if (trigger instanceof TextView) {
            int brand = ThemeColors.resolve(ctx).center;
            applyTriggerStyle((TextView) trigger, s, brand);
            int px = (int) (TriggerStyle.clampSize(s.sizeDp)
                    * ctx.getResources().getDisplayMetrics().density);
            if (triggerParams != null && (triggerParams.width != px || triggerParams.height != px)) {
                triggerParams.width = px;
                triggerParams.height = px;
                try { wm.updateViewLayout(trigger, triggerParams); } catch (Throwable ignored) {}
            }
            liftTriggerAboveCard();
        }
        // Card action buttons: change text size in place, no window rebuild needed.
        if (card != null && card.getChildCount() >= 4 && card.getChildAt(3) instanceof LinearLayout) {
            LinearLayout row = (LinearLayout) card.getChildAt(3);
            int ts = TriggerStyle.clampCardText(s.cardTextSp);
            for (int i = 0; i < row.getChildCount(); i++) {
                View v = row.getChildAt(i);
                if (v instanceof TextView) ((TextView) v).setTextSize(TypedValue.COMPLEX_UNIT_SP, ts);
            }
        }
    }

    private void scheduleDismiss(int seconds) {
        cancelDismiss();
        if (seconds <= 0) return;
        dismissTask = this::hide;
        main.postDelayed(dismissTask, seconds * 1000L);
    }

    private void cancelDismiss() {
        if (dismissTask != null) main.removeCallbacks(dismissTask);
        dismissTask = null;
    }

    public boolean isShowing() { return card != null; }

    public void hide() {
        cancelDismiss();
        if (trigger != null) {
            try { wm.removeViewImmediate(trigger); } catch (Throwable ignored) {}
        }
        if (card != null) {
            try { wm.removeViewImmediate(card); } catch (Throwable ignored) {}
        }
        trigger = null;
        triggerParams = null;
        card = null;
        cardParams = null;
        scroller = null;
        body = null;
        if (onGone != null) {
            Runnable r = onGone;
            onGone = null;
            main.post(r);
        }
    }

    private void toast(String s) {
        Toast.makeText(ctx, s, Toast.LENGTH_LONG).show();
    }
}
