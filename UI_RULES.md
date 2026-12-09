# QuizLite UI 规则（v0.11.2 起为唯一规范）

本文件是界面的单一规范来源。`design/ui-v5.html` 给出像素基准，
`res/values*/colors.xml` + `res/values/dimens.xml` + `styles.xml` 是它的
资源映射，`Ui.java` / `UiSwitch.java` / `UiSheet.java` / `UiToast.java` 是它
的组件实现，`tools/ui_contract.py` 逐条把三者锁在一起。

不引入任何第三方 UI 组件库。全部控件是平台 View 的自绘或自组装，
启动链（`SafeModeActivity` 的纯平台主题）因此不受任何 aar 影响。

## 1. 五种页面骨架

每个页面必须归入其中一种，同种骨架的顶部、间距、分组方式必须一致。

| 骨架 | 用在哪 | 固定结构 |
|---|---|---|
| 主壳页 | 服务 / 资料 / 外观 | 状态栏下直接是三段 pill 导航；分组标题 + 卡片；卡片内行之间不画线，靠 52dp 行高与 8dp 留白；分组靠 24dp 间距 |
| 详情页 | 连接设置 | 白底返回栏 + 配置列表卡 + 一张合并编辑卡（基本 / 高级 / 连通性）+ 底部固定「保存并启用」 |
| 列表页 | 知识库 / 读屏过滤规则 / 历史问答 | 返回栏 + 胶囊筛选 + 统一列表行 + 空状态 |
| 表单页 | 新建规则 / 编辑知识库 | 标题 + 一句话 + 分组输入 + 底部主按钮；错误就地显示在字段下 |
| 弹层 | 选择 / 确认 / 输入 / 表单 | 底部 sheet（把手 + 标题 + 内容 + 至多一个主按钮，28dp 上圆角）或居中 dialog（四角 28dp、24dp padding） |

列表行的解剖固定：左侧是标签或图标，中间主标题一行、副标题一行，
右侧是状态、值或按 App 规则的包名；一屏至多一个主色实心元素。

## 2. 标准组件清单

页面只能用这些组件；需要新形状时先改组件层，再改页面。

| 组件 | 实现 | 尺寸来源 |
|---|---|---|
| 胶囊开关 | `UiSwitch`（继承 CompoundButton，自绘） | switch_width / switch_height / switch_thumb |
| 权限进度条 | `@style/PermBar` + progress_permbar | permbar_height / permbar_radius |
| 状态条与状态点 | `@style/StatusStrip` / `StatusDot` | status_strip_pad / dot_size |
| 预览舞台 | `@style/Stage` + SkeletonLine + StageTrigger + bg_answer | stage_height / stage_radius |
| 来源标签 | `@style/SourceChip` / `Ui.srcChip()` | src_pad_h / src_pad_v |
| 胶囊提示 | `UiToast` / `Ui.toast()` | toast_radius / text_label |
| 筛选胶囊 | `Ui.chip()` / `PillChip` | chip_height / radius_pill |
| 状态徽标 | `Ui.pillBadge()` / `PillBadge` | text_mini / badge_pad_* |
| 卡片 | `Ui.card()` / `@style/Card` | radius_card / card_elevation |
| 分段导航 | `@style/NavButton` + bg_segment | segment_inset / radius_pill |
| 行内小按钮 | `MiniButton` / `MiniButtonPrimary` | mini_height |
| 统一弹层 | `UiSheet.select/confirm/prompt/form` | radius_sheet / sheet_pad_* |

## 3. 样式黑名单

以下属性不允许出现在 Activity、layout 或 drawable 的字面量里，
必须由 token 或组件层提供。契约会逐文件扫描：

- `android:radius` 数值、`setTextSize(数字f)`、`setCornerRadius(数字)`
- `android:padding` 数值、`android:textSize` 数值（一律引用 `@dimen/`）
- `android:color="#..."` 硬编码（一律引用 `@color/`）
- `Color.rgb(...)`、渐变、阴影、`fontFamily`、任意字号 / 行高
- 几何定位、层叠、透明度、动效时长（一律走 `Motion` 常量）

例外只有三处，且都在白名单里：安全模式页（资源异常时仍要能启动）、
悬浮窗动态绘制（几何随数据变化）、`Ui.java` 组件工厂（形状的唯一出生地）。

## 4. 动效

所有动效经过 `Motion`，系统关闭动画时一律归零：

- 按压：`Motion.press()`，缩到 0.97，不回弹越过 1
- 进入：`ENTER_MS` 220ms 减速；列表首次出现淡入上移，前 8 项错开 ≤30ms
- 退出：`EXIT_MS` 180ms
- 开关滑块：`SWITCH_MS` 180ms，滑块跟随手指的线性位移，无回弹

## 5. 可读性与一致性

- 所有可点目标 ≥48dp（`touch_target`）
- 正文与背景 ≥4.5:1；`--text-3 #7C86A0` 在白底只有约 3.6:1，
  因此 caption 用 WCAG 安全的 `text_hint`，装饰文字才用 `text_tertiary`
- 深浅两套颜色只是同一 token 的两个值，不新增第二套调色板
- 同一事物只用一个名字；按钮文字写清动作与结果，不写「记得保存」之类旁白
- 长内容一律单行省略，不挤压相邻控件

## 6. 契约映射

| 守什么 | 在哪 |
|---|---|
| HTML / colors.xml / dimens.xml / DesignTokens.java 一致 | `tools/ui_contract.py` 第 1–3 节 |
| 单一组件层、sheet 上圆下直、dialog 四角 | 第 4–5 节 |
| 无手写样式字面量 | 第 6–7 节 |
| 组件形态、页面骨架、组件清单、黑白名单 | 第 8 节 |
| 主题瘦身、LAUNCHER、findViewById 强转、XML 注释 | `tools/preflight.py` |
| 上述结构在 JVM 测试报告中可见 | `UiV5Test.java` |

改设计稿就改 token，改 token 就跑契约；任何一处漂移都会在 CI 的第一步失败，
而不是等装到手机上才发现。
