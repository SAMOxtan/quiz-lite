package com.samo.quizlite;

import android.app.Application;

/** Installs the platform XML parser once, before any Activity can import a document. */
public class QuizApp extends Application {
    @Override
    public void onCreate() {
        super.onCreate();
        DocumentParser.installFactory(AndroidXmlEvents.FACTORY);
    }
}
