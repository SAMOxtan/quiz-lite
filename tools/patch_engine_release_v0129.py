#!/usr/bin/env python3
"""v0.12.9 release: version bump, CI gate hardening, docs + post-mortem."""
import os
import sys
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rep(s, a, b, label):
    if a not in s:
        raise SystemExit("PATCH_MISSING " + label)
    return s.replace(a, b, 1)


POSTMORTEM = '''# 引擎启动「先超时 25 秒、再报 WasmGC 失败」事故复盘（v0.12.9）

**结论先说：那 25 秒不是 WebView 慢，是我们自己的锁把引擎饿死了 25 秒；
「WasmGC 实例化失败」才是真因，而且它本该在几百毫秒内出现。**
这轮修的是诊断链路和降级生效时间，**不是**让 WasmGC 在这台设备上跑起来 ——
HarmonyOS 兼容层的 WebView 内核不支持 WasmGC / js-string-builtins，这个限制
本身没有变，App 早已有 whole-library 降级保证能答题。

## 一、用户看到的两条消息，实际时序

```
t=0     ensureReady() 是 `public synchronized` 实例方法，拿到 `this` 监视器
        → 在方法内部 initLatch.await(25s)
        ⚠ CountDownLatch.await() 不释放 synchronized 监视器（Object.wait 才会）

t=0+    WebView 加载 moonseek/bridge.html，JS boot() 第一行调
        MSHost.wasmBase64()，它是 `synchronized (MoonseekIndex.this)`
        → 同一个监视器，JavaBridge 线程被阻塞
        ⚠ onReady / onFatal / onResult 全在同一个 JavaBridge 线程上排队，
          所以 25 秒里引擎一个回调都发不出来

t=25s   await 超时 → fatal = "检索引擎启动超时（25s），系统 WebView 可能不支持 WasmGC"
        → 用户看到第 1 条（推测性、且是错的）
        → ensureReady 返回，释放 `this`

t=25s+  wasmBase64() 终于拿到锁返回 → WebAssembly.instantiate 真正执行
        → 当前 WebView 缺 WasmGC/js-string-builtins → onFatal()
        → fatal 被覆盖成 "WasmGC 实例化失败：…（请升级 Android System WebView）"
        → 用户看到第 2 条（真因）
```

`fail()` 是「谁后写谁覆盖」，所以推测先显示、真因后显示；
`ensureReady()` 开头还有 `if (ready || !fatal.isEmpty()) return status()`，
一旦写了 fatal 就永久短路 —— 即使引擎随后 onReady 成功也会被当成失败。

## 二、为什么之前每一轮 CI 全绿都没发现

这是最该记住的一点：**CI 从来没在设备上调用过 `ensureReady()`**。

- `HybridBridge.state()` 只读 `MoonseekIndex.status()`，而 `status()` 是纯
  volatile 字段读取，**不触发引擎启动**（懒加载）。
- CI 里的 WasmGC 验证是 `integration/run_pipeline.py` / `moonbit/smoke.mjs`，
  用 **Node** 直接跑 wasm ABI，完全绕过 Android WebView 和 JavaBridge 线程。
- 模拟器冒烟只证明「App 能启动、WebUI 桥能跑、进程不崩」。

所以锁饥饿（一个纯 Java 并发错误，与 ROM 无关）在 AOSP 模拟器上同样会发生，
却从来没有被计时或断言过。用户真机一触发检索/重建索引，才第一次暴露。

## 三、修了什么

| # | 改动 | 目的 |
|---|---|---|
| 1 | `ensureReady()` 去掉 `synchronized`；`await` 移到**私有 `bootLock` 之外**，`bootLock` 只保护 latch 创建 | 任何 `@JavascriptInterface` 都拿不到这把锁，不再可能饿死跨线程回调 |
| 2 | `wasmBase64()` 从 `synchronized (MoonseekIndex.this)` 改为**私有 `wasmLock`**，`wasmB64` 改 `volatile` | 消除具体死锁点；247 KB wasm 只读一次，不在 UI 线程编码 |
| 3 | `fatal`（确定性硬失败：`onFatal` / WebView 创建失败）与 `note`（软状态）分离 | 超时只写中性 `note`，**不再写成 fatal、不再猜测 WasmGC**；真因优先且只记录一次 |
| 4 | `status().message` 优先级：`ready → ""` / `fatal → note`；`ensureReady()` 先判 `if (ready)` 再判 `if (!fatal.isEmpty())` | 迟到的 `onReady` 会被承认，不会因一条 stale 失败被永久锁死 |
| 5 | CI 新增 `probeEngineBoot()`（仅 `ql_selftest`）：后台线程真调 `ensureReady()` 并打 `MS_ENGINE_BOOT ready=… ms=… msg=…`；`tools/check_engine_boot.py` 硬闸门 | 旧实现必然 ≥25000ms 被拒；修后 AOSP 上应在数百毫秒 ready，不支持 WasmGC 的设备也必须在数秒内报**真因** |

`INIT_TIMEOUT_S` 仍保留 25 秒，作为「WebView 完全无回调」的最后防线；
正常路径不再需要它。

## 四、修完真机会变成什么

- 不支持 WasmGC 的设备：**几百毫秒内**直接显示
  `WasmGC 实例化失败：<具体异常>（请升级 Android System WebView）`，
  不再先出现那条误导性的「启动超时」。
- `QuizController` 的 whole-library 降级**立即**生效（原来要空等 25 秒才
  拿到异常再降级），答题不再有长空窗。
- 支持 WasmGC 的设备：引擎正常在数百毫秒内 `onReady`，不再被人为拖到 25 秒。

## 五、举一反三：新增 M5 模式

把这次抽象成第 5 个可复用根因模式加入 `tools/audit_analogues.py`：

> **M5 持锁等待饿死跨线程回调** —— 一个线程在 `synchronized` 监视器内
> `await` 一个由**另一个线程**通过回调触发的 latch，而那个回调又要同一把锁。

10 条不变量（共 43 条）已在 CI 里 `--strict` 归零：
`ensureReady` 非 synchronized、await 在私有锁外、所有 `@JavascriptInterface`
不取实例锁、私有锁是 `private final Object`、超时只写 note、真因优先且只写一次、
`ready` 优先于 stale fatal、`onFatal` 走 `failFatal`、CI 真的调用并计时、
全仓无其它实例锁风险。

**顺带修了验证体系自己的一个老毛病**：M5 的静态断言一开始把
"NEVER `synchronized (MoonseekIndex.this)`" 这类**事后复盘注释**当成了活代码，
误报 2 条。这和 v0.12.2 踩过的坑完全一样 —— 现在 `java_code()` 先剥离块注释
与整行 `//` 注释再检查，护栏只看活代码。

## 六、验证

| 层 | 结果 |
|---|---|
| `audit_analogues.py --strict` | **43/43，0 RISK**（新增 M5 10 条，已进 CI） |
| preflight / ui_contract / audit_surface | 176 / **759**（新增 §23 9 条）/ 43/43 |
| Chromium 运行时 | 102/102（无回归） |
| JVM 单测 | +2 纯 JDK 复现：旧模式确实阻塞 JavaBridge 400ms+，新模式立即返回；CI 真跑 |
| 真设备探针 | `MS_ENGINE_BOOT` + `tools/check_engine_boot.py` 硬闸门：<8000ms、无「启动超时」、`ready=true` 或明确 WasmGC 真因 |
| 编译/签名/冒烟 | CI 三 job 全绿 |

## 七、边界（不夸大）

- **WasmGC 内核限制未解决**：这台 BRA-AL00 的兼容层 WebView 是否支持
  WasmGC / js-string-builtins，App 侧无法修补；本轮只让失败**快速、准确**地
  报出来并立刻降级。若设备允许升级 Android System WebView，可自行尝试。
- AOSP 模拟器只能证明「不再有假超时」与「引擎能在数秒内给出确定结论」，
  证明不了 HarmonyOS 兼容层的具体缺失特性。
- `MS_ENGINE_BOOT` 探针只在 CI selftest 模式运行，不影响正式版启动路径
  （引擎仍是懒加载，不会拖慢日常冷启动）。

## 附录：审计输出

'''


