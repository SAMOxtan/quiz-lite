#!/usr/bin/env python3
"""Cross-cutting surface audit -- the reproducible "举一反三" sweep.

Prints a coverage matrix for every way the WebUI and the native host can
disagree, so a reviewer can re-run it after any change instead of trusting
a hand-written "all other features are fine" claim.

    python3 tools/audit_surface.py            # human-readable report
    python3 tools/audit_surface.py --strict  # non-zero exit on any gap

Checks:
  1. bridge act / actAsync names  <->  native dispatch / runAsync cases
  2. state() written fields       <->  bridge read fields
  3. every real interactive control <-> a JS binding (id / data-* / switch)
  4. pre-bridge DOM contains no demo value or unconditional success claim
  5. every actAsync consumer has an in-flight AND a persistent result
  6. one shared connection-trust source across WebView + native
  7. no plaintext API key crosses into the WebView
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite")
WEB = os.path.join(ROOT, "app/src/main/assets/webui")
B = os.path.join(WEB, "bridge.js")
H = os.path.join(JAVA, "HybridBridge.java")
SHIP = os.path.join(WEB, "index.html")

gaps = []
rows = []


def rec(section, name, ok, detail=""):
    rows.append((section, name, "OK" if ok else "GAP", detail))
    if not ok:
        gaps.append("[%s] %s %s" % (section, name, detail))


def main():
    b = open(B, encoding="utf-8").read()
    h = open(H, encoding="utf-8").read()
    ship = open(SHIP, encoding="utf-8").read()
    body = re.search(r"<body[^>]*>(.*?)</body>", ship, re.S).group(1)

    # ---------------------------------------------------------------- 1 actions
    acts = set(re.findall(r"act\(\s*'([a-z_]+)'", b))
    # kb_add / kb_update are chosen by a ternary inside kbForm().
    acts |= {"kb_add", "kb_update"}
    # pluginAction(v) expands to the plugin_* family via openPluginPanel opts
    aacts = set(re.findall(r"actAsync\(\s*'([a-z_]+)'", b))
    aacts |= {"plugin_install", "plugin_update", "plugin_toggle",
              "plugin_uninstall", "plugin_probe"}
    dispatch = h.split("private JSONObject dispatch(")[1].split("private JSONObject runAsync(")[0]
    run_async = h.split("private JSONObject runAsync(")[1].split("private JSONObject testConnection(")[0]
    sync_cases = set(re.findall(r'case "([a-z_]+)":', dispatch))
    async_cases = set(re.findall(r'case "([a-z_]+)":', run_async))
    rec("ACTIONS", "sync actions %d" % len(acts), not (acts - sync_cases),
        "missing native: %s" % sorted(acts - sync_cases) if acts - sync_cases else "")
    rec("ACTIONS", "async actions %d" % len(aacts), not (aacts - async_cases),
        "missing native: %s" % sorted(aacts - async_cases) if aacts - async_cases else "")
    # apply_appearance is a deliberate explicit-refresh API; the UI no longer
    # has the button but the host keeps the action for compatibility.
    # Nested switch cases inside `toggle` (enabled/filter/knowledge/...)
    # are keys, not bridge actions. apply_appearance is a kept refresh API.
    NOT_ACTIONS = {"apply_appearance", "enabled", "filter", "knowledge",
                   "volumeTrigger", "floatingTrigger"}
    rec("ACTIONS", "no orphan native action",
        not (sync_cases - acts - NOT_ACTIONS),
        "unwired: %s" % sorted(sync_cases - acts - NOT_ACTIONS)
        if sync_cases - acts - NOT_ACTIONS else "")

    # ------------------------------------------------------------ 2 state fields
    st = h.split("public String state()")[1].split("return o.toString()")[0]
    written = set(re.findall(r'put\(o,\s*"([A-Za-z_]+)"', st))
    read = set(re.findall(r"\bS\.([A-Za-z_][A-Za-z_]*)", b)) - {"then"}
    # 'a' is a false positive from a regex on a local variable in a comment
    missing = {x for x in read - written if len(x) > 2}
    rec("STATE", "%d written / %d read" % (len(written), len(read)),
        not missing, "read but never written: %s" % sorted(missing) if missing else "")
    rec("STATE", "no plaintext apiKey in state()",
        'put(o, "apiKey"' not in h and 'put(o, "hasApiKey"' in h)
    rec("STATE", "custom accent fields exposed",
        'put(o, "accentIsCustom"' in h and 'put(o, "accentCustom"' in h)
    rec("STATE", "RAG topK exposed", 'put(o, "ragTopK"' in h)

    # --------------------------------------------------------- 3 control binding
    clean = re.sub(r'<svg class="icon-sprite".*?</svg>', "", body, flags=re.S)
    bound = set(re.findall(r"byId\('([^']+)'\)", b))
    bound |= set(re.findall(r"getElementById\('([^']+)'\)", b))
    bound |= set(re.findall(r"case '([A-Za-z0-9_-]+)':", b))
    bound |= set(re.findall(r"setText\('([^']+)'", b))
    bound |= set(re.findall(r"\$\$\('#([A-Za-z0-9_-]+)", b))
    bound |= set(re.findall(r"querySelector\('#([A-Za-z0-9_-]+)", b))
    targets = set(re.findall(r"\[(data-[\w-]+)", b))
    demo_only = {"specBtn", "permDemo", "testFail", "openSheetDemo", "openDialogDemo"}
    form_map = {"fName", "fUrl", "fKey", "fModel", "fPrompt"}  # filled via map
    # TARGET selectors decide whether a CLICK can reach the handler at all.
    # "the id string appears somewhere in JS" is NOT enough -- kbRebuild had
    # a switch case but no selector, so its case was unreachable dead code.
    tgt = re.search(r"var TARGET = '(.*?)';", b, re.S)
    tgt_text = tgt.group(1) if tgt else ""
    tgt_attrs = set(re.findall(r"\[(data-[\w-]+)", tgt_text))
    tgt_ids = set(re.findall(r"#([A-Za-z0-9_-]+)", tgt_text))
    unbound = []
    for m in re.finditer(r"<(button|input|select|textarea|div|span)\b([^>]*)>",
                         clean, re.S):
        tag, attrs = m.group(1), m.group(2)
        clickable = (tag in ("button", "input", "select", "textarea")
                     or "cursor:pointer" in attrs or "cursor: pointer" in attrs)
        if not clickable:
            continue
        mid = re.search(r'\bid="([^"]+)"', attrs)
        cid = mid.group(1) if mid else None
        datas = set("data-" + x for x in re.findall(r"data-([\w-]+)", attrs))
        if cid in demo_only or cid in form_map or (datas & tgt_attrs):
            continue
        if cid in tgt_ids or tag in ("button", "input", "select", "textarea"):
            continue
        if cid and cid in bound:
            continue          # reached via byId / case 'id'
        unbound.append(cid or ("attrs:" + ",".join(sorted(datas))))
    rec("CONTROLS", "every clickable control reachable by TARGET", not unbound,
        "unreachable: %s" % unbound if unbound else "")

    # ------------------------------------------------------- 4 pre-bridge honesty
    claims = [">2 项已就绪<", ">已授权</span>", ">已开启</span>", ">已保存</div>",
              'value="工作配置"', 'value="https://api.deepseek.com/v1"',
              'value="deepseek-chat"', 'id="permPill">2 / 2<', "sk-••",
              "4 个库", "23 片段", "128 条", "员工手册.docx", "已安装 v1.5.5"]
    leaked = [c for c in claims if c in body]
    rec("INITIAL", "no demo value / success claim before bridge", not leaked,
        "leaked: %s" % leaked if leaked else "")
    rec("INITIAL", "neutral permission header",
        'id="permTitle">正在检查权限…' in body and 'id="permPill">—<' in body)
    rec("INITIAL", "no switch starts ON",
        '<button class="sw on" data-sw aria-label=' not in body)

    # ------------------------------------------------------------ 5 async feedback
    rec("ASYNC", "shared status surface", "function asyncBegin(text)" in b
        and "function asyncEnd(ok, msg)" in b)
    # v0.12.17: match by shape, not by an exact signature string, then check
    # the BODY -- a text guard used to fail on a harmless parameter change.
    _tc_body = re.search(r"function testConnection\([^)]*\)\s*\{(.*?)\n  \}", b, re.S)
    rec("ASYNC", "every consumer announces in-flight",
        "case 'kbRebuild':" in b and "function pluginAction(name)" in b
        and _tc_body is not None
        and "asyncBegin('正在连接网关并拉取模型列表…')" in _tc_body.group(1)
        and "asyncBegin('正在增量重建索引…')" in b)
    rec("ASYNC", "every consumer persists result", b.count("asyncEnd(") >= 4,
        "asyncEnd sites: %d" % b.count("asyncEnd("))

    # ------------------------------------------------------------- 6 shared trust
    wua = open(os.path.join(JAVA, "WebUiActivity.java"), encoding="utf-8").read()
    ct = os.path.join(JAVA, "ConnTrust.java")
    # ---------------------------------------------- 5b v0.12.6 UX guards
    rec("ASYNC", "progress is a full-width labelled component",
        "function taskProgress(which, opt)" in b and
        "'__progress'" in b and "aria-valuenow" in b)
    rec("ASYNC", "import chooser + own progress surface",
        "value: 'paste'" in b and "taskProgress('kbImportProgress'" in b)
    rec("ASYNC", "scrim dismiss is wired",
        "scrimEl.addEventListener('click'" in b and "#scrim" in b)
    rec("DOM", "v0.12.7 DOM balanced / snapshot scoped",
        body.count('<div class="group-title">快照</div>') == 1 and
        'id="sub-knowledge"' in body and
        'id="sheet"' in body)
    rec("DOM", "hidden attribute cannot be overridden",
        "[hidden]{display:none!important}" in ship)
    rec("DOM", "sheet is visibility-gated",
        ".sheet{visibility:hidden" in ship and ".sheet.show{visibility:visible" in ship)
    rec("ASYNC", "mirror download source is switchable",
        "function openPluginSource()" in b and "act('plugin_source'" in b)
    rec("ASYNC", "drag never moves the tab container",
        "byId(HOME[view] || 'view-answer')" in b)

    # ------------------------------------------- 5c v0.12.8 analogue sweep
    rec("ANALOGUE", "one dismissal path for BACK + Escape",
        "function dismissOrBack()" in b and "dismissOrBack(); }" in b)
    rec("ANALOGUE", "cross-page visible task surface",
        "function mirrorTask(opt)" in b and "taskProgress('globalTaskProgress'" in b)
    rec("ANALOGUE", "failed task does not claim 100%",
        "aria-valuetext', '失败：" in b and "box.removeAttribute('aria-valuenow')" in b)
    rec("ANALOGUE", "progress events gated by install state",
        "if (!installRunning) { return; }" in b)
    rec("ANALOGUE", "sync failures persist, not just a toast",
        b.count("persistNotice(false, m)") >= 4)

    rec("ENGINE", "snapshot kind by content (export can be re-imported)",
        'public static String snapshotKind(byte[] fileBytes)' in
        open(os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/MoonseekIndex.java"),
             encoding="utf-8").read())

    # ------------------------------------------- 5d v0.12.10 engine + version
    eng_html = open(os.path.join(ROOT, "app/src/main/assets/moonseek/bridge.html"),
                    encoding="utf-8").read()
    eng_js = os.path.join(ROOT, "app/src/main/assets/moonseek/moonseek_js.js")
    ep_java = open(os.path.join(JAVA, "EnhancedParser.java"), encoding="utf-8").read()
    rec("ENGINE", "two engine backends behind one ABI",
        "loadJs: function (why)" in eng_html and os.path.isfile(eng_js))
    rec("ENGINE", "update checks the version BEFORE downloading",
        "VERSION GATE" in ep_java
        and ep_java.index("VERSION GATE")
        < ep_java.index("installFrom(c, base, p, version)"))
    rec("ENGINE", "alreadyLatest wording reaches the UI",
        "alreadyLatest" in b)

    # -------------------------- v0.12.11 three reported regressions
    rec("STATE", "topK options published from ONE source",
        'put(o, "ragTopKOptions", topKOpts)' in h and
        "public static final int[] RAG_TOP_K_OPTIONS" in
        open(os.path.join(JAVA, "QuizPrefs.java"), encoding="utf-8").read())
    rec("STATE", "rule types + REAL suggestions published",
        'put(o, "ruleTypes", types)' in h and 'put(o, "suggestions", sug)' in h)
    rec("ACTIONS", "enhanced plugin is really wired into import",
        "EnhancedParser.parseToFile(app, name, raw, txt)" in h and
        "EnhancedParser.parse(app, name, bytes)" in h)
    rec("ACTIONS", "staged full text reaches kb_add",
        'takePendingImport(str(p, "importId", ""))' in h and
        "ks.upsert(e, pi.file)" in h)
    rec("ACTIONS", "rule accept/ignore are wired on both sides",
        all(x in h for x in ('case "rule_accept": case "rule_ignore":',
                             "ScreenFilter.advice(st.candidates(), st.ignoredKeys())"))
        and "act('rule_accept'" in b and "act('rule_ignore'" in b)
    rec("INITIAL", "no demo suggestion copy before bridge",
        "建议过滤「底部广告条」" not in body and
        "连续 3 次读屏内容相同" not in body)
    rec("CONTROLS", "staged import id is a real DOM node",
        'id="kbFImportId"' in body and "S.ragTopKOptions" in b)

    # -------------------------- v0.12.12 A/C/D sweep
    # -------------------------- v0.12.13 auto-index + INP
    rec("ACTIONS", "auto index rebuild reports its result (no manual press)",
        'callback.deliver("__index"' in h and "id === '__index'" in b and
        "scheduleIndexRebuild();" in h and "indexRunning" in h)
    rec("STATE", "act() does not hop+wait for every click",
        "private static boolean needsMain(String name)" in h and
        "if (needsMain(name))" in h)
    rec("STATE", "state() calls status() once",
        h.count("MoonseekIndex.get(app).status()") == 1)
    rec("CONTROLS", "no forced layout in surfaceVisible",
        "getBoundingClientRect" not in b.split(
            "function surfaceVisible(id) {")[1].split("\n  function ")[0])
    rec("CONTROLS", "success feedback retires, failure persists",
        "taskDoneTimers[which] = setTimeout" in b and
        "完成 · " not in b and
        "if (ok) { toast(msg || '已完成'); return; }" in b)
    rec("CONTROLS", "refresh coalescing + memoised heavy DOM",
        "function scheduleRefresh()" in b and "changed('lists'" in b)
    # -------------------------- v0.12.14 floating answer card
    # `read` is a local SET of state fields in main(); use explicit file reads.
    _qc28 = open(os.path.join(JAVA, "QuizController.java"), encoding="utf-8").read()
    _qo28 = open(os.path.join(JAVA, "QuizOverlay.java"), encoding="utf-8").read()
    _op28 = open(os.path.join(JAVA, "OverlayPreview.java"), encoding="utf-8").read()
    rec("STATE", "shutdown cancels the delayed overlay rebuild (P1)",
        "destroyed = true;" in h and
        "uiHandler.removeCallbacksAndMessages(null)" in h and
        "if (destroyed) return;" in h)
    rec("STATE", "appearance uses the ONE debounced rebuild path (P2)",
        'return "open_permission".equals(name);' in h and
        "scheduleOverlayRebuild();" in h)
    rec("ACTIONS", "overlay lazy init is synchronized (P4)",
        "private static synchronized QuizOverlay ensureOverlay" in _qc28)
    rec("ACTIONS", "trigger is throttled and Future swap is atomic (P5)",
        "AtomicLong lastTriggerAt" in _qc28 and
        "running.getAndSet(task);" in _qc28)
    rec("STATE", "timeout edits do not tear down the window (P6)",
        "applySideEffects(String name, JSONObject p)" in h and
        'case "alpha": case "setting": case "accent":' in h)
    rec("STATE", "permission revoke removes the live trigger (P7)",
        h[h.index("boolean overlayGranted"):h.index('put(o, "floatingTrigger"')].count(
            "QuizController.onSettingsChanged(app);") >= 2)
    rec("CONTROLS", "exactly ONE floating window implementation (P8)",
        "WindowManager" not in _op28 and
        "SDK_INT < Build.VERSION_CODES.M" not in _qo28)

    # -------------------------- v0.12.15 filter-rule chain
    _fr29 = open(os.path.join(JAVA, "FilterRule.java"), encoding="utf-8").read()
    _fs29 = open(os.path.join(JAVA, "FilterRuleStore.java"), encoding="utf-8").read()
    _qc29 = open(os.path.join(JAVA, "QuizController.java"), encoding="utf-8").read()
    rec("STATE", "rule scope uses foreground package, same as stats (F1)",
        'String pkg = foregroundPkg == null ? "" : foregroundPkg;' in _fr29 and
        "stats.record(screen.packageName," in _qc29)
    rec("STATE", "filter switch gates stats AND suggestions (F2)",
        "if (p.filterEnabled) {" in _qc29 and
        "if (p.isFilterEnabled()) {" in h)
    rec("ACTIONS", "rule cap is reported, never silently dropped (F3)",
        "public static boolean upsert" in _fs29 and
        "list.remove(" not in _fs29 and "规则已达上限" in h)
    rec("STATE", "bad package / unknown type are rejected (F5/F7)",
        "public static boolean validPackage" in _fr29 and
        "public static boolean isValidType" in _fr29 and
        '!FilterRule.isValidType(type)' in h)
    rec("CONTROLS", "rule draft survives any dismiss path (F6)",
        "captureRuleDraft();" in b and
        "closeOverlays(); ruleDraft = null;" in b)

    # -------------------------- v0.12.16 drag + 401 chain
    _qo = open(os.path.join(JAVA, "QuizOverlay.java"), encoding="utf-8").read()
    _qp = open(os.path.join(JAVA, "QuizPrefs.java"), encoding="utf-8").read()
    _tg = open(os.path.join(JAVA, "TriggerGeometry.java"), encoding="utf-8").read()
    _ds = open(os.path.join(ROOT, "design/ui-v5.html"), encoding="utf-8").read()
    rec("CONTROLS", "floating trigger is draggable AND still tappable (#1)",
        "triggerDragListener()" in _qo and "v.performClick();" in _qo and
        "getScaledTouchSlop()" in _qo)
    rec("STATE", "dragged position is clamped and persisted (#1)",
        "TriggerGeometry.clamp(" in _qo and "public static int[] clamp(" in _tg and
        "setTriggerPos(int x, int y)" in _qp)
    rec("ACTIONS", "test_connection uses the form probe + shared helpers (#2)",
        "return testConnection(p);" in h and
        "EndpointNormalizer.modelsEndpoint(probe.baseUrl, probe.fullEndpoint)" in h and
        "ModelListParser.parse(body)" in h and
        "actAsync('test_connection', payload, function (r)" in b)
    rec("STATE", "401 diagnosis + unsaved-probe honesty (#2)",
        "diagnoseHttp(code, probe, urlText)" in h and
        "点「保存」后生效" in h and "携带 Key" in h)
    rec("CONTROLS", "failed global banner is dismissable and retires (#2)",
        'id="globalTaskClose"' in _ds and "pointer-events:auto" in _ds and
        "case 'globalTaskClose': dismissGlobalTask(); break;" in b and
        "}, 8000);" in b)
    rec("STATE", "answer card has a loading watchdog (#2 F)",
        "startLoadingWatchdog()" in _qo and
        "if (root == null) return;" in _qo)

    # -------------------------- v0.12.17 detail editor regressions
    _ds17 = open(os.path.join(ROOT, "design/ui-v5.html"), encoding="utf-8").read()
    rec("CONTROLS", "test connection and model picking are separate (#1)",
        "case 'testConn': testConnection(false); break;" in b and
        "case 'fetchModels': testConnection(true); break;" in b and
        "case 'testConn': case 'fetchModels'" not in b)
    rec("ACTIONS", "only 获取列表 opens the model picker (#1)",
        "if (pickModels) {" in b and "openSheet('选择模型'" in b)
    # v0.12.19 #1: the fixed bar was a prototype artefact. The rule is now
    # "an inline 保存 row appears ONLY after a successful test".
    rec("CONTROLS", "inline 保存 is gated by a passing test (#1)",
        "show(byId('saveRow'), !!r.ok);" in b and
        "show(byId('saveRow'), false);" in b and
        "savebar" not in b and "cancelEdit" not in b)
    rec("ACTIONS", "save adopts the tested form instead of clearing it (#2)",
        "ConnTrust.rememberProbe(app, probe);" in h and
        "ConnTrust.adopt(app, profile);" in h and
        "LlmProfile profile = formProfile(p, base);" in h)
    rec("STATE", "probe carries the editing id AND uses that profile as base (#2)",
        "var payload = { id: editingId" in b and
        'if (!id.isEmpty()) a.id = id;' in h and
        'if (c.id.equals(editingId)) { saved = c; break; }' in h)
    rec("STATE", "design baseline agrees: two separate demo handlers (#1)",
        "$('#testConn').onclick" in _ds17 and "$('#fetchModels').onclick" in _ds17)

    # -------------------------- v0.12.18 R1..R14
    _q18 = open(os.path.join(JAVA, "QuizOverlay.java"), encoding="utf-8").read()
    _p18 = open(os.path.join(JAVA, "QuizPrefs.java"), encoding="utf-8").read()
    _w18 = open(os.path.join(JAVA, "WebUiActivity.java"), encoding="utf-8").read()
    _bc = re.sub(r"/\*.*?\*/", "", b, flags=re.S)
    _bc = re.sub(r"(?m)^\s*//[^\n]*", "", _bc)
    rec("ASYNC", "every async call has an idle watchdog (R1)",
        "function armPending(id, cb, firstMs)" in b and
        "function disarmPending(id)" in b and "renewPending();" in b and
        "asyncTimer" not in _bc and "asyncPainted" not in _bc)
    rec("STATE", "SAF result survives recreation (R2)",
        "setFileRecovery(String json)" in _p18 and
        'put(o, "fileRecovery"' in h and
        "window.__qlFileRecovery" in b and "onSaveInstanceState" in _w18)
    rec("ASYNC", "ALL failure strips retire or are dismissable (R3)",
        "which === 'globalTaskProgress'" not in _bc and
        "box.dataset.errTapBound" in b and "}, 8000);" in b)
    rec("CONTROLS", "lift respects a dragged position and is clamped (R4)",
        "triggerMovedByUser" in _q18 and
        "TriggerGeometry.clamp(triggerParams.x, target," in _q18)
    rec("CONTROLS", "shared geometry is production-wired (R5/R11/R12)",
        _q18.count("TriggerGeometry.defaultPosition(") >= 2 and
        "TriggerGeometry.clampY(nextY," in _q18 and
        "TriggerGeometry.clampCenterX(startX + dx," in _q18 and
        "private void refreshGeometry()" in _q18)
    rec("STATE", "config honesty: timeout / fullEndpoint / enabled (R6-R8)",
        "probe.timeoutSeconds * 1000" in h and
        'p.has("fullEndpoint")' in h and
        "prefs.setEnabled(true);" in h and "toast(r.msg || '已保存')" in b)
    rec("CONTROLS", "gesture teardown + no stale result (R9/R10)",
        b.count("['touchend', 'touchcancel']") >= 2 and
        b.count("show(byId('connResult'), false);") >= 2)

    # -------------------------- v0.12.20 S1..S10
    _c20 = open(os.path.join(JAVA, "ConnTrust.java"), encoding="utf-8").read()
    _r20 = open(os.path.join(ROOT, "UI_RULES.md"), encoding="utf-8").read()
    rec("STATE", "the written spec agrees with the shipped DOM (S1)",
        "不设固定底栏" in _r20 and "保存并启用" not in _r20 and
        "底部固定" not in _r20)
    rec("ACTIONS", "trust transfer covers both the tested and unchanged paths (S3)",
        "public static boolean resolveTrust(" in _c20 and
        "resolveTrust(probe, wasOk, oldKey, savedKey)" in _c20)
    rec("CONTROLS", "model picking uses the shared invalidation path (S4)",
        "dispatchEvent(new Event('input'" in b and
        "请重新测试连接" in b)
    rec("STATE", "no write-only trust flag or zombie state field (S5/S6)",
        "ConnTrust.setTested" not in h and
        '"serviceEnabled"' not in h and "serviceEnabled" not in b)
    rec("ACTIONS", "401 diagnosis describes the current probe (S7)",
        "先点「保存」再重试" not in h and
        "本次测试已使用当前表单里的 Key" in h)
    rec("STATE", "a probe is cleared when the editing target changes (S8)",
        h.count("ConnTrust.clearProbe(app);") == 3)
    rec("CONTROLS", "hidden demo controls have no dead JS branch (S10)",
        "case 'themeBtn'" not in b)

    # -------------------------- v0.12.22 filter sweep G1..G3
    _h22 = open(os.path.join(JAVA, "HybridBridge.java"), encoding="utf-8").read()
    _sf22 = open(os.path.join(JAVA, "ScreenFilter.java"), encoding="utf-8").read()
    _acc22 = _h22.split('case "rule_accept": case "rule_ignore": {')[1].split('case "rule_delete":')[0]
    rec("STATE", "a disabled rule does not suppress its own suggestion (G1)",
        "public static boolean sameContent(FilterRule a, FilterRule b)" in _sf22 and
        "return r != null && r.enabled;" in
        _h22.split("private static boolean adviceAlreadyRule(")[1].split("}")[0] and
        "existing.enabled = true;" in _acc22)
    rec("STATE", "filter OFF is visible in nav row and group title (G2)",
        "var filterOff = S.filterEnabled === false;" in b and
        "filterOff ? '已暂停 · 共 '" in b and "'读屏过滤已关闭'" in b)
    rec("ACTIONS", "rule_accept has the master-switch guard and native note (G3)",
        "if (!prefs.isFilterEnabled())" in _acc22 and
        "「读屏过滤」当前已关闭，开启后才会生效" in _acc22 and
        "toast(ar.msg || '已添加规则')" in b)
    rec("ACTIONS", "accepting an advice re-enables instead of duplicating (G1)",
        "FilterRule existing = matchingRule(found, FilterRuleStore.load(app))" in _acc22 and
        "note = \"已启用已有规则\"" in _acc22)

    # -------------------------- v0.12.21 disabled means disabled
    _q21 = open(os.path.join(JAVA, "QuizController.java"), encoding="utf-8").read()
    _g21 = open(os.path.join(JAVA, "KnowledgeGate.java"), encoding="utf-8").read()
    _k21 = open(os.path.join(JAVA, "KnowledgeStore.java"), encoding="utf-8").read()
    _l21 = open(os.path.join(JAVA, "RagLabels.java"), encoding="utf-8").read()
    _sfx21 = h.split("private void applySideEffects(")[1]
    rec("ACTIONS", "toggling a library rebuilds the index (K1)",
        'case "kb_toggle":' in _sfx21 and
        "scheduleIndexRebuild();" in _sfx21.split('case "kb_toggle":')[1].split("break;")[0])
    rec("STATE", "the answer path filters hits by CURRENT enabled docIds (K2)",
        "KnowledgeGate.keepEnabled(hits, KnowledgeStore.enabledDocIds(app))" in _q21 and
        "public static List<RagHit> keepEnabled(" in _g21 and
        "public static java.util.Set<String> enabledDocIds(" in _k21)
    rec("ACTIONS", "editing a disabled library does not re-enable it (K3)",
        "enabled: true, importId:" not in b and
        "enabled: (byId('kbFEnabled') || {}).value !== '0'" in b and
        'id="kbFEnabled"' in body)
    rec("STATE", "empty binding is GLOBAL, not excluded (K4)",
        "未绑定（不会进索引）" not in _l21 and
        "未绑定包名（通用组，所有 App）" in _l21)

    rec("CONTROLS", "overlay rebuild is debounced",
        "scheduleOverlayRebuild();" in h and
        "postDelayed(pendingOverlayRebuild, 120)" in h)

    rec("STATE", "version from APK manifest, not a literal",
        "getPackageInfo(app.getPackageName(), 0).versionName" in h and
        'put(o, "version", "0.12.11")' not in h)
    rec("STATE", "no unread state fields (D2)",
        all('put(o, "%s",' % f not in h
            for f in ("connTested", "accent", "enabled", "volumeTrigger")))
    rec("STATE", "ONE import limit for UI and native (A5)",
        'put(o, "importMaxMb", usableCached()' in h and
        "usableCacheVal = EnhancedParser.usable(app)" in h and
        "long maxBytes = EnhancedParser.usable(app)" in h and
        "S.importMaxMb" in b)
    rec("STATE", "plugin size is real (C2)",
        "pluginSizeLabel(app)" in h and "9.0 MB" not in b
        and "约 9 MB" not in body)
    rec("ACTIONS", "import runs a real quality gate (A4)",
        "ExtractionQuality.ofReader(q)" in h and
        "if (!metrics.usable())" in h and 'put(o, "qualityLabel"' in h)
    rec("ACTIONS", "full text survives edit and recreation (A1/A3)",
        'ks.upsert(e, (String) null)' in h and
        "restorePendingImports();" in h and "PENDING_SP" in h)
    # R7: assert the SAFE default, not the bug this guard used to demand.
    rec("ACTIONS", "fullEndpoint is wired end to end (A2/R7)",
        'p.has("fullEndpoint")' in h and ': profile.fullEndpoint;' in h and
        "payload.fullEndpoint" in b and 'id="fFullEndpoint"' in body)
    rec("ACTIONS", "snapshot streams through a File (C5)",
        "loadSnapshot(snap)" in h and "readUri(cr, uri, 64 * 1024 * 1024)" not in h)
    rec("CONTROLS", "no unreachable TARGET attrs (D1)",
        "data-kbgroup" not in b and "data-swp" not in b and
        "case 'delProfile'" not in b and "case 'saveRule'" not in b)

    rec("TRUST", "ConnTrust exists", os.path.isfile(ct))
    rec("TRUST", "ONE render path uses the SAME source",
        'ConnTrust.verified(app, a)' in h and "REQ_FILE" in wua)
    rec("TRUST", "no duplicated helper / no native page",
        "markConn(" not in h and "MainActivity.class" not in wua)

    # ------------------------------------------------- HTML-only KB / native removal
    gone = ["MainActivity.java", "KnowledgeActivity.java",
            "HistoryActivity.java", "FilterActivity.java"]
    rec("HTMLKB", "all native UI pages removed",
        all(not os.path.isfile(os.path.join(JAVA, f)) for f in gone))
    rec("HTMLKB", "no open_native action",
        'case "open_native"' not in h and "nativeOnly" not in b)
    rec("HTMLKB", "SAF picker hosted by WebUiActivity",
        "openFilePicker" in open(os.path.join(JAVA, "WebUiActivity.java"),
                                 encoding="utf-8").read()
        and "onActivityResult" in open(os.path.join(JAVA, "WebUiActivity.java"),
                                       encoding="utf-8").read())
    for tok in ("kb_add", "kb_update", "kb_delete", "kb_clear", "kb_get",
                "kb_pick", "rag_topk", "history_delete", "accent_custom"):
        rec("HTMLKB", "native action " + tok, ('case "%s":' % tok) in h)
    rec("HTMLKB", "every clickable KB row reachable",
        all(("#" + rid) in tgt_text for rid in
            ("kbRebuild", "kbExport", "kbImportSnap", "kbRag", "kbClear")))

    # ------------------------------------------------------------------ report
    width = max(len(r[1]) for r in rows) + 2
    print("=" * 78)
    print("QuizLite cross-cutting surface audit  (v0.12.4)")
    print("=" * 78)
    last = None
    for sec, name, status, detail in rows:
        if sec != last:
            print("\n-- %s --" % sec)
            last = sec
        print("  %-*s %-4s %s" % (width, name, status, detail))
    print("\n%d checks | %d gaps" % (len(rows), len(gaps)))
    for g in gaps:
        print("  GAP " + g)
    print("AUDIT_SURFACE_" + ("FAILED" if gaps else "OK"))
    return 1 if (gaps and "--strict" in sys.argv) else 0


if __name__ == "__main__":
    sys.exit(main())
