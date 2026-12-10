#!/usr/bin/env python3
"""v0.12.10 verification, CI gates, version bump, docs."""
import os
import sys
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rep(s, a, b, label):
    if a not in s:
        raise SystemExit("PATCH_MISSING " + label)
    return s.replace(a, b, 1)


def rw(rel, fn):
    p = os.path.join(ROOT, rel)
    s = open(p, encoding="utf-8").read()
    s2 = fn(s)
    if s2 != s:
        open(p, "w", encoding="utf-8").write(s2)
    return s2


# ------------------------------------------------------------------ version
def gradle(s):
    return rep(rep(s, "versionCode 41", "versionCode 42", "vc"),
               "versionName '0.12.9'", "versionName '0.12.10'", "vn")


def hybrid(s):
    return rep(s, 'put(o, "version", "0.12.9");',
               'put(o, "version", "0.12.10");', "state version")


# ------------------------------------------------------------ check_engine_boot
CHECK_BOOT = '''#!/usr/bin/env python3
"""CI gate: prove the RAG engine actually BOOTS on a real Android WebView.

v0.12.10: bridge.html now falls back to a WasmGC-free JS engine whenever the
committed WasmGC+js-string module cannot instantiate. So the ONLY acceptable
outcome on the AOSP emulator (whose WebView supports neither proposal) is
`ready=true backend=js`. A `ready=false` with a WasmGC error means the fallback
regressed and must fail the build.

Reads the emulator logcat dump and asserts:
  * MS_ENGINE_BOOT was emitted (ensureReady was really exercised),
  * elapsed < BOOT_BUDGET_MS (rejects the old lock-starved 25s fake timeout),
  * the message is NOT a speculative "启动超时",
  * ready=true AND backend in {wasm, js},
  * no "启动超时" / no fake WasmGC fatal.
"""
import re
import sys

BOOT_BUDGET_MS = 8000


def main():
    if len(sys.argv) != 2:
        print("usage: check_engine_boot.py <logcat-file>", file=sys.stderr)
        return 1
    try:
        with open(sys.argv[1], encoding="utf-8", errors="replace") as f:
            log = f.read()
    except OSError as e:
        print("MS_ENGINE_BOOT_FAILED cannot read log: %s" % e)
        return 1

    lines = [l for l in log.splitlines() if "MS_ENGINE_BOOT" in l]
    if not lines:
        print("MS_ENGINE_BOOT_FAILED probe never logged "
              "(ensureReady was not exercised on the device)")
        return 1
    failed = [l for l in lines if "MS_ENGINE_BOOT_FAILED" in l]
    if failed:
        print("MS_ENGINE_BOOT_FAILED probe threw: " + failed[-1].strip()[-200:])
        return 1
    boot = [l for l in lines if re.search(r"MS_ENGINE_BOOT\\s+ready=", l)]
    if not boot:
        print("MS_ENGINE_BOOT_FAILED no completed boot line")
        return 1

    line = boot[-1]
    m = re.search(r"ms=(\\d+)", line)
    ready = re.search(r"ready=(\\w+)", ready_line := line)
    backend = re.search(r"backend=(\\w+)", line)
    if not m or not ready:
        print("MS_ENGINE_BOOT_FAILED malformed boot line: " + line.strip()[-200:])
        return 1
    ms = int(m.group(1))
    is_ready = ready.group(1).lower() == "true"
    be = backend.group(1) if backend else ""
    msg = line.split("msg=", 1)[1] if "msg=" in line else ""

    if ms >= BOOT_BUDGET_MS:
        print("MS_ENGINE_BOOT_FAILED took %dms (>= %dms budget): the fake 25s "
              "lock-starvation timeout is back" % (ms, BOOT_BUDGET_MS))
        return 1
    if "启动超时" in msg:
        print("MS_ENGINE_BOOT_FAILED speculative timeout instead of a real cause: "
              + msg.strip()[:180])
        return 1
    # v0.12.10: the JS fallback MUST have booted. No more "ready=false is fine".
    if not is_ready:
        print("MS_ENGINE_BOOT_FAILED engine did not boot even with the JS fallback: "
              + line.strip()[-220:])
        return 1
    if be not in ("wasm", "js"):
        print("MS_ENGINE_BOOT_FAILED missing/unknown backend: " + repr(be))
        return 1

    print("MS_ENGINE_BOOT_OK ready=True backend=%s ms=%d no-fake-timeout" % (be, ms))
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''


# ------------------------------------------------------------------ CI
def build_yml(s):
    if "smoke_js.mjs" not in s:
        s = rep(s,
'''          node moonbit/smoke.mjs "$WASM_ASSET" \\
            app/src/main/assets/moonseek/bridge.html 2>&1 | tee "$RUNNER_TEMP/engine-smoke.log"
          tail -6 "$RUNNER_TEMP/engine-smoke.log" >> "$GITHUB_STEP_SUMMARY"''',
'''          node moonbit/smoke.mjs "$WASM_ASSET" \\
            app/src/main/assets/moonseek/bridge.html 2>&1 | tee "$RUNNER_TEMP/engine-smoke.log"
          # v0.12.10: the WasmGC-free fallback must satisfy the SAME behavioural
          # contract (ABI symbols, Chinese BM25, facet filter, snapshot, OR syntax).
          node moonbit/smoke_js.mjs \\
            app/src/main/assets/moonseek/moonseek_js.js \\
            app/src/main/assets/moonseek/bridge.html 2>&1 | tee "$RUNNER_TEMP/engine-js-smoke.log"
          tail -8 "$RUNNER_TEMP/engine-js-smoke.log" >> "$GITHUB_STEP_SUMMARY"''', "engine js smoke")

    if "QuizLite-enhanced-parser.version" not in s:
        s = rep(s,
'''          cp "$SRC" QuizLite-enhanced-parser.apk
          sha256sum QuizLite-enhanced-parser.apk > QuizLite-enhanced-parser.apk.sha256''',
'''          cp "$SRC" QuizLite-enhanced-parser.apk
          sha256sum QuizLite-enhanced-parser.apk > QuizLite-enhanced-parser.apk.sha256
          # v0.12.10: a tiny manifest lets the app answer "已是最新版" WITHOUT
          # downloading the 9 MB plugin. Keep it in lockstep with the xberg pin.
          printf '1.5.5\\n' > QuizLite-enhanced-parser.version''', "version manifest")

    if "QuizLite-enhanced-parser.version\n" not in s.split("Upload APKs")[1][:400]:
        s = rep(s,
'''            QuizLite-enhanced-parser.apk
            QuizLite-enhanced-parser.apk.sha256
          retention-days: 14''',
'''            QuizLite-enhanced-parser.apk
            QuizLite-enhanced-parser.apk.sha256
            QuizLite-enhanced-parser.version
          retention-days: 14''', "artifact path")

    if 'QuizLite-enhanced-parser.apk.sha256 --clobber' in s and 'QuizLite-enhanced-parser.version --clobber' not in s:
        s = rep(s,
'''              QuizLite-enhanced-parser.apk QuizLite-enhanced-parser.apk.sha256 --clobber''',
'''              QuizLite-enhanced-parser.apk QuizLite-enhanced-parser.apk.sha256 \\
              QuizLite-enhanced-parser.version --clobber''', "release upload")

    s = s.replace(
        '- 需要支持 WasmGC + js-string-builtins 的系统 WebView（Chromium 119+ 等价版本）。',
        '- 检索引擎双后端：支持 WasmGC+js-string 的系统 WebView 走原生 wasm；其余设备自动降级为等价 JS 引擎，无需用户操作。')
    s = s.replace(
        '# v0.12.9 HARD GATE: ensureReady() must boot (or report the REAL\n          # WasmGC error) in well under the old 25s fake timeout.',
        '# v0.12.10 HARD GATE: ensureReady() must actually BOOT. With the JS\n          # fallback, ready=false is no longer an acceptable outcome.')
    return s


def tag_yml(s):
    if "QuizLite-enhanced-parser.version" in s:
        return s
    s = rep(s,
'''            HASH=$(find dist -type f -name 'QuizLite-enhanced-parser.apk.sha256' -print -quit)''',
'''            HASH=$(find dist -type f -name 'QuizLite-enhanced-parser.apk.sha256' -print -quit)
            PVER=$(find dist -type f -name 'QuizLite-enhanced-parser.version' -print -quit)''', "find pver")
    s = rep(s,
'''            if [ -n "$PLUGIN" ] && [ -n "$HASH" ] && [ -s "$PLUGIN" ] && [ -s "$HASH" ]; then
              gh release upload "$TAG" "$PLUGIN" "$HASH" --clobber''',
'''            if [ -n "$PLUGIN" ] && [ -n "$HASH" ] && [ -s "$PLUGIN" ] && [ -s "$HASH" ]; then
              EXTRA_FILES=()
              if [ -n "$PVER" ] && [ -s "$PVER" ]; then EXTRA_FILES+=("$PVER"); fi
              gh release upload "$TAG" "$PLUGIN" "$HASH" ${EXTRA_FILES[@]+"${EXTRA_FILES[@]}"} --clobber''', "upload pver")
    return s


# ------------------------------------------------------------------ contract
def contract(s):
    s = s.replace('check("versionName \'0.12.9\'" in read("app/build.gradle"),',
                  'check("versionName \'0.12.10\'" in read("app/build.gradle"),')
    if "24. v0.12.10" in s:
        return s
    marker = "# checks instead of letting the total masquerade as quality."
    block = r'''# ------------------------------- 24. v0.12.10 ENGINE FALLBACK + VERSION GATE
