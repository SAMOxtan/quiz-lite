package com.samo.quizlite;

import android.accessibilityservice.AccessibilityService;
import android.util.Log;
import android.view.KeyEvent;
import android.view.accessibility.AccessibilityEvent;

/**
 * The only service in the app. It reads the foreground window on demand and listens for
 * the VOLUME_DOWN x3 shortcut. Nothing else: no event watching, no gestures, no screenshots.
 */
public class QuizAccessibilityService extends AccessibilityService {
    private static final String TAG = "QuizLiteA11y";

    private final QuizTriggerDetector detector = new QuizTriggerDetector();

    @Override
    public void onServiceConnected() {
        super.onServiceConnected();
        Log.i(TAG, "connected");
        QuizController.attach(this);
    }

    /**
     * Three VOLUME_DOWN presses inside 900 ms. The first two are passed through so the user
     * can still change the volume; only the third one is consumed.
     * Requires flagRequestFilterKeyEvents in res/xml/quiz_accessibility.xml.
     */
    @Override
    protected boolean onKeyEvent(KeyEvent event) {
        if (event == null
                || event.getKeyCode() != KeyEvent.KEYCODE_VOLUME_DOWN
                || event.getAction() != KeyEvent.ACTION_DOWN) {
            return false;
        }
        if (!new QuizPrefs(this).isVolumeTriggerEnabled()) return false;
        if (!detector.onVolumeDown(event.getEventTime())) return false;
        QuizController.trigger(getApplicationContext(), "volume_down_x3");
        return true;
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
        // Intentionally unused: the tree is read only when the user triggers a run.
    }

    @Override
    public void onInterrupt() {
        Log.i(TAG, "interrupted");
    }

    @Override
    public void onDestroy() {
        detector.reset();
        QuizController.detach(this);
        Log.i(TAG, "destroyed");
        super.onDestroy();
    }
}
