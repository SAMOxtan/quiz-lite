package com.samo.quizlite;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.View;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** The settings screen. All chrome is platform-only: no Material Components dependency. */
public class MainActivity extends Activity {
    private final ExecutorService network = Executors.newSingleThreadExecutor();

    private QuizPrefs prefs;
    private Spinner preset;
    private EditText baseUrl, apiKey, model, systemPrompt, timeout, maxChars, alpha, autoDismiss;
    private EditText knowledgeMaxChars;
    private CheckBox fullEndpoint, showKey, enabled, volumeTrigger, volumeUp, floatingTrigger;
    private CheckBox knowledgeEnabled, ragFallbackWholeLibrary;
    private TextView result, status, accentText;
    private TextView[] navButtons;
    private View[] groupViews;
    private int currentGroup = 0;
    private TextView knowledgeStatus;
    private boolean spinnerReady = false;

    // Live answer-card style preview
    private SeekBar alphaSeek;
    private TextView alphaPercent, previewLength, previewDismissLabel;
    private Button previewFloat;
    private LinearLayout previewHost;
    private OverlayPreview overlayPreview;
    private boolean previewLong = false;

    // Multiple LLM profiles
    private Spinner profileSpinner;
    private TextView profileNew, profileRename, profileDelete, profileHint;
    private boolean profileSpinnerReady = false;
    private String editingProfileId = "";

    // Model list fetching
    private TextView fetchModels, modelsHint;

    // Trigger-button appearance
    private SeekBar triggerSizeSeek, triggerAlphaSeek, cardTextSeek;
    private TextView triggerSizeLabel, triggerAlphaLabel, cardTextLabel;
    private TextView triggerShape, triggerColorLabel;
    private LinearLayout triggerColors;
    // Layout declares <FrameLayout>; addView() uses FrameLayout.LayoutParams.
    // Declaring this as LinearLayout caused ClassCastException at startup.
    private FrameLayout triggerPreviewHost;
    private String triggerShapeMode = TriggerStyle.SHAPE_CIRCLE;
    private String triggerColorMode = TriggerStyle.COLOR_BRAND;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        // 1) A previous crash means the full UI is unsafe on this device. Show
        //    a programmatic, dependency-free screen with the full stack trace.
        String previous = CrashLog.readIfCurrent(this);
        if (previous != null) {
            CrashLog.showSafeScreen(this, "检测到上次启动崩溃", previous);
            return;
        }

        // 2) Even layout inflation can fail on a compatibility layer (bad
        //    theme attribute, vector drawable, missing style). Catch it.
        boolean layoutOk;
        try {
            setContentView(R.layout.activity_main);
            layoutOk = true;
        } catch (Throwable t) {
            CrashLog.record(this, t);
            layoutOk = false;
        }
        if (!layoutOk) {
            CrashLog.showSafeScreen(this, "主界面布局加载失败", CrashLog.readIfCurrent(this));
            return;
        }