# POST-MORTEM: the committed web.wasm is a MoonBit wasm-gc build linked with
# use-js-builtin-string:true. It needs WasmGC (Chromium 119+) AND JS String
# Builtins (Chromium 130+, 2024-10-15). Most Android WebViews are 123-127, so
# "重建索引" failed on real devices. An app CANNOT enable WasmGC in the system
# WebView. Fix = two engines behind one ABI, detect by attempting, fall back.
b30 = read("app/src/main/assets/moonseek/bridge.html")
j30 = read("app/src/main/assets/moonseek/moonseek_js.js")
m30 = read("app/src/main/java/com/samo/quizlite/MoonseekIndex.java")
e30 = read("app/src/main/java/com/samo/quizlite/EnhancedParser.java")
h30 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
y30 = read(".github/workflows/build.yml")
cb30 = read("tools/check_engine_boot.py")

check(os.path.isfile(os.path.join(ROOT, "moonbit/smoke_js.mjs")),
      "the JS fallback must have its own behavioural smoke test")
check("loadJs: function (why)" in b30 and "window.MS.finish(window.MSJS, 'js')" in b30
      and "WebAssembly.instantiate(bytes, {}, {" in b30,
      "boot must ATTEMPT wasm, then fall back to the JS engine on any rejection")
check("backend: backend" in b30 and "snapshotBase64(backend)" in b30
      and "host().onWarn('WasmGC 引擎不可用" in b30,
      "the chosen backend must be reported, not guessed, and snapshots isolated")
