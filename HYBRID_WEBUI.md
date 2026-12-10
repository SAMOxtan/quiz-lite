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

`open_native` 转发到已有的原生 Activity，并通过 `ql_action` extra **真正执行**对应动作（`import_file` / `export_snapshot` / `import_snapshot` / `new_group` 由 `KnowledgeActivity.runWebUiAction()` 在视图 attach 后 `performClick()`），不是「跳过去还要再点一次」。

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

## 设置改动的副作用（v0.12.0 补全）

`@JavascriptInterface` 跑在 WebView 的 `JavaBridge` 线程，**不是 UI 线程**。`act()` 现在整体 `runOnUiThread` + `CountDownLatch` 同步等待（6s 超时），保证 `startActivity`、窗口外观、`QuizController` 都在主线程。每次成功动作后 `applySideEffects()`：

- `appearance` → `QuizController.rebuildOverlay(app)`（跨应用卡片/触发按钮按新 Context 重建）+ `ThemeColors.applySystemBarAppearance`
- 配置保存/切换、开关、不透明度、尺寸/超时、知识库启停、规则增删改 → `QuizController.onSettingsChanged(app)`（刷新通知与触发按钮）

原型里点第二套配置名称现在编辑**被点的那套**（`openDetail(ds.profile)`），不是永远编辑生效配置。知识库列表行可点（启用/停用、跳转原生编辑），`alpha` 滑块实时改 `.stage` 里答案卡与触发按钮的透明度。

## CI 运行时桥探针

`am start -e ql_selftest 1` 时，`WebUiActivity` 在 `__qlReady` 之后跑一段只读脚本：`QL.state()`、4 个同步 `QL.act`（含一个必然返回 false 的未知开关、一个会触发 `rebuildOverlay` 的 `appearance(system)`）、1 个异步 `QL.actAsync('plugin_probe')`，成功打 `WEBUI_SELFTEST_OK`。冒烟对这行做硬断言——它证明同步桥经主线程跳转**真的返回、不死锁**，副作用不崩，异步回调能回来。不删数据、不跳系统设置。

## 验证

- 本地：`tools/preflight.py`（251）、`tools/ui_contract.py`（347，含 §10 字节一致性）、`security_gate.py`、`node --check bridge.js`、全部 XML 解析、javalang 解析三个新增/改动 Java、`tools/build_webui_asset.py` 可重放
- CI：`quality` + `testReleaseUnitTest` + `assembleRelease` + 签名 + `aapt2` badging；opt-in 模拟器冒烟验证 WebView 启动后进程存活
- 真机：装到 BRA-AL00 后逐页看 CSS 是否渲染、桥是否双向同步、触发一次答题看悬浮卡

## v0.12.1 · 真机回归修复（2026-12-10）

v0.12.0 在真机上暴露四项问题，根因都在实现层，已全部修复：

| 现象 | 根因 | 修复 |
|---|---|---|
| 资料/外观/子页空白 | 原型用 HTML `hidden` **属性**控显隐，`bridge.show()` 只写 `style.display`；UA 规则 `[hidden]{display:none}` 仍然生效。返回栏还需 `.backbar.show` class | `show()` 同步设置 `el.hidden`、内联 display 与 `.show` class |
| 权限进度条不变化 | `host.css` 把 `#permFill` / `[data-permstate]` / `#dismissCur` 与演示按钮一起 `display:none !important` | 移回真实 UI；`renderPerm()` 按授权数设 0/50/100% 与 `.miss` 警告态 |
| 悬浮答按钮无权限也能开 | 无权限联动 | 未授予 `SYSTEM_ALERT_WINDOW` → 开关置灰 + 锁图标 + 提示文案，点按跳系统授权页；`HybridBridge.state()` 在授权后**自动启用一次**；`QuizPrefs.isTriggerPendingAutoEnable()` 记住"因权限被强制关"，用户手动关闭不会被覆盖 |
| icon 抽象难辨 | `.ricon` 是 `▣ ◉ ⌫ ○ ▢ ▤ ◷ ✓ ✦`，`.chev` 是 `›/⌄` | `tools/apply_icon_set.py` 把设计基准的 16 个 ricon + 24 个 chev 换成一套 15 个语义 SVG（内联 `<symbol>` sprite + `<use>`），再由 `build_webui_asset.py` 重新生成 asset，字节一致性契约不变；动态列表行通过 `qlUse()` 复用同一套 |

