package com.samo.quizlite;

import android.Manifest;
import android.app.Activity;
import android.content.Context;
import android.app.AlertDialog;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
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
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.Spinner;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** The settings screen. All chrome is platform-only: no Material Components dependency. */
public class MainActivity extends Activity {

    /** Apply the user's light/dark override BEFORE any resource is resolved. */
    @Override
    protected void attachBaseContext(Context base) {
        super.attachBaseContext(ThemeAppearance.wrap(base));
    }

    private final ExecutorService network = Executors.newSingleThreadExecutor();

    private QuizPrefs prefs;
    private Spinner preset;
    private EditText baseUrl, apiKey, model, systemPrompt, timeout, maxChars, alpha, autoDismiss;
    private EditText knowledgeMaxChars;
    private UiSwitch fullEndpoint, showKey, enabled, volumeTrigger, volumeUp, floatingTrigger;
    private UiSwitch knowledgeEnabled, ragFallbackWholeLibrary, filterEnabled;
    private TextView result, status, accentText;
    private TextView[] navButtons;
    private View[] groupViews;
    private int currentGroup = 0;
    private TextView knowledgeStatus;
    private boolean spinnerReady = false;

    // v5: service page status, connection detail page and radio profile list
    private boolean detailMode = false;
    private TextView permSummary, permA11yState, permOverlayState;
    private ProgressBar permBar;
    private View modelDot;
    private TextView modelStripName, modelStripMeta, activeStripLabel, editTitle, connResult;
    private LinearLayout profileList;
    private Button testInCard;
    private View detailBackbar, saveBar;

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
        filterEnabled = findViewById(R.id.filter_enabled);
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

        permSummary = findViewById(R.id.perm_summary);
        permA11yState = findViewById(R.id.perm_a11y_state);
        permOverlayState = findViewById(R.id.perm_overlay_state);
        permBar = findViewById(R.id.perm_bar);
        modelDot = findViewById(R.id.model_dot);
        modelStripName = findViewById(R.id.model_strip_name);
        modelStripMeta = findViewById(R.id.model_strip_meta);
        activeStripLabel = findViewById(R.id.active_strip_label);
        editTitle = findViewById(R.id.edit_title);
        connResult = findViewById(R.id.conn_result);
        profileList = findViewById(R.id.profile_list);
        testInCard = findViewById(R.id.test_in_card);
        detailBackbar = findViewById(R.id.detail_backbar);
        saveBar = findViewById(R.id.save_bar);

        ThemeColors.apply(this, 0);          // full-bleed header has no corner radius
        applyEdgeToEdge();
        buildThemeDots();
        buildAppearanceModes();
        setupNav();
        animateCards();

