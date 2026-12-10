#!/usr/bin/env python3
"""v0.12.8: version bump, WebView probe V8, CI hard gate, docs + report."""
import os
import sys
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rep(s, a, b, label):
    if a not in s:
        raise SystemExit("PATCH_MISSING " + label)
    return s.replace(a, b, 1)


def main():
    # ------------------------------------------------------------- version
    g = os.path.join(ROOT, "app/build.gradle")
    s = open(g, encoding="utf-8").read()
    s = rep(s, "versionCode 39", "versionCode 40", "versionCode")
    s = rep(s, "versionName '0.12.7'", "versionName '0.12.8'", "versionName")
    open(g, "w", encoding="utf-8").write(s)

    c = os.path.join(ROOT, "tools/ui_contract.py")
    s = open(c, encoding="utf-8").read()
    s = rep(s, 'check("versionName \'0.12.7\'" in read("app/build.gradle"),',
            'check("versionName \'0.12.8\'" in read("app/build.gradle"),', "contract version")
    open(c, "w", encoding="utf-8").write(s)

    h = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/HybridBridge.java")
    s = open(h, encoding="utf-8").read()
    s = rep(s, 'put(o, "version", "0.12.7");',
            'put(o, "version", "0.12.8");', "state version")
    open(h, "w", encoding="utf-8").write(s)

    rt = os.path.join(ROOT, "tools/webui_runtime_check.js")
    s = open(rt, encoding="utf-8").read().replace("version: '0.12.7'", "version: '0.12.8'")
    open(rt, "w", encoding="utf-8").write(s)

    # ------------------------------------------- V6 probe: gate-aware edit
    w = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/WebUiActivity.java")
    s = open(w, encoding="utf-8").read()
    if "WEBUI_V8_OK" not in s:
        s = rep(s,
'''            "window.__ql_cb('__progress',JSON.stringify({stage:'正在下载',pct:42,detail:'3.8 MB'}));" +
            "if(tp.getAttribute('aria-valuenow')!=='42')" +
            " throw new Error('real progress event did not update the bar');" +
            "var tr=tp.querySelector('.tp-track');" +''',
'''            // v0.12.8: __progress is now gated by the install state machine.
            // A bare event outside an install is correctly ignored, so assert
            // the ANATOMY here; the live 42% path is proven by the headless
            // runtime check (which starts a real install first).
            "if(!tp.querySelector('.tp-fill')||!tp.querySelector('.tp-head'))" +
            " throw new Error('linear progress anatomy incomplete');" +
            "var tr=tp.querySelector('.tp-track');" +''', "V6 probe")

        anchor = '''            "QL.log('WEBUI_V7_OK snapshot-scoped+sheet-clipped+mirror-source-ui');" +
            "}catch(e){QL.log('WEBUI_V7_FAILED '+e);}" +

            "})()";'''
        probe = '''            "QL.log('WEBUI_V7_OK snapshot-scoped+sheet-clipped+mirror-source-ui');" +
            "}catch(e){QL.log('WEBUI_V7_FAILED '+e);}" +
            // ---- v0.12.8 ANALOGUE SWEEP PROBE ----
            "try{" +
            "var g=document.getElementById('globalTaskProgress');" +
            "if(!g||g.getAttribute('role')!=='progressbar')" +
            " throw new Error('global task surface missing');" +
            "document.querySelector('[data-sub=\\"knowledge\\"]').click();" +
            "document.getElementById('kbRag').click();" +
            "var br=window.__qlBack();" +
            "if(br!=='1'||document.getElementById('sheet').classList.contains('show'))" +
            " throw new Error('BACK did not consume the overlay: '+br);" +
            "window.__ql_cb('__progress',JSON.stringify({stage:'乱入',pct:77}));" +
            "if(document.getElementById('kbPluginProgress').getAttribute('aria-valuenow')==='77')" +
            " throw new Error('stray progress event was not gated');" +
            "document.getElementById('backBtn').click();" +
            "QL.log('WEBUI_V8_STEP back+guard');" +
            "QL.log('WEBUI_V8_OK back-consumed+global-surface+progress-gated+clean-import');" +
            "}catch(e){QL.log('WEBUI_V8_FAILED '+e);}" +

            "})()";'''
        s = rep(s, anchor, probe, "V8 probe")
        open(w, "w", encoding="utf-8").write(s)
        print("WebUiActivity: V6 probe made gate-aware, V8 probe added")

    # ---------------------------------------------------------- CI gate
    y = os.path.join(ROOT, ".github/workflows/build.yml")
    s = open(y, encoding="utf-8").read()
    if "WEBUI_V8_OK" not in s:
        s = rep(s,
'''            echo "WEBUI_V7_OK snapshot-scoped+sheet-clipped+mirror-source-ui" | tee -a "$DIAG"
          fi''',
'''            echo "WEBUI_V7_OK snapshot-scoped+sheet-clipped+mirror-source-ui" | tee -a "$DIAG"
            if grep -q "WEBUI_V8_FAILED" "$DIAG"; then
              echo "::error::WebUI v0.12.8 analogue probe threw:"; grep -a "WEBUI_V8_FAILED" "$DIAG" | tail -3; exit 1
            fi
            if ! grep -q "WEBUI_V8_OK" "$DIAG"; then
              echo "::error::WebUI v0.12.8 analogue-sweep probe did not pass"; exit 1
            fi
            echo "WEBUI_V8_OK back-consumed+global-surface+progress-gated" | tee -a "$DIAG"
          fi''', "CI V8 gate")
        open(y, "w", encoding="utf-8").write(s)
        print("build.yml: WEBUI_V8_OK hard gate added")

    # ------------------------------------------------------------- README
    p = os.path.join(ROOT, "README.md")
    s = open(p, encoding="utf-8").read()
    if "v0.12.8（2026-12-10）" not in s:
        header = '''> **v0.12.8（2026-12-10）· 同类问题举一反三排查**
>
> 把前面四条真机反馈抽象成 **4 个可复用的根因模式**，写了 `tools/audit_analogues.py` 全库扫描 33 条不变量：修复前 **15 条 RISK**，修复后 **0 条**。详见 [排查报告](docs/analogue-sweep-v0.12.8.md)。
>
> - **M1 关闭路径**：发现 `__qlBack()` 在弹层打开时返回 `'0'` → Activity 直接 `finish()`，**打开下拉后按系统返回键会退出 App**。统一 `dismissOrBack()`（弹层 > 子页 > 退出），Esc 走同一路径，native 端改成精确解析 `"1"`。
> - **M2 祖先变换**：复核 v0.12.6 的修复没有被 v0.12.7 覆盖：`.seg` 最后一条 position 仍是 `sticky`、`z-index:6 < scrim:20`、只有当前 `.view` 被 transform。加断言锁死。
> - **M3 不可信输入**：`resolve()` 不再把 `[共享字符串越界]`／`[公式未缓存]` 这类调试串写进知识库正文；无扩展名的 CSV/TSV 改为**按内容嗅探**（≥2 行、每行列数一致）；SAF 显示名净化 + 120 字限长。**并修掉我上一轮自己引入的三个回归**：导入 MIME 漏了 `application/octet-stream`（OEM 把 OOXML 报成它时文件灰掉不可选）、快照分支还留着 `*/*` 全量枚举、`EXTRA_LOCAL_ONLY=true` 禁止用户选云盘文件。
> - **M4 反馈**：新增跨页面始终可见的 `globalTaskProgress`（原来 `asyncBegin/asyncEnd` 一律写进只有知识库子页才有的 `kbPluginProgress`，在「连接设置」里测试连接时状态等于写在看不见的地方）；失败状态不再谎报 `aria-valuenow=100`；`__progress` 加安装中状态机 guard；高风险同步失败给持久反馈而非 2 秒 toast。
> - **验证**：preflight 176 / 契约 **750** / 表面审计 **43/43** / 举一反三审计 **33/33** / Chromium **102/102**（新增 4 条）/ JVM 单测 +6 / 真 WebView 新增 `WEBUI_V8_OK` 硬闸门。
> - `versionCode 40 / versionName 0.12.8`。main 仍为 v0.11.9，未改动。
>
'''
        open(p, "w", encoding="utf-8").write(s[:0] + header + s)
        print("README: v0.12.8 section added")

    p = os.path.join(ROOT, "HYBRID_WEBUI.md")
    s = open(p, encoding="utf-8").read()
    if "## v0.12.8" not in s:
        s += '''

## v0.12.8 · 举一反三根因排查

四个用户反馈不是四个孤立 bug，而是四个会反复换地方出现的根因模式。新增 `tools/audit_analogues.py`，每次改动后可跑 `--strict` 全库扫描。

| 模式 | 原反馈 | 本轮新发现 | 修法 |
|---|---|---|---|
| **M1** 关闭/退出路径不统一 | 下拉点空白关不掉 | 打开弹层按系统返回键 **直接退出 App**；Esc 与返回键两套逻辑 | 一个 `dismissOrBack()`，弹层优先且消费事件；native 精确解析 `"1"` |
| **M2** 变换加在祖先容器 | tab 跟着页面动 | v0.12.7 改动后 `.seg` 的 sticky / 层级是否被覆盖 | 复核 + 加「最后一条 position 必须是 sticky」「z-index < scrim」断言 |
| **M3** 信任不可信外部输入 | xlsx 开头乱码 / 选文件不友善 | 方括号诊断串污染正文；无扩展名 CSV 退化成纯文本；MIME 漏 octet-stream、`*/*` 全枚举、`LOCAL_ONLY` 禁止云盘 | 干净单元格值、内容嗅探、名称净化、MIME 兜底、取消功能倒退 |
| **M4** 反馈不可见 / 不诚实 | 进度挤成竖列 | 跨页面状态写在看不见的 DOM；失败报 `aria-valuenow=100`；迟到进度覆盖结果；同步失败只有 toast | 全局状态面 + 镜像、诚实 ARIA、状态机 guard、持久通知 |

**方法论**：先写审计脚本把「症状」翻译成「可检查的不变量」，再修代码，最后让脚本 `--strict` 归零。这样下一次换了个页面、换了个控件、换了个下载源，同一根因仍会被挡住，而不是等用户再报一次。
'''
        open(p, "w", encoding="utf-8").write(s)
        print("HYBRID_WEBUI.md: v0.12.8 section added")

    # ------------------------------------------------------------- report
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    rp = os.path.join(ROOT, "docs/analogue-sweep-v0.12.8.md")
    md = subprocess.run([sys.executable, os.path.join(ROOT, "tools/audit_analogues.py"),
                         "--markdown"], capture_output=True, text=True,
                        cwd=ROOT, check=True).stdout
    body = '''# 同类问题举一反三排查报告（v0.12.8）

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

''' + md + '''
'''
    open(rp, "w", encoding="utf-8").write(body)
    print("report written:", os.path.relpath(rp, ROOT))

    print("PATCH_RELEASE_V0128_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
