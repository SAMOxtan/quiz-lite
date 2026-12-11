#!/usr/bin/env python3
"""举一反三：把用户报过的 4 类真机反馈抽象成可复用的根因模式，每次改动后
自动扫描整个代码库，找出「同一根因换了个地方又出现」的残留。

  M1 关闭/退出路径不统一   <- 下拉栏不能点空白关闭
  M2 变换加在祖先容器       <- tab 跟着页面移动
  M3 信任不可信外部输入     <- xlsx 乱码 / 选文件不友善
  M4 反馈不可见或不诚实     <- 进度挤成竖列 / 假进度

用法:
    python3 tools/audit_analogues.py            # 打印报告
    python3 tools/audit_analogues.py --strict   # 有 RISK 时退出码 1
    python3 tools/audit_analogues.py --markdown # 输出 Markdown（写报告用）
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


J = read("app/src/main/assets/webui/bridge.js")
D = read("design/ui-v5.html")
W = read("app/src/main/java/com/samo/quizlite/WebUiActivity.java")
DP = read("app/src/main/java/com/samo/quizlite/DocumentParser.java")
OX = read("app/src/main/java/com/samo/quizlite/OoxmlReader.java")
HB = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
EP = read("app/src/main/java/com/samo/quizlite/EnhancedParser.java")
MI = read("app/src/main/java/com/samo/quizlite/MoonseekIndex.java")
BH = read("app/src/main/assets/moonseek/bridge.html")
JS30 = read("app/src/main/assets/moonseek/moonseek_js.js")
EP = read("app/src/main/java/com/samo/quizlite/EnhancedParser.java")
WU = read("app/src/main/java/com/samo/quizlite/WebUiActivity.java")

CSS = re.search(r"<style>(.*?)</style>", D, re.S).group(1)
BODY = re.search(r"<body[^>]*>(.*?)</body>", D, re.S).group(1)

ROWS = []


def chk(mode, name, ok, evidence=""):
    ROWS.append((mode, name, bool(ok), evidence))


def css_rules(exact_selector):
    """Match a CSS rule by its EXACT selector, ignoring preceding comments.
    The old `".seg{" in selector` check could never match: the regex delimiter
    `{` is NOT part of the captured selector group."""
    out = []
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", CSS):
        for part in m.group(1).split(","):
            sel = re.sub(r"/\*.*?\*/", "", part, flags=re.S).strip()
            if sel == exact_selector:
                out.append(m.group(2))
    return out


def last_css_value(exact_selector, prop):
    val = None
    for body in css_rules(exact_selector):
        mm = re.search(r"(?:^|;)\s*" + re.escape(prop) + r"\s*:\s*([^;]+)", body)
        if mm:
            val = mm.group(1).strip()
    return val


# ============================================================ M1 关闭路径
back_fn = re.search(r"function dismissOrBack\(\)\s*\{(.*?)\n\s*\}", J, re.S)
back_src = back_fn.group(1) if back_fn else ""
chk("M1", "系统返回键先关弹层，且明确消费事件（不会退出 App）",
    "overlaysOpen()" in back_src and "return '1'" in back_src
    and "closeOverlays()" in back_src,
    "__qlBack 必须在 overlay 打开时返回 '1'；Activity 收到 '0' 会 finish()")
chk("M1", "Esc 与系统返回键走同一个 dismiss 函数",
    "dismissOrBack()" in J and J.count("dismissOrBack()") >= 3,
    "避免两条关闭路径逻辑漂移")
chk("M1", "Activity 明确解析返回值，不用脆弱的 contains('1')",
    '"1".equals' in W or "equals(\"1\")" in W,
    "onBackPressed 应解析 JSON 字符串 \"1\" 而非子串匹配")
chk("M1", "遮罩层是独立 click target 且在 TARGET 里",
    "scrimEl.addEventListener('click'" in J and "#scrim" in J)
chk("M1", "表单类弹层走独立保存按钮，校验失败可保持打开不丢内容",
    "if (ds.kbSave)" in J and "if (ds.ruleAdd)" in J and "return false" in J,
    "opt3 是「单选立即生效」，无条件关闭是设计意图；表单必须走 data-* 按钮")
chk("M1", "所有 overlay 打开点都能被 closeOverlays 收起",
    J.count("show(byId('sheet'), true)") >= 1
    and J.count("show(byId('dialog'), true)") >= 1
    and "function closeOverlays()" in J)

# ============================================================ M2 祖先变换
apply = re.search(r"function applyDrag\(dx\)\s*\{(.*?)\n\s*\}", J, re.S)
apply_src = apply.group(1) if apply else ""
chk("M2", "拖动只变换当前 .view，绝不变换 #homeViews",
    "byId(HOME[view]" in apply_src and "byId('homeViews')" not in apply_src)
chk("M2", "#homeViews 被 transform:none!important 硬锁",
    "#homeViews{transform:none!important" in CSS)
_seg_rules = css_rules(".seg")
_seg_z = re.search(r"z-index\s*:\s*(\d+)", " ".join(_seg_rules))
chk("M2", "tab 栏最终 position 仍是 sticky（没有被后续规则覆盖回 relative）",
    last_css_value(".seg", "position") in ("sticky", "-webkit-sticky"))
chk("M2", "tab 栏层级低于遮罩层",
    bool(_seg_z) and int(_seg_z.group(1)) < 20)
chk("M2", "绝对定位的 toast/scrim/sheet/dialog 都是 .phone 直接子元素",
    all(k in BODY for k in ['class="toast"', 'class="scrim"', 'class="sheet"',
                            'class="dialog"'])
    and BODY.find('class="toast"') > BODY.find('class="phone"'))
chk("M2", "没有给 scroll 容器加 transform（会破坏 sticky 的滚动基准）",
    not re.search(r"\.scroll\{[^}]*transform\s*:\s*(?!none)", CSS))

# ============================================================ M3 不可信输入
chk("M3", "解析分派以 magic bytes 开头，不先看扩展名",
    DP.find("if (isZip(bytes))") < DP.find("parseDelimited(") - 200
    and "looksLikeBinary(bytes)" in DP)
chk("M3", "UTF-16 BOM 文本不会被二进制守卫误杀",
    "0xFF" in DP and "0xFE" in DP and "return false" in DP)
chk("M3", "提取文本统一过 sanitize()",
    "r.text = sanitize(r.text)" in DP)
chk("M3", "单元格解析不把方括号诊断占位符写进知识库正文",
    not re.search(r'return\s*"\[', OX),
    "resolve() 返回 [共享字符串越界] / [公式未缓存] 这类调试串会被模型读到")
chk("M3", "无扩展名的 CSV/TSV 靠内容嗅探而不是按文件名分派",
    "sniffDelimiter(" in DP)
chk("M3", "SAF 显示名做净化 + 长度限制后才当资料名",
    "sanitizeName(" in HB and "MAX_NAME" in HB)
chk("M3", "导入 MIME 含 application/octet-stream 兜底",
    "application/octet-stream" in W.split("kb_import_file").pop(1).split("} else {")[0]
    if "kb_import_file" in W else False,
    "OEM 常把 OOXML 报成 octet-stream；缺了它文件在选择器里直接灰掉")
chk("M3", "快照导入不再用 */* 全量枚举 provider",
    not re.search(r'putExtra\(Intent\.EXTRA_MIME_TYPES[^;]*"\*/\*"', W, re.S)
    and 'setType("*/*")' not in W,
    "注释里提到 */* 不算，只看真实的 Intent 调用")
chk("M3", "不靠 EXTRA_LOCAL_ONLY 缓解卡顿（会禁止用户选云盘文件）",
    not re.search(r'putExtra\(Intent\.EXTRA_LOCAL_ONLY', W),
    "卡顿应靠精确 MIME + Downloads 初始目录解决，而不是砍功能")
chk("M3", "ZIP 白名单仍拒绝 .. 与绝对路径",
    'name.contains("..")' in DP and 'name.startsWith("/")' in DP)

# ============================================================ M4 反馈
chk("M4", "存在跨页面始终可见的全局任务状态面",
    'id="globalTaskProgress"' in D and "taskProgress('globalTaskProgress'" in J)
chk("M4", "asyncBegin/asyncEnd 同时镜像到全局状态面",
    J.count("taskProgress('globalTaskProgress'") >= 2)
chk("M4", "失败状态不谎报 aria-valuenow=100",
    "st === 'err'" in J and "removeAttribute('aria-valuenow')" in J
    and 'aria-valuetext' in J)
chk("M4", "__progress 事件有安装中状态机 guard（迟到事件不覆盖结果）",
    "installRunning" in J and "if (id === '__progress')" in J)
chk("M4", "主源失败切备用源时百分比不回退",
    "final boolean primary" in EP
    and 'emit(cb, "正在切换下载源", -1' in EP)
chk("M4", "进度条具备等宽数字 / 减弱动效 / ARIA 语义",
    "tabular-nums" in CSS and "prefers-reduced-motion" in CSS
    and 'role="progressbar"' in D)
chk("M4", "高风险同步失败也有持久反馈，不只是 2s toast",
    "persistNotice(" in J and J.count("persistNotice(") >= 4)


chk("M4", "知识库页不会同时显示两份相同的状态条",
    "if (!globalWanted()) { taskProgress('globalTaskProgress', null); }" in J)
chk("M3", "导入回来的名称在 JS 侧也过 cleanName（双保险）",
    "cleanName(res.name)" in J and "name: safeName" in J)
chk("M3", "CSV 嗅探要求 >=2 行且每行列数一致（不误判正文）",
    "rows.size() < 2" in DP and "row.size() != cols" in DP)
chk("M3", "导入 MIME 同时覆盖 .doc / .tsv / octet-stream 兜底",
    all(t in W for t in ["application/msword",
                         "text/tab-separated-values",
                         "application/octet-stream"]))


def java_code(src):
    """Strip Java block comments and whole-line // comments. Static guards
    must inspect LIVE CODE, not the post-mortem prose that documents the bug
    (this exact false positive happened in v0.12.2)."""
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"(?m)^\s*//[^\n]*", "", src)

MIC = java_code(MI)
HBC = java_code(read("app/src/main/java/com/samo/quizlite/HybridBridge.java"))

# ============================================================ M5 持锁等待
# NEW pattern learned from the v0.12.9 report: "先是引擎启动超时25秒，
# 然后才是提示WasmGC实例化失败". The 25s was MANUFACTURED by our own lock:
# a synchronized instance method awaited a latch (await does NOT release a
# monitor), while the WebView JavaBridge thread needed that same monitor for
# wasmBase64(). Every engine callback queued behind it for the full timeout.
chk("M5", "ensureReady 不是 synchronized 实例方法",
    "public Status ensureReady()" in MIC
    and "public synchronized Status ensureReady()" not in MIC)
chk("M5", "await 在私有 bootLock 之外、不持实例监视器",
    "synchronized (bootLock) {" in MIC and "latch.await(INIT_TIMEOUT_S" in MIC
    and MIC.index("synchronized (bootLock) {") < MIC.index("latch.await(INIT_TIMEOUT_S"))
chk("M5", "@JavascriptInterface 不取实例监视器",
    "synchronized (MoonseekIndex.this)" not in MIC
    and "synchronized (wasmLock) {" in MIC,
    "wasmBase64 必须用私有锁，否则 JavaBridge 线程会被饿死")
chk("M5", "bootLock / wasmLock 是 private final Object",
    "private final Object bootLock = new Object();" in MIC
    and "private final Object wasmLock = new Object();" in MIC)
chk("M5", "超时是软状态 note，绝不写成 fatal / 绝不猜测 WasmGC",
    "setNote(\"检索引擎启动超时" in MIC
    and "failFatal(\"检索引擎启动超时" not in MIC
    and "可能不支持 WasmGC" not in MIC)
chk("M5", "确定性真因优先于推测性超时，且只写一次",
    "private void failFatal(String msg)" in MIC
    and "if (fatal.isEmpty()) {" in MIC
    and "!fatal.isEmpty() ? fatal" in MIC)
chk("M5", "ready 优先于 stale fatal（迟到的 onReady 必须被承认）",
    MIC.index("if (ready) return status();") < MIC.index("if (!fatal.isEmpty()) return status();"))
chk("M5", "onFatal 走 failFatal，不是旧的 fail",
    "public void onFatal(String msg) { failFatal(msg); }" in MIC
    and "public void onFatal(String msg) { fail(msg); }" not in MIC)
chk("M5", "CI 真的调用 ensureReady 并计时（旧 CI 只读 lazy status）",
    "probeEngineBoot()" in WU and "MS_ENGINE_BOOT ready=" in WU
    and os.path.isfile(os.path.join(ROOT, "tools/check_engine_boot.py")))
chk("M5", "全仓没有别的 @JavascriptInterface 取实例锁",
    "synchronized (this)" not in MIC and "synchronized (this)" not in
    read("app/src/main/java/com/samo/quizlite/HybridBridge.java"))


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

# ============================================================ report
def render(markdown=False):
    by = {}
    for m, n, ok, ev in ROWS:
        by.setdefault(m, []).append((n, ok, ev))
    labels = {
        "M1": "M1 关闭/退出路径不统一（← 下拉栏点空白关不掉）",
        "M2": "M2 变换作用在祖先容器（← tab 跟着页面移动）",
        "M3": "M3 信任不可信外部输入（← xlsx 乱码 / 选文件不友善）",
        "M4": "M4 反馈不可见 / 不一致 / 不诚实（← 进度挤成竖列）",
        "M5": "M5 持锁等待饿死跨线程回调（← 假 25s 启动超时）",
        "M6": "M6 宿主能力基线假设（← WasmGC 实例化失败 / 更新不判版本）",
    "M5": "M5 持锁等待饿死跨线程回调（← 先假超时25s、再报真因）",
    }
    total = len(ROWS)
    bad = sum(1 for _, _, ok, _ in ROWS if not ok)
    if markdown:
        out = ["# 举一反三根因审计", "",
               "四类根因模式，共 %d 条不变量；**RISK %d**。" % (total, bad), ""]
        for m in ("M1", "M2", "M3", "M4", "M5", "M6"):
            out += ["## " + labels[m], "", "| 状态 | 不变量 | 证据 / 说明 |",
                    "|---|---|---|"]
            for n, ok, ev in by[m]:
                out.append("| %s | %s | %s |" %
                           ("PASS" if ok else "**RISK**", n.replace("|", "\\|"),
                            ev.replace("|", "\\|")))
            out.append("")
        return "\n".join(out)
    out = ["ANALOGUE_AUDIT %d checks | RISK %d" % (total, bad), ""]
    for m in ("M1", "M2", "M3", "M4", "M5", "M6"):
        out.append(labels[m])
        for n, ok, ev in by[m]:
            out.append("  %-4s %s%s" % ("PASS" if ok else "RISK", n,
                                        ("  << " + ev) if not ok and ev else ""))
        out.append("")
    out.append("ANALOGUE_AUDIT_%s" % ("FAILED" if bad else "OK"))
    return "\n".join(out)


# -------------------------- v0.12.15 filter-rule chain (F8 behavioural)
# chk(mode, name, ok, evidence). F1/F3/F5/F7 are all "the UI claims success
# while nothing happened" -> M4; F6 is a dismiss path -> M1.
_root29 = os.path.dirname(os.path.abspath(__file__))
_r29 = lambda p: open(os.path.join(_root29, p), encoding="utf-8").read()
_fr29 = _r29("../app/src/main/java/com/samo/quizlite/FilterRule.java")
_fs29 = _r29("../app/src/main/java/com/samo/quizlite/FilterRuleStore.java")
_hb29 = _r29("../app/src/main/java/com/samo/quizlite/HybridBridge.java")
_qc29 = _r29("../app/src/main/java/com/samo/quizlite/QuizController.java")
_bj29 = _r29("../app/src/main/assets/webui/bridge.js")
chk("M4", "scope source == stats source (F1)",
    'String pkg = foregroundPkg == null ? "" : foregroundPkg;' in _fr29 and
    "stats.record(screen.packageName," in _qc29)
chk("M4", "one switch gates stats AND suggestions (F2)",
    "if (p.filterEnabled) {" in _qc29 and "if (p.isFilterEnabled()) {" in _hb29)
chk("M4", "cap reports instead of silently deleting (F3)",
    "if (list.size() >= MAX_RULES) return false;" in _fs29 and
    "list.remove(" not in _fs29 and "规则已达上限" in _hb29)
chk("M4", "bad package / unknown type rejected, not downgraded (F5/F7)",
    "isValidType" in _fr29 and "validPackage" in _fr29 and "未知规则类型" in _hb29)
chk("M1", "rule draft survives any dismiss path (F6)",
    "captureRuleDraft();" in _bj29 and "closeOverlays(); ruleDraft = null;" in _bj29)


# -------------------------- v0.12.16 (M4 / M1 / M2 analogues)
_r16 = lambda p: open(os.path.join(_root29, p), encoding="utf-8").read()
_qo16 = _r16("../app/src/main/java/com/samo/quizlite/QuizOverlay.java")
_hb16 = _r16("../app/src/main/java/com/samo/quizlite/HybridBridge.java")
_bj16 = _r16("../app/src/main/assets/webui/bridge.js")
_ds16 = _r16("../design/ui-v5.html")
chk("M4", "test_connection is wired to the helpers that already had tests (#2 B/C)",
    "EndpointNormalizer.modelsEndpoint(probe.baseUrl, probe.fullEndpoint)" in _hb16 and
    "ModelListParser.parse(body)" in _hb16 and
    'base + "models"' not in java_code(_hb16))
chk("M4", "a failed global banner is never undismissable (#2 E)",
    'id="globalTaskClose"' in _ds16 and
    "case 'globalTaskClose': dismissGlobalTask(); break;" in _bj16 and
    "}, 8000);" in _bj16)
chk("M4", "unsaved form values are probed but never silently saved (#2 A)",
    "probeFromForm(p, saved)" in _hb16 and
    "actAsync('test_connection', payload, function (r)" in _bj16)
chk("M1", "a drag gesture has ONE dismiss/tap path, like every other overlay (#1)",
    "triggerDragListener()" in _qo16 and "v.performClick();" in _qo16)
chk("M2", "geometry is clamped by a pure helper, not inline magic numbers (#1)",
    "TriggerGeometry.clamp(" in _qo16)
chk("M4", "a loading card cannot stay forever if its update is lost (#2 F)",
    "startLoadingWatchdog()" in _qo16 and
    "if (root == null) return;" in _qo16)


# -------------------------- v0.12.17 (M4: logic verified != control visible)
_bj17 = _r16("../app/src/main/assets/webui/bridge.js")
_rt17 = _r16("../tools/webui_runtime_check.js")
chk("M4", "a hidden control is a bug even if its click handler passes (#2)",
    # v0.12.19: the old invariant froze a PROTOTYPE-ONLY fixed bottom bar.
    # The corrected rule: no fixed bar; an inline 保存 row is gated by a
    # passing test; the geometry must still be proven in a real browser.
    "show(byId('saveRow'), !!r.ok);" in _bj17 and
    "savebar" not in _bj17 and "cancelEdit" not in _bj17 and
    "v0.12.19 #1: inline save gate" in _rt17 and
    "getBoundingClientRect()" in _rt17)
chk("M4", "two buttons with different labels keep different handlers (#1)",
    "case 'testConn': testConnection(false); break;" in _bj17 and
    "case 'fetchModels': testConnection(true); break;" in _bj17)
chk("M4", "a text guard must not fire on a harmless signature change",
    r"function testConnection\([^)]*\)" in _r16("../tools/ui_contract.py"))


# -------------------------- v0.12.18 (full analogue sweep R1..R15)
_b18 = _r16("../app/src/main/assets/webui/bridge.js")
_b18c = re.sub(r"/\*.*?\*/", "", _b18, flags=re.S)
_b18c = re.sub(r"(?m)^\s*//[^\n]*", "", _b18c)
_q18 = _r16("../app/src/main/java/com/samo/quizlite/QuizOverlay.java")
_p18 = _r16("../app/src/main/java/com/samo/quizlite/QuizPrefs.java")
_h18 = _r16("../app/src/main/java/com/samo/quizlite/HybridBridge.java")
_c18 = _r16("../.github/workflows/build.yml")
chk("M4", "no async path can leave a permanent in-flight state (R1)",
    "function armPending" in _b18 and "function disarmPending" in _b18 and
    "setTimeout(watchdog," in _b18 and "asyncTimer" not in _b18c)
chk("M4", "a lost SAF callback is persisted and replayed (R2)",
    "setFileRecovery(String json)" in _p18 and "window.__qlFileRecovery" in _b18)
chk("M4", "EVERY failure strip has a dismissal path, not just the global one (R3)",
    "which === 'globalTaskProgress'" not in _b18c and
    "box.dataset.errTapBound" in _b18)
chk("M2", "one geometry policy for BOTH overlay windows (R4/R5/R11/R12)",
    "triggerMovedByUser" in _q18 and
    "TriggerGeometry.clampY(nextY," in _q18 and
    "TriggerGeometry.clampCenterX(startX + dx," in _q18 and
    _q18.count("TriggerGeometry.defaultPosition(") >= 2 and
    "private void refreshGeometry()" in _q18)
chk("M3", "no silent reset of a stored setting (R7)",
    'p.has("fullEndpoint")' in _r16("../app/src/main/java/com/samo/quizlite/HybridBridge.java")
    and ': profile.fullEndpoint;' in _r16("../app/src/main/java/com/samo/quizlite/HybridBridge.java"))
chk("M4", "UI never claims more than native did (R8)",
    "prefs.setEnabled(true);" in _h18 and "toast(r.msg || '已保存')" in _b18)
chk("M1", "gesture teardown invalidates cached geometry (R10)",
    _b18.count("['touchend', 'touchcancel']") >= 2)
chk("M4", "orphans are gated in CI, not reported once (R13/R15)",
    "audit_orphans.py --strict" in _c18)


# -------------------------- v0.12.19 TRUST TRANSFER INVARIANTS
_h19 = _r16("../app/src/main/java/com/samo/quizlite/HybridBridge.java")
_c19 = _r16("../app/src/main/java/com/samo/quizlite/ConnTrust.java")
_b19 = _r16("../app/src/main/assets/webui/bridge.js")
_sh19 = _r16("../app/src/main/assets/webui/index.html")
chk("M3", "a save must not destroy the test result it was asked to adopt",
    "boolean verified = ConnTrust.adopt(app, profile);" in _h19 and
    "ConnTrust.mark(app, false" not in
    _h19.split('case "config_save": {')[1].split('case "config_new": {')[0])
chk("M3", "probe and save share ONE form policy and the same profile id",
    "private static LlmProfile formProfile(" in _h19 and
    "LlmProfile profile = formProfile(p, base);" in _h19 and
    "var payload = { id: editingId" in _b19 and
    'if (c.id.equals(editingId)) { saved = c; break; }' in _h19)
chk("M3", "a failed test clears the pending probe",
    'if (!ok) { e.remove("probe_key"); }' in _c19)
chk("M4", "UI wording never references a retired control",
    "点「保存并启用」后生效" not in _h19 and "点「保存」后生效" in _h19)
chk("M2", "no fixed bottom bar remains in the shipped DOM",
    "savebar" not in _sh19 and 'id="cancelEdit"' not in _sh19 and
    'id="saveEdit">保存<' in _sh19)


# -------------------------- v0.12.20 S1..S10
_r20 = _r16("../UI_RULES.md")
_c20 = _r16("../app/src/main/java/com/samo/quizlite/ConnTrust.java")
_h20 = _r16("../app/src/main/java/com/samo/quizlite/HybridBridge.java")
_b20 = _r16("../app/src/main/assets/webui/bridge.js")
_t20 = _r16("../app/src/test/java/com/samo/quizlite/QuizLogicTest.java")
chk("M1", "the living written spec must match what is shipped (S1)",
    "不设固定底栏" in _r20 and "保存并启用" not in _r20 and
    "规范与实现必须同批" in _r20)
chk("M3", "a trust transition must cover EVERY path, not just the reported one (S3)",
    "public static boolean resolveTrust(" in _c20 and
    "wasOk && oldKey != null && oldKey.equals(savedKey)" in _c20 and
    "trustSurvivesAnUnchangedSaveButNotAnEditedOne" in _t20)
chk("M3", "every writer of a form value goes through the same invalidation (S4)",
    "dispatchEvent(new Event('input'" in _b20 and
    "请重新测试连接" in _b20)
chk("M4", "no write-only flags, no zombie state fields (S5/S6)",
    "ConnTrust.setTested" not in _h20 and
    '"serviceEnabled"' not in _h20 and "serviceEnabled" not in _b20)
chk("M4", "diagnostics never describe a retired implementation (S7)",
    "先点「保存」再重试" not in _h20 and
    "本次测试已使用当前表单里的 Key" in _h20)
chk("M3", "a pending probe is scoped to ONE editing session (S8)",
    "public static void clearProbe(" in _c20 and
    _h20.count("ConnTrust.clearProbe(app);") == 3)
chk("M2", "no dead JS branch for a hidden prototype control (S10)",
    "case 'themeBtn'" not in _b20)


# -------------------------- v0.12.21 (disabled means disabled)
_h21 = _r16("../app/src/main/java/com/samo/quizlite/HybridBridge.java")
_q21 = _r16("../app/src/main/java/com/samo/quizlite/QuizController.java")
_g21 = _r16("../app/src/main/java/com/samo/quizlite/KnowledgeGate.java")
_b21 = _r16("../app/src/main/assets/webui/bridge.js")
_l21 = _r16("../app/src/main/java/com/samo/quizlite/RagLabels.java")
_rt21 = _r16("../tools/webui_runtime_check.js")
chk("M3", "EVERY corpus-changing action goes through the same rebuild path (K1)",
    'case "kb_toggle":' in _h21 and
    "scheduleIndexRebuild();" in
    _h21.split("private void applySideEffects(")[1]
    .split('case "kb_toggle":')[1].split("break;")[0])
chk("M3", "a state change has a second line of defence at READ time (K2)",
    "KnowledgeGate.keepEnabled(hits, KnowledgeStore.enabledDocIds(app))" in _q21 and
    "public static List<RagHit> keepEnabled(" in _g21)
chk("M3", "no second writer may silently flip a setting back on (K3)",
    "enabled: true, importId:" not in _b21 and
    "enabled: (byId('kbFEnabled') || {}).value !== '0'" in _b21)
chk("M4", "wording never claims the opposite of the implementation (K4)",
    "未绑定（不会进索引）" not in _l21 and
    "未绑定包名（通用组，所有 App）" in _l21)
chk("M4", "the complete disable/edit sequence is proven in a real browser (K3/K5)",
    "v0.12.21 K3: editing a disabled library keeps it disabled" in _rt21 and
    "v0.12.21 K5: toggling a library updates the chunk count" in _rt21)


# -------------------------- v0.12.22 filter switch sweep (G1..G4)
_h22 = _r16("../app/src/main/java/com/samo/quizlite/HybridBridge.java")
_sf22 = _r16("../app/src/main/java/com/samo/quizlite/ScreenFilter.java")
_b22 = _r16("../app/src/main/assets/webui/bridge.js")
_t22 = _r16("../app/src/test/java/com/samo/quizlite/QuizLogicTest.java")
_rt22 = _r16("../tools/webui_runtime_check.js")
_acc22 = _h22.split('case "rule_accept": case "rule_ignore": {')[1].split('case "rule_delete":')[0]
chk("M3", "ONE content-identity policy for state() and accept (G1)",
    "public static boolean sameContent(FilterRule a, FilterRule b)" in _sf22 and
    "ScreenFilter.sameContent(ad.rule, r)" in _h22)
chk("M3", "every writer respects the master switch (G3)",
    "if (!prefs.isFilterEnabled())" in _acc22 and
    "「读屏过滤」当前已关闭，开启后才会生效" in _acc22)
chk("M4", "the UI never claims rules are active while filtering is off (G2)",
    "var filterOff = S.filterEnabled === false;" in _b22 and
    "filterOff ? '已暂停 · 共 '" in _b22 and "'读屏过滤已关闭'" in _b22)
chk("M4", "feedback comes from the real result, not a hardcoded success (G3)",
    "toast(ar.msg || '已添加规则')" in _b22 and "toast('已添加规则')" not in _b22)
chk("M4", "the disable -> suggestion -> accept sequence is browser-proven (G1/G3/G4)",
    "v0.12.22 G1: a disabled rule no longer suppresses the suggestion" in _rt22 and
    "v0.12.22 G3: accept forwards the native message" in _rt22 and
    "assertFalse(back.get(1).enabled);" in _t22)


if __name__ == "__main__":
    print(render("--markdown" in sys.argv))
    if "--strict" in sys.argv and any(not ok for _, _, ok, _ in ROWS):
        sys.exit(1)
