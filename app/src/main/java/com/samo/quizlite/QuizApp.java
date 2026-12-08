package com.samo.quizlite;

import android.app.Application;

/** Installs the platform XML parser once, before any Activity can import a document. */
public class QuizApp extends Application {
    @Override
    public void onCreate() {
        // Must be first: on devices without adb (HarmonyOS compatibility layer),
        // this is the only way to learn why a launch failed.
        CrashLog.install(this);
        super.onCreate();
        DocumentParser.installFactory(AndroidXmlEvents.FACTORY);
    }
}
