package com.samo.quizlite;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;

/**
 * The actual LAUNCHER entry point.
 *
 * Why this exists: a theme attribute is resolved in Activity.performCreate,
 * BEFORE onCreate(). If a vendor / HarmonyOS compatibility layer chokes on an
 * application-level theme attribute, MainActivity.onCreate never runs and no
 * try/catch inside it can ever show a crash log. That produced an endless
 * "opens -> crashes -> opens -> crashes" loop with no diagnostics.
 *
 * This Activity declares a pure platform theme (no custom style, no custom
 * drawable, no XML layout). It only reads an app-private text file and either
 * shows a programmatic diagnostics screen or forwards to MainActivity. There
 * is essentially nothing here that a trimmed framework can fail to resolve.
 */
public class SafeModeActivity extends Activity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        String log;
        try {
            log = CrashLog.readIfCurrent(this);
        } catch (Throwable t) {
            log = null;
        }

        if (log != null) {
            CrashLog.showSafeScreen(this, "检测到上次启动崩溃", log);
            return;
        }

        try {
            // Same task: SafeModeActivity has noHistory=true and finishes,
            // leaving the WebUI as the only entry in the back stack.
            // WebUiActivity itself falls back to MainActivity.class if the
            // the system web kernel cannot be created (see its fallbackToNative).
            Intent ui = new Intent(this, WebUiActivity.class);
            if (getIntent().getExtras() != null) ui.putExtras(getIntent().getExtras());
            startActivity(ui);
            finish();
        } catch (Throwable t) {
            // Second-level fallback: if the WebUI host cannot be started at all,
            // try the original native settings UI before giving up.
            try {
                startActivity(new Intent(this, MainActivity.class));
                finish();
                return;
            } catch (Throwable t2) {
                try { CrashLog.record(this, t2); } catch (Throwable ignored) {}
            }
            try { CrashLog.record(this, t); } catch (Throwable ignored) {}
            CrashLog.showSafeScreen(this, "无法打开主界面", CrashLog.readIfCurrent(this));
        }
    }
}
