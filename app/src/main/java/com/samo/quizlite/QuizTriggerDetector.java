package com.samo.quizlite;

import java.util.ArrayDeque;

/** Detects "three VOLUME_DOWN presses inside a short window". No Android types: JVM-testable. */
public class QuizTriggerDetector {
    public static final long DEFAULT_WINDOW_MILLIS = 900L;

    private final long windowMillis;
    private final int requiredPresses;
    private final ArrayDeque<Long> pressTimes = new ArrayDeque<>();

    public QuizTriggerDetector() {
        this(DEFAULT_WINDOW_MILLIS, 3);
    }

    public QuizTriggerDetector(long windowMillis, int requiredPresses) {
        this.windowMillis = windowMillis;
        this.requiredPresses = requiredPresses;
    }

    /** @return true only on the press that completes the sequence. */
    public synchronized boolean onVolumeDown(long eventTime) {
        while (!pressTimes.isEmpty() && eventTime - pressTimes.peekFirst() > windowMillis) {
            pressTimes.removeFirst();
        }
        pressTimes.addLast(eventTime);
        if (pressTimes.size() < requiredPresses) return false;
        pressTimes.clear();
        return true;
    }

    public synchronized void reset() {
        pressTimes.clear();
    }
}
