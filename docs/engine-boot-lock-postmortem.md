# 引擎启动「先超时 25 秒、再报 WasmGC 失败」事故复盘（v0.12.9）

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
| 5 | CI 新增 `probeEngineBoot()`（仅 `ql_selftest`）：后台线程真调 `ensureReady()` 并打 `MS_ENGINE_BOOT ready=… ms=… msg=…`；`tools/check_engine_boot.py` 硬闸门 | 旧实现必然 ≥25000ms 被拒；修后实测 `ms=2763 / ready=false`（AOSP 模拟器 WebView 同样不支持 WasmGC，快速报出真因），不再有假超时 |

`INIT_TIMEOUT_S` 仍保留 25 秒，作为「WebView 完全无回调」的最后防线；
正常路径不再需要它。

## 四、修完真机会变成什么

- 不支持 WasmGC 的设备：**几百毫秒内**直接显示
  `WasmGC 实例化失败：<具体异常>（请升级 Android System WebView）`，
  不再先出现那条误导性的「启动超时」。
- `QuizController` 的 whole-library 降级**立即**生效（原来要空等 25 秒才
  拿到异常再降级），答题不再有长空窗。
- 支持 WasmGC 的设备：理论上会在 WebView 冷启动后直接 `onReady`（不再被人为拖到 25 秒）。**但本轮没有取得任何 `ready=true` 的设备证据** —— CI 的 AOSP 模拟器与用户真机都报了 WasmGC 不支持，所以这一条只作为设计意图，不写成已验证结论。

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
| 真设备探针 | **实测 `MS_ENGINE_BOOT_OK ready=False ms=2763 real-cause-first no-fake-timeout`**；硬闸门要求 <8000ms、无「启动超时」、`ready=true` 或明确 WasmGC 真因 |
| 编译/签名/冒烟 | CI 三 job 全绿 |

## 七、边界（不夸大）

- **WasmGC 内核限制未解决**：这台 BRA-AL00 的兼容层 WebView 是否支持
  WasmGC / js-string-builtins，App 侧无法修补；本轮只让失败**快速、准确**地
  报出来并立刻降级。若设备允许升级 Android System WebView，可自行尝试。
- **CI 的 AOSP 模拟器 WebView 同样不支持 WasmGC / js-string-builtins**：实测
  `ready=false ms=2763`，说明这台模拟器上引擎一直也是走 whole-library 降级。
  换句话说，之前所有「全绿」不仅没测过 `ensureReady()` 的耗时，也**从没在设备上
  验证过引擎能真的启动** —— wasm ABI 是用 Node 单独跑的。本轮把「真实启动耗时
  与确定性结论」变成每次构建的硬闸门，但没有把 WebView 内核变支持。
- 证明不了 HarmonyOS 兼容层具体缺失哪些 builtin；`logcat.txt` artifact 被沙盒出口
  策略 403 挡住，原始 `msg=` 行没能直接读到，不过 `check_engine_boot.py` 在
  `ready=false` 时**必须**匹配到「WasmGC 实例化失败」才会放行，所以真因可确定。
- **降级仍是静默的**：`QuizController` catch 到 WasmGC 异常后自动切 whole-library，
  界面上没有明确告诉用户「当前未启用本地检索」。这是既有设计，本轮没改，列为下一轮候选。
- `MS_ENGINE_BOOT` 探针只在 CI selftest 模式运行，不影响正式版启动路径
  （引擎仍是懒加载，不会拖慢日常冷启动）。

## 附录：审计输出

# 举一反三根因审计

四类根因模式，共 43 条不变量；**RISK 0**。

## M1 关闭/退出路径不统一（← 下拉栏点空白关不掉）

| 状态 | 不变量 | 证据 / 说明 |
|---|---|---|
| PASS | 系统返回键先关弹层，且明确消费事件（不会退出 App） | __qlBack 必须在 overlay 打开时返回 '1'；Activity 收到 '0' 会 finish() |
| PASS | Esc 与系统返回键走同一个 dismiss 函数 | 避免两条关闭路径逻辑漂移 |
| PASS | Activity 明确解析返回值，不用脆弱的 contains('1') | onBackPressed 应解析 JSON 字符串 "1" 而非子串匹配 |
| PASS | 遮罩层是独立 click target 且在 TARGET 里 |  |
| PASS | 表单类弹层走独立保存按钮，校验失败可保持打开不丢内容 | opt3 是「单选立即生效」，无条件关闭是设计意图；表单必须走 data-* 按钮 |
| PASS | 所有 overlay 打开点都能被 closeOverlays 收起 |  |