### 新增的验证手段（针对「静态断言证明不了渲染」）

- `tools/webui_runtime_check.js`：真实 Chromium（Playwright）加载 asset、注入假 QL、模拟点击，**26/26** 断言全过。覆盖 tab 可见性（computed display + bounding rect）、子页与返回栏、进度条宽度与警告态、权限联动前后两套状态、SVG `<use>` 的 `getBBox()` 解析、无 JS 运行时错误。
- `WebUiActivity.SELFTEST_JS` 扩展为**在真 WebView 内**断言 DOM 几何与 computed style，输出 `WEBUI_RENDER_OK` / `WEBUI_RENDER_FAILED`；`.github/workflows/build.yml` 的模拟器冒烟对这两条做硬闸门。
- `tools/ui_contract.py` §13 锁住四项机制（hidden 属性、隐藏选择器、权限门、SVG 覆盖），共 423 项静态检查。

### 图标清单

`i-a11y`（无障碍/眼睛）、`i-overlay`（画中画）、`i-trigger`（闪电）、`i-book`（书）、`i-filter`（漏斗）、`i-kb`（文件夹）、`i-rules`（滑杆）、`i-history`（时钟回溯）、`i-check`（勾选圈）、`i-radio`（空圈）、`i-file`（文档）、`i-spark`（星芒）、`i-lock`（锁，权限门动态切换）、`i-chev-right` / `i-chev-down`。统一 24×24、`stroke:currentColor`、`stroke-width:1.9`，`.ricon` 18px / `.chev` 14px。

## v0.12.2 · icon 联网查证后换成 Lucide 官方原图（2026-12-10）

### 问题

v0.12.1 的 15 个 SVG **是手画的路径**：既不是任何图标库的实际图标，形状也经不起推敲（例如把「无障碍」画成一只眼睛、把「答按钮」画成闪电）。这不符合「一套成熟图标库、统一风格」的要求。

### 联网查证与选型

查了许可与几何规格后对比：

| 库 | 许可 | 形态 | 结论 |
|---|---|---|---|
| **Lucide** | **ISC**（部分 Feather 派生为 MIT） | 24×24 网格、2px 描边、round caps/joins、`fill:none` + `stroke:currentColor` | **选它**：与现有 `.ricon svg.i` CSS 天然吻合；ISC 可商用、免页面署名（只需随副本保留版权与许可声明）；官方 `icons/*.svg` 可原文件内联，纯离线 |
| Material Symbols | Apache-2.0 | 7,890 符号，主形态是 variable font（fill/wght/grade/opsz 轴）+ 填充路径 | 不选：要引字体或大幅 subset，与「WebView 零运行时依赖、离线 asset」冲突 |
| Tabler / Phosphor / Heroicons | MIT | 线性为主 | 不选：几何和端点风格与现有 CSS 略有差异，且没有比 Lucide 更贴合的理由 |

来源：Lucide 官方仓库与图标库说明、Google Material Symbols 指南、2026 年图标库许可对比。ISC 与 Feather MIT 全文已随仓库和 APK 分发。

**只用这一套库，不混用**；统一 2px 线宽、18px（`.ricon`）/ 14px（`.chev`）、round caps。

### 替换方式（关键：不再手写任何路径）

- `design/lucide/*.svg`：**15 个官方原始 SVG**，从 `https://github.com/lucide-icons/lucide/tree/main/icons` 原样下载（2026-12-10）
- `tools/apply_lucide_icons.py`：读上游文件，逐字节提取 `<svg>` 内部 XML，生成 `<symbol>`；每个 symbol 前写 `<!-- icon-source: Lucide/<name> (...) -->`
- `tools/ui_contract.py` §14：把每个 `<symbol>` 的内部 XML 与对应上游文件**逐字节比对**，并断言 15 个源文件、许可文件、来源注释、2px 线宽、无遗留手绘路径全部到位
- 旧的 `tools/apply_icon_set.py`（手写路径生成器）**已删除**
- `design/lucide/LICENSE.txt` + `app/src/main/assets/webui/LICENSE-ICONS.txt`：ISC 全文 + Feather MIT 全文 + 语义映射清单，后者随 APK 分发
- 生成链：`apply_lucide_icons.py` → `build_webui_asset.py` → asset，§10 的 `<style>/<body>` 字节一致性契约不变

### 语义映射（官方图标名）

