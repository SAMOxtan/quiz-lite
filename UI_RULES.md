# QuizLite UI 规则（v0.11.3 起为唯一规范）

本文件是界面的单一规范来源。`design/ui-v5.html` 给出像素基准，
`res/values*/colors.xml` + `res/values/dimens.xml` + `styles.xml` 是资源映射，
`Ui.java` / `UiSwitch.java` / `UiSheet.java` / `UiToast.java` / `QuizOverlay.java`
是组件实现，`tools/ui_contract.py` 逐条把三者锁在一起。

不引入任何第三方 UI 组件库。全部控件是平台 View 的自绘或自组装，
启动链（`SafeModeActivity` 的纯平台主题）因此不受任何 aar 影响。

**修订说明（v0.11.3）**：v0.11.2 版规范有三处与设计稿自相矛盾
（行分隔线、48dp 触控、组件清单里列了未实现的组件），且把
「text_tertiary 仅装饰」写进了规范却用在信息性文字上。本版以设计稿原文为准
逐条更正；设计稿里实现已修正的深色值也已回写原型。改基准与改实现必须同批提交。

## 1. 五种页面骨架

| 骨架 | 用在哪 | 固定结构 |
|---|---|---|
| 主壳页 | 服务 / 资料 / 外观 | 状态栏下直接是三段 pill 导航；分组标题（12sp 粗体 + 右侧细线）+ 卡片；卡片内 `.row+.row` 有 1px `--line` 分隔线；分组靠 20px 上间距 |
| 详情页 | 连接设置 | 返回栏 + 当前生效状态条 + 配置列表卡 + 合并编辑卡；**不设固定底栏**，「保存」是连通性结果卡片下方的内联 `.btnrow`，仅在「测试连接」通过后出现，表单一改动即收回 |
| 列表页 | 知识库 / 读屏过滤规则 / 历史问答 | 返回栏 + 概览或搜索 + 胶囊筛选 + 统一列表行 + 空状态 |
| 表单页 | 新建规则 / 编辑知识库 | 标题 + 一句话 + 分组输入 + 底部主按钮；错误就地显示在字段下 |
| 弹层 | 选择 / 确认 / 输入 / 表单 | 底部 sheet（把手 + 标题 + 内容，28dp 上圆角、全宽贴底、72% 高上限）或居中 dialog（四角 28dp、24dp padding、缩放淡入） |

**规范与实现必须同批（v0.12.20）**：本文件是唯一规范来源，契约逐条锁它。
v0.12.19 删掉了原型的固定底栏之后，这一节的骨架描述却仍记着那对已删除的按钮——
实现与设计稿都改了，规范没改，于是「按规范做」会把已删除的组件加回来。
契约原先只检查章节标题是否存在（`存在即通过`），查不出内容漂移；现在新增语义断言，
禁止规范里再出现已删除的控件与文案。演示稿 `design/ui-v5.html` 里自带的 demo
脚本（含编辑器按钮的演示态）不代表发布态门禁，发布行为以 `bridge.js` 为准。

**行的解剖（设计稿 `.row`，必须完整）**：左侧 34×34 `ricon`（11px 圆角、
surface-2 底、品牌色符号，或按语义的 scope/badge）；中间主标题一行
+ 副标题一行；右侧是状态 pill / 值 / 开关 / chevron。列表行还要有
1px 分隔线与 ≥48dp 点击区域。

历史详情页用**内联展开** `.histdetail`（surface-2 圆角卡 + 答案 + 多个
`.src` + 复制按钮），不用平台对话框代替。

## 2. 标准组件清单

页面只能用这些组件；需要新形状时先改组件层，再改页面。