## M2 变换作用在祖先容器（← tab 跟着页面移动）

| 状态 | 不变量 | 证据 / 说明 |
|---|---|---|
| PASS | 拖动只变换当前 .view，绝不变换 #homeViews |  |
| PASS | #homeViews 被 transform:none!important 硬锁 |  |
| PASS | tab 栏最终 position 仍是 sticky（没有被后续规则覆盖回 relative） |  |
| PASS | tab 栏层级低于遮罩层 |  |
| PASS | 绝对定位的 toast/scrim/sheet/dialog 都是 .phone 直接子元素 |  |
| PASS | 没有给 scroll 容器加 transform（会破坏 sticky 的滚动基准） |  |

## M3 信任不可信外部输入（← xlsx 乱码 / 选文件不友善）

| 状态 | 不变量 | 证据 / 说明 |
|---|---|---|
| PASS | 解析分派以 magic bytes 开头，不先看扩展名 |  |
| PASS | UTF-16 BOM 文本不会被二进制守卫误杀 |  |
| PASS | 提取文本统一过 sanitize() |  |
| PASS | 单元格解析不把方括号诊断占位符写进知识库正文 | resolve() 返回 [共享字符串越界] / [公式未缓存] 这类调试串会被模型读到 |
| PASS | 无扩展名的 CSV/TSV 靠内容嗅探而不是按文件名分派 |  |
| PASS | SAF 显示名做净化 + 长度限制后才当资料名 |  |
| PASS | 导入 MIME 含 application/octet-stream 兜底 | OEM 常把 OOXML 报成 octet-stream；缺了它文件在选择器里直接灰掉 |
| PASS | 快照导入不再用 */* 全量枚举 provider | 注释里提到 */* 不算，只看真实的 Intent 调用 |
| PASS | 不靠 EXTRA_LOCAL_ONLY 缓解卡顿（会禁止用户选云盘文件） | 卡顿应靠精确 MIME + Downloads 初始目录解决，而不是砍功能 |
| PASS | ZIP 白名单仍拒绝 .. 与绝对路径 |  |
| PASS | 导入回来的名称在 JS 侧也过 cleanName（双保险） |  |
| PASS | CSV 嗅探要求 >=2 行且每行列数一致（不误判正文） |  |
| PASS | 导入 MIME 同时覆盖 .doc / .tsv / octet-stream 兜底 |  |

## M4 反馈不可见 / 不一致 / 不诚实（← 进度挤成竖列）

| 状态 | 不变量 | 证据 / 说明 |
|---|---|---|
| PASS | 存在跨页面始终可见的全局任务状态面 |  |
| PASS | asyncBegin/asyncEnd 同时镜像到全局状态面 |  |
| PASS | 失败状态不谎报 aria-valuenow=100 |  |
| PASS | __progress 事件有安装中状态机 guard（迟到事件不覆盖结果） |  |
| PASS | 主源失败切备用源时百分比不回退 |  |
| PASS | 进度条具备等宽数字 / 减弱动效 / ARIA 语义 |  |
| PASS | 高风险同步失败也有持久反馈，不只是 2s toast |  |
| PASS | 知识库页不会同时显示两份相同的状态条 |  |

## M5 持锁等待饿死跨线程回调（← 先假超时25s、再报真因）

| 状态 | 不变量 | 证据 / 说明 |
|---|---|---|
| PASS | ensureReady 不是 synchronized 实例方法 |  |
| PASS | await 在私有 bootLock 之外、不持实例监视器 |  |
| PASS | @JavascriptInterface 不取实例监视器 | wasmBase64 必须用私有锁，否则 JavaBridge 线程会被饿死 |
| PASS | bootLock / wasmLock 是 private final Object |  |
| PASS | 超时是软状态 note，绝不写成 fatal / 绝不猜测 WasmGC |  |
| PASS | 确定性真因优先于推测性超时，且只写一次 |  |
| PASS | ready 优先于 stale fatal（迟到的 onReady 必须被承认） |  |
| PASS | onFatal 走 failFatal，不是旧的 fail |  |
| PASS | CI 真的调用 ensureReady 并计时（旧 CI 只读 lazy status） |  |
| PASS | 全仓没有别的 @JavascriptInterface 取实例锁 |  |