| 语义 id | Lucide 图标 | 用途 |
|---|---|---|
| `i-a11y` | `scan-text` | 无障碍读取 / 扫描界面文字 |
| `i-overlay` | `picture-in-picture-2` | 悬浮窗权限 |
| `i-trigger` | `mouse-pointer-click` | 悬浮「答」按钮（点一下触发） |
| `i-book` | `text-search` | 资料参与检索 |
| `i-filter` | `list-filter` | 读屏过滤 |
| `i-kb` | `library` | 知识库 |
| `i-rules` | `sliders-horizontal` | 读屏过滤规则 |
| `i-history` | `rotate-ccw-clock` | 历史问答（Lucide 新版 `history` 名，旧名已 404） |
| `i-check` / `i-radio` | `circle-check` / `circle` | 生效 / 未生效配置 |
| `i-file` | `file-text` | 资料文档 |
| `i-spark` | `lightbulb` | 建议过滤 |
| `i-lock` | `lock` | 权限未授予（运行时动态切换） |
| `i-chev-right` / `i-chev-down` | `chevron-right` / `chevron-down` | 进入 / 展开 |

CSS 线宽从猜测的 `1.9` 改成官方 `2`；深色模式靠 `currentColor` 自动反色，无需额外规则。

### 验证

- 静态契约 **463** 项（含 §14 逐字节溯源）
- `tools/webui_runtime_check.js` 真实 Chromium **30/30**：新增 4 条来源断言 —— 15 个 symbol 全部解出非零 `getBBox()`、每个都有 `icon-source: Lucide/` 注释、每个都含官方路径数据、`stroke-width` 实测 `2px`
- CI 的 `WEBUI_RENDER_OK` 硬闸门保持不变；`<use href="#i-...">` 语义 id 未改，所以桥接层、权限门、动态列表、CI 探针都无需改动

### 补充审计：原生兜底页的字符图标也全部清零

第一版 v0.12.2 只换了 WebView 里的 15 个 `.ricon` / `.chev`，复查发现**原生兜底页仍在用 Unicode 字符冒充图标** —— 这些页面在「WebView 创建失败回退」「文件选择器转发」「安全诊断页」「跨应用悬浮答案卡回退」路径上真机可见：

| 位置 | 原来 | 现在 |
|---|---|---|
| `activity_main.xml` 4 个 `UiSwitch` | `app:iconGlyph="◉"/"▤"/"⌫"`（`canvas.drawText` 画字符） | `app:iconDrawable="@drawable/ic_lucide_*"`，`UiSwitch.onDraw` 用 `Drawable.draw(canvas)`；attrs.xml 新增 `iconDrawable` reference 属性，删掉 `iconGlyph` |
| `activity_main.xml` / `item_knowledge.xml` / `item_history.xml` | `◉ ▢ ▣ › ⌄` 共 9 个 TextView | `<ImageView style="@style/RowIconVector|ChevronVector">` + Lucide vector |
| `Ui.dot()` / `UiSheet.option()` | `setText("✓")` | `ImageView` + `ic_lucide_check` + `setImageTintList`；MainActivity 两处 `TextView` 强转改成 `View` |
| `HistoryActivity` 展开箭头 | `setText(open ? "⌃" : "⌄")` | `ImageView` + `ic_lucide_chevron_down` + `setRotation(180f)` |
| `FilterActivity` 选择行 / `MainActivity` 更多设置 | 文字尾随 `"  ⌄"` / `"  ⌃"` | 新增 `Ui.endChevron(TextView, expanded)`：Lucide `chevron-down` / `chevron-up` 作 end compound drawable，统一 tint |
| 状态文案前缀 | `"✓ 完整解析"` / `"○ 停用"` / `"● 已开启"` 等 8 处 | 去掉符号，只留文字（徽标本身已有背景色表达状态） |
| 原型演示 script | `⌄ / ⌃ / ✓` | 改用同一 SVG sprite 的 `<use href="#i-chev-down">` / `#i-check` |

**10 个 native VectorDrawable**（`ic_lucide_check/chevron_down/chevron_up/chevron_right/scan_text/layers/file_text/library/list_filter/mouse_pointer_click`）由 `tools/apply_lucide_native_icons.py` 从 `design/lucide/*.svg` 生成，`android:pathData` 与官方 `d` 属性**逐字节一致**；只用纯 `<path>` 图标（含 circle/rect 的需转 arc 几何，沙盒无 Android 编译器无法验证，故不用于原生侧）。尺寸统一 `@dimen/lucide_vector_size=24dp`，tint 用 `ricon_tint` / `text_hint` / `on_brand` / `accent`。