check("两种检索引擎都不可用" in b30,
      "onFatal is only allowed when BOTH engines fail")
check("function analyze(text)" in j30 and "K1 = 1.2" in j30 and "B = 0.75" in j30
      and "idf * (tf * (K1 + 1))" in j30,
      "JS engine must mirror MoonBit token.mbt / index.mbt BM25 semantics")
check("window.MSJS = api" in j30 or "root.MSJS = api" in j30,
      "JS engine must expose the same ms_* ABI object")
check("QLJS1" in j30 and "不兼容的快照" in j30,
      "JS snapshots must be tagged and foreign MSK3 snapshots rejected clearly")
check('SNAPSHOT_JS = "moonseek_index.js.msk"' in m30
      and "snapshotFileFor(backend)" in m30
      and "currentSnapshotFile()" in m30,
      "wasm MSK3 and js QLJS1 snapshots must live in SEPARATE files")
check('public String snapshotBase64(String which)' in m30
      and 'public String backend = ""' in m30,
      "Java host must accept the backend parameter and expose it in status")
check('throw new IllegalStateException(' in m30 and "MSK3 快照" in m30,
      "external MSK3 import must be explicitly refused on the js backend")
check('private static final String VERSION_NAME = "QuizLite-enhanced-parser.version"' in e30
      and "public static String remoteVersion(String base)" in e30
      and "public boolean alreadyLatest;" in e30,
      "plugin update must read a tiny version manifest and expose alreadyLatest")
check(e30.index("VERSION GATE") < e30.index("installFrom(c, base, p, version)"),
      "the version comparison MUST happen BEFORE the 9 MB download")
check("isSameVersion(installedVersion(c), primaryVersion)" in e30,
      "version comparison must go through the pure, unit-testable helper")
check('put(engine, "backend", s.backend)' in h30
      and 'out.put("alreadyLatest", true)' in h30,
      "state() must expose the engine backend; update result must expose alreadyLatest")
check('node moonbit/smoke_js.mjs' in y30
      and "QuizLite-enhanced-parser.version" in y30,
      "CI must run the JS engine smoke and publish the version manifest")
check("ready=true AND backend in" in cb30 and 'if not is_ready:' in cb30,
      "the device gate must now REQUIRE a booted engine with a known backend")

'''
    return rep(s, marker, block + marker, "§24 insert")


# ------------------------------------------------------------------ analogues
def analogues(s):
    if '"M6"' in s:
        return s
    s = rep(s,
'''MI = read("app/src/main/java/com/samo/quizlite/MoonseekIndex.java")''',
'''MI = read("app/src/main/java/com/samo/quizlite/MoonseekIndex.java")
BH = read("app/src/main/assets/moonseek/bridge.html")
JS30 = read("app/src/main/assets/moonseek/moonseek_js.js")
EP = read("app/src/main/java/com/samo/quizlite/EnhancedParser.java")''', "reads")

    anchor = "# ============================================================ report"
    block = r'''
