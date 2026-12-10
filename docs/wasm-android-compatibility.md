# WasmGC / Android WebView 兼容性查证与方案取舍（v0.12.10）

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