`tools/ui_contract.py` §15 扫全部 Java / XML / asset / HTML，命中 `⌃⌄✓›◉▢▣◷▤✦⌫○●` 任一即失败；同时断言 10 个 vector 的 pathData 与上游文件一致、`UiSwitch` 不再有 `iconGlyph`、4 个 SwitchRow 都用 `iconDrawable`。当前**全仓零字符图标**。

**例外（明确不算界面功能图标）**：launcher adaptive icon 是品牌 logo（自绘 vector，平台惯例）、`ic_empty_book`/`ic_empty_history` 是空态插画、`.dot` 状态点与 `.badge`/`.rule-scope` 是形状和文字标签、悬浮触发按钮上的「答」是按钮文字而非图标。

## v0.12.2 追加 · tab 左右滑动切换（2026-12-10）

### 交互定义

在**内容区**水平滑动切换三个顶级 tab，顺序从 `#seg [data-view]` 的 DOM 顺序读取（`answer → data → appearance`），不硬编码：

| 手势 | 结果 |
|---|---|
| 左滑（dx < 0） | 下一个 tab |
| 右滑（dx > 0） | 上一个 tab |
| 第一个 tab 再右滑 / 最后一个 tab 再左滑 | **不循环**，保持原位 |
| 明显竖向拖动 | 取消手势，正常滚动页面 |
| 起点在开关 / 滑块 / chip / 输入框 / 行按钮 / tab 按钮上 | 不触发（避免拖拽与点击打架） |
| 底部弹层 / 确认框 / 遮罩打开时 | 不触发 |
| 连接设置详情页 / 知识库等子页 | 不触发，保留返回键语义 |

阈值：`|dx| ≥ 56px`、`|dx| ≥ |dy| × 1.3`、时长 ≤ 800ms、单指触摸。全部监听为 `passive: true`，不调用 `preventDefault`（触摸通道），所以垂直滚动手感不变。切页后用 Web Animations API 做 190ms `translateX(28px) + opacity .55 → 0/1` 滑入；`Element.animate` 不可用时静默降级为无动画（装饰不能影响功能）。

触摸是主通道（WebView 兼容性最广），另加 `mousedown/mousemove/mouseup` 的桌面通道，两者共用 `commitSwipe()`，阈值与护栏不会漂移。桌面通道在水平位移超过 10px 时才 `preventDefault()` 阻止文本选择。

### 实现位置

`app/src/main/assets/webui/bridge.js`：
- `setupTabSwipe()` —— 事件绑定，由 `bind()` 调用一次
- `commitSwipe()` / `tabOrder()` / `swipeAllowed()` / `interactiveTarget()` / `overlaysOpen()`
- `showView(v, swipeDir)` 增加可选方向参数，末尾调 `animateSwipeIn()`
- **未改 `design/ui-v5.html`**：`<style>` / `<body>` 与设计基准的字节一致性契约（§10）不受影响；手势纯行为层。

### 顺带修掉的真实弹层 bug

`.scrim` / `.sheet` / `.dialog` 的 CSS 靠 `.show` class 显隐（`display:none → block`、`translateY(105%) → 0`、`opacity 0 → 1`），而桥的 `show()` 只写 `hidden` 属性和 `style.display`。结果：**弹层其实一直没真正显示**。现在 `show()` 对这四类元素同步 `classList.toggle('show', on)`。

这也直接决定了滑动能否生效：第一版用 `getBoundingClientRect()` 判断「弹层是否打开」，但 `.sheet` / `.dialog` 始终有布局（只是被 transform/opacity 藏起来），几何判断**恒为 true**，把所有滑动都挡掉了。改为读 `.show` class 后才有确定状态。这里没有用新增布尔变量，DOM 本身就是唯一状态源。

> 方法论备注：这个 bug 是运行时验证抓出来的，不是静态断言。而且修契约时我自己又踩了一次「文本断言」的坑 —— 一条检查把**注释里**提到的 `getBoundingClientRect()` 误判成活代码。已改成先剥离 `//` 注释再检查。

### 验证

