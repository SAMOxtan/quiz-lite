# 同类问题举一反三排查报告（v0.12.8）

**结论**：把 4 条真机反馈抽象成 4 个根因模式，写成 33 条可复用不变量
（`tools/audit_analogues.py`）。扫描当前代码库：**修复前 15 条 RISK，修复后 0 条**。
其中 3 条是上一轮修「选文件不友善」时**我自己引入的回归**，属于最典型的
「同一根因换了个地方又出现」。

## 一、排查方法

不看症状看根因，每个模式都问「这个错误还能在哪些地方再发生一次」：

| 模式 | 从哪条反馈抽象 | 泛化后的根因 |
|---|---|---|
| M1 | 下拉栏不能点空白关闭 | 一个状态有 N 种打开方式，却只有部分/不一致的关闭路径，且没有优先级 |
| M2 | tab 跟着页面移动 | `transform` / 定位作用在**含固定或吸顶子元素的祖先容器**上 |
| M3 | xlsx 开头乱码、选文件不友善 | 用**不可信外部输入**（文件名 / 扩展名 / MIME / URI）决定分派，或把调试噪声当内容 |
| M4 | 安装进度挤成竖列 | 反馈写在用户看不见的地方、状态与事实不符、或没有状态机约束 |

## 二、确认并修复的问题

### M1 关闭/退出路径（1 个真 bug，严重）

`window.__qlBack()` 原来的逻辑是：detail/sub 页返回 `'1'`，否则 `closeOverlays()` 后返回 `'0'`；
而 `WebUiActivity.onBackPressed()` 收到非 `'1'` 就 `finish()`。
**结果：用户打开任意下拉/确认框后按系统返回键，弹层关了，App 也退了。**
且它先判断 detail/sub 再关弹层，在子页里按返回会连带翻页而弹层还在。
另外 Esc 键只调 `closeOverlays()`，与返回键是两套逻辑。

修法：`dismissOrBack()` 单一路径，优先级 **弹层 > 子页 > 交给 Activity 退出**；
被消费时明确返回 `'1'`；Esc 走同一函数；native 端把 `value.contains("1")`
改成精确解析 JSON 字符串 `"1"`。

### M2 祖先变换（复核，0 个新 bug）

逐条复核 v0.12.7 的改动没有把 v0.12.6 的修复覆盖掉：
`applyDrag` 只变换当前 `.view`；`#homeViews` 被 `transform:none!important` 锁死；
`.seg` 的**最后一条** position 规则仍是 `sticky`（前面还有一条 `relative`，
顺序错了就会静默退化）；`z-index:6` 低于 `scrim:20`；toast/scrim/sheet/dialog
都是 `.phone` 直接子元素，不受任何祖先 transform 影响；`.scroll` 无 transform。
这些现在都是可自动检查的不变量。

### M3 不可信输入（7 个真 bug，含 3 个自身回归）

1. **方括号诊断串污染正文**：`OoxmlReader.resolve()` 对越界共享字符串、非法布尔、
   错误值、日期、未缓存公式返回 `[共享字符串越界: x]` / `[公式未缓存: =...]` 等
   调试占位符。它们会被写进知识库并被模型读回 —— 和「xlsx 开头乱七八糟的符号」
   是同一类内容污染。改成：不可解析 → 空单元格，真实错误码 / ISO 日期 → 原样文本。
2. **无扩展名的 CSV 静默退化**：magic bytes 修了二进制，但文本文件仍按扩展名分派；
   OEM 把 `题库.csv` 报成「表格」时，会当纯文本导入，丢掉「表头: 值」结构。
   加 `sniffDelimiter()`：≥2 非空行、≥2 列、**每行列数完全一致**才判为表格，
   普通中文散文不会误判。
3. **SAF 显示名直接当资料标题**：可能含 BOM / 控制符 / U+FFFD / 超长。
   Java 端 `sanitizeName()`（净化 + 120 字上限），JS 端 `cleanName()` 双保险。
4. **（自身回归）导入 MIME 漏 `application/octet-stream`**：上一轮为了「收窄 MIME」
   把它删了，但很多 OEM 文档提供者把 .xlsx/.docx 报成 octet-stream —— 文件在选择器里
   **直接灰掉不可选**，正是「选文件不友善」换了个形式复发。已加回，并补 `.doc`、`.tsv`。