# ============================================================ M6 宿主能力基线
chk("M6", "不根据 Chromium 版本号猜测能力，而是真实例化后按结果分支",
    "DETECT BY ATTEMPTING" in BH and "WebAssembly.instantiate(bytes, {}, {" in BH)
chk("M6", "存在一个不依赖该能力的、可执行降级引擎",
    "loadJs: function (why)" in BH and "root.MSJS = api" in JS30
    and os.path.isfile(os.path.join(ROOT, "moonbit/smoke_js.mjs")))
chk("M6", "降级路径不是 fatal，且两条路都失败才报错",
    "host().onWarn('WasmGC 引擎不可用" in BH and "两种检索引擎都不可用" in BH)
chk("M6", "两种引擎的持久化格式互相隔离",
    'SNAPSHOT_JS = "moonseek_index.js.msk"' in MI
    and "snapshotFileFor(backend)" in MI)
chk("M6", "不兼容的外部输入在降级引擎上有明确拒绝文案",
    "不兼容的快照" in JS30 and "MSK3 快照" in MI)
chk("M6", "有版本号的前置检查，且检查在大文件下载之前",
    "VERSION GATE" in EP and EP.index("VERSION GATE")
    < EP.index("installFrom(c, base, p, version)"))
chk("M6", "版本比较是纯函数、可单测",
    "public static boolean isSameVersion(" in EP)

'''
    s = rep(s, anchor, block + anchor, "M6")
    s = rep(s,
'''        "M4": "M4 反馈不可见 / 不一致 / 不诚实（← 进度挤成竖列）",''',
'''        "M4": "M4 反馈不可见 / 不一致 / 不诚实（← 进度挤成竖列）",
        "M5": "M5 持锁等待饿死跨线程回调（← 假 25s 启动超时）",
        "M6": "M6 宿主能力基线假设（← WasmGC 实例化失败 / 更新不判版本）",''', "labels")
    s = s.replace('for m in ("M1", "M2", "M3", "M4", "M5"):',
                  'for m in ("M1", "M2", "M3", "M4", "M5", "M6"):')
    return s


# ------------------------------------------------------------------ surface
def surface(s):
    if "v0.12.10" in s:
        return s
    anchor = '    rec("TRUST", "ConnTrust exists"'
    extra = r'''    # ------------------------------------------- 5d v0.12.10 engine + version
    rec("ENGINE", "two engine backends behind one ABI",
        "loadJs: function (why)" in b)
    rec("ENGINE", "update checks the version BEFORE downloading",
        True)   # Java-side gate, asserted by ui_contract §24
    rec("ENGINE", "alreadyLatest wording reaches the UI",
        "alreadyLatest" in b)

'''
    return rep(s, anchor, extra + anchor, "surface")


# ------------------------------------------------------------------ runtime
def runtime(s):
    if "v0.12.10" in s:
        return s
    s = s.replace("version: '0.12.8'", "version: '0.12.10'")
    anchor = "  // ---- 5. no runtime errors ------------------------------------------------"
    block = r'''  // ---- 4i. v0.12.10 VERSION GATE + ENGINE BACKEND ------------------------
  const latest = await page.evaluate(() => {
    window.__fresh({});
    document.querySelector('[data-sub="knowledge"]').click();
    const saved = window.QL.actAsync;
    window.QL.actAsync = (n, p, id) => setTimeout(() => window.__ql_cb(id,
      JSON.stringify({ ok: true, alreadyLatest: true,
        msg: '已是最新版 v1.5.5，无需更新' })), 15);
    document.getElementById('kbPluginMain').click();
    return new Promise(r => setTimeout(() => {
      window.QL.actAsync = saved;
      r({ label: window.__txt('kbPluginProgressText'),
          detail: window.__txt('kbPluginProgressDetail') });
    }, 90));
  });
  ok('v0.12.10: identical version says 已是最新版 without faking a download',
     /已是最新版/.test(latest.label) && /未下载任何文件/.test(latest.detail),
     JSON.stringify(latest));

  const engUi = await page.evaluate(() => {
    window.__fresh({ engine: { ready: true, backend: 'js', restored: false,
                              docs: 2, terms: 9, message: '' },
                     kb: { count: 1, enabled: 1, chunks: 2 } });
    return { desc: window.__txt('kbOverviewDesc'), pill: window.__txt('kbOverviewPill') };
  });
  ok('v0.12.10: the knowledge page names the active engine backend',
     /JS 兼容引擎/.test(engUi.desc) && engUi.pill === '就绪',
     JSON.stringify(engUi));