| 层 | 证据 |
|---|---|
| 静态 | `tools/ui_contract.py` §16（16 条机制护栏）+ 全量 **527** 项；preflight **263** |
| 真实 Chromium | `tools/webui_runtime_check.js` **43/43**。新增 17 条：touch 左滑 answer→data、mouse 右滑 data→answer、连续左滑到 appearance、两端不循环、view 显隐与 seg 高亮同步、竖向拖动不切页、开关起点不切页、弹层打开不切页、子页不切页、守卫结束后状态可用 |
| 真 WebView | `WebUiActivity.SELFTEST_JS` 在 AOSP API 31 WebView 内 dispatch 合成 `TouchEvent`，断言 `answer ↔ data`、view 可见、竖滑不误触；输出 `WEBUI_SWIPE_OK` / `WEBUI_SWIPE_FAILED` |
| CI | `.github/workflows/build.yml` 模拟器冒烟对 `WEBUI_SWIPE_OK` 做硬闸门（缺则红），与 `WEBUI_RENDER_OK` 并列 |

剩余边界照旧：HarmonyOS 兼容层 WebView 是否完整支持 `TouchEvent` / WAAPI / CSS 变量仍无真机证据；WAAPI 不可用时自动无动画，手势本身不依赖它。

## v0.12.3 · 数据真实化、状态可信、外观真生效、异步可见

### 四个根因（都不是「样式差一点」）

| 现象 | 根因 |
|---|---|
| 切页没动画 | `Element.animate()` 在部分 OEM / HarmonyOS WebView 缺失，WAAPI 分支被静默跳过 |
| 模型设置页/知识库子页还有 tab 栏 | `showView()` 只隐藏 5 个 view，从未隐藏装着 `#seg` 的 `#homeViews` |
| 没配置、没测连通却绿色「生效中」 | `renderModel()` 硬编码 `p.textContent='生效中'`，状态点只看引擎 ready |
| 写死「4 个库 23 片段 / 128 条 / 员工手册.docx」 | 设计基准的演示文案被当运行时 DOM 原样发布，`renderLists()` 只覆盖了三张列表，`renderCounts()` 只改了一个 `ruleCount` |

还有两个更隐蔽的：

- **外观只改预览**：`accent` 写 `theme_mode`（全局主题 ramp），但悬浮按钮读 `trigger_color`；`alpha` 写 `overlay_alpha`（答案卡），但按钮读 `trigger_alpha`。**两套字段只写了一半**。`applySideEffects` 又只调 `onSettingsChanged()`（仅重贴 trigger button），不重建长生命周期 window，所以已显示的卡片也不变。
- **配色 chips 点不动**：设计稿是「靛蓝/石墨/青绿/琥珀」，原生 `TriggerStyle.COLOR_LABELS` 是「跟随主题/靛蓝/青绿/珊瑚/紫罗兰」。两个标签 `act('accent')` 永远返回 false，`labelForMode()` 返回的标签又永远匹配不到任何 chip，于是既不高亮也不生效。

### 修法

1. **动画**：`host.css` 加 `@keyframes ql-swipe-next/prev`；`animateSwipeIn()` 改 class + 强制 reflow + 260ms 移除，彻底不依赖 WAAPI；点击 tab 也按当前 index 计算方向。
2. **tab 栏**：`show(byId('homeViews'), !!HOME[v])`，返回栏与之互斥。
3. **三态**：`HybridBridge.state()` 暴露 `configComplete` / `connOk` / `connTested`。验证结果存在独立 `quiz_lite_conn` prefs，key 为 `profileId|baseUrl|model|apiKey|fullEndpoint` —— 任何配置编辑自动失效；`test_connection` 成功与失败都写。服务页状态条、详情页状态条、`profileList` 的「生效中」三处只在 `connOk && configComplete` 时出现。
4. **数据**：所有演示文案换成 `id` 锚点（`kbNavDesc` / `ruleNavDesc` / `histNavDesc` / `kbOverviewCount` / `kbOverviewDesc` / `kbOverviewPill` / `ruleCount`），三张列表与配置列表的静态行直接从设计基准删除；`renderCounts()` 全量从 `state()` 填充。空态默认就是「暂无资料 / 0 条 / 暂无记录 / 未安装」。
5. **外观生效**：`accent` 同时写 `trigger_color` + `theme_mode`（两个数组顺序一致，一个 index 双写）；`alpha` 同时写 `overlay_alpha` + `trigger_alpha`；副作用升级为 `rebuildOverlay() + onSettingsChanged()`；新增 `apply_appearance` act 与「应用到悬浮窗」按钮做显式重建。预览同步 `width/height/borderRadius/background/opacity`，滑块 `input` 实时预览。
6. **配色标签统一**：chips 改为与 `TriggerStyle.COLOR_LABELS` 完全一致的 5 项；`state().accentLabel` 改从 `TriggerStyle` 取。三个 select 行重做成 `select2`。
7. **插件进度**：`kbPluginProgress` 常驻条 + 「安装中…」禁用态 + 回调后成功/失败原因常驻（`ok`/`err` class），不再只靠 2 秒 toast。

