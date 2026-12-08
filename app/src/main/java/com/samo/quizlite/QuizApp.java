package com.samo.quizlite;

import android.app.Application;

/** Installs the platform XML parser once, before any Activity can import a document. */
public class QuizApp extends Application {
    @Override
    public void onCreate() {
        // Must be first: on devices without adb (HarmonyOS compatibility layer),
        // this is the only way to learn why a launch failed.
        try { CrashLog.install(this); } catch (Throwable ignored) {}
        super.onCreate();
        // On some vendor compatibility layers android.util.Xml can throw at
        // class-init time. Losing the accelerated parser is recoverable; a
        // crash here would make the app impossible to open at all.
        try {
            DocumentParser.installFactory(AndroidXmlEvents.FACTORY);
        } catch (Throwable t) {
            android.util.Log.w("QuizLite", "platform XML parser unavailable", t);
        }
    }
}
