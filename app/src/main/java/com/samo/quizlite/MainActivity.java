package com.samo.quizlite;

import android.Manifest;
import android.app.Activity;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.text.InputType;
import android.view.View;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** The entire UI of the app: one settings screen. */
public class MainActivity extends Activity {
    private final ExecutorService network = Executors.newSingleThreadExecutor();

    private QuizPrefs prefs;
    private Spinner preset;
    private EditText baseUrl, apiKey, model, systemPrompt, timeout, maxChars, alpha, autoDismiss;
    private CheckBox fullEndpoint, showKey, enabled, volumeTrigger, volumeUp, floatingTrigger;
    private TextView result, status;
    private boolean spinnerReady = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);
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
        fullEndpoint = findViewById(R.id.full_endpoint);
        showKey = findViewById(R.id.show_key);
        enabled = findViewById(R.id.enabled);
        volumeTrigger = findViewById(R.id.volume_trigger);
        volumeUp = findViewById(R.id.volume_up);
        floatingTrigger = findViewById(R.id.floating_trigger);
        result = findViewById(R.id.result);
        status = findViewById(R.id.status);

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
                // The last entry ("自定义") leaves the current values alone.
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

        showKey.setOnCheckedChangeListener((button, checked) -> apiKey.setInputType(
                InputType.TYPE_CLASS_TEXT | (checked
                        ? InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD
                        : InputType.TYPE_TEXT_VARIATION_PASSWORD)));

        findViewById(R.id.save).setOnClickListener(v -> save());
        findViewById(R.id.test).setOnClickListener(v -> testConnection());
        findViewById(R.id.history).setOnClickListener(v -> {
            try {
                startActivity(new Intent(this, HistoryActivity.class));
            } catch (Exception e) {
                toast("无法打开历史问答");
            }
        });
        findViewById(R.id.open_a11y).setOnClickListener(v -> {
            try {
                startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            } catch (Exception e) {
                toast("无法打开无障碍设置");
            }
        });
        findViewById(R.id.open_overlay).setOnClickListener(v -> {
            try {
                Intent i = new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                        Uri.parse("package:" + getPackageName()));
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(i);
            } catch (Exception e) {
                toast("无法打开悬浮窗设置");
            }
        });

        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1);
        }
        QuizController.onSettingsChanged(this);
        updateStatus();
    }

    @Override
    protected void onResume() {
        super.onResume();
        updateStatus();
    }

    private void load() {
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
        // Keep the spinner consistent with what is actually saved. Otherwise reopening the
        // app shows "DeepSeek" at position 0 while the saved URL is a custom gateway, and
        // an accidental tap on the spinner silently rewrites the endpoint (classic 401).
        preset.setSelection(prefs.presetIndexFor(prefs.getBaseUrl()), false);
    }

    private void save() {
        prefs.setBaseUrl(text(baseUrl));
        prefs.setApiKey(text(apiKey));
        prefs.setModel(text(model));
        String prompt = text(systemPrompt);
        prefs.setSystemPrompt(prompt.isEmpty() ? TextAggregator.DEFAULT_SYSTEM_PROMPT : prompt);
        prefs.setFullEndpoint(fullEndpoint.isChecked());
        prefs.setEnabled(enabled.isChecked());
        prefs.setVolumeTriggerEnabled(volumeTrigger.isChecked());
        prefs.setVolumeUpTrigger(volumeUp.isChecked());
        prefs.setFloatingTriggerEnabled(floatingTrigger.isChecked());
        prefs.setTimeoutSeconds(intOf(timeout, 30));
        prefs.setMaxChars(intOf(maxChars, TextAggregator.DEFAULT_MAX_CHARS));
        prefs.setOverlayAlpha(intOf(alpha, 0xD9));
        prefs.setAutoDismissSeconds(intOf(autoDismiss, 20));
        QuizController.onSettingsChanged(this);
        updateStatus();
        result.setText("已保存。现在可以连按 3 下音量下键，或点通知栏「立即答题」。");
        toast("设置已保存");
    }

    /** Builds a snapshot from the *form* (not necessarily saved yet) for the test button. */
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
        result.setText("正在测试：" + safeEndpoint(s));
        Button test = findViewById(R.id.test);
        test.setEnabled(false);
        network.execute(() -> {
            String message;
            try {
                String reply = QuizClient.test(s);
                message = "✅ 连接成功，模型回复：" + AnswerCleaner.clean(reply);
            } catch (Throwable t) {
                message = "❌ 失败：" + (t.getMessage() == null
                        ? t.getClass().getSimpleName() : t.getMessage());
            }
            final String out = message;
            runOnUiThread(() -> {
                result.setText(out);
                test.setEnabled(true);
            });
        });
    }

    private String safeEndpoint(QuizPrefs.Snapshot s) {
        try {
            return EndpointNormalizer.normalize(s.baseUrl, s.fullEndpoint);
        } catch (Exception e) {
            return "(地址不合法：" + e.getMessage() + ")";
        }
    }

    private void updateStatus() {
        boolean a11y = accessibilityEnabled();
        boolean overlay = Build.VERSION.SDK_INT < Build.VERSION_CODES.M
                || Settings.canDrawOverlays(this);
        StringBuilder b = new StringBuilder("权限状态：\n");
        b.append(a11y ? "✓ 无障碍读屏已开启" : "✗ 无障碍读屏未开启").append('\n');
        b.append(overlay ? "✓ 悬浮窗权限已开启" : "✗ 悬浮窗权限未开启").append('\n');
        b.append("请求端点：").append(safeEndpoint(prefs.snapshot()));
        b.append("\n当前模式：").append(prefs.isEnabled() ? "启用" : "停用");
        status.setText(b.toString());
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
        } catch (Exception e) {
            return false;
        }
    }

    private static String text(EditText e) {
        return e.getText() == null ? "" : e.getText().toString().trim();
    }

    private static int intOf(EditText e, int fallback) {
        try {
            return Integer.parseInt(text(e));
        } catch (Exception ex) {
            return fallback;
        }
    }

    private void toast(String s) {
        Toast.makeText(this, s, Toast.LENGTH_SHORT).show();
    }

    @Override
    protected void onDestroy() {
        network.shutdownNow();
        super.onDestroy();
    }
}