5. **（自身回归）快照分支仍用 `*/*`**：`EXTRA_MIME_TYPES` 里带 `"*/*"`，
   DocumentsUI 又回到全量 provider 枚举，卡顿照旧。已收窄为纯 octet-stream。
6. **（自身回归）`EXTRA_LOCAL_ONLY=true`**：为了缓解卡顿禁止了所有网络 provider，
   用户放在网盘里的题库**选不了**。这是拿功能换性能。已移除；卡顿改由精确 MIME +
   Downloads 初始 URI 解决。
7. `decode()` 现在只调用一次（原来嗅探路径会重复解码），减少大文件导入的卡顿。

### M4 反馈（4 个真 bug）

1. **状态写在看不见的 DOM**：`asyncBegin/asyncEnd` 一律写 `kbPluginProgress`，
   而它只在「资料 → 知识库」子页存在。在「连接设置」里点测试连接、或在其他页面触发
   异步任务时，那份持久结果用户根本看不到。新增 `globalTaskProgress`
   （absolute、不占位、不拦点击、detail 页自动下移到返回栏之下），
   `mirrorTask()` 按当前可见面镜像，知识库页自动隐藏全局条避免重复显示。
2. **失败谎报 100%**：`taskProgress` 在 `state:'err'` 时仍 `aria-valuenow=100`。
   改成移除数值、写 `aria-valuetext="失败：原因"`，成功才 100。
3. **迟到进度事件覆盖最终结果**：`__ql_cb('__progress')` 是全局广播，无状态机约束。
   加 `installRunning` 闸门，安装回调结束前先关门再写结果。
   （v0.12.7 的镜像 failover 已经用 indeterminate 避免了 60%→10% 回退，本轮复核保留。）
4. **同步失败只有 2 秒 toast**：切换生效配置、保存配置、RAG 设置、清空知识库、
   清空历史等失败会一闪而过。加 `persistNotice()` 写全局持久状态面。

## 三、已验证「不是问题」的项（不扩大改动）

- 表单类弹层（`kbForm` / `newRuleForm`）走独立的 `data-kb-save` / `data-rule-add`
  按钮，校验失败 `return false` 时弹层保持打开、已填内容不丢；
  `opt3` 的无条件关闭是「单选立即生效」的设计意图，不是 bug。
- 主源失败切备用源时百分比不回退：v0.12.7 已用
  `final boolean primary` + 备用源强制 indeterminate 处理，符合 M3 线性进度规范。
- ZIP 白名单仍拒绝 `..` 与绝对路径；UTF-16 BOM 文本不会被二进制守卫误杀。
- toast / scrim / sheet / dialog 层级与裁剪在 v0.12.7 已修，DOM 平衡检查通过。

## 四、观察项（本轮不改，附理由）

- **失败后切到备用源时进度条从确定态转不确定态**：M3 允许
  indeterminate→determinate，反向在 failover 语义下也成立（「不知道新源还要多久」），
  但视觉上填充条会从当前值跳回 32% 动画。已用文字「正在切换下载源」说明，不隐藏状态。
- **`EXTRA_LOCAL_ONLY` 移除后云盘 provider 仍可能拖慢首次枚举**：这是功能正确性与
  速度的取舍；精确 MIME 已把绝大多数 provider 过滤掉，实际幅度取决于厂商
  DocumentsUI 实现，AOSP 模拟器测不出，需要真机确认。
- **部分低频同步动作仍只有 toast**：本轮只覆盖会改变数据且影响较大的 5 处，
  没有把每个 `act()` 都包一层，避免为了「全绿」把界面塞满通知。

## 五、验证

| 层 | 修复前 | 修复后 |
|---|---|---|
| `tools/audit_analogues.py --strict` | **15 RISK** | **0 RISK / 33 条** |
| preflight | 176 | 176 |
| ui_contract | 731 | **750** |
| audit_surface | 38/38 | **43/43 零 gap** |
| Chromium 运行时 | 98/98（1 条因新 guard 失效） | **102/102**（修用例 + 新增 4 条） |
| JVM 单测 | — | +6（方括号污染、CSV/TSV 嗅探、散文不误判、嗅探严格性、名称净化），改 1 条旧断言 |
| 真 WebView 探针 | V6/V7 | V6 改为结构断言（裸进度事件现在被正确忽略）、新增 **V8** 硬闸门 |

## 六、附录：可复用审计输出

# 举一反三根因审计

四类根因模式，共 33 条不变量；**RISK 0**。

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