        List<String> names = new ArrayList<>();
        for (String[] p : QuizPrefs.PRESETS) names.add(p[0]);
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this,
                R.layout.spinner_item, names);
        adapter.setDropDownViewResource(R.layout.spinner_item);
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
        findViewById(R.id.open_a11y).setOnClickListener(v -> openAccessibilitySettings());
        findViewById(R.id.open_overlay).setOnClickListener(v -> openOverlaySettings());
        findViewById(R.id.open_connection).setOnClickListener(v -> {
            Motion.press(v); openConnection();
        });
        findViewById(R.id.model_strip).setOnClickListener(v -> {
            Motion.press(v); openConnection();
        });
        // The four legacy toggles stay reachable but no longer crowd the first
        // screen: the prototype shows exactly three rich rows under 答题方式.
        View moreBox = findViewById(R.id.more_box);
        TextView moreToggle = findViewById(R.id.more_toggle);
        Ui.endChevron(moreToggle, false);
        moreToggle.setOnClickListener(v -> {
            Motion.press(v);
            boolean expand = moreBox.getVisibility() != View.VISIBLE;
            moreBox.setVisibility(expand ? View.VISIBLE : View.GONE);
            moreToggle.setText(expand ? "收起更多设置" : "更多设置");
            Ui.endChevron(moreToggle, expand);
            moreToggle.setContentDescription(expand ? "收起更多设置" : "展开更多设置");
        });
        findViewById(R.id.detail_back).setOnClickListener(v -> closeConnection());
        findViewById(R.id.perm_a11y_row).setOnClickListener(v -> openAccessibilitySettings());
        findViewById(R.id.perm_overlay_row).setOnClickListener(v -> openOverlaySettings());
        testInCard.setOnClickListener(v -> { Motion.press(v); testConnection(); });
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
        if (contentRoot != null) {
            contentRoot.setPadding(0, top, 0, dp(48) + nav);
        }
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

    /** Three equal destinations: service / data / appearance. Connection
     *  settings is a detail page, not a fourth top-level tab. */
    private void setupNav() {
        navButtons = new TextView[]{
                findViewById(R.id.nav_answer), findViewById(R.id.nav_data),
                findViewById(R.id.nav_appearance)};
        groupViews = new View[]{
                findViewById(R.id.group_answer), findViewById(R.id.group_data),
                findViewById(R.id.group_appearance)};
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
        for (int i = 0; i < navButtons.length; i++) {
            if (i == index) {
                // One pill indicator from the shared component layer; no
                // hand-written radius, and the 4dp track inset prevents the
                // flat-bottom corner artefact from the old design.
                navButtons[i].setBackgroundResource(R.drawable.bg_segment_selected);
                navButtons[i].setTextColor(getColorCompat(R.color.accent));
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
            boolean on = ThemeColors.MODES[i].equals(current);
            View dot = Ui.dot(this, ThemeColors.DOT_COLORS[i], on,
                    ThemeColors.LABELS[i]);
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

    /** system / light / dark. Three chips, same component as the other filters. */
    private void buildAppearanceModes() {
        LinearLayout row = findViewById(R.id.appearance_modes);
        if (row == null) return;
        row.removeAllViews();
        String current = prefs.getAppearance();
        for (int i = 0; i < ThemeAppearance.MODES.length; i++) {
            final int idx = i;
            boolean on = ThemeAppearance.MODES[i].equals(current);
            TextView chip = Ui.chip(this, ThemeAppearance.LABELS[i], on);
            chip.setOnClickListener(v -> {
                Motion.press(v);
                if (ThemeAppearance.MODES[idx].equals(prefs.getAppearance())) return;
                prefs.setAppearance(ThemeAppearance.MODES[idx]);
                // Both non-Activity windows hold a Context; rebuild them so the
                // answer card and the trigger button pick up the new appearance.
                try { if (overlayPreview != null) overlayPreview.hide(); }
                catch (Throwable ignored) {}
                try { QuizController.rebuildOverlay(this); }
                catch (Throwable ignored) {}
                recreate();   // Activities re-attach with the overridden Configuration
            });
            row.addView(chip);
        }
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
        if (!detailMode && navButtons != null) showGroup(currentGroup, false);
        updatePreviewButton();
        refreshPreview();
        try { Ui.normalizeTextMetrics(getWindow().getDecorView()); }
        catch (Throwable ignored) {}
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
        t.setText("启用 " + rules + " 条 · 建议 " + suggestions + " 条");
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
        filterEnabled.setChecked(prefs.isFilterEnabled());
        knowledgeMaxChars.setText(String.valueOf(prefs.getKnowledgeMaxChars()));
        preset.setSelection(prefs.presetIndexFor(prefs.getBaseUrl()), false);
        spinnerReady = wasReady;
    }

    // ---------------------------------------------------------------- multiple LLM profiles

    private void setupProfileSpinner() {
        refreshProfileSpinner();
        // v5: the visible radio list owns profile switching. The hidden Spinner
        // stays only as a compatibility binding, so its listener is inert.
        profileSpinner.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(android.widget.AdapterView<?> parent, View view,
                                                 int position, long id) {}
            @Override public void onNothingSelected(android.widget.AdapterView<?> parent) {}
        });

        profileNew.setOnClickListener(v -> {
            Motion.press(v);
            UiSheet.prompt(this, "新建配置", "例如：工作用 DeepSeek / 本地 Ollama", "", name -> {
                if (name.isEmpty()) name = "配置 " + (prefs.profileCount() + 1);
                LlmProfile p = LlmProfile.defaults(LlmProfile.newId(), name);
                p.adoptFrom(formLlmProfile(editingProfileId));
                prefs.upsertProfile(p);
                prefs.setActiveProfileId(p.id);
                editingProfileId = p.id;
                load();
                refreshProfileSpinner();
                updateStatus();
                toast("已创建并启用「" + p.displayName() + "」");
            });
        });

        profileRename.setOnClickListener(v -> {
            Motion.press(v);
            LlmProfile active = prefs.activeProfile();
            UiSheet.prompt(this, "重命名配置", "配置名称", active.name, name -> {
                if (name.isEmpty()) { toast("名称不能为空"); return; }
                active.name = name;
                prefs.upsertProfile(active);
                refreshProfileSpinner();
                updateStatus();
            });
        });

        profileDelete.setOnClickListener(v -> {
            Motion.press(v);
            if (prefs.profileCount() <= 1) { toast("至少保留一套配置"); return; }
            LlmProfile active = prefs.activeProfile();
            UiSheet.confirm(this, "删除「" + active.displayName() + "」？",
                    "这套配置会从本机移除，知识库与历史不受影响。", "删除", () -> {
                        if (prefs.deleteProfile(active.id)) {
                            editingProfileId = prefs.activeProfileId();
                            load();
                            refreshProfileSpinner();
                            updateStatus();
                            toast("已删除");
                        }
                    });
        });
    }

    private void refreshProfileSpinner() {
        profileSpinnerReady = false;
        List<LlmProfile> list = prefs.listProfiles();
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this,
                R.layout.spinner_item, ProfileCodec.names(list));
        adapter.setDropDownViewResource(R.layout.spinner_item);
        profileSpinner.setAdapter(adapter);
        int idx = ProfileCodec.indexOfId(list, editingProfileId);
        if (idx < 0) { idx = 0; editingProfileId = list.get(0).id; }
        profileSpinner.setSelection(idx, false);
        profileHint.setText("共 " + list.size() + " 套 · 点圆圈切换生效，点名称进入编辑。");
        profileSpinnerReady = true;
        renderProfileList();
        updateActiveStrip();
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
            boolean on = TriggerStyle.COLOR_MODES[i].equals(triggerColorMode);
            int rgb = TriggerStyle.COLOR_MODES[i].equals(TriggerStyle.COLOR_BRAND)
                    ? brandRgb() : TriggerStyle.COLOR_RGB[i];
            View dot = Ui.dot(this, 0xFF000000 | (rgb & 0xFFFFFF), on,
                    TriggerStyle.COLOR_LABELS[i]);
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
                    setResultText("获取失败，可手动填写模型名", false);
                    modelsHint.setText("获取失败，可手动填写");
                    return;
                }
                modelsHint.setText("已获取 " + result.size() + " 个模型");
                String[] items = result.toArray(new String[0]);
                UiSheet.select(this, "选择模型", items, -1, which -> {
                    model.setText(result.get(which));
                    setResultText("已填入 " + result.get(which), true);
                });
                setResultText("已获取 " + result.size() + " 个模型", true);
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
            toast(previewLong ? "长答案" : "短答案");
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

        alphaPercent.setText("不透明度 " + OverlayStyle.alphaPercent(a) + "%");
        previewDismissLabel.setText(OverlayStyle.dismissLabel(dismiss));
        triggerSizeLabel.setText("尺寸：" + st.sizeDp + "dp");
        triggerShape.setText("形状：" + TriggerStyle.shapeLabel(st.shape));
        triggerColorLabel.setText("颜色："
                + TriggerStyle.COLOR_LABELS[TriggerStyle.indexOfColor(st.colorMode)]);
        triggerAlphaLabel.setText("按钮不透明度："
                + TriggerStyle.alphaPercent(st.alpha) + "%");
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
        toast("悬浮预览已显示");
    }

    private void updatePreviewButton() {
        if (previewFloat == null) return;
        previewFloat.setText(overlayPreview != null && overlayPreview.isShowing()
                ? "关闭悬浮预览" : "查看真实悬浮效果");
    }

    private void save() {
        // "保存并启用": the profile shown in the form becomes the active one.
        prefs.upsertProfile(formLlmProfile(editingProfileId));
        prefs.setActiveProfileId(editingProfileId);
        prefs.setEnabled(enabled.isChecked());
        prefs.setVolumeTriggerEnabled(volumeTrigger.isChecked());
        prefs.setVolumeUpTrigger(volumeUp.isChecked());
        prefs.setFloatingTriggerEnabled(floatingTrigger.isChecked());
        prefs.setMaxChars(intOf(maxChars, TextAggregator.DEFAULT_MAX_CHARS));
        prefs.setOverlayAlpha(intOf(alpha, 0xD9));
        prefs.setAutoDismissSeconds(intOf(autoDismiss, 20));
        prefs.setKnowledgeEnabled(knowledgeEnabled.isChecked());
        prefs.setRagFallbackWholeLibrary(ragFallbackWholeLibrary.isChecked());
        prefs.setFilterEnabled(filterEnabled.isChecked());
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
        setResultText("已保存并启用", true);
        toast("已保存并启用");
        closeConnection();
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
        showConnResult("正在测试：" + safeEndpoint(s), true);
        testInCard.setEnabled(false);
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
                showConnResult(out, good);
                testInCard.setEnabled(true);
            });
        });
    }

    private void showConnResult(String s, boolean ok) {
        if (connResult == null) return;
        connResult.setVisibility(View.VISIBLE);
        connResult.setText(s);
        connResult.setBackgroundResource(ok ? R.drawable.bg_pill_ok : R.drawable.bg_pill_warn);
        connResult.setTextColor(getColorCompat(ok ? R.color.success_text : R.color.fail_text));
        result.setText(s);
    }

    private void setResultText(String s, boolean ok) {
        result.setText(s);
        result.setBackgroundResource(ok ? R.drawable.bg_pill_ok : R.drawable.bg_pill_warn);
        result.setTextColor(getColorCompat(ok ? R.color.success_text : R.color.fail_text));
    }

    private String safeEndpoint(QuizPrefs.Snapshot s) {
        try { return EndpointNormalizer.normalize(s.baseUrl, s.fullEndpoint); }
        catch (Exception e) { return "(地址不合法：" + e.getMessage() + ")"; }
    }

    // ---------------------------------------------------------------- v5 navigation

    /** Connection settings is a detail page, not a fourth tab. */
    private void openConnection() {
        setDetailMode(true);
        ScrollView scroll = findViewById(R.id.scroll_root);
        if (scroll != null) scroll.post(() -> scroll.smoothScrollTo(0, 0));
    }

    private void closeConnection() {
        setDetailMode(false);
    }

    private void setDetailMode(boolean on) {
        detailMode = on;
        View nav = findViewById(R.id.nav_group);
        View connect = findViewById(R.id.group_connect);
        if (nav != null) nav.setVisibility(on ? View.GONE : View.VISIBLE);
        if (detailBackbar != null) detailBackbar.setVisibility(on ? View.VISIBLE : View.GONE);
        if (connect != null) connect.setVisibility(on ? View.VISIBLE : View.GONE);
        if (saveBar != null) saveBar.setVisibility(on ? View.VISIBLE : View.GONE);
        if (groupViews != null) {
            for (int i = 0; i < groupViews.length; i++) {
                if (groupViews[i] == null) continue;
                groupViews[i].setVisibility(on ? View.GONE
                        : (i == currentGroup ? View.VISIBLE : View.GONE));
            }
        }
        View contentRoot = findViewById(R.id.content_root);
        if (contentRoot != null) {
            int navH = ThemeColors.navigationBarHeight(this);
            contentRoot.setPadding(0, ThemeColors.statusBarHeight(this), 0,
                    dp(on ? 176 : 48) + navH);
        }
        if (on) {
            renderProfileList();
            updateActiveStrip();
        }
    }

    @Override
    public void onBackPressed() {
        if (detailMode) { closeConnection(); return; }
        super.onBackPressed();
    }

    // ---------------------------------------------------------------- required permissions

    private void openAccessibilitySettings() {
        try {
            startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } catch (Throwable t) { toast("无法打开无障碍设置"); }
    }

    private void openOverlaySettings() {
        try {
            Intent i = new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                    Uri.parse("package:" + getPackageName()));
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
        } catch (Throwable t) { toast("无法打开悬浮窗设置"); }
    }

    private boolean overlayGranted() {
        return Build.VERSION.SDK_INT < Build.VERSION_CODES.M || Settings.canDrawOverlays(this);
    }

    /** Two required permissions, each row actionable, no prose explaining them. */
    private void updatePermissions() {
        boolean a11y = accessibilityEnabled();
        boolean overlay = overlayGranted();
        int ready = (a11y ? 1 : 0) + (overlay ? 1 : 0);
        if (permSummary != null) permSummary.setText(ready + " / 2 已就绪");
        if (permBar != null) {
            boolean all = ready == 2;
            permBar.setProgressDrawable(getDrawable(all
                    ? R.drawable.progress_permbar : R.drawable.progress_permbar_miss));
            // .permbar i { transition:width .25s }
            if (!Motion.reduced(this) && android.os.Build.VERSION.SDK_INT >= 24) {
                android.animation.ValueAnimator a =
                        android.animation.ValueAnimator.ofInt(permBar.getProgress(), ready);
                a.setDuration(250);
                a.addUpdateListener(an -> permBar.setProgress((Integer) an.getAnimatedValue()));
                a.start();
            } else {
                permBar.setProgress(ready);
            }
        }
        if (modelDot != null) {
            modelDot.setBackgroundResource(ready == 2
                    ? R.drawable.bg_dot_ok : R.drawable.bg_dot_off);
        }
        statePill(permA11yState, a11y, "已开启", "去开启");
        statePill(permOverlayState, overlay, "已授权", "去授权");
    }

    private void statePill(TextView v, boolean ok, String yes, String no) {
        if (v == null) return;
        v.setText(ok ? yes : no);
        v.setBackgroundResource(ok ? R.drawable.bg_pill_ok : R.drawable.bg_pill_warn);
        v.setTextColor(getColorCompat(ok ? R.color.success_text : R.color.fail_text));
    }

    // ---------------------------------------------------------------- active model card

    private void updateModelStrip() {
        LlmProfile p = prefs.activeProfile();
        String m = p.model == null || p.model.isEmpty() ? "未设置模型" : p.model;
        if (modelStripName != null) modelStripName.setText(p.displayName() + " · " + m);
        // Same EARNED status as the WebView: no config -> 未配置, untested ->
        // 待验证, real test passed -> 生效中. ConnTrust is the single source.
        if (modelStripMeta != null) {
            modelStripMeta.setText(hostOf(p.baseUrl) + " · " + ConnTrust.label(this, p));
        }
        if (modelDot != null) {
            modelDot.setBackgroundResource(ConnTrust.verified(this, p)
                    ? R.drawable.bg_dot_ok : R.drawable.bg_dot_off);
        }
        updateActiveStrip();
    }

    private void updateActiveStrip() {
        if (activeStripLabel == null) return;
        LlmProfile p = prefs.activeProfile();
        String m = p.model == null || p.model.isEmpty() ? "未设置模型" : p.model;
        activeStripLabel.setText(p.displayName() + " · " + m);
    }

    private static String hostOf(String url) {
        if (url == null || url.trim().isEmpty()) return "未填写地址";
        String u = url.trim().replaceFirst("^https?://", "");
        int slash = u.indexOf('/');
        if (slash > 0) u = u.substring(0, slash);
        return u.isEmpty() ? "未填写地址" : u;
    }

    // ---------------------------------------------------------------- radio profile list

    /** Visible replacement for the hidden Spinner: circle switches active,
     *  row body loads that profile into the editor without activating it. */
    private void renderProfileList() {
        if (profileList == null) return;
        profileList.removeAllViews();
        List<LlmProfile> list = prefs.listProfiles();
        String activeId = prefs.activeProfileId();
        for (LlmProfile p : list) {
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(android.view.Gravity.CENTER_VERTICAL);
            row.setBackgroundResource(R.drawable.bg_row_ripple);
            row.setMinimumHeight(getResources().getDimensionPixelSize(R.dimen.touch_target));

            TextView radio = UiSheet.radio(this, p.id.equals(activeId));
            radio.setContentDescription("启用 " + p.displayName());
            final String id = p.id;
            radio.setOnClickListener(v -> switchToProfile(id));
            row.addView(radio);

            LinearLayout text = new LinearLayout(this);
            text.setOrientation(LinearLayout.VERTICAL);
            TextView name = new TextView(this);
            name.setText(p.displayName());
            name.setTextColor(getColorCompat(R.color.text_primary));
            name.setTextSize(Ui.sp(this, R.dimen.text_body));
            name.setTypeface(name.getTypeface(), android.graphics.Typeface.BOLD);
            TextView meta = new TextView(this);
            meta.setText(hostOf(p.baseUrl) + " · " + (p.model == null ? "" : p.model));
            meta.setTextColor(getColorCompat(R.color.text_hint));
            meta.setTextSize(Ui.sp(this, R.dimen.text_caption));
            text.addView(name);
            text.addView(meta);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0,
                    LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
            row.addView(text, lp);
            row.setOnClickListener(v -> editProfile(p));
            profileList.addView(row);
        }
    }

    private void switchToProfile(String target) {
        if (target.equals(editingProfileId) && target.equals(prefs.activeProfileId())) {
            toast("已在使用这套配置");
            return;
        }
        prefs.upsertProfile(formLlmProfile(editingProfileId));
        prefs.setActiveProfileId(target);
        editingProfileId = target;
        load();
        refreshProfileSpinner();
        updateStatus();
        toast("已启用「" + prefs.activeProfile().displayName() + "」");
    }

    /** Load a profile into the form without changing which one is active. */
    private void editProfile(LlmProfile p) {
        if (p == null) return;
        editingProfileId = p.id;
        baseUrl.setText(p.baseUrl == null ? "" : p.baseUrl);
        apiKey.setText(p.apiKey == null ? "" : p.apiKey);
        model.setText(p.model == null ? "" : p.model);
        systemPrompt.setText(p.systemPrompt == null ? "" : p.systemPrompt);
        fullEndpoint.setChecked(p.fullEndpoint);
        timeout.setText(String.valueOf(p.timeoutSeconds));
        if (editTitle != null) editTitle.setText("编辑 · " + p.displayName());
        ScrollView scroll = findViewById(R.id.scroll_root);
        View card = findViewById(R.id.card_endpoint);
        if (scroll != null && card != null) {
            scroll.post(() -> scroll.smoothScrollTo(0, Math.max(0, card.getTop() - dp(16))));
        }
    }

    private void updateStatus() {
        boolean a11y = accessibilityEnabled();
        boolean overlay = Build.VERSION.SDK_INT < Build.VERSION_CODES.M
                || Settings.canDrawOverlays(this);
        StringBuilder b = new StringBuilder();
        b.append(a11y ? "无障碍读屏已开启" : "无障碍读屏未开启").append('\n');
        b.append(overlay ? "悬浮窗权限已开启" : "悬浮窗权限未开启").append('\n');
        b.append("请求端点：").append(safeEndpoint(prefs.snapshot())).append('\n');
        b.append("当前配置：").append(prefs.activeProfile().displayName())
                .append("（共 ").append(prefs.profileCount()).append(" 套）").append('\n');
        b.append("当前模式：").append(prefs.isEnabled() ? "启用" : "停用")
                .append("   ·   知识库：").append(prefs.isKnowledgeEnabled() ? "开" : "关")
                .append("   ·   过滤规则：").append(prefs.isFilterEnabled()
                        ? String.valueOf(FilterRuleStore.enabledCount(this)) : "关")
                .append("   ·   外观：").append(labelOf(prefs.getThemeMode()));
        status.setText(b.toString());
        updatePermissions();
        updateModelStrip();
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
        s.append(total).append(" 个资料 · ").append(enabled).append(" 个启用");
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

    private void toast(String s) { UiToast.show(this, s); }

    @Override
    protected void onDestroy() {
        if (overlayPreview != null) overlayPreview.hide();
        network.shutdownNow();
        super.onDestroy();
    }
}
