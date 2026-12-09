# Hybrid WebUI（feature/hybrid-webui）

**结论：设置域改用 WebView 直接渲染 `design/ui-v5.html`，悬浮域保持原生。**
这样「样式和 HTML 不一致」不再是「逼近」问题，而是被契约在字节层面锁死。

## 为什么这样切

| 区域 | 实现 | 理由 |
|---|---|---|
| 服务 / 资料 / 外观 / 连接详情 / 知识库 / 规则 / 历史 / 弹层 | **WebView + JSBridge** | 都在 Activity 内；项目本来就有 headless WebView + `addJavascriptInterface`（`MoonseekIndex`），桥不是新机制 |
| 跨应用答案卡 + 触发按钮（`QuizOverlay` / `OverlayPreview`） | **原生 View，不动** | WebView 首次初始化在主线程（官方明确有 ANR 风险）、透明背景在悬浮窗会白块闪烁、多一个 Chromium 上下文；答题要求立刻出答案 |
| `SafeModeActivity`（LAUNCHER） | **纯平台 View，不动** | 兼容层缺 framework attr 时的诊断网，不能赌 WebView 内核 |

## 文件

| 文件 | 作用 |
|---|---|
| `design/ui-v5.html` | **唯一视觉真值**，不改 |
| `tools/build_webui_asset.py` | 由真值生成 asset：复制 `<style>` 与 `<body>`，删除演示内联 script，注入 `host.css` / `bridge.js` |
| `app/src/main/assets/webui/index.html` | 生成产物（已提交，CI 校验而非重生成） |
| `app/src/main/assets/webui/host.css` | 宿主适配：隐藏 `.pagehead` / `.notes` 等演示外壳，`.phone` 全屏；**不含任何组件样式** |
| `app/src/main/assets/webui/bridge.js` | 行为层：原型 demo JS 的替代，所有状态来自 `QL.state()`，所有动作走 `QL.act` / `QL.actAsync` |
| `WebUiActivity.java` | WebView 宿主：纯代码建树、虚拟 HTTPS origin、安全配置、原生回退 |
| `HybridBridge.java` | 唯一桥对象，4 个 `@JavascriptInterface` 方法 |
| `tools/ui_contract.py` §10 | 契约：asset 的 `<style>` / `<body>` 与真值**字节一致**，桥/宿主/悬浮域边界断言 |

## 桥接口

原生注入对象名 `QL`，仅 4 个方法：`state()`、`act(name, json)`、`actAsync(name, json, cbId)`、`log(msg)`。异步结果回 `window.__ql_cb(cbId, json)`。

`state()` 返回真实数据：权限、明暗、配色、不透明度、自动收起、触发按钮、引擎状态、知识库/片段数、规则数与列表、历史数与列表、插件状态、配置列表与生效项。

同步动作（`act`）：`open_permission`、`open_native`、`copy`、`appearance`、`accent`、`alpha`、`setting`、`toggle`、`config_active`、`config_save`、`config_new`、`config_delete`、`kb_toggle`、`rule_add`、`rule_delete`、`rule_toggle`、`history_clear`。

异步动作（`actAsync`）：`test_connection`（真实 GET `/models`）、`rebuild`（走 `MoonseekIndex.rebuild` + `KnowledgeStore.openReader` 流式）、`plugin_install` / `plugin_update` / `plugin_toggle` / `plugin_uninstall` / `plugin_probe`。

`open_native` 是**逃生舱**：需要系统文件选择器（导入资料、快照导入/导出、新建分组）的动作转发到已有的原生 Activity，功能不丢，但这一步不在 WebView 内完成。

## 安全

- 只服务固定虚拟 origin `https://quizlite.local/` 的三个文件（`index.html` / `host.css` / `bridge.js`），其余一律本地 404，**不发网络请求**
- `setAllowFileAccess(false)` / `setAllowContentAccess(false)` / 两个 `*FromFileURLs(false)`
- `MIXED_CONTENT_NEVER_ALLOW`、关闭 DOM storage / database / form data / 定位 / 缓存
- 桥对象只暴露 4 个方法，不暴露 `Context` / `Runtime` / `System`
- 传给 `evaluateJavascript` 的 JSON 用 `jsString()` 转义 `<`、`&`、U+2028/U+2029

## 启动与回退链

```
LAUNCHER: SafeModeActivity (纯平台 View)
  ├─ 有 crash.log → 程序化安全页
  └─ 无 → WebUiActivity
        ├─ WebView 创建失败 → CrashLog + 原生 MainActivity
        └─ SafeMode 转发本身失败 → MainActivity.class（二级回退）
```

## 已知边界（如实）

1. **真机 WebView 内核是最大未知**：HTML 用了 173 处 CSS 变量、7 处 grid、21 处 gap、14 处 `font-weight:600`、14 处 `box-shadow`、2 处渐变。BRA-AL00 的兼容层是否完整支持，AOSP 模拟器验不了；这与 moonseek 的 WasmGC 是同一个问号。
2. 切换明暗只更新 HTML 的 `data-theme`，**不 `recreate()`**（避免 WebView 重建白闪）；悬浮答案卡沿用既有窗口，下次触发答题时按新配置构建。
3. 需要 SAF 文件选择器的动作走 `open_native` 打开原生页。
4. `MainActivity` 及 v0.11.x 的整套原生 XML/Java UI **保留**，作为 WebView 不可用时的兜底，未删除。
5. 现在进程里有两个 WebView 上下文（headless 检索引擎 + 设置 UI），内存开销比纯原生高；`onDestroy` 会 `removeJavascriptInterface` + `destroy()`。
6. `design/ui-v5.html` 的演示外壳按钮（`themeBtn` / `specBtn` / `permDemo` 等）由 `host.css` 隐藏而非删除，DOM 与 CSS 级联保持完整。

## 验证

- 本地：`tools/preflight.py`（251）、`tools/ui_contract.py`（347，含 §10 字节一致性）、`security_gate.py`、`node --check bridge.js`、全部 XML 解析、javalang 解析三个新增/改动 Java、`tools/build_webui_asset.py` 可重放
- CI：`quality` + `testReleaseUnitTest` + `assembleRelease` + 签名 + `aapt2` badging；opt-in 模拟器冒烟验证 WebView 启动后进程存活
- 真机：装到 BRA-AL00 后逐页看 CSS 是否渲染、桥是否双向同步、触发一次答题看悬浮卡
