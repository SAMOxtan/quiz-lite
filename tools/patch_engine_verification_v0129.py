#!/usr/bin/env python3
"""v0.12.9 verification: M5 lock-starvation pattern + real boot timing gate."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AU = os.path.join(ROOT, "tools/audit_analogues.py")
CT = os.path.join(ROOT, "tools/ui_contract.py")
QT = os.path.join(ROOT, "app/src/test/java/com/samo/quizlite/QuizLogicTest.java")
YML = os.path.join(ROOT, ".github/workflows/build.yml")


def rep(s, a, b, label):
    if a not in s:
        raise SystemExit("PATCH_MISSING " + label)
    return s.replace(a, b, 1)


def main():
    # ------------------------------------------------- audit_analogues: M5
    a = open(AU, encoding="utf-8").read()
    if "M5" not in a:
        a = rep(a,
'''EP = read("app/src/main/java/com/samo/quizlite/EnhancedParser.java")''',
'''EP = read("app/src/main/java/com/samo/quizlite/EnhancedParser.java")
MI = read("app/src/main/java/com/samo/quizlite/MoonseekIndex.java")
WU = read("app/src/main/java/com/samo/quizlite/WebUiActivity.java")''', "audit vars")

        a = rep(a,
'''    "M4": "M4 反馈不可见 / 不一致 / 不诚实（← 进度挤成竖列）",''',
'''    "M4": "M4 反馈不可见 / 不一致 / 不诚实（← 进度挤成竖列）",
    "M5": "M5 持锁等待饿死跨线程回调（← 先假超时30s、再报真因）",''', "audit labels")

        anchor = "# ============================================================ report"
        if anchor not in a:
            raise SystemExit("PATCH_MISSING audit report anchor")
        block = r'''# ============================================================ M5 持锁等待
# NEW pattern learned from the v0.12.9 report: "先是引擎启动超时25秒，
# 然后才是提示WasmGC实例化失败". The 25s was MANUFACTURED by our own lock:
# a synchronized instance method awaited a latch (await does NOT release a
# monitor), while the WebView JavaBridge thread needed that same monitor for
# wasmBase64(). Every engine callback queued behind it for the full timeout.
chk("M5", "ensureReady 不是 synchronized 实例方法",
    "public Status ensureReady()" in MI
    and "public synchronized Status ensureReady()" not in MI)
chk("M5", "await 在私有 bootLock 之外、不持实例监视器",
    "synchronized (bootLock) {" in MI and "latch.await(INIT_TIMEOUT_S" in MI
    and MI.index("synchronized (bootLock) {") < MI.index("latch.await(INIT_TIMEOUT_S"))
chk("M5", "@JavascriptInterface 不取实例监视器",
    "synchronized (MoonseekIndex.this)" not in MI
    and "synchronized (wasmLock) {" in MI,
    "wasmBase64 必须用私有锁，否则 JavaBridge 线程会被饿死")
chk("M5", "bootLock / wasmLock 是 private final Object",
    "private final Object bootLock = new Object();" in MI
    and "private final Object wasmLock = new Object();" in MI)
chk("M5", "超时是软状态 note，绝不写成 fatal / 绝不猜测 WasmGC",
    "setNote(\"检索引擎启动超时" in MI
    and "failFatal(\"检索引擎启动超时" not in MI
    and "可能不支持 WasmGC" not in MI)
chk("M5", "确定性真因优先于推测性超时，且只写一次",
    "private void failFatal(String msg)" in MI
    and "if (fatal.isEmpty()) {" in MI
    and "!fatal.isEmpty() ? fatal" in MI)
chk("M5", "ready 优先于 stale fatal（迟到的 onReady 必须被承认）",
    MI.index("if (ready) return status();") < MI.index("if (!fatal.isEmpty()) return status();"))
chk("M5", "onFatal 走 failFatal，不是旧的 fail",
    "public void onFatal(String msg) { failFatal(msg); }" in MI
    and "public void onFatal(String msg) { fail(msg); }" not in MI)
chk("M5", "CI 真的调用 ensureReady 并计时（旧 CI 只读 lazy status）",
    "probeEngineBoot()" in WU and "MS_ENGINE_BOOT ready=" in WU
    and os.path.isfile(os.path.join(ROOT, "tools/check_engine_boot.py")))
chk("M5", "全仓没有别的 @JavascriptInterface 取实例锁",
    "synchronized (this)" not in MI and "synchronized (this)" not in
    read("app/src/main/java/com/samo/quizlite/HybridBridge.java"))

'''
        a = a.replace(anchor, block + anchor, 1)
        open(AU, "w", encoding="utf-8").write(a)
        print("audit_analogues: M5 (10 invariants) added")
    else:
        print("audit_analogues M5 already present")

    # ------------------------------------------------------- ui_contract §23
    c = open(CT, encoding="utf-8").read()
    if "23. v0.12.9 ENGINE BOOT" not in c:
        marker = "# ------------------------------- 21. v0.12.7 DOM INTEGRITY + MIRRORS"
        if marker not in c:
            raise SystemExit("PATCH_MISSING §21 marker")
        block = r'''# ------------------------------- 23. v0.12.9 ENGINE BOOT LOCK POST-MORTEM
# The user saw "先是引擎启动超时25秒，然后才是提示WasmGC实例化失败".
# Root cause: a synchronized INSTANCE method awaited a CountDownLatch while
# MSHost.wasmBase64() (WebView JavaBridge thread) needed the SAME monitor.
# await() does not release a synchronized monitor, so the engine was starved
# for 25s, a SPECULATIVE timeout was written to fatal, then the real onFatal
# overwrote it. CI never caught this because it only read lazy status() and
# ran the wasm ABI in Node -- it never called ensureReady() on a device.
m29 = read("app/src/main/java/com/samo/quizlite/MoonseekIndex.java")
w29 = read("app/src/main/java/com/samo/quizlite/WebUiActivity.java")

check("public Status ensureReady()" in m29
      and "public synchronized Status ensureReady()" not in m29,
      "ensureReady must NOT hold the instance monitor")
check("private final Object bootLock = new Object();" in m29
      and "private final Object wasmLock = new Object();" in m29,
      "boot/wasm locks must be PRIVATE, unreachable from JavascriptInterface")
check("synchronized (MoonseekIndex.this)" not in m29
      and "synchronized (wasmLock) {" in m29,
      "wasmBase64 must not synchronise on the instance")
check(m29.index("synchronized (bootLock) {") < m29.index("latch.await(INIT_TIMEOUT_S"),
      "the latch await must be OUTSIDE every monitor the JavaBridge needs")
check('setNote("检索引擎启动超时' in m29
      and 'failFatal("检索引擎启动超时' not in m29
      and "可能不支持 WasmGC" not in m29,
      "a timeout is a soft note, never a fatal diagnosis and never a guess")
check("private void failFatal(String msg)" in m29
      and "if (fatal.isEmpty()) {" in m29
      and "!fatal.isEmpty() ? fatal" in m29,
      "the deterministic real cause wins over a speculative note, logged once")
check(m29.index("if (ready) return status();") < m29.index("if (!fatal.isEmpty()) return status();"),
      "a late onReady must be honoured before any stale fatal short-circuit")
check("probeEngineBoot()" in w29 and "MS_ENGINE_BOOT ready=" in w29
      and os.path.isfile(os.path.join(ROOT, "tools/check_engine_boot.py")),
      "CI must measure REAL ensureReady() elapsed time on the device")
check("BOOT_BUDGET_MS = 8000" in read("tools/check_engine_boot.py"),
      "the boot gate must reject the old 25s fake timeout")

'''
        c = c.replace(marker, block + marker, 1)
        open(CT, "w", encoding="utf-8").write(c)
        print("ui_contract: §23 engine boot guards added")
    else:
        print("ui_contract §23 already present")

    # ---------------------------------------------------------- JVM tests
    q = open(QT, encoding="utf-8").read()
    if "awaitingInsideAnInstanceMonitor" not in q:
        q = rep(q,
'''import java.util.zip.ZipOutputStream;''',
'''import java.util.zip.ZipOutputStream;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;''', "test imports")

        anchor = "    @Test\n    public void unsupportedOrEmptyFileFailsGracefully() {"
        if anchor not in q:
            raise SystemExit("PATCH_MISSING QuizLogicTest anchor")
        block = '''    // ---------------------------------------------------------- v0.12.9
    // Pure-JDK reproduction of the "先是引擎启动超时25秒，然后才是提示
    // WasmGC实例化失败" root cause. CountDownLatch.await() does NOT release
    // a synchronized monitor (unlike Object.wait()). The old
    // `public synchronized Status ensureReady()` held `this` for 25s while
    // MSHost.wasmBase64() on the WebView JavaBridge thread needed that same
    // monitor -- so onFatal / onReady queued behind it for the whole timeout.
    @Test
    public void awaitingInsideAnInstanceMonitorStarvesTheJsBridgeThread()
            throws Exception {
        final Object monitor = new Object();      // stands for `this`
        final CountDownLatch engineDone = new CountDownLatch(1);
        final CountDownLatch jsReturned = new CountDownLatch(1);
        Thread boot = new Thread(() -> {
            synchronized (monitor) {
                try { engineDone.await(2, TimeUnit.SECONDS); }
                catch (InterruptedException ignored) {}
            }
        }, "old-ensureReady");
        boot.start();
        Thread.sleep(80);
        Thread js = new Thread(() -> {
            synchronized (monitor) { jsReturned.countDown(); }  // wasmBase64()
        }, "old-JavaBridge");
        js.start();

        // The old pattern starves the bridge for the FULL timeout.
        assertFalse("OLD: bridge must be blocked by the awaited monitor",
                jsReturned.await(400, TimeUnit.MILLISECONDS));
        engineDone.countDown();                  // monitor finally released
        assertTrue("OLD: bridge only runs after the fake timeout ends",
                jsReturned.await(2, TimeUnit.SECONDS));
        boot.join(2000);
        js.join(2000);
    }

    @Test
    public void awaitingOutsideAPrivateBootLockDoesNotStarveTheJsBridgeThread()
            throws Exception {
        final Object bootLock = new Object();   // PRIVATE, unreachable from JS
        final Object instanceMonitor = new Object();
        final CountDownLatch engineDone = new CountDownLatch(1);
        final CountDownLatch jsReturned = new CountDownLatch(1);
        Thread boot = new Thread(() -> {
            synchronized (bootLock) { /* create latch only */ }
            try { engineDone.await(2, TimeUnit.SECONDS); }
            catch (InterruptedException ignored) {}
        }, "new-ensureReady");
        boot.start();
        Thread.sleep(80);
        Thread js = new Thread(() -> {
            synchronized (instanceMonitor) { jsReturned.countDown(); }
        }, "new-JavaBridge");
        js.start();

        assertTrue("NEW: JavaBridge returns immediately, so onFatal/onReady "
                        + "arrive in milliseconds instead of after 25s",
                jsReturned.await(400, TimeUnit.MILLISECONDS));
        engineDone.countDown();
        boot.join(2000);
        js.join(2000);
    }

'''
        q = q.replace(anchor, block + anchor, 1)
        open(QT, "w", encoding="utf-8").write(q)
        print("QuizLogicTest: 2 pure-JDK lock-starvation tests added")
    else:
        print("QuizLogicTest already updated")

    # ------------------------------------------------------------- CI gate
    y = open(YML, encoding="utf-8").read()
    if "MS_ENGINE_BOOT_OK" not in y:
        y = rep(y,
'''          echo "=== collect logcat ===" | tee -a "$DIAG"
          adb logcat -d -b crash -b main -v threadtime >> "$DIAG" 2>&1 || true''',
'''          # v0.12.9: the engine boot probe runs on a background thread after
          # onPageFinished. Wait for its log line before dumping the buffer.
          for i in $(seq 1 12); do
            if adb logcat -d -b main -v threadtime 2>/dev/null | grep -q "MS_ENGINE_BOOT"; then break; fi
            sleep 1
          done
          echo "=== collect logcat ===" | tee -a "$DIAG"
          adb logcat -d -b crash -b main -v threadtime >> "$DIAG" 2>&1 || true''', "CI boot wait")

        y = rep(y,
'''            echo "WEBUI_V8_OK back-consumed+global-surface+progress-gated" | tee -a "$DIAG"
          fi''',
'''            echo "WEBUI_V8_OK back-consumed+global-surface+progress-gated" | tee -a "$DIAG"
          fi
          # v0.12.9 HARD GATE: ensureReady() must boot (or report the REAL
          # WasmGC error) in well under the old 25s fake timeout.
          python3 tools/check_engine_boot.py "$DIAG" | tee -a "$DIAG"
          if [ "${PIPESTATUS[0]}" -ne 0 ]; then
            echo "::error::engine boot gate failed (fake 25s timeout / no real cause / probe missing)"; exit 1
          fi''', "CI boot gate")
        open(YML, "w", encoding="utf-8").write(y)
        print("build.yml: boot wait + MS_ENGINE_BOOT gate added")
    else:
        print("build.yml boot gate already present")

    print("PATCH_ENGINE_VERIFICATION_V0129_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