### 验证

- 静态契约 **583** 项（§17：零演示数据、锚点齐全、HOME-only tab bar、无 WAAPI、三态、双写、apply action、标签集合一致、进度可见）
- 真实 Chromium **66/66**（新增 23 条，含空安装零演示数据、模型三态、子页/详情页无 tab、CSS 动画 class + keyframes、5 个 chip 全可点且高亮同步、预览四项同步、滑块实时 + 应用按钮、安装中间态/成功常驻/失败原因常驻）
- CI：`WebUiActivity.SELFTEST_JS` 新增 `WEBUI_STATE_OK` 探针（真 WebView 内验证 homeViews 显隐、动画 class、演示数据零泄漏、模型状态、apply/progress 节点），workflow 做硬闸门

**边界**：HarmonyOS 兼容层 WebView 对 CSS 变量 / animation / grid 的支持、插件下载的实际网络可达性，仍需真机确认；若安装失败，现在进度条会常驻显示具体原因，可直接反馈。

## v0.12.4 · 根因复盘后的全表面加固

复盘结论：前几轮不是"一个个 bug"，是 **7 层系统性缺陷**。其中三处是母因：

1. **设计原型即运行时 DOM** —— `build_webui_asset.py` 把 `<body>` 字节原样发布，契约还反向锁死"字节一致"，等于把设计稿的假数据也锁成了正确。桥用补丁式覆盖，没覆盖到的节点就露出演示态。
2. **声明式状态** —— UI 直接写结论（生效中 / 就绪 / 已安装），没有证据链。
3. **文本断言式验证** —— 契约查 `"xxx" in file`，代码里写过就算通过；真机 mock 永远是富状态，空安装 / 未验证 / 失败态从未被测。

按这套根因做全表面扫描（`tools/audit_surface.py`），又发现 5 类残留：

| 残留 | 同类根因 |
|---|---|
| 原生 MainActivity 仍无条件「生效中」 | 只修了 WebView 侧，范围按主路径而非全路径 |
| 表单 5 个 input 写死演示值（含假 key）、权限头/徽标/开关/toast 初始完成态 | 演示 DOM 残留 |
| 索引重建 / 插件自检启停卸载 / 连接测试只靠 toast | 异步无生命周期 |
| **`kbRebuild` / `kbExport` / `kbImportSnap` 点了没反应** | 有 switch case 但 `closest(TARGET)` 命不中，死代码 |
| 明文 API Key 经 `state()` 进 WebView | 敏感数据无最小化 |

修法：`ConnTrust` 单一信任源（WebView + 原生共用）、初始态全中性、`hasApiKey` + 留空保持、`asyncBegin/asyncEnd` 统一状态面、TARGET 补 id 选择器、审计脚本判定升级为可达性。**验证目标也从"字符串存在"换成"行为 / 状态 / 可达性"**：pre-bridge 诚实态测试、桥未就绪 DOM 扫描、控件可达性矩阵、异步中间态/结果态实测。

详见同批交付的《根因复盘与全表面排查报告》。

**仍未覆盖的边界**（不能据此说"所有功能都没问题"）：HarmonyOS/OEM WebView 的 CSS animation / grid 能力、插件下载的真实网络与 native lib 解包、悬浮窗 `rebuildOverlay()` 在各 Android 版本的时序、原生兜底页逐控件 e2e 与 TalkBack 焦点、`test_connection` 只证明网关可达不证明补全可用。这些需要真机或 Firebase Test Lab，模拟器验不了。

## v0.12.5 · 动画重构 + 原生 UI 页归零

