package com.samo.quizlite;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.util.Log;
import android.view.KeyEvent;
import android.view.accessibility.AccessibilityEvent;
import android.widget.Toast;

/**
 * The only service in the app. It reads the foreground window on demand and listens for
 * the three-press volume shortcut. Nothing else: no event watching, no gestures, no screenshots.
 *
 * Why setServiceInfo() is done manually: several ROMs (MIUI/HyperOS/ColorOS and some
 * Android 13+ builds) ignore the static flagRequestFilterKeyEvents declaration and never
 * deliver hardware keys to onKeyEvent(). Re-applying the flag at connection time is the
 * reliable way to make the shortcut work everywhere.
 */
public class QuizAccessibilityService extends AccessibilityService {
    private static final String TAG = "QuizLiteA11y";

    private final QuizTriggerDetector detector = new QuizTriggerDetector();

    @Override
    public void onServiceConnected() {
        super.onServiceConnected();
        Log.i(TAG, "connected");

        try {
            AccessibilityServiceInfo info = getServiceInfo();
            if (info != null) {
                info.flags |= AccessibilityServiceInfo.FLAG_REQUEST_FILTER_KEY_EVENTS;
                info.flags |= AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;
                setServiceInfo(info);
                Log.i(TAG, "key filter flag re-applied at runtime");
            }
        } catch (Throwable t) {
            Log.w(TAG, "setServiceInfo failed: " + t);
        }

        QuizController.attach(this);
        QuizController.onServiceReady(this);
        toast("轻答已就绪：连按 3 下音量下键即可答题");
    }

    /**
     * Three presses inside 900 ms. The first two are passed through so the user can still
     * change the volume; only the third is consumed. A short toast fires immediately on
     * the third press so "the key was not received" can be told apart from "the request failed".
     */
    @Override
    protected boolean onKeyEvent(KeyEvent event) {
        if (event == null || event.getAction() != KeyEvent.ACTION_DOWN) return false;

        QuizPrefs prefs = new QuizPrefs(this);
        if (!prefs.isVolumeTriggerEnabled()) return false;

        int key = event.getKeyCode();
        boolean useUp = prefs.isVolumeUpTrigger();
        if (key != (useUp ? KeyEvent.KEYCODE_VOLUME_UP : KeyEvent.KEYCODE_VOLUME_DOWN)) {
            return false;
        }
        if (!detector.onVolumeDown(event.getEventTime())) return false;

        toast("已触发答题…");
        QuizController.trigger(getApplicationContext(), useUp ? "volume_up_x3" : "volume_down_x3");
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

    private void toast(String message) {
        try {
            Toast.makeText(getApplicationContext(), message, Toast.LENGTH_SHORT).show();
        } catch (Throwable ignored) {
            // A few ROMs block background Toasts; the ongoing notification still works.
        }
    }
}