        // 3) Isolate every non-essential startup step. Any Throwable is
        //    recorded and surfaced on a safe screen instead of killing launch.
        try {
            setupFull();
        } catch (Throwable t) {
            CrashLog.record(this, t);
            CrashLog.showSafeScreen(this, "启动初始化失败", CrashLog.readIfCurrent(this));
        }
    }

    private void setupFull() {
        prefs = new QuizPrefs(this);

        preset = findViewById(R.id.preset);
        baseUrl = findViewById(R.id.base_url);
        apiKey = findViewById(R.id.api_key);
        model = findViewById(R.id.model);
        systemPrompt = findViewById(R.id.system_prompt);
        timeout = findViewById(R.id.timeout);
        maxChars = findViewById(R.id.max_chars);
        alpha = findViewById(R.id.alpha);
        autoDismiss = findViewById(R.id.auto_dismiss);
        knowledgeMaxChars = findViewById(R.id.knowledge_max_chars);
        fullEndpoint = findViewById(R.id.full_endpoint);
        showKey = findViewById(R.id.show_key);
        enabled = findViewById(R.id.enabled);
        volumeTrigger = findViewById(R.id.volume_trigger);
        volumeUp = findViewById(R.id.volume_up);
        floatingTrigger = findViewById(R.id.floating_trigger);
        knowledgeEnabled = findViewById(R.id.knowledge_enabled);
        ragFallbackWholeLibrary = findViewById(R.id.rag_fallback_whole_library);
        result = findViewById(R.id.result);
        status = findViewById(R.id.status);
        accentText = findViewById(R.id.accent_text);
        knowledgeStatus = findViewById(R.id.knowledge_status);
        alphaSeek = findViewById(R.id.alpha_seek);
        alphaPercent = findViewById(R.id.alpha_percent);
        previewLength = findViewById(R.id.preview_length);
        previewDismissLabel = findViewById(R.id.preview_dismiss_label);
        previewFloat = findViewById(R.id.preview_float);
        previewHost = findViewById(R.id.preview_host);

        profileSpinner = findViewById(R.id.profile_spinner);
        profileNew = findViewById(R.id.profile_new);
        profileRename = findViewById(R.id.profile_rename);
        profileDelete = findViewById(R.id.profile_delete);
        profileHint = findViewById(R.id.profile_hint);

        fetchModels = findViewById(R.id.fetch_models);
        modelsHint = findViewById(R.id.models_hint);
        triggerSizeSeek = findViewById(R.id.trigger_size_seek);
        triggerSizeLabel = findViewById(R.id.trigger_size_label);
        triggerAlphaSeek = findViewById(R.id.trigger_alpha_seek);
        triggerAlphaLabel = findViewById(R.id.trigger_alpha_label);
        cardTextSeek = findViewById(R.id.card_text_seek);
        cardTextLabel = findViewById(R.id.card_text_label);
        triggerShape = findViewById(R.id.trigger_shape);
        triggerColorLabel = findViewById(R.id.trigger_color_label);
        triggerColors = findViewById(R.id.trigger_colors);
        triggerPreviewHost = findViewById(R.id.trigger_preview_host);

        ThemeColors.apply(this, 0);          // full-bleed header has no corner radius
        applyEdgeToEdge();
        buildThemeDots();
        setupNav();
        animateCards();

        List<String> names = new ArrayList<>();
        for (String[] p : QuizPrefs.PRESETS) names.add(p[0]);
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this,
                android.R.layout.simple_spinner_item, names);
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        preset.setAdapter(adapter);
        preset.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(android.widget.AdapterView<?> parent, View view,
                                                 int position, long id) {
                if (!spinnerReady) return;
                String[] p = QuizPrefs.PRESETS[position];
                if (!p[1].isEmpty()) {
                    baseUrl.setText(p[1]);
                    model.setText(p[2]);
                    fullEndpoint.setChecked(false);
                }
            }
            @Override public void onNothingSelected(android.widget.AdapterView<?> parent) {}
        });

        load();
        spinnerReady = true;

        editingProfileId = prefs.activeProfileId();
        setupProfileSpinner();

        overlayPreview = new OverlayPreview(this);
        alphaSeek.setProgress(OverlayStyle.alphaToSeek(prefs.getOverlayAlpha()));
        triggerShapeMode = prefs.getTriggerShape();
        triggerColorMode = prefs.getTriggerColorMode();
        triggerSizeSeek.setProgress(TriggerStyle.sizeToSeek(prefs.getTriggerSizeDp()));
        triggerAlphaSeek.setProgress(TriggerStyle.alphaToSeek(prefs.getTriggerAlpha()));
        cardTextSeek.setProgress(cardTextToSeek(prefs.getCardButtonTextSp()));
        buildColorDots();
        setupPreview();

        fetchModels.setOnClickListener(v -> {
            Motion.press(v);
            fetchModels();
        });

        showKey.setOnCheckedChangeListener((button, checked) -> apiKey.setInputType(
                InputType.TYPE_CLASS_TEXT | (checked
                        ? InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD
                        : InputType.TYPE_TEXT_VARIATION_PASSWORD)));

        findViewById(R.id.save).setOnClickListener(v -> {
            Motion.press(v);
            save();
        });
        findViewById(R.id.test).setOnClickListener(v -> {
            Motion.press(v);
            testConnection();
        });
        findViewById(R.id.open_a11y).setOnClickListener(v -> {
            try {
                startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            } catch (Exception e) { toast("无法打开无障碍设置"); }
        });
        findViewById(R.id.open_overlay).setOnClickListener(v -> {
            try {
                Intent i = new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                        Uri.parse("package:" + getPackageName()));
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(i);
            } catch (Exception e) { toast("无法打开悬浮窗设置"); }
        });
        findViewById(R.id.open_knowledge).setOnClickListener(v -> {
            Motion.press(v);
            try { startActivity(new Intent(this, KnowledgeActivity.class)); }
            catch (Exception e) { toast("无法打开知识库"); }
        });
        findViewById(R.id.open_filter).setOnClickListener(v -> {
            Motion.press(v);
            try { startActivity(new Intent(this, FilterActivity.class)); }
            catch (Exception e) { toast("无法打开读屏过滤器"); }
        });

        try {
            if (Build.VERSION.SDK_INT >= 33
                    && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                    != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1);
            }
        } catch (Throwable ignored) {}
        // Neither of these is essential to showing the settings screen. On
        // unusual ROMs a notification channel or overlay prefs lookup can
        // throw; swallow it so the user can still reach the UI and the crash
        // log dialog.
        try { QuizController.onSettingsChanged(this); } catch (Throwable ignored) {}
        try { updateStatus(); } catch (Throwable ignored) {}
    }

    // ---------------------------------------------------------------- modernisation

    /** Edge-to-edge: the tonal header reaches the status bar, the pinned save bar
     *  clears the navigation bar, and scrollable content ends above the save bar. */
    private void applyEdgeToEdge() {
        ThemeColors.applySystemBarAppearance(getWindow(), ThemeColors.isDark(this));
        int top = ThemeColors.statusBarHeight(this);
        int nav = ThemeColors.navigationBarHeight(this);
        View header = findViewById(R.id.header);
        if (header != null) {
            header.setPadding(header.getPaddingLeft(), header.getPaddingTop() + top,
                    header.getPaddingRight(), header.getPaddingBottom());
        }
        View contentRoot = findViewById(R.id.content_root);
        if (contentRoot != null) contentRoot.setPadding(0, 0, 0, dp(176) + nav);
        View saveBar = findViewById(R.id.save_bar);
        if (saveBar != null) {
            saveBar.setPadding(saveBar.getPaddingLeft(), saveBar.getPaddingTop(),
                    saveBar.getPaddingRight(), saveBar.getPaddingBottom() + nav);
        }
    }

    private void animateCards() {
        Motion.popIn(findViewById(R.id.nav_group), 0);
        if (groupViews != null) Motion.popIn(groupViews[0], 0);
    }

    /** Four task-oriented groups, one visible at a time. */
    private void setupNav() {
        navButtons = new TextView[]{
                findViewById(R.id.nav_connect), findViewById(R.id.nav_answer),
                findViewById(R.id.nav_appearance), findViewById(R.id.nav_data)};
        groupViews = new View[]{
                findViewById(R.id.group_connect), findViewById(R.id.group_answer),
                findViewById(R.id.group_appearance), findViewById(R.id.group_data)};
        for (int i = 0; i < navButtons.length; i++) {
            final int idx = i;
            navButtons[i].setOnClickListener(v -> { Motion.press(v); showGroup(idx, true); });
        }

        // "资料" group: plain navigation entries, not disguised tabs.
        findViewById(R.id.data_knowledge).setOnClickListener(v -> open(KnowledgeActivity.class, "知识库"));
        findViewById(R.id.data_filter).setOnClickListener(v -> open(FilterActivity.class, "读屏过滤器"));
        findViewById(R.id.data_history).setOnClickListener(v -> open(HistoryActivity.class, "历史问答"));

        // Long diagnostics are collapsed to 4 lines in the bar; tap for the full text.
        result.setOnClickListener(v -> new AlertDialog.Builder(this)
                .setTitle("详情")
                .setMessage(result.getText().toString())
                .setPositiveButton("关闭", null).show());

        showGroup(0, false);
    }

    private void open(Class<?> target, String name) {
        try { startActivity(new Intent(this, target)); }
        catch (Exception e) { toast("无法打开" + name); }
    }

    private void showGroup(int index, boolean animate) {
        if (groupViews == null || index < 0 || index >= groupViews.length) return;
        currentGroup = index;
        for (int i = 0; i < groupViews.length; i++) {
            groupViews[i].setVisibility(i == index ? View.VISIBLE : View.GONE);
        }
        ThemeColors.Brand b = ThemeColors.resolve(this);
        for (int i = 0; i < navButtons.length; i++) {
            if (i == index) {
                GradientDrawable g = new GradientDrawable();
                g.setColor(b.accentSoft);
                g.setCornerRadius(dp(12));
                navButtons[i].setBackground(g);
                navButtons[i].setTextColor(b.accent);
                navButtons[i].setTypeface(null, android.graphics.Typeface.BOLD);
            } else {
                navButtons[i].setBackground(null);
                navButtons[i].setTextColor(getColorCompat(R.color.text_secondary));
                navButtons[i].setTypeface(null, android.graphics.Typeface.NORMAL);
            }
        }
        if (animate) {
            ScrollView scroll = findViewById(R.id.scroll_root);
            View nav = findViewById(R.id.nav_group);
            if (scroll != null && nav != null) {
                scroll.post(() -> scroll.smoothScrollTo(0, Math.max(0, nav.getTop() - dp(16))));
            }
            // One unified vertical fade, no overlapping cross-fades.
            Motion.popIn(groupViews[index], 0);
        }
    }

    /** Five colour dots = a pick-one control with shape contrast, M3 Expressive style. */
    private void buildThemeDots() {
        LinearLayout row = findViewById(R.id.theme_dots);
        row.removeAllViews();
        String current = prefs.getThemeMode();
        for (int i = 0; i < ThemeColors.MODES.length; i++) {
            final int index = i;
            TextView dot = new TextView(this);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(dp(48), dp(48));
            lp.setMargins(0, 0, dp(10), 0);
            dot.setLayoutParams(lp);
            dot.setGravity(android.view.Gravity.CENTER);
            dot.setTextSize(17f);
            dot.setTextColor(Color.WHITE);
            dot.setContentDescription(ThemeColors.LABELS[i]);
            boolean on = ThemeColors.MODES[i].equals(current);
            dot.setText(on ? "✓" : "");
            GradientDrawable g = new GradientDrawable();
            g.setShape(GradientDrawable.OVAL);
            g.setColor(ThemeColors.DOT_COLORS[i]);
            g.setStroke(dp(on ? 3 : 0), on ? Color.WHITE : Color.TRANSPARENT);
            dot.setBackground(g);
            dot.setOnClickListener(v -> {
                Motion.press(v);
                if (ThemeColors.MODES[index].equals(prefs.getThemeMode())) return;
                prefs.setThemeMode(ThemeColors.MODES[index]);
                recreate();   // instant theme change, no restart needed
            });
            row.addView(dot);
        }
        accentText.setText("当前：" + labelOf(current));
    }

    private String labelOf(String mode) {
        for (int i = 0; i < ThemeColors.MODES.length; i++) {
            if (ThemeColors.MODES[i].equals(mode)) return ThemeColors.LABELS[i];
        }
        return ThemeColors.LABELS[0];
    }

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density);
    }

    private int getColorCompat(int res) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) return getColor(res);
        return getResources().getColor(res);
    }

    // ---------------------------------------------------------------- settings

    @Override
    protected void onResume() {
        super.onResume();
        updateStatus();
        updateKnowledgeStatus();
        updateFilterStatus();
        if (navButtons != null) showGroup(currentGroup, false);
        updatePreviewButton();
        refreshPreview();
    }

    private void updateFilterStatus() {
        TextView t = findViewById(R.id.filter_status);
        if (t == null) return;
        int rules = FilterRuleStore.enabledCount(this);
        int suggestions = 0;
        FilterStatsStore st = null;
        try {
            st = new FilterStatsStore(this);
            suggestions = ScreenFilter.advice(st.candidates(), st.ignoredKeys()).size();
        } catch (Throwable ignored) {
        } finally {
            if (st != null) { try { st.close(); } catch (Throwable ignored) {} }
        }
        t.setText("启用规则 " + rules + " 条　·　待处理建议 " + suggestions
                + " 条\n统计只在本机：同一控件连续 3 次读屏内容不变才会建议；"
                + "规则支持文本正则 / 精确文本 / 控件 ID / 类名 / 包名，可按 App 限定作用域。");
    }

    @Override
    protected void onPause() {
        // Never leave a demo window hanging over other apps when the user leaves Settings.
        if (overlayPreview != null) overlayPreview.hide();
        updatePreviewButton();
        super.onPause();
    }

    private void load() {
        // setSelection() fires the preset listener even with animate=false. When switching
        // LLM profiles that would overwrite the freshly loaded model with the preset's model.
        boolean wasReady = spinnerReady;
        spinnerReady = false;
        baseUrl.setText(prefs.getBaseUrl());
        apiKey.setText(prefs.getApiKey());
        model.setText(prefs.getModel());
        systemPrompt.setText(prefs.getSystemPrompt());
        fullEndpoint.setChecked(prefs.isFullEndpoint());
        enabled.setChecked(prefs.isEnabled());
        volumeTrigger.setChecked(prefs.isVolumeTriggerEnabled());
        volumeUp.setChecked(prefs.isVolumeUpTrigger());
        floatingTrigger.setChecked(prefs.isFloatingTriggerEnabled());
        timeout.setText(String.valueOf(prefs.getTimeoutSeconds()));
        maxChars.setText(String.valueOf(prefs.getMaxChars()));
        alpha.setText(String.valueOf(prefs.getOverlayAlpha()));
        autoDismiss.setText(String.valueOf(prefs.getAutoDismissSeconds()));
        knowledgeEnabled.setChecked(prefs.isKnowledgeEnabled());
        ragFallbackWholeLibrary.setChecked(prefs.isRagFallbackWholeLibrary());
        knowledgeMaxChars.setText(String.valueOf(prefs.getKnowledgeMaxChars()));
        preset.setSelection(prefs.presetIndexFor(prefs.getBaseUrl()), false);
        spinnerReady = wasReady;
    }

    // ---------------------------------------------------------------- multiple LLM profiles

    private void setupProfileSpinner() {
        refreshProfileSpinner();
        profileSpinner.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(android.widget.AdapterView<?> parent, View view,
                                                 int position, long id) {
                if (!profileSpinnerReady) return;
                List<LlmProfile> list = prefs.listProfiles();
                if (position < 0 || position >= list.size()) return;
                String target = list.get(position).id;
                if (target.equals(editingProfileId)) return;
                // Switching must not silently discard edits made in the form.
                prefs.upsertProfile(formLlmProfile(editingProfileId));
                prefs.setActiveProfileId(target);
                editingProfileId = target;
                load();
                refreshProfileSpinner();
                updateStatus();
                toast("已切换到「" + list.get(position).displayName() + "」，答题立即使用这套配置");
            }
            @Override public void onNothingSelected(android.widget.AdapterView<?> parent) {}
        });

        profileNew.setOnClickListener(v -> {
            Motion.press(v);
            final EditText input = new EditText(this);
            input.setHint("例如：工作用 DeepSeek / 本地 Ollama");
            input.setInputType(InputType.TYPE_CLASS_TEXT);
            new AlertDialog.Builder(this)
                    .setTitle("新建 LLM 配置")
                    .setMessage("会以当前表单的地址 / Key / 模型为起点，之后各套独立保存。")
                    .setView(input)
                    .setPositiveButton("创建", (d, w) -> {
                        String name = input.getText() == null
                                ? "" : input.getText().toString().trim();
                        if (name.isEmpty()) name = "配置 " + (prefs.profileCount() + 1);
                        LlmProfile p = LlmProfile.defaults(LlmProfile.newId(), name);
                        p.adoptFrom(formLlmProfile(editingProfileId));
                        prefs.upsertProfile(p);
                        prefs.setActiveProfileId(p.id);
                        editingProfileId = p.id;
                        load();
                        refreshProfileSpinner();
                        updateStatus();
                        toast("已创建并切换到「" + p.displayName() + "」");
                    })
                    .setNegativeButton("取消", null).show();
        });

        profileRename.setOnClickListener(v -> {
            Motion.press(v);
            LlmProfile active = prefs.activeProfile();
            final EditText input = new EditText(this);
            input.setText(active.name);
            input.setInputType(InputType.TYPE_CLASS_TEXT);
            new AlertDialog.Builder(this)
                    .setTitle("重命名当前配置")
                    .setView(input)
                    .setPositiveButton("保存", (d, w) -> {
                        String name = input.getText() == null
                                ? "" : input.getText().toString().trim();
                        if (name.isEmpty()) { toast("名称不能为空"); return; }
                        active.name = name;
                        prefs.upsertProfile(active);
                        refreshProfileSpinner();
                        updateStatus();
                    })
                    .setNegativeButton("取消", null).show();
        });

        profileDelete.setOnClickListener(v -> {
            Motion.press(v);
            if (prefs.profileCount() <= 1) { toast("至少保留一套配置"); return; }
            LlmProfile active = prefs.activeProfile();
            new AlertDialog.Builder(this)
                    .setTitle("删除「" + active.displayName() + "」？")
                    .setMessage("该套配置里的地址 / Key / 模型会一起删除，无法恢复。")
                    .setPositiveButton("删除", (d, w) -> {
                        if (prefs.deleteProfile(active.id)) {
                            editingProfileId = prefs.activeProfileId();
                            load();
                            refreshProfileSpinner();
                            updateStatus();
                            toast("已删除，自动切换到剩余配置");
                        }
                    })
                    .setNegativeButton("取消", null).show();
        });
    }

    private void refreshProfileSpinner() {
        profileSpinnerReady = false;
        List<LlmProfile> list = prefs.listProfiles();
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this,
                android.R.layout.simple_spinner_item, ProfileCodec.names(list));
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        profileSpinner.setAdapter(adapter);
        int idx = ProfileCodec.indexOfId(list, editingProfileId);
        if (idx < 0) { idx = 0; editingProfileId = list.get(0).id; }
        profileSpinner.setSelection(idx, false);
        LlmProfile active = ProfileCodec.pickActive(list, editingProfileId);
        profileHint.setText("共 " + list.size() + " 套配置，当前「"
                + (active == null ? "?" : active.displayName())
                + "」。每套独立保存地址 / Key / 模型 / 提示词 / 超时；触发方式、悬浮框样式、知识库与过滤规则为全局共享。切换后答题与「测试连接」立即使用新配置。");
        profileSpinnerReady = true;
    }

    /** Build a profile from the CURRENT form without touching global settings. */
    private LlmProfile formLlmProfile(String id) {
        LlmProfile p = null;
        for (LlmProfile q : prefs.listProfiles()) {
            if (q.id.equals(id)) { p = q.copy(); break; }
        }
        if (p == null) p = LlmProfile.defaults(id, "新配置");
        p.baseUrl = text(baseUrl);
        p.apiKey = text(apiKey);
        p.model = text(model);
        String prompt = text(systemPrompt);
        p.systemPrompt = prompt.isEmpty() ? TextAggregator.DEFAULT_SYSTEM_PROMPT : prompt;
        p.fullEndpoint = fullEndpoint.isChecked();
        p.timeoutSeconds = Math.max(LlmProfile.TIMEOUT_MIN,
                Math.min(LlmProfile.TIMEOUT_MAX, intOf(timeout, 30)));
        return p.normalise();
    }

    // ---------------------------------------------------------------- model list + trigger style

    private static int cardTextToSeek(int sp) {
        int v = TriggerStyle.clampCardText(sp);
        return Math.round((v - TriggerStyle.CARD_TEXT_MIN) * 100f
                / (TriggerStyle.CARD_TEXT_MAX - TriggerStyle.CARD_TEXT_MIN));
    }

    private static int seekToCardText(int progress) {
        int p = Math.max(0, Math.min(100, progress));
        return TriggerStyle.clampCardText(TriggerStyle.CARD_TEXT_MIN
                + Math.round(p * (TriggerStyle.CARD_TEXT_MAX - TriggerStyle.CARD_TEXT_MIN) / 100f));
    }

    /** Build the four trigger-button knobs from the CURRENT form, not the saved prefs. */
    private OverlayPreview.Style formStyle() {
        OverlayPreview.Style s = new OverlayPreview.Style();
        s.sizeDp = TriggerStyle.seekToSize(triggerSizeSeek.getProgress());
        s.shape = triggerShapeMode;
        s.colorMode = triggerColorMode;
        s.alpha = TriggerStyle.seekToAlpha(triggerAlphaSeek.getProgress());
        s.cardTextSp = seekToCardText(cardTextSeek.getProgress());
        return s;
    }

    private int brandRgb() { return ThemeColors.resolve(this).center; }

    /** Five colour dots, same pick-one pattern as the theme dots on the settings page. */
    private void buildColorDots() {
        triggerColors.removeAllViews();
        for (int i = 0; i < TriggerStyle.COLOR_MODES.length; i++) {
            final int index = i;
            TextView dot = new TextView(this);
            int dotPx = getResources().getDimensionPixelSize(R.dimen.touch_target);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(dotPx, dotPx);
            lp.setMargins(0, 0, dp(10), 0);
            dot.setLayoutParams(lp);
            dot.setGravity(android.view.Gravity.CENTER);
            dot.setTextSize(16f);
            dot.setTextColor(Color.WHITE);
            dot.setContentDescription(TriggerStyle.COLOR_LABELS[i]);
            boolean on = TriggerStyle.COLOR_MODES[i].equals(triggerColorMode);
            dot.setText(on ? "✓" : "");
            GradientDrawable g = new GradientDrawable();
            g.setShape(GradientDrawable.OVAL);
            int rgb = TriggerStyle.COLOR_MODES[i].equals(TriggerStyle.COLOR_BRAND)
                    ? brandRgb() : TriggerStyle.COLOR_RGB[i];
            g.setColor(0xFF000000 | (rgb & 0xFFFFFF));
            g.setStroke(dp(on ? 3 : 0), on ? Color.WHITE : Color.TRANSPARENT);
            dot.setBackground(g);
            dot.setOnClickListener(v -> {
                Motion.press(v);
                triggerColorMode = TriggerStyle.COLOR_MODES[index];
                buildColorDots();
                refreshPreview();
            });
            triggerColors.addView(dot);
        }
        triggerColorLabel.setText("颜色："
                + TriggerStyle.COLOR_LABELS[TriggerStyle.indexOfColor(triggerColorMode)]);
    }

    /** GET /models with the CURRENT form values; no need to press 保存 first. */
    private void fetchModels() {
        final QuizPrefs.Snapshot s = formSnapshot();
        String endpoint;
        try { endpoint = EndpointNormalizer.modelsEndpoint(s.baseUrl, s.fullEndpoint); }
        catch (Exception e) { endpoint = "(地址不合法：" + e.getMessage() + ")"; }
        setResultText("正在获取模型列表：" + endpoint, true);
        fetchModels.setEnabled(false);
        network.execute(() -> {
            List<String> models = null;
            String error = null;
            try {
                models = QuizClient.listModels(s);
            } catch (Throwable t) {
                error = t.getMessage() == null ? t.getClass().getSimpleName() : t.getMessage();
            }
            final List<String> result = models;
            final String err = error;
            runOnUiThread(() -> {
                fetchModels.setEnabled(true);
                if (err != null || result == null || result.isEmpty()) {
                    setResultText("❌ 获取模型失败：" + (err == null ? "列表为空" : err)
                            + "\n\n该网关可能不提供 GET /models。模型名称仍可手动填写，"
                            + "填完点「保存设置」即可。", false);
                    return;
                }
                modelsHint.setText("最近一次获取到 " + result.size()
                        + " 个模型（读取的是表单当前地址 / Key，未保存也能拉取）。"
                        + "网关不支持 GET /models 时可手动填写。");
                String[] items = result.toArray(new String[0]);
                new AlertDialog.Builder(this)
                        .setTitle("选择模型（共 " + result.size() + " 个）")
                        .setItems(items, (d, which) -> {
                            model.setText(result.get(which));
                            setResultText("已选择模型：" + result.get(which)
                                    + "\n记得点「保存设置」才会对答题生效。", true);
                            toast("已填入模型名称");
                        })
                        .setNegativeButton("取消", null)
                        .show();
                setResultText("✅ 获取到 " + result.size()
                        + " 个模型，请在弹窗里选一个（当前模型：" + text(model) + "）。", true);
            });
        });
    }

    // ---------------------------------------------------------------- answer-card preview

    private void setupPreview() {
        alphaSeek.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar s, int progress, boolean fromUser) {
                int a = OverlayStyle.seekToAlpha(progress);
                // fromUser guard + idempotent check: programmatic setProgress from the
                // EditText watcher must never bounce back into another setText.
                if (fromUser && a != formAlpha()) alpha.setText(String.valueOf(a));
                refreshPreview();
            }
            @Override public void onStartTrackingTouch(SeekBar s) {}
            @Override public void onStopTrackingTouch(SeekBar s) {}
        });

        alpha.addTextChangedListener(simpleWatcher(() -> {
            int want = OverlayStyle.alphaToSeek(formAlpha());
            if (alphaSeek.getProgress() != want) alphaSeek.setProgress(want);
            refreshPreview();
        }));
        autoDismiss.addTextChangedListener(simpleWatcher(this::refreshPreview));

        SeekBar.OnSeekBarChangeListener styleSeek = new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar s, int p, boolean fromUser) {
                refreshPreview();
            }
            @Override public void onStartTrackingTouch(SeekBar s) {}
            @Override public void onStopTrackingTouch(SeekBar s) {}
        };
        triggerSizeSeek.setOnSeekBarChangeListener(styleSeek);
        triggerAlphaSeek.setOnSeekBarChangeListener(styleSeek);
        cardTextSeek.setOnSeekBarChangeListener(styleSeek);

        triggerShape.setOnClickListener(v -> {
            Motion.press(v);
            triggerShapeMode = TriggerStyle.SHAPE_ROUNDED.equals(triggerShapeMode)
                    ? TriggerStyle.SHAPE_CIRCLE : TriggerStyle.SHAPE_ROUNDED;
            refreshPreview();
        });

        previewLength.setOnClickListener(v -> {
            Motion.press(v);
            previewLong = !previewLong;
            previewLength.setText(previewLong ? "切换短答案" : "切换长答案");
            refreshPreview();
            toast(previewLong ? "长答案：卡片向上生长、正文内部滚动"
                    : "短答案：卡片保持最小高度");
        });

        previewFloat.setOnClickListener(v -> {
            Motion.press(v);
            toggleRealPreview();
        });

        refreshPreview();
    }

    private TextWatcher simpleWatcher(Runnable after) {
        return new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void onTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void afterTextChanged(Editable s) { after.run(); }
        };
    }

    private int formAlpha() {
        return OverlayStyle.clampAlpha(intOf(alpha, OverlayStyle.ALPHA_DEFAULT));
    }

    private int formDismiss() {
        return Math.max(0, Math.min(300, intOf(autoDismiss, 20)));
    }

    /** Rebuild the embedded card from the CURRENT form values (not the saved prefs),
     *  so the user sees the effect before pressing 保存. */
    private void refreshPreview() {
        if (previewHost == null) return;
        int a = formAlpha();
        int dismiss = formDismiss();
        OverlayPreview.Style st = formStyle();

        alphaPercent.setText("当前不透明度 " + OverlayStyle.alphaPercent(a)
                + "%（" + a + "/255）");
        previewDismissLabel.setText(OverlayStyle.dismissLabel(dismiss)
                + " · 正式答题时右下角「答」按钮会自动上移到卡片上方。");
        triggerSizeLabel.setText("尺寸：" + st.sizeDp + "dp");
        triggerShape.setText("形状：" + TriggerStyle.shapeLabel(st.shape));
        triggerColorLabel.setText("颜色："
                + TriggerStyle.COLOR_LABELS[TriggerStyle.indexOfColor(st.colorMode)]);
        triggerAlphaLabel.setText("按钮不透明度："
                + TriggerStyle.alphaPercent(st.alpha) + "%（" + st.alpha + "/255）");
        cardTextLabel.setText("卡片内按钮字号：" + st.cardTextSp + "sp");

        previewHost.removeAllViews();
        previewHost.addView(OverlayPreview.buildEmbedded(this, a, dismiss,
                previewLong, st.cardTextSp));

        // Embedded button preview: same factory as the real window, shown at real size.
        if (triggerPreviewHost != null) {
            triggerPreviewHost.removeAllViews();
            TextView demo = OverlayPreview.createTrigger(this, st, brandRgb(), null);
            demo.setClickable(false);
            demo.setContentDescription("触发按钮样式示意（按实际尺寸显示）");
            int px = (int) (st.sizeDp * getResources().getDisplayMetrics().density);
            android.widget.FrameLayout.LayoutParams lp =
                    new android.widget.FrameLayout.LayoutParams(px, px,
                            android.view.Gravity.CENTER);
            triggerPreviewHost.addView(demo, lp);
        }

        if (overlayPreview != null && overlayPreview.isShowing()) {
            overlayPreview.updateAlpha(a);
            overlayPreview.updateStyle(st);
        }
    }

    private void toggleRealPreview() {
        if (overlayPreview == null) return;
        if (overlayPreview.isShowing()) {
            overlayPreview.hide();
            updatePreviewButton();
            return;
        }
        if (!overlayPreview.canDraw()) {
            toast("需要「显示在其他应用上层」权限才能看真实悬浮效果");
            try {
                Intent i = new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                        Uri.parse("package:" + getPackageName()));
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(i);
            } catch (Exception e) { toast("无法打开悬浮窗设置"); }
            return;
        }
        overlayPreview.show(formAlpha(), formDismiss(), previewLong,
                formStyle(), this::updatePreviewButton);
        updatePreviewButton();
        toast("真实悬浮预览已显示：拖动标题栏可移动，框外仍可操作其它 App");
    }

    private void updatePreviewButton() {
        if (previewFloat == null) return;
        previewFloat.setText(overlayPreview != null && overlayPreview.isShowing()
                ? "关闭悬浮预览" : "查看真实悬浮效果");
    }

    private void save() {
        // One synchronous write for all LLM fields of the active profile.
        prefs.saveActiveLlmFields(formLlmProfile(prefs.activeProfileId()));
        prefs.setEnabled(enabled.isChecked());
        prefs.setVolumeTriggerEnabled(volumeTrigger.isChecked());
        prefs.setVolumeUpTrigger(volumeUp.isChecked());
        prefs.setFloatingTriggerEnabled(floatingTrigger.isChecked());
        prefs.setMaxChars(intOf(maxChars, TextAggregator.DEFAULT_MAX_CHARS));
        prefs.setOverlayAlpha(intOf(alpha, 0xD9));
        prefs.setAutoDismissSeconds(intOf(autoDismiss, 20));
        prefs.setKnowledgeEnabled(knowledgeEnabled.isChecked());
        prefs.setRagFallbackWholeLibrary(ragFallbackWholeLibrary.isChecked());
        prefs.setKnowledgeMaxChars(intOf(knowledgeMaxChars,
                KnowledgeMatcher.DEFAULT_BLOCK_CHARS));
        OverlayPreview.Style st = formStyle();
        prefs.setTriggerSizeDp(st.sizeDp);
        prefs.setTriggerShape(st.shape);
        prefs.setTriggerColorMode(st.colorMode);
        prefs.setTriggerAlpha(st.alpha);
        prefs.setCardButtonTextSp(st.cardTextSp);
        QuizController.onSettingsChanged(this);
        updateStatus();
        updateKnowledgeStatus();
        refreshPreview();
        setResultText("已保存。现在可以点右下角「答」按钮或连按 3 下音量键。", true);
        toast("设置已保存");
    }

    private QuizPrefs.Snapshot formSnapshot() {
        QuizPrefs.Snapshot s = prefs.snapshot();
        s.baseUrl = text(baseUrl);
        s.apiKey = text(apiKey);
        s.model = text(model);
        s.systemPrompt = text(systemPrompt).isEmpty()
                ? TextAggregator.DEFAULT_SYSTEM_PROMPT : text(systemPrompt);
        s.fullEndpoint = fullEndpoint.isChecked();
        s.timeoutSeconds = intOf(timeout, 30);
        return s;
    }

    private void testConnection() {
        QuizPrefs.Snapshot s = formSnapshot();
        setResultText("正在测试：" + safeEndpoint(s), true);
        Button test = findViewById(R.id.test);
        test.setEnabled(false);
        network.execute(() -> {
            String message;
            boolean ok;
            try {
                message = "✅ 连接成功，模型回复：" + AnswerCleaner.clean(QuizClient.test(s));
                ok = true;
            } catch (Throwable t) {
                message = "❌ 失败：" + (t.getMessage() == null
                        ? t.getClass().getSimpleName() : t.getMessage());
                ok = false;
            }
            final String out = message;
            final boolean good = ok;
            runOnUiThread(() -> {
                setResultText(out, good);
                test.setEnabled(true);
            });
        });
    }

    private void setResultText(String s, boolean ok) {
        result.setText(s);
        result.setBackgroundResource(ok ? R.drawable.bg_chip : R.drawable.bg_badge_fail);
        result.setTextColor(getColorCompat(ok ? R.color.text_on_variant : R.color.fail_text));
    }

    private String safeEndpoint(QuizPrefs.Snapshot s) {
        try { return EndpointNormalizer.normalize(s.baseUrl, s.fullEndpoint); }
        catch (Exception e) { return "(地址不合法：" + e.getMessage() + ")"; }
    }

    private void updateStatus() {
        boolean a11y = accessibilityEnabled();
        boolean overlay = Build.VERSION.SDK_INT < Build.VERSION_CODES.M
                || Settings.canDrawOverlays(this);
        StringBuilder b = new StringBuilder();
        b.append(a11y ? "● 无障碍读屏已开启" : "○ 无障碍读屏未开启").append('\n');
        b.append(overlay ? "● 悬浮窗权限已开启" : "○ 悬浮窗权限未开启").append('\n');
        b.append("请求端点：").append(safeEndpoint(prefs.snapshot())).append('\n');
        b.append("当前配置：").append(prefs.activeProfile().displayName())
                .append("（共 ").append(prefs.profileCount()).append(" 套）").append('\n');
        b.append("当前模式：").append(prefs.isEnabled() ? "启用" : "停用")
                .append("   ·   知识库：").append(prefs.isKnowledgeEnabled() ? "开" : "关")
                .append("   ·   过滤规则：").append(FilterRuleStore.enabledCount(this))
                .append("   ·   外观：").append(labelOf(prefs.getThemeMode()));
        status.setText(b.toString());
    }

    private void updateKnowledgeStatus() {
        renderKnowledgeStatus(0, 0);
        network.execute(() -> {
            KnowledgeStore ks = null;
            int total = 0, on = 0;
            try {
                ks = new KnowledgeStore(this);
                total = ks.count();
                on = ks.enabledCount();
            } catch (Throwable ignored) {
            } finally {
                if (ks != null) { try { ks.close(); } catch (Throwable ignored) {} }
            }
            final int t = total, e = on;
            runOnUiThread(() -> {
                if (isFinishing() || isDestroyed()) return;
                try { renderKnowledgeStatus(t, e); } catch (Throwable ignored) {}
            });
        });
    }

    private void renderKnowledgeStatus(int total, int enabled) {
        int scans = prefs.getScanDetections();
        int ocrDemands = prefs.getScanDeepTaps();
        StringBuilder s = new StringBuilder();
        s.append("已建 ").append(total).append(" 个 · 启用 ").append(enabled)
                .append(" 个　|　支持导入：").append(DocumentParser.SUPPORTED)
                .append("\n解析：真 XML 解析器（防 XXE）＋ 乱码拦截；乱码内容不会入库。");
        if (scans > 0 || ocrDemands > 0) {
            s.append("\n扫描件探测 ").append(scans).append(" 次 · 深度识别需求 ")
                    .append(ocrDemands).append(" 次（用于决定是否做端侧 OCR 包）");
        }
        s.append("\n旧版 xls / doc 与 PDF 为尽力解析，中文可能乱码，建议另存为 docx / xlsx / txt。");
        knowledgeStatus.setText(s.toString());
    }

    private boolean accessibilityEnabled() {
        try {
            String list = Settings.Secure.getString(getContentResolver(),
                    Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
            if (list == null) return false;
            ComponentName cn = new ComponentName(this, QuizAccessibilityService.class);
            return list.contains(cn.flattenToString())
                    || list.contains(cn.flattenToShortString())
                    || list.contains(getPackageName() + "/.QuizAccessibilityService");
        } catch (Exception e) { return false; }
    }

    private static String text(EditText e) {
        return e.getText() == null ? "" : e.getText().toString().trim();
    }

    private static int intOf(EditText e, int fallback) {
        try { return Integer.parseInt(text(e)); } catch (Exception ex) { return fallback; }
    }

    private void toast(String s) { Toast.makeText(this, s, Toast.LENGTH_SHORT).show(); }

    @Override
    protected void onDestroy() {
        if (overlayPreview != null) overlayPreview.hide();
        network.shutdownNow();
        super.onDestroy();
    }
}