### 动画（联网核对后的实践）
| 结论 | 落地 |
|---|---|
| 只有 `transform` / `opacity` 走 compositor，动 `left`/`width`/`box-shadow` 每帧重排重绘 | 页面切换、指示条、拖动全部 `translate3d` + `opacity` |
| CSS transition 可在中途 retarget；`@keyframes` 每次从头重启（快速切 tab 的抖动来源） | `animateViewTransition()` 用双 rAF + CSS transition，删掉 `ql-swipe-*` keyframes |
| `will-change` 不能常驻，图层过多反而拖慢合成 | 只在动画期间加 `ql-will`，`transitionend` 移除 |
| 移动端时长 ≤ 300ms、ease-out 类缓动 | 220ms `cubic-bezier(.22,.61,.36,1)` |
| 必须尊重 `prefers-reduced-motion` | 降到 0.01ms + 淡入 |
| 手指拖动要跟手，不能只做"松手后动画" | `applyDrag()` 阻尼位移跟随，`clearDrag()` 松手吸附 |
| 指示条用 `transform: translateX` 而非 `left` | 一条 `.seg-ind`，点击与滑动共用 |

**阴影残留**根因是 `.seg button.on` 的 inset box-shadow 加上 Android WebView 默认 tap highlight。现在选中态完全由指示条表达，按钮自身 `box-shadow:none` + `-webkit-tap-highlight-color:transparent` + focus/active 无阴影。

### 单一 UI
删除 `MainActivity` / `KnowledgeActivity` / `HistoryActivity` / `FilterActivity` 与全部 8 个 `res/layout/*.xml`。现在：
- **唯一界面**：`SafeModeActivity`（launcher + 崩溃诊断）→ `WebUiActivity`（唯一 Activity）→ HTML。
- **跨应用悬浮窗**仍是原生 `QuizOverlay` / `OverlayPreview` 程序化 View（不是 WebView，避免冷启动延迟与第二个 Chromium 上下文），但它不是「页面」。
- 知识库 CRUD、导入/快照、RAG 设置、历史删除、规则管理全在 HTML；系统文件选择器由 `WebUiActivity.startActivityForResult` 托管，`HybridBridge.onFileResult()` 在后台处理后回投 `window.__ql_cb`。
- `QuizController` 的「设置 / 历史」快捷入口改为 `WebUiActivity` + `ql_view` 深链。
- WebView 内核创建失败 → `CrashLog.showSafeScreen()`，**没有第二套设置界面**。

这一轮顺手验证了上一轮复盘提到的边界：新增的 `kbRag` / `kbClear` 两个可点击 `div.row` 一开始又漏进 `TARGET`，是 `audit_surface.py` 的可达性矩阵把它抓出来的 —— 护栏确实在起作用。



## v0.12.6 · 四项真机反馈

| 反馈 | 根因 | 修复 |
|---|---|---|
| 下拉不能点空白关闭 | `scrim` 是纯 DIV，`switch(el.id)` 依赖 `closest(TARGET)`，几何判断曾恒真 | 独立 `scrim.addEventListener('click')` + `#scrim` 进 TARGET + `cursor:pointer` |
| tab 跟着页面移动 | 拖动把 `translate3d` 加在 `#homeViews`（tab 栏的父容器） | 只变换当前 `.view`；tab 栏 `position:sticky`；容器 `transform:none!important` 硬锁 |
| xlsx 开头乱码 | SAF `DISPLAY_NAME` 在 HarmonyOS 常丢扩展名 → 按文件名分派把二进制喂给文本解码 | magic bytes 优先；未知二进制头直接拒绝并给可操作提示；`sanitize()` 去 BOM/控制符；只解压一次 |
| 选文件不友善、卡顿 | 直接抛 `*/*` 系统选择器，遍历所有 provider | 应用内三选一 + 7 个精确 MIME + `EXTRA_LOCAL_ONLY` + 下载目录直达 + 全宽进度反馈 |
| 安装进度把文字挤成竖列 | `.plug-progress` 是 `.plugin-row` flex 的最后一个子项，被压成窄列 | 搬出 row，改全宽 `.task-progress`；M3 线性进度解剖（标签/百分比/轨道/明细/成功失败）；`EnhancedParser` 真实字节流 |

**进度条最佳实践依据**：Material 3 / SAP Fiori 线性进度指示器规范要求「确定态 0→100 不回退、标签一行且末尾带百分比、明细带单位、成功与失败必须有说明且不显示百分比、轨道与指示器对比度、减弱动效降级」；Microsoft 进度栏指南要求标签在条上方左对齐、细节在条下方带单位。实现里百分比用 `font-variant-numeric:tabular-nums` 防止 9%→10% 抖动，填充只动 `transform` 走合成线程，ARIA 值实时更新，进度来自 `HttpURLConnection.getContentLengthLong()` 的真实字节数而非计时器。