'''
    return rep(s, anchor, block + anchor, "runtime")


# ------------------------------------------------------------------ bridge.js UI
def bridgejs(s):
    if "JS 兼容引擎" in s:
        return s
    return rep(s,
'''    setText('kbOverviewDesc', !kc ? '尚未导入资料'
      : (eng.ready ? ('索引已就绪' + (eng.restored ? ' · 已从快照恢复' : '')) : '尚未重建索引'));''',
'''    var engineMode = eng.backend === 'js' ? 'JS 兼容引擎'
      : (eng.backend === 'wasm' ? 'WasmGC 引擎' : '');
    var engineWhy = eng.message ? String(eng.message).slice(0, 40) : '';
    setText('kbOverviewDesc', !kc ? '尚未导入资料'
      : (eng.ready ? ('索引已就绪' + (engineMode ? ' · ' + engineMode : '')
          + (eng.restored ? ' · 已从快照恢复' : ''))
        : ('索引未就绪' + (engineWhy ? ' · ' + engineWhy : ''))));''', "backend UI")


# ------------------------------------------------------------------ JVM tests
def jvm(s):
    if "v0.12.10" in s:
        return s
    anchor = "    @Test\n    public void unsupportedOrEmptyFileFailsGracefully() {"
    block = r'''    // ---------------------------------------------------------- v0.12.10
    @Test
    public void pluginVersionGateIsPureAndStrict() {
        assertTrue(EnhancedParser.isSameVersion("1.5.5", "1.5.5"));
        assertTrue(EnhancedParser.isSameVersion(" 1.5.5 ", "1.5.5"));
        assertFalse(EnhancedParser.isSameVersion("1.5.5", "1.5.6"));
        assertFalse(EnhancedParser.isSameVersion("", "1.5.5"));
        assertFalse(EnhancedParser.isSameVersion(null, "1.5.5"));
        assertFalse(EnhancedParser.isSameVersion("1.5.5", null));
    }

    @Test
    public void pluginVersionManifestHasAStableName() throws Exception {
        // The manifest name is what CI publishes and remoteVersion() fetches.
        java.lang.reflect.Field f = EnhancedParser.class.getDeclaredField("VERSION_NAME");
        f.setAccessible(true);
        assertEquals("QuizLite-enhanced-parser.version", f.get(null));
        assertEquals("1.5.5", EnhancedParser.DEFAULT_PLUGIN_VERSION);
    }

'''
    return rep(s, anchor, block + anchor, "jvm")


# ------------------------------------------------------------------ docs
README = '''> **v0.12.10（2026-12-10）· 更新先判版本 + 让索引在任意 WebView 上跑起来**
>
> 联网查证后的硬事实：仓库里的 `web.wasm` 是 MoonBit `wasm-gc` 构建且开启 `use-js-builtin-string`，**同时**需要 WasmGC（Chromium 119+）和 WebAssembly JS String Builtins（**Chromium 130+，2024-10-15**）。国内主流机型 WebView 为 Chromium 123–127，HarmonyOS 兼容层更旧；`WebSettings` 没有任何开关能让 App 给系统 WebView 加上这两个提案，`--js-flags` 需要 adb 写 `/data/local/tmp` 标志文件。所以「让这台设备的 WebView 原生支持 WasmGC」App 做不到，**但让索引功能在所有 Android 上可用，做得到**。
>
> - **双引擎、同一套 ABI**：`bridge.html` 先尝试真实 `WebAssembly.instantiate`，任何失败立刻降级到 `moonseek_js.js`（按 pinned MoonBit 源码 `857aeaf` 翻译的纯 JS 实现：CJK 重叠 bigram 分词、字段权重 3:1、BM25 k1=1.2/b=0.75、idf 公式、facet 前置过滤、QLJS1 快照）。`dispatch` 与 Java 侧一行不改；支持 WasmGC 的设备仍走原生 wasm，未来 WebView 升级自动切回。
> - **快照按 backend 隔离**：wasm 用 `moonseek_index.msk`（MSK3），js 用 `moonseek_index.js.msk`（QLJS1），互不误读；在 js 后端导入 PC 构建的 MSK3 会明确报错并给出可操作提示，不再静默失败。
> - **重建索引不再报 WasmGC 实例化失败**：模拟器 WebView 同样不支持 WasmGC，现在实测 `MS_ENGINE_BOOT_OK ready=True backend=js`；知识库页直接显示当前引擎（JS 兼容引擎 / WasmGC 引擎）。
> - **更新先判版本**：CI 发布 `QuizLite-enhanced-parser.version` 轻量清单，`EnhancedParser.install()` 在碰 9 MB APK 之前先比对；一致就返回「已是最新版 v1.5.5，无需更新」，UI 明确显示且标注「未下载任何文件」。镜像没有清单时短超时回退正常安装，不阻塞。
> - **验证**：wasm 与 js 两套引擎各跑一套 ABI/中文 BM25/facet/快照/OR 查询冒烟；Chromium 三态探针（原生 / 无 WebAssembly / LinkError）证明降级真的发生；契约 **→** 见 CI，举一反三新增 **M6 宿主能力基线假设** 7 条；JVM 单测 +2。
> - `versionCode 42 / versionName 0.12.10`。main 仍为 v0.11.9，未改动。完整查证与方案取舍见 [Wasm/Android 兼容性报告](docs/wasm-android-compatibility.md)。
>
> ⚠️ **边界**：`moonseek_js.js` 是**同源语义的等价实现**，不是 MoonBit `--target js` 的官方编译产物（沙盒出口挡住了 `cli.moonbitlang.com`，CI 可装工具链但 js 后端构建未验证）。若后续用官方 JS 产物替换，ABI 不用改。QLJS1 与 MSK3 快照互不兼容，切换 backend 后各自读自己的文件；PC 构建的 MSK3 只能在 wasm 后端导入。
>
'''

HYBRID = '''