| 组件 | 实现 | 尺寸来源 |
|---|---|---|
| 胶囊开关 | `UiSwitch`（CompoundButton 自绘，支持 ricon/副标题） | switch_* / ricon_* |
| 权限进度条 | `@style/PermBar` + progress_permbar | permbar_* |
| 状态条与状态点 | `@style/StatusStrip` / `StatusDot` | status_strip_pad / dot_* |
| 预览舞台 | `@style/Stage` + SkeletonLine + StageTrigger + bg_answer | stage_* / answer_radius |
| 答案卡（含悬浮窗） | `bg_answer` 白底 + 品牌色答案标题 + `.sources` 来源标签 | answer_radius / answer_pad |
| 来源标签 | `@style/SourceChip` / `Ui.srcChip()` | src_pad_* |
| 胶囊提示 | `UiToast` / `Ui.toast()` | toast_radius / text_label |
| 筛选胶囊 | `Ui.chip()` / `PillChip` | chip_height / radius_pill |
| 状态徽标 | `Ui.pillBadge()` / `PillBadge` | text_mini / badge_pad_* |
| 分组图标 | `@style/RowIcon` + bg_ricon | ricon_size / ricon_radius |
| 平坦卡 | `@style/CardFlat`（surface-2、无阴影无边框） | radius_card |
| 分隔线 | `@style/RowDivider` / `InnerDivider` | outline |
| 统一选择行 | `@style/SelectRow`（替代系统 Spinner） | radius_field / select_height |
| 卡片 | `Ui.card()` / `@style/Card` | radius_card / card_elevation |
| 分段导航 | `@style/NavButton` + bg_segment | segment_inset / radius_pill |
| 行内小按钮 | `MiniButton` / `MiniButtonPrimary` | mini_height |
| 统一弹层 | `UiSheet.select/confirm/prompt/form` | radius_sheet / sheet_pad_* |

## 3. 样式黑名单

以下属性不允许以**字面量**出现在 Activity、layout、styles 或 drawable 里，
必须由 token 或组件层提供。契约会逐文件扫描全部 `android:*` 属性：

- 任意 `数字dp` / `数字sp` / `数字px`（仅 `0dp` / `1dp` 与固定图标资产例外）
- `android:color="#..."` 硬编码、`Color.rgb(...)` / `Color.argb(...)` 在可见界面
- `setTextSize(数字f)`、`setCornerRadius(数字)`、`Ui.dp(数字)`
- 渐变、阴影、fontFamily、字距、行高的即时数值

例外只有三处，且都在白名单里：安全模式页（资源异常时仍要能启动）、
启动器图标与空状态插图（固定尺寸资产）、`Ui.java` 组件工厂（形状唯一出生地，
且其内部几何也必须用 token）。

## 4. 动效

所有动效经过 `Motion`，系统关闭动画时一律归零：

- 按压：`Motion.press()`，缩到 **0.985**（与设计稿 `.btn:active` 一致），不回弹越过 1
- 进入：`ENTER_MS` 220ms 减速；列表首次出现淡入上移，前 8 项错开 ≤30ms
- 退出：`EXIT_MS` 180ms
- 开关滑块：`SWITCH_MS` **200ms**（CSS `.2s`），带 1dp/3dp 投影
- 弹层：sheet 240ms 上滑、dialog 180ms 缩放淡入；权限条 250ms 宽度过渡
- 遮罩：`rgba(12,16,32,.45)`，由 window dim 承担

## 5. 可读性与一致性

- **主操作**（按钮、开关行、列表行、导航）触控区域 ≥48dp。
  设计稿在 390px 手机框里把 `.mini` / `.linkbtn` / `.ghost` / `.chip` / `.seg`
  画成 36–44px 的紧凑视觉高度，实现保留视觉尺寸但用透明 padding 把
  **点击区域补到 ≥48dp**，二者不矛盾。
- 正文与背景 ≥4.5:1。`--text-3 #7C86A0` 在白底只有 3.64:1，因此：
  `text_tertiary` **只允许用于真正的装饰**（细线、插图、非信息性符号）；
  分组标题、说明、选项描述、placeholder、按钮文字一律用
  `text_hint`（5.79:1）或 `text_secondary`（6.74:1）。
- 深浅两套颜色只是同一 token 的两个值，不新增第二套调色板；
  夜间主题父级必须是非 Light 的平台主题，否则平台控件默认色会串味。
- 同一事物只用一个名字；按钮文字写清动作与结果，不写「记得保存」、
  「按钮为示意」之类旁白。保存类按钮统一叫「保存」，不得暗示会自动启用
  或自动验证；是否生效由状态条表达。
- 长内容一律单行省略，不挤压相邻控件；装饰 View 必须
  `importantForAccessibility="no"`，交互 View 必须有 contentDescription。
- 所有界面文案必须来自 `strings.xml`，layout 与 Java 不写中文硬编码。

## 6. 契约映射

| 守什么 | 在哪 |
|---|---|
| HTML / colors.xml / dimens.xml / DesignTokens.java 一致 | `tools/ui_contract.py` 第 1–3 节 |
| 单一组件层、sheet 上圆下直、dialog 四角 | 第 4–5 节 |
| 无手写样式字面量（含 styles.xml、全部 android:* 属性、Java Ui.dp） | 第 6–7 节 |
| 组件形态、页面骨架、组件清单、样式黑名单 | 第 8 节 |
| 深浅调色板名称一致、WCAG 用法、文案单一来源、可点反馈、弹层窗口参数 | 第 9 节 |
| 主题瘦身、LAUNCHER、findViewById 强转、XML 注释 | `tools/preflight.py` |
| 结构在 JVM 测试报告中可见 | `UiV5Test.java` |