## v0.12.7 · v0.12.6 事故复盘与镜像下载源

| 现象 | 真正的根因 | 结构性修法 |
|---|---|---|
| 每个页面都有快照 | `patch_design_v0126.py` 移动进度条时多插一个 `</div>`、吞掉一个，`#subView` 提前闭合，`快照/清空` 块掉进 `#scroll` 直接子元素 | 从干净基线重建；移动进度条时**不触碰任何 `</div>` 平衡**；div 栈平衡检查进契约 + CI |
| 底部上拉能看到选择器 / HTML 混乱 | 多余的 `</div>` 把 `.sheet/.scrim/.dialog` 挤出 `.phone`，`overflow:hidden` 失效；`.task-progress{display:block}` 还覆盖了 `hidden` 属性 | DOM 平衡恢复；`[hidden]{display:none!important}`；`.sheet` 隐藏态 visibility/pointer-events 双闸；`.wrap` 裁剪到 `100dvh` |
| 插件下载慢 / 连不上 | 单一 `github.com` Release 直连 | 镜像池 + 自动回退 + 官方兜底 + UI 可切换 |

**为什么用池而不是换一个域名**：2026-11 的公开实测里 `ghfast.top / gh-proxy.com / ghproxy.net` 三者都可用，但 2026-09 的单连接测速差异很大（1.19 / 0.69 / 0.22 MB/s），且免费反代域名更替频繁。硬编码任何一个都会在某天集体失效，所以 `PluginSources.candidateBasesFor()` 返回有序列表，`EnhancedParser.install()` 逐个尝试并汇总失败原因；用户还能在插件面板里锁定单个节点或强制官方。

**进度条不倒退**：M3 的确定态进度必须从 0 单调填到 100%。首个源失败后若直接把 60% 重置成 10%，视觉上就是「进度倒退」。实现里只有第一个候选上报百分比，后续备用源统一走 `pct=-1` 的不确定态，并在明细里写明正在尝试哪个主机。

**bind() 幂等**：`__qlReady` 会被状态刷新、WebView 恢复、无头测试反复调用，原来每次都 `document.addEventListener('click', ...)`。第二个 listener 在第一个已执行 `closeOverlays()`（清空 `sheetPick`）之后才跑，会把选择器回调吞掉。现在 `window.__qlBound` 保证只绑一次。


## v0.12.8 · 举一反三根因排查

四个用户反馈不是四个孤立 bug，而是四个会反复换地方出现的根因模式。新增 `tools/audit_analogues.py`，每次改动后可跑 `--strict` 全库扫描。

| 模式 | 原反馈 | 本轮新发现 | 修法 |
|---|---|---|---|
| **M1** 关闭/退出路径不统一 | 下拉点空白关不掉 | 打开弹层按系统返回键 **直接退出 App**；Esc 与返回键两套逻辑 | 一个 `dismissOrBack()`，弹层优先且消费事件；native 精确解析 `"1"` |
| **M2** 变换加在祖先容器 | tab 跟着页面动 | v0.12.7 改动后 `.seg` 的 sticky / 层级是否被覆盖 | 复核 + 加「最后一条 position 必须是 sticky」「z-index < scrim」断言 |
| **M3** 信任不可信外部输入 | xlsx 开头乱码 / 选文件不友善 | 方括号诊断串污染正文；无扩展名 CSV 退化成纯文本；MIME 漏 octet-stream、`*/*` 全枚举、`LOCAL_ONLY` 禁止云盘 | 干净单元格值、内容嗅探、名称净化、MIME 兜底、取消功能倒退 |
| **M4** 反馈不可见 / 不诚实 | 进度挤成竖列 | 跨页面状态写在看不见的 DOM；失败报 `aria-valuenow=100`；迟到进度覆盖结果；同步失败只有 toast | 全局状态面 + 镜像、诚实 ARIA、状态机 guard、持久通知 |

**方法论**：先写审计脚本把「症状」翻译成「可检查的不变量」，再修代码，最后让脚本 `--strict` 归零。这样下一次换了个页面、换了个控件、换了个下载源，同一根因仍会被挡住，而不是等用户再报一次。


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
