package com.samo.quizlite;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

public class QuizActionReceiver extends BroadcastReceiver {
    public static final String ACTION_TRIGGER = "com.samo.quizlite.TRIGGER";
    public static final String ACTION_TOGGLE = "com.samo.quizlite.TOGGLE";
    public static final String ACTION_DISMISS = "com.samo.quizlite.DISMISS";

    @Override
    public void onReceive(Context context, Intent intent) {
        Context app = context.getApplicationContext();
        String action = intent.getAction();
        if (ACTION_TRIGGER.equals(action)) {
            QuizController.trigger(app, "notification");
        } else if (ACTION_DISMISS.equals(action)) {
            QuizController.dismiss();
        } else if (ACTION_TOGGLE.equals(action)) {
            QuizPrefs prefs = new QuizPrefs(app);
            boolean next = !prefs.isEnabled();
            prefs.setEnabled(next);
            QuizController.onSettingsChanged(app);
            if (!next) QuizController.dismiss();
        }
    }
}