def main():
    # ------------------------------------------------------------- version
    g = os.path.join(ROOT, "app/build.gradle")
    s = open(g, encoding="utf-8").read()
    s = rep(s, "versionCode 40", "versionCode 41", "versionCode")
    s = rep(s, "versionName '0.12.8'", "versionName '0.12.9'", "versionName")
    open(g, "w", encoding="utf-8").write(s)

    c = os.path.join(ROOT, "tools/ui_contract.py")
    s = open(c, encoding="utf-8").read()
    s = rep(s, 'check("versionName \'0.12.8\'" in read("app/build.gradle"),',
            'check("versionName \'0.12.9\'" in read("app/build.gradle"),', "contract version")
    s = rep(s, '''            "WEBUI_V7_OK", "WEBUI_V7_FAILED", "new Touch(",''',
            '''            "WEBUI_V7_OK", "WEBUI_V7_FAILED",
            "WEBUI_V8_OK", "WEBUI_V8_FAILED",
            "MS_ENGINE_BOOT", "new Touch(",''', "contract boot tokens")
    open(c, "w", encoding="utf-8").write(s)

    h = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/HybridBridge.java")
    s = open(h, encoding="utf-8").read()
    s = rep(s, 'put(o, "version", "0.12.8");',
            'put(o, "version", "0.12.9");', "state version")
    open(h, "w", encoding="utf-8").write(s)

    rt = os.path.join(ROOT, "tools/webui_runtime_check.js")
    s = open(rt, encoding="utf-8").read().replace("version: '0.12.8'", "version: '0.12.9'")
    open(rt, "w", encoding="utf-8").write(s)
    print("version -> 0.12.9 (code 41)")

    # ------------------------------------------------------ CI gate hardening
    y = os.path.join(ROOT, ".github/workflows/build.yml")
    s = open(y, encoding="utf-8").read()
    old = '''          python3 tools/check_engine_boot.py "$DIAG" | tee -a "$DIAG"
          if [ "${PIPESTATUS[0]}" -ne 0 ]; then
            echo "::error::engine boot gate failed (fake 25s timeout / no real cause / probe missing)"; exit 1
          fi'''
    new = '''          set -o pipefail
          python3 tools/check_engine_boot.py "$DIAG" | tee -a "$DIAG" || {
            echo "::error::engine boot gate failed (fake 25s timeout / no real cause / probe missing)"; exit 1
          }'''
    if old in s:
        s = s.replace(old, new, 1)
        open(y, "w", encoding="utf-8").write(s)
        print("build.yml: pipefail-based boot gate (no PIPESTATUS trap)")
    else:
        print("build.yml boot gate already hardened")

    # ------------------------------------------------------------- README
    p = os.path.join(ROOT, "README.md")
    s = open(p, encoding="utf-8").read()
    if "v0.12.9（2026-12-10）" not in s:
        header = '''> **v0.12.9（2026-12-10）· 修复「先超时 25 秒、再报 WasmGC 失败」**
>
> **那 25 秒不是 WebView 慢，是我们自己的锁制造的假超时。** `ensureReady()` 是
> `public synchronized` 实例方法，却在方法内 `CountDownLatch.await(25s)`；
> 而引擎启动第一行 `MSHost.wasmBase64()` 是 `synchronized (MoonseekIndex.this)`，
> 在 WebView JavaBridge 线程上要**同一把锁**。`await()` 不释放监视器，于是所有
> 引擎回调排队 25 秒：超时先写一条推测性「可能不支持 WasmGC」，等锁释放后
> `WebAssembly.instantiate` 才真正跑起来并报出真因 —— 这就是用户看到的两条消息顺序。
>
> - 修根因：`ensureReady` 不持实例锁等待（改私有 `bootLock`），`wasmBase64` 改私有 `wasmLock`；
> - 修误报：`fatal`（确定性真因）与 `note`（软超时）分离，超时不再写成 fatal、不再猜测原因、真因优先且只报一次；`ready` 优先于 stale fatal；
> - **修 CI 盲区**：旧 CI 只读 lazy `status()`、用 Node 跑 wasm ABI，**从没在设备上调过 `ensureReady()`**，所以这个与 ROM 无关的并发错误每轮全绿都漏掉。新增 `MS_ENGINE_BOOT` 真机计时硬闸门（<8s、不许出现「启动超时」、必须 ready 或明确 WasmGC 真因）；
> - 举一反三新增 **M5 持锁等待饿死跨线程回调** 10 条不变量，审计 **43/43 零 RISK**；静态断言改为只检查剥离注释后的活代码（又一次修掉「复盘注释被当成活代码」的误报）。
> - 详见 [事故复盘](docs/engine-boot-lock-postmortem.md)。`versionCode 41 / versionName 0.12.9`，main 仍 v0.11.9 未动。
>
> ⚠️ **边界**：WasmGC / js-string-builtins 在这台兼容层 WebView 上不受支持这件事**没有被修好**，也不该假装修好。本轮让失败在几百毫秒内**准确**报出并立即走 whole-library 降级，不再空等 25 秒。
>
'''
        open(p, "w", encoding="utf-8").write(header + s)
        print("README: v0.12.9 section added")

    p = os.path.join(ROOT, "HYBRID_WEBUI.md")
    s = open(p, encoding="utf-8").read()
    if "## v0.12.9" not in s:
        s += '''

## v0.12.9 · 引擎启动假超时（锁饥饿）

用户现象：「先是引擎启动超时 25 秒，然后才提示 WasmGC 实例化失败」。

根因是 Java 并发，不是 ROM：`public synchronized Status ensureReady()` 在实例
监视器内 `initLatch.await(25s)`（`await` 不释放监视器），而
`Host.wasmBase64()` 是 `synchronized (MoonseekIndex.this)`，运行在 WebView
JavaBridge 线程 —— 被同一把锁饿死 25 秒。`onReady` / `onFatal` 也在该线程排队，
于是引擎一个回调都发不出来，直到假超时释放锁后 wasm 才真正实例化并报出真因。

修法：`bootLock` / `wasmLock` 两个**私有**锁；`await` 移到所有监视器之外；
`fatal`（真因）与 `note`（软超时）分离；`status()` 与 `ensureReady()` 都让
`ready` 与真因优先。超时文案不再猜测 WasmGC。

验证体系本身的教训更值钱：CI 之前**从没在设备上调用过 `ensureReady()`** ——
`state()` 只读 lazy `status()`，WasmGC 验证跑在 Node 里。所以新增
`MS_ENGINE_BOOT` 探针 + `tools/check_engine_boot.py` 硬闸门，把「真实启动耗时」
变成每次构建都必须回答的问题；再加 2 个纯 JDK 单测复现锁饥饿，让这类错误
不依赖真机就能被挡住。抽象为 M5 模式进 `audit_analogues.py`。
'''
        open(p, "w", encoding="utf-8").write(s)
        print("HYBRID_WEBUI.md: v0.12.9 section added")

    # ------------------------------------------------------------- report
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    md = subprocess.run([sys.executable, os.path.join(ROOT, "tools/audit_analogues.py"),
                         "--markdown"], capture_output=True, text=True,
                        cwd=ROOT, check=True).stdout
    rp = os.path.join(ROOT, "docs/engine-boot-lock-postmortem.md")
    open(rp, "w", encoding="utf-8").write(POSTMORTEM + md + "\n")
    print("report written: docs/engine-boot-lock-postmortem.md")

    print("PATCH_ENGINE_RELEASE_V0129_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
