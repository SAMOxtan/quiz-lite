package com.samo.quizlite;

import android.app.Application;

/** Installs the platform XML parser once, before any Activity can import a document. */
public class QuizApp extends Application {
    @Override
    public void onCreate() {
        // Framework initialisation first: some compatibility layers do not
        // provide a usable Context (openFileOutput / getFilesDir) until
        // Application.onCreate has run its superclass.
        super.onCreate();
        // Install the crash recorder immediately afterwards. On devices
        // without adb this is the only way to learn why a launch failed.
        try { CrashLog.install(this); } catch (Throwable ignored) {}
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