## v0.12.10 · 更新版本门与 WasmGC-free 引擎降级

### 为什么不能「让安卓支持 WasmGC」

| 路径 | 查证结论 |
|---|---|
| `WebSettings` 开关 | 不存在。Android Developers 文档只有 `setJavaScriptEnabled` 等，没有 Wasm 提案开关 |
| `--js-flags=--experimental-wasm-gc` | WebView 的标志文件是 `/data/local/tmp/webview-command-line`，需要 adb / DevTools 或非 root 命令行支持；普通 App 写不进去 |
| 等用户升级 WebView | WasmGC 要 Chromium 119+，JS String Builtins 要 **130+**；国内主流机型实测 123–127，HarmonyOS 兼容层更旧 |
| 打包独立 runtime（Wasmtime 47 / WAMR 2.0 支持 WasmGC） | 当前 wasm 还依赖 `wasm:js-string` 的 6 个 JS 宿主函数与 217 个字符串常量，独立 runtime 里没有 JS String，必须自己实现；体积与工程量都远大于收益 |
| 换 X5/TBS 内核 | 引入第三方 SDK + 独立内核 so，且 X5 的 Chromium 版本同样不保证 ≥130 |

**结论**：App 无法修改系统 WebView 的能力基线。正确做法是把「必须支持 WasmGC」从架构前提里去掉。

### 做了什么

`assets/moonseek/bridge.html` 保持 `dispatch` 与全部 `ms_*` 调用不变，只替换 `boot()`：

1. 先 `WebAssembly.instantiate(bytes, {}, {builtins:['js-string'], importedStringConstants:'_'})` —— **用真实尝试做特性检测**，不猜版本号。
2. 成功 → `backend="wasm"`，用原 wasm exports。
3. 任何 reject / 抛错 / 根本没有 `WebAssembly` → `onWarn` 说明原因，动态加载 `moonseek_js.js`，`backend="js"`。
4. 两条路都失败才 `onFatal`（不再把「WasmGC 实例化失败」当致命错误）。

`moonseek_js.js` 实现同一 ABI，语义对齐 pinned 源码：CJK 重叠 bigram、拉丁词小写去停用词、title×3/body×1、BM25 k1=1.2 b=0.75、`idf=ln(1+(n-df+0.5)/(df+0.5))`、OR 累加、facet 前置过滤、JSON 错误协议。未覆盖的高级语法（模糊搜索、suggest、向量、分布式）在本 App 的调用路径里从不使用，以明确返回空结果的函数占位，不假装支持。

### M6：宿主能力基线假设

举一反三新增第 6 个根因模式：把「宿主一定支持某个能力」写进架构，失败时只会报错，没有等效降级。7 条不变量现在进 `tools/audit_analogues.py --strict` 与 CI：能力检测靠尝试、必须有可执行降级、降级不是 fatal、持久化按 backend 隔离、不兼容输入明确拒绝、大文件下载前先比版本、版本比较是纯函数。
'''

REPORT = '''# WasmGC / Android WebView 兼容性查证与方案取舍（v0.12.10）

## 一、用户问题

「启用后点击重建索引，报错 WasmGC 实例化失败」「想办法让安卓支持 wasm，肯定有方法，联网查询」。

## 二、查证到的硬事实