**改契约前必须回读设计稿原文**：v0.11.2 曾把设计稿里真实存在的
「管理模型配置」按钮断言成违规并锁进测试。任何一条断言如果不能在设计稿
里指出对应行，就不该写进契约。

## 明暗模式（v0.11.8 起）

这是**功能新增**，不是对 `design/ui-v5.html` 的还原：演示稿的深浅切换按钮代表系统/演示态，不对应 App 的设置项。

| 规则 | 内容 |
|---|---|
| 默认值 | **跟随系统**，`theme_appearance=system`。此路径 `ThemeAppearance.wrap()` 原样返回 Context，行为与 v0.11.7 完全一致，不允许引入任何回归。 |
| 可选项 | `system / light / dark`，三选一，用与筛选 chips 相同的 `Ui.chip()` 组件呈现在「主题」卡片内。 |
| 单一来源 | 明暗只由 `ThemeAppearance.isDark(Context)` 判定；`ThemeColors.isDark()` 必须委托它。禁止在别处直接读 `uiMode`。 |
| 资源一致性 | override 施加在 **Context 的 Configuration** 上（`createConfigurationContext`），不是仅靠一个 boolean。`-night` 资源限定符、`Ui.color()`、系统栏外观、品牌 ramp 因此同源。 |
| 必须 wrap 的窗口 | 4 个主 Activity（`attachBaseContext`）、`QuizOverlay`、`OverlayPreview`。**任何绘制 UI 的 Context 都要 wrap**，否则跨应用浮层会与设置页分色。 |
| 切换动作 | 写 prefs（同步 commit）→ 隐藏预览 → `QuizController.rebuildOverlay()` 重建长生命周期浮层 → `recreate()`。缺少重建那一步，悬浮答案卡会保留旧色。 |
| 有意例外 | `SafeModeActivity` / `CrashLog.showSafeScreen` 固定亮色纯平台主题，是启动链的诊断网，preflight 有硬断言；它不跟随明暗偏好，也不 wrap。 |
| 兜底 | `wrap()` 全程 `catch(Throwable)`，失败返回原 Context。明暗是外观，启动不是。 |

## 文本度量容错（v0.11.9 起）

AOSP 上标题与副标题可以「零间隙」不重叠，是因为平台字体的 ascent/descent 恰好留够了空间。**OEM / HarmonyOS 兼容层的字体度量不同，同样的布局会成片重叠**。因此：

| 规则 | 内容 |
|---|---|
| 禁止放大行距 | 所有 `lineSpacingMultiplier` 必须为 `1.0`；需要行距用确定值 `lineSpacingExtra`，不用倍率 |
| 禁止零间隙双行 | 任何 vertical 容器里连续两个纯文本 View，后者必须有 ≥3dp 的 `topMargin`，不得依赖 font padding 硬顶 |
| 消除字体留白差异 | 所有 TextView 一律 `includeFontPadding=false` |
| 唯一兜底入口 | `Ui.normalizeTextMetrics(View)` 递归做上面三件事，**幂等**（已有 topMargin 不覆盖）。每个 Activity 在 `onResume` 末尾对 decorView 调一次（此时 `reload()` 已完成、动态 View 已建好）；`UiSheet` 主路径 show 后、`QuizOverlay` / `OverlayPreview` 卡片构建完成后各调一次 |
| 明暗覆盖的度量保护 | `ThemeAppearance.wrap()` 必须显式固化 `fontScale / densityDpi / screenWidthDp / screenHeightDp / smallestScreenWidthDp`，并验证 wrapped Context 未改动 `fontScale` 与 `densityDpi`；不一致则**回退原 Context**（放弃外观覆盖，也不能让文字错乱） |
| 运行时护栏 | `tools/layout_overlap.py` 解析 `uiautomator dump` 的文字 bounds，报告交叠 >35% 的文本对；冒烟在默认 / 外观页 / 暗色覆盖三态各跑一次 |

这条是**运行时缺陷修复**，不是对 `design/ui-v5.html` 的还原：设计稿 `.row .d` 本来就有 `margin-top:2px`，是之前实现漏了。

