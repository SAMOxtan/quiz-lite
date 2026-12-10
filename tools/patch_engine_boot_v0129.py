#!/usr/bin/env python3
"""v0.12.9 — fix the FAKE 25s engine-start timeout.

POST-MORTEM (user report: "先是引擎启动超时25秒，然后才是提示WasmGC实例化失败")
--------------------------------------------------------------------------
`ensureReady()` was a `synchronized` INSTANCE METHOD and called
`initLatch.await(25s)` INSIDE that monitor. CountDownLatch.await() does NOT
release a synchronized monitor (unlike Object.wait()). Meanwhile the engine's
very first JS action is `MSHost.wasmBase64()`, which was
`synchronized (MoonseekIndex.this)` -- the SAME monitor, on the WebView
JavaBridge thread. It was starved for the entire 25 seconds.

So the sequence the user saw was manufactured by our own lock, not by a slow
WebView:

  t=0     ensureReady() takes `this`, starts awaiting 25s
  t=0+    JS boot() calls wasmBase64() -> BLOCKED on `this`
          (onReady / onFatal share that JavaBridge thread, so they queue too)
  t=25s   await times out -> fatal = "检索引擎启动超时（25s），可能不支持 WasmGC"
          -> user sees the FIRST (speculative, wrong) message; ensureReady
          returns and RELEASES the monitor
  t=25s+  wasmBase64() finally returns -> WebAssembly.instantiate runs ->
          HarmonyOS WebView lacks WasmGC/js-string-builtins -> onFatal() ->
          fatal OVERWRITTEN with the REAL reason
          -> user sees "WasmGC 实例化失败" as the SECOND message

Two bugs on top of the deadlock:
  * `fail()` let any later caller overwrite `fatal`, so a speculative timeout
    was shown before the deterministic root cause.
  * `ensureReady()` short-circuited on `!fatal.isEmpty()`, so even if the
    engine later reported ready, a stale failure kept it marked unusable.

Fix:
  1. `ensureReady()` no longer holds the instance monitor while awaiting; a
     PRIVATE `bootLock` guards only latch creation. No JavascriptInterface can
     ever take that lock.
  2. `wasmBase64()` uses a PRIVATE `wasmLock` instead of `this`, and wasmB64 is
     volatile (247 KB asset -> ~330 KB Base64, read once, off the UI path).
  3. Split `fatal` (deterministic hard failure: onFatal / WebView cannot be
     created) from `note` (soft "not ready yet" state). A timeout writes ONLY
     a neutral note, never guesses WasmGC, and can never overwrite a real
     failure. `status().message` prefers the real cause.
  4. `if (ready)` is checked BEFORE `if (!fatal.isEmpty())`, so a late onReady
     is honoured even if a stale failure string exists.

After this fix a device without WasmGC reports the REAL error in well under a
second, and the whole-library fallback (QuizController) kicks in immediately
instead of after a 25s blank wait. The WebView kernel limitation itself is
unchanged -- this fixes the diagnostic chain and the time-to-fallback.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MI = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/MoonseekIndex.java")
WU = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/WebUiActivity.java")


def rep(s, a, b, label):
    if a not in s:
        raise SystemExit("PATCH_MISSING " + label)
    return s.replace(a, b, 1)


def main():
    # ------------------------------------------------------------ MoonseekIndex
    s = open(MI, encoding="utf-8").read()
    if "bootLock" not in s:
        s = rep(s,
'''    private volatile WebView web;
    private volatile CountDownLatch initLatch;
    private volatile boolean ready;
    private volatile String fatal = "";
    private volatile int docCount;
    private volatile int termCount;
    private volatile boolean restored;
    private String wasmB64;''',
'''    /* PRIVATE locks. The old code awaited initLatch while holding the
       INSTANCE monitor (`public synchronized ensureReady`), and
       Host.wasmBase64() took that same monitor on the WebView JavaBridge
       thread. That starved the engine for the full 25s timeout and produced
       a FAKE "启动超时" before the real WasmGC error could be reported.
       No JavascriptInterface method may ever synchronise on `this`. */
    private final Object bootLock = new Object();
    private final Object wasmLock = new Object();

    private volatile WebView web;
    private volatile CountDownLatch initLatch;
    private volatile boolean ready;
    /** Deterministic hard failure: onFatal / WebView creation failure. */
    private volatile String fatal = "";
    /** Soft "not ready yet" state: a timeout is NOT a diagnosis. */
    private volatile String note = "";
    private volatile int docCount;
    private volatile int termCount;
    private volatile boolean restored;
    private volatile String wasmB64;''', "fields")

        s = rep(s,
'''        s.restored = restored;
        s.message = ready ? "" : (fatal.isEmpty() ? "检索引擎尚未就绪" : fatal);
        return s;''',
'''        s.restored = restored;
        // A real failure always wins over a speculative timeout note.
        s.message = ready ? ""
                : (!fatal.isEmpty() ? fatal
                : (note.isEmpty() ? "检索引擎尚未就绪" : note));
        return s;''', "status")

        old = '''    /** Idempotent. Safe to call from a background thread. */
    public synchronized Status ensureReady() {
        if (ready || !fatal.isEmpty()) return status();
        if (initLatch == null) {
            initLatch = new CountDownLatch(1);
            main.post(() -> {
                try {
                    WebView w = new WebView(app);
                    w.setBackgroundColor(Color.TRANSPARENT);
                    WebSettings st = w.getSettings();
                    st.setJavaScriptEnabled(true);
                    st.setAllowFileAccess(true);
                    st.setAllowContentAccess(false);
                    st.setDomStorageEnabled(false);
                    st.setDatabaseEnabled(false);
                    st.setCacheMode(WebSettings.LOAD_NO_CACHE);
                    st.setMediaPlaybackRequiresUserGesture(true);
                    w.addJavascriptInterface(new Host(), "MSHost");
                    w.setWebViewClient(new WebViewClient());
                    web = w;
                    w.loadUrl(PAGE);
                } catch (Throwable t) {
                    fail("WebView 创建失败：" + t);
                }
            });
        }
        try {
            if (!initLatch.await(INIT_TIMEOUT_S, TimeUnit.SECONDS)) {
                fail("检索引擎启动超时（" + INIT_TIMEOUT_S + "s），系统 WebView 可能不支持 WasmGC");
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
        return status();
    }

    private void fail(String msg) {
        fatal = msg;
        Log.e(TAG, msg);
        CountDownLatch l = initLatch;
        if (l != null) l.countDown();
    }'''
        new = '''    /** Idempotent. Safe to call from a background thread.
        MUST NOT be `synchronized`: awaiting while holding the instance
        monitor starves every JavascriptInterface callback (see bootLock). */
    public Status ensureReady() {
        // Order matters: a late onReady must be honoured even if a stale
        // failure string is present. The old `ready || !fatal.isEmpty()`
        // short-circuit kept a recovered engine marked as broken forever.
        if (ready) return status();
        if (!fatal.isEmpty()) return status();

        final CountDownLatch latch;
        synchronized (bootLock) {
            if (initLatch == null) {
                initLatch = new CountDownLatch(1);
                main.post(() -> {
                    try {
                        WebView w = new WebView(app);
                        w.setBackgroundColor(Color.TRANSPARENT);
                        WebSettings st = w.getSettings();
                        st.setJavaScriptEnabled(true);
                        st.setAllowFileAccess(true);
                        st.setAllowContentAccess(false);
                        st.setDomStorageEnabled(false);
                        st.setDatabaseEnabled(false);
                        st.setCacheMode(WebSettings.LOAD_NO_CACHE);
                        st.setMediaPlaybackRequiresUserGesture(true);
                        w.addJavascriptInterface(new Host(), "MSHost");
                        w.setWebViewClient(new WebViewClient());
                        web = w;
                        w.loadUrl(PAGE);
                    } catch (Throwable t) {
                        failFatal("WebView 创建失败：" + t);
                    }
                });
            }
            latch = initLatch;
        }
        // CRITICAL: await OUTSIDE every monitor a JavascriptInterface could
        // need. bootLock is private and only guards latch creation above.
        try {
            if (!latch.await(INIT_TIMEOUT_S, TimeUnit.SECONDS)) {
                // Timeout is a SOFT state, not a diagnosis. Never guess the
                // cause ("可能不支持 WasmGC") and never overwrite a real
                // onFatal message. After the lock fix, onFatal/onReady arrive
                // in well under a second on every device.
                setNote("检索引擎启动超时（" + INIT_TIMEOUT_S
                        + "s），引擎尚未回报状态；可重建索引或检查系统 WebView");
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
        return status();
    }

    /** Deterministic hard failure. First real cause wins; a late timeout
        note can never replace it, and duplicate onFatal calls log once. */
    private void failFatal(String msg) {
        synchronized (bootLock) {
            if (fatal.isEmpty()) {
                fatal = msg;
                Log.e(TAG, msg);
            }
        }
        CountDownLatch l = initLatch;
        if (l != null) l.countDown();
    }

    private void setNote(String msg) {
        synchronized (bootLock) {
            if (fatal.isEmpty() && note.isEmpty()) note = msg;
        }
    }'''
        s = rep(s, old, new, "ensureReady+fail")

        s = rep(s,
'''        @JavascriptInterface
        public String wasmBase64() {
            synchronized (MoonseekIndex.this) {
                if (wasmB64 == null) {
                    try {
                        wasmB64 = Base64.encodeToString(readAsset(WASM_ASSET), Base64.NO_WRAP);
                    } catch (Throwable t) {
                        Log.e(TAG, "wasm asset read failed", t);
                        wasmB64 = "";
                    }
                }
                return wasmB64;
            }
        }''',
'''        @JavascriptInterface
        public String wasmBase64() {
            // NEVER `synchronized (MoonseekIndex.this)`: this runs on the
            // WebView JavaBridge thread and used to be starved by
            // ensureReady() awaiting on that same monitor for 25 seconds.
            String v = wasmB64;
            if (v != null) return v;
            synchronized (wasmLock) {          // PRIVATE lock, not `this`
                if (wasmB64 == null) {
                    try {
                        wasmB64 = Base64.encodeToString(
                                readAsset(WASM_ASSET), Base64.NO_WRAP);
                    } catch (Throwable t) {
                        Log.e(TAG, "wasm asset read failed", t);
                        wasmB64 = "";
                    }
                }
                return wasmB64;
            }
        }''', "wasmBase64")

        s = rep(s,
'''            ready = true;
            CountDownLatch l = initLatch;
            if (l != null) l.countDown();''',
'''            ready = true;
            note = "";                       // clear any soft "not ready" note
            CountDownLatch l = initLatch;
            if (l != null) l.countDown();''', "onReady")

        s = rep(s,
'''        @JavascriptInterface
        public void onFatal(String msg) { fail(msg); }''',
'''        @JavascriptInterface
        public void onFatal(String msg) { failFatal(msg); }''', "onFatal")

        open(MI, "w", encoding="utf-8").write(s)
        print("MoonseekIndex: lock starvation, fatal/note split, ready-first fixed")
    else:
        print("MoonseekIndex already fixed")

    # ------------------------------------------------------- WebUiActivity probe
    s = open(WU, encoding="utf-8").read()
    if "MS_ENGINE_BOOT" not in s:
        s = rep(s,
'''            if (selftestRequested()) {
                web.evaluateJavascript(SELFTEST_JS, null);
            }''',
'''            if (selftestRequested()) {
                web.evaluateJavascript(SELFTEST_JS, null);
                probeEngineBoot();
            }''', "selftest hook")

        anchor = '''    /** `am start --ez` gives a boolean, `am start -e ... 1` gives a String. */'''
        probe = '''    /** CI-only. Measure the REAL engine boot time on the device.
        Before v0.12.9 this always took the full 25s on EVERY device, because
        ensureReady() held the instance monitor across the latch await and
        starved MSHost.wasmBase64(). The old CI never called ensureReady() --
        it only read status() (lazy) and ran the wasm ABI in Node -- which is
        exactly why the deadlock survived every green build. */
    private void probeEngineBoot() {
        new Thread(() -> {
            long t0 = android.os.SystemClock.elapsedRealtime();
            try {
                MoonseekIndex.Status st = MoonseekIndex
                        .get(getApplicationContext()).ensureReady();
                long ms = android.os.SystemClock.elapsedRealtime() - t0;
                String msg = (st.message == null ? "" : st.message)
                        .replace('\\n', ' ').replace('\\r', ' ');
                Log.i(TAG, "MS_ENGINE_BOOT ready=" + st.ready + " ms=" + ms
                        + " msg=" + msg);
            } catch (Throwable t) {
                Log.e(TAG, "MS_ENGINE_BOOT_FAILED " + t);
            }
        }, "ql-engine-boot-probe").start();
    }

'''
        s = rep(s, anchor, probe + anchor, "probe method")
        open(WU, "w", encoding="utf-8").write(s)
        print("WebUiActivity: MS_ENGINE_BOOT timing probe added")
    else:
        print("WebUiActivity probe already present")

    print("PATCH_ENGINE_BOOT_V0129_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