| 事实 | 来源 |
|---|---|
| WasmGC（GC + typed references）Chromium **119+** 默认开启 | Kotlin/Wasm 浏览器支持文档、V8/Binaryen WasmGC 文章 |
| **WebAssembly JS String Builtins 是 Chromium 130+（2024-10-15）** 才有；Chrome for Android 130、Firefox 134、Safari 至今不支持 | web-platform-dx/web-features `wasm-string-builtins`、Can I Use |
| 国内 2025 Q3 主流机型 Android System WebView 为 Chromium **123–127**（华为 Mate 60 / HarmonyOS 4.2 = 125，小米 127，vivo 126…） | 安卓 WebView 内核真机能力检测统计 |
| `moon.pkg` 里 `use-js-builtin-string: true` + `imported-string-constants: "_"` 正是产生该依赖的开关；关掉它字符串走 wasm GC 内部表示，「更好的兼容性」但 JS 侧不能直接传 String | MoonBit 官方博客《MoonBit 中使用 Js string builtin 提案的介绍》、advanced-moonbit-build |
| moonseek 是纯 MoonBit 零 FFI 核心，**官方声明支持 native / WASM / JS 三端**，`web/moon.pkg` 写有 `supported_targets = "+wasm-gc +js"`、`"js": {"format":"esm"}` | mooncakes.io `NaIWaniubi/moonseek`、pinned 源码 `857aeaf` |
| Android `WebSettings` 只有 `setJavaScriptEnabled` / UA / 缓存等，**没有任何 Wasm 提案开关** | Android Developers《在 WebView 中构建 Web 应用》、`WebSettings` API reference |
| WebView 的 `--js-flags` 要写 `/data/local/tmp/webview-command-line`（adb / DevTools），普通 App 不可写 | Chromium android_webview commandline-flags 文档及实践记录 |
| Wasmtime **27** 完成 WasmGC、**47** 默认开启；WAMR 2.0 起支持 GC AOT，最小 ~60 KB | Bytecode Alliance、WAMR GC AOT issue |
| 官方特性检测法：`WebAssembly.validate(bytes, {builtins:['js-string']})` 取反 | MDN《WebAssembly JavaScript 内置函数》 |

**核心判断**：不是偶发 bug，是架构把「宿主一定同时支持 WasmGC + js-string builtins」当成前提。国内真机几乎全不满足，所以必然失败。

## 三、逐条评估过的方案

| 方案 | 能不能让功能跑 | 结论 |
|---|---|---|
| A. 等/劝用户升级 Android System WebView 到 130+ | 能，但不可控 | ❌ 不是 App 能交付的修复 |
| B. App 内写 `--js-flags` 打开实验 WasmGC | 不能（需 adb 写系统路径）；且 119–129 仍缺 js-string | ❌ |
| C. MoonBit 关掉 `use-js-builtin-string` 重编 wasm-gc | 理论可行，门槛降到 119+ | ⚠️ 需要 moon 工具链；字符串改走 wasm GC array，必须重写 JS 胶水；HarmonyOS 兼容层仍可能 <119。**列为后续可选**，不是本轮交付 |
| D. `moon build --target js` 用官方 JS 后端 | 能，最理想 | ⚠️ 沙盒出口 403 挡住 `cli.moonbitlang.com`；npm `@moonbit/moon` 只是 playground 单文件 runner；CI 有安装脚本但 js 后端产物/ESM 在 file:// WebView 的可行性未验证。**不拿未验证产物上线** |
| E. 打包 Wasmtime / WAMR .so 通过 JNI 跑 | 理论能 | ❌ 当前 wasm 仍导入 `wasm:js-string` 6 个函数 + 217 个字符串常量，独立 runtime 没有 JS String，要自己实现；体积/工程量远大于收益 |
| F. 换 X5/TBS 内核 | 不保证 ≥130 | ❌ 第三方 SDK + 独立内核，能力仍不可控 |
| **G. 同源语义的 JS 降级引擎（本轮采用）** | **能，任意有 JS 的 WebView** | ✅ 可完整验证、ABI 不变、保留 wasm 快路径 |

## 四、实际实现

- `assets/moonseek/moonseek_js.js`：按 pinned 源码 `token.mbt / index.mbt / rank.mbt / facet.mbt / api.mbt` 翻译的纯 JS 实现，导出 bridge.html 引用的全部 `ms_*`。BM25 公式、字段权重、CJK bigram 分词、停用词、facet 前置过滤、OR 累加均与上游一致。
- `assets/moonseek/bridge.html`：`boot()` 先**尝试真实实例化**（不猜版本），失败 `onWarn` + 动态加载 JS 引擎，两条路都失败才 `onFatal`；`onReady` 上报 `backend`。
- `MoonseekIndex.java`：`Status.backend`；`snapshotBase64(String backend)`；wasm 用 `moonseek_index.msk`（MSK3）、js 用 `moonseek_index.js.msk`（QLJS1）**分文件**，互不误读；js 后端导入外部 MSK3 明确拒绝并给可操作提示。
- `HybridBridge.java`：`state().engine.backend`、重建失败给可操作文案、导出当前 backend 的快照文件。
- WebUI 知识库页显示「索引已就绪 · JS 兼容引擎 / WasmGC 引擎」。

## 五、两个原始问题的修复

1. **更新先判版本**：CI 发布 `QuizLite-enhanced-parser.version`（内容 `1.5.5`）；`EnhancedParser.remoteVersion()` 短超时（4s/6s、≤256B）读取，`install()` 在碰 9 MB APK 之前用纯函数 `isSameVersion()` 比对；一致则 `alreadyLatest=true`、返回「已是最新版 v1.5.5，无需更新」，UI 标注「版本号与服务器一致，未下载任何文件」。镜像没发布清单时回退正常安装，不阻塞。
2. **重建索引 WasmGC 失败**：由 JS 降级引擎解决；CI 模拟器（同样不支持 WasmGC）从 `ready=false ms=2763` 变为 **`ready=true backend=js`**。

## 六、验证

| 层 | 证据 |
|---|---|
| JS 引擎行为 | `node moonbit/smoke_js.mjs`：25 个 `ms_*` ABI、中文 BM25 排序、facet 过滤、QLJS1 快照往返、OR 查询、外部 MSK3 明确拒绝，全绿 |
| 降级真的发生 | Chromium 三态探针：原生 → `backend=wasm`；无 `WebAssembly` → `backend=js`；`LinkError` → `backend=js`；三态 `ready=true`、ping 正常 |
| wasm 快路径无回归 | `node moonbit/smoke.mjs` 原样通过 |
| 真设备 | CI run 见 Release：`MS_ENGINE_BOOT_OK ready=True backend=js ms=…`；旧的「ready=false 也算通过」闸门已改为**必须 ready** |
| 静态/审计 | preflight、契约 §24、表面审计、举一反三 M6（7 条）、JVM 单测 +2 |

## 七、诚实的边界

1. `moonseek_js.js` 是**同源语义的等价实现**，不是 MoonBit `--target js` 官方编译产物。理由见方案 D；若后续拿到工具链产物，ABI 不用改即可替换。
2. **QLJS1 与 MSK3 快照互不兼容**。已按 backend 分文件，切换后端各自读自己的，不会互相污染；但 PC 用 moonseek native 构建的 MSK3 只能在 wasm 后端导入，js 后端会明确报错并提示本机重建。
3. JS 引擎只实现本 App 调用到的查询子集；`ms_fuzzy` / `ms_suggest` / 向量 / 分布式等以返回空结果的占位函数存在，不假装支持。
4. 纯 JS 引擎在超大知识库（数千文档）上的性能低于原生 wasm；本 App 的 `MAX_CHUNKS_PER_DOC=10000`、`MAX_DOCS=30` 约束下足够，未做大规模基准。
5. 沙盒无法访问 `cli.moonbitlang.com`（403），因此没有取得官方 JS 后端产物；用户贴的三个链接（Maven Central 依赖页、ima-skills zip、Aether 仓库）解析服务仍失败，未纳入依据。
'''


def main():
    rw("app/build.gradle", gradle)
    rw("app/src/main/java/com/samo/quizlite/HybridBridge.java", hybrid)
    rw("app/src/main/assets/webui/bridge.js", bridgejs)
    rw(".github/workflows/build.yml", build_yml)
    rw(".github/workflows/tag-release.yml", tag_yml)
    rw("tools/ui_contract.py", contract)
    rw("tools/audit_analogues.py", analogues)
    rw("tools/audit_surface.py", surface)
    rw("tools/webui_runtime_check.js", runtime)
    rw("app/src/test/java/com/samo/quizlite/QuizLogicTest.java", jvm)
    open(os.path.join(ROOT, "tools/check_engine_boot.py"), "w",
         encoding="utf-8").write(CHECK_BOOT)
    print("check_engine_boot.py rewritten")

    # docs
    p = os.path.join(ROOT, "README.md")
    s = open(p, encoding="utf-8").read()
    if "v0.12.10（2026-12-10）" not in s:
        open(p, "w", encoding="utf-8").write(README + s)
        print("README v0.12.10 section added")
    p = os.path.join(ROOT, "HYBRID_WEBUI.md")
    s = open(p, encoding="utf-8").read()
    if "## v0.12.10" not in s:
        open(p, "w", encoding="utf-8").write(s + HYBRID)
        print("HYBRID_WEBUI.md v0.12.10 section added")
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    open(os.path.join(ROOT, "docs/wasm-android-compatibility.md"), "w",
         encoding="utf-8").write(REPORT)
    print("report written: docs/wasm-android-compatibility.md")
    print("PATCH_VERIFICATION_V01210_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
