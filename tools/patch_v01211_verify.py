#!/usr/bin/env python3
"""v0.12.11 batch 3/3 — lock the three fixes into the verification layer,
add real runtime/JVM tests, and bump the version. No new dependencies."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(p):
    return open(os.path.join(ROOT, p), encoding="utf-8").read()


def write(p, s):
    open(os.path.join(ROOT, p), "w", encoding="utf-8").write(s)


def rep(s, a, b, label, count=1):
    if a not in s:
        raise SystemExit("PATCH_MISSING " + label)
    return s.replace(a, b, count)


def main():
    # ------------------------------------------- 0. dynamic import size note
    js = read("app/src/main/assets/webui/bridge.js")
    js = rep(js,
'''  function openKbImport() {
    openSheet('导入资料', opts([
      { value: 'file', label: '从手机选择文件',
        note: 'xlsx / docx / csv / txt / md / pdf · 单个 ≤ 12 MB' },''',
'''  function openKbImport() {
    // With the enhanced plugin enabled the native stage limit is 64 MB, not
    // 12 MB. Same "UI says one bound, native uses another" class as the topK
    // bug -- derive the number from state instead of hardcoding it.
    var maxMb = (S.plugin && S.plugin.enabled) ? 64 : 12;
    openSheet('导入资料', opts([
      { value: 'file', label: '从手机选择文件',
        note: 'xlsx / docx / csv / txt / md / pdf · 单个 ≤ ' + maxMb + ' MB' },''',
            "dynamic import size note")
    write("app/src/main/assets/webui/bridge.js", js)

    # ------------------------------------------- 1. UI contract section 25
    ct = read("tools/ui_contract.py")
    if "25. v0.12.11" not in ct:
        anchor = "# checks instead of letting the total masquerade as quality."
        block = r'''# ------------------------------- 25. v0.12.11 THREE REPORTED REGRESSIONS
# Root causes, not symptoms:
#  (1) a hardcoded JS option list disagreed with the native clamp;
#  (2) the HTML migration dropped the ENTIRE EnhancedParser call chain;
#  (3) rule_add hardcoded one rule type and the suggestion card was demo data.
q25 = read("app/src/main/java/com/samo/quizlite/QuizPrefs.java")
h25 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
b25 = read("app/src/main/assets/webui/bridge.js")
d25 = read("design/ui-v5.html")
ship25 = read("app/src/main/assets/webui/index.html")
ts25 = read("app/src/main/java/com/samo/quizlite/TriggerStyle.java")
lp25 = read("app/src/main/java/com/samo/quizlite/LlmProfile.java")

# (1) one source of truth for the option list AND the clamp
check("public static final int[] RAG_TOP_K_OPTIONS = {3, 5, 8, 12};" in q25,
      "the topK option array must contain the reported value 12")
check("RAG_TOP_K_OPTIONS[RAG_TOP_K_OPTIONS.length - 1]" in q25
      and "clampRagTopK(v)" in q25 and "clampRagTopK(sp.getInt" in q25,
      "clamp must be derived from the SAME array, not a magic 10")
check("clamp(v, 1, 10)" not in q25, "the old 1..10 clamp must be gone")
check('put(o, "ragTopKOptions", topKOpts)' in h25
      and "QuizPrefs.RAG_TOP_K_OPTIONS" in h25,
      "state() must publish the option array to the WebUI")
check("S.ragTopKOptions" in b25 and "[3, 5, 8, 12]" not in b25,
      "bridge.js must render the published options, not a second hardcoded list")

# (1b) SWEEP: every other dynamic option list must fit its native clamp.
def _opts25(kind):
    m = re.search(r"if \(kind === '" + kind + r"\) \{\s*return opts\(\[([0-9,\s]+)\]", b25)
    return [int(x) for x in m.group(1).split(",") if x.strip()] if m else []

size_min = int(re.search(r"SIZE_MIN\s*=\s*(\d+)", ts25).group(1))
size_max = int(re.search(r"SIZE_MAX\s*=\s*(\d+)", ts25).group(1))
t_min = int(re.search(r"TIMEOUT_MIN\s*=\s*(\d+)", lp25).group(1))
t_max = int(re.search(r"TIMEOUT_MAX\s*=\s*(\d+)", lp25).group(1))
for kind, lo, hi in (("size", size_min, size_max),
                     ("timeout", t_min, t_max), ("dismiss", 0, 300)):
    vals = _opts25(kind)
    check(bool(vals) and min(vals) >= lo and max(vals) <= hi,
          "%s options %s must all fit native clamp %d..%d" % (kind, vals, lo, hi))
check("maxMb" in b25 and "S.plugin && S.plugin.enabled" in b25,
      "the import size hint must follow the native stage limit, not a fixed 12 MB")

# (2) enhanced parser really wired into the HTML import path
check("EnhancedParser.parseToFile(app, name, raw, txt)" in h25,
      "streaming plugin parse must be the FIRST tier of import")
check("EnhancedParser.parse(app, name, bytes)" in h25,
      "legacy plugin parse must be the second tier for older plugin APKs")
check("DocumentParser.parse(name, bytes)" in h25,
      "built-in parser must remain as the final fallback")
check("stageUri(cr, uri, raw, maxBytes)" in h25
      and "sanitiseTextFile(txt)" in h25,
      "import must stage stream the SAF URI and sanitise extracted text")
check('put(o, "importId", importId)' in h25
      and 'put(o, "truncated", chars > preview.length())' in h25,
      "import result must carry a staged-file id and honest preview flag")
check('takePendingImport(str(p, "importId", ""))' in h25
      and "ks.upsert(e, pi.file)" in h25,
      "an UNEDITED preview must persist the FULL staged text, not 8000 chars")
check('importId: (byId(\'kbFImportId\')' in b25
      and 'id="kbFImportId"' in ship25,
      "the staged id must be a real DOM node and reach kb_add")
check("res.importId" in b25 and "res.engine === 'enhanced'" in b25,
      "the import form must surface full-text + plugin-engine status")

# (3) rule editor: all types, validation, REAL suggestions
check('String type = str(p, "type", FilterRule.TEXT_REGEX);' in h25
      and "String err = r.validate();" in h25,
      "rule_add must accept a type and validate the regex before saving")
check("FilterRule.create(FilterRule.TEXT_REGEX, pkg, pattern, pattern)" not in h25,
      "rule_add must not hardcode one rule type")
check("FilterRule.TYPES.length" in h25 and 'put(o, "ruleTypes", types)' in h25,
      "the editor's type list must come from the engine's own enum")
check("ScreenFilter.advice(st.candidates(), st.ignoredKeys())" in h25
      and "new FilterStatsStore(app)" in h25,
      "suggestions must be computed from REAL accumulated read-screen stats")
check('case "rule_accept": case "rule_ignore":' in h25
      and "st.ignore(found.seen.pkg, found.seen.key)" in h25,
      "accept/ignore must write back to the stats store, not hide a div")
check('put(o, "suggestions", sug)' in h25
      and "S.suggestions" in b25
      and "act('rule_accept'" in b25 and "act('rule_ignore'" in b25,
      "the suggestion card must be data-driven on BOTH sides of the bridge")
check("data-ruletype" in b25 and "S.ruleTypes" in b25
      and "[data-ruletype]" in b25,
      "all five rule types must be selectable in the form")
check("toast(ra.msg || '添加失败'); return;" in b25,
      "a rejected regex must keep the editor open instead of discarding input")
for bait in ("建议过滤「底部广告条」", "连续 3 次读屏内容相同",
             "pattern: '底部广告条'"):
    check(bait not in d25 and bait not in ship25 and bait not in b25,
          "demo suggestion copy/data must not ship: " + bait)
check('id="suggestTitle"' in ship25 and 'id="suggestDesc"' in ship25,
      "suggestion card must have neutral, data-driven anchors")

'''
        ct = rep(ct, anchor, block + anchor, "§25 block")
        write("tools/ui_contract.py", ct)
        print("ui_contract: §25 added")

    # ------------------------------------------- 2. surface audit
    su = read("tools/audit_surface.py")
    if "v0.12.11 three reported regressions" not in su:
        anchor = '    rec("TRUST", "ConnTrust exists", os.path.isfile(ct))'
        block = '''    # -------------------------- v0.12.11 three reported regressions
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

'''
        su = rep(su, anchor, block + anchor, "surface §v0.12.11")
        write("tools/audit_surface.py", su)
        print("audit_surface: v0.12.11 checks added")

    # ------------------------------------------- 3. JVM tests
    qt = read("app/src/test/java/com/samo/quizlite/QuizLogicTest.java")
    if "ragTopKOptionsAreAllAccepted" not in qt:
        tests = '''    // ------------------------------------------------------------ v0.12.11
    @Test
    public void ragTopKOptionsAreAllAccepted() {
        // The UI offered 12 while the native clamp silently stored 10.
        assertEquals(12, QuizPrefs.RAG_TOP_K_MAX);
        assertEquals(12, QuizPrefs.clampRagTopK(12));
        for (int v : QuizPrefs.RAG_TOP_K_OPTIONS) {
            assertEquals("option " + v + " must survive the clamp",
                    v, QuizPrefs.clampRagTopK(v));
        }
        assertEquals(1, QuizPrefs.clampRagTopK(0));
        assertEquals(QuizPrefs.RAG_TOP_K_MAX, QuizPrefs.clampRagTopK(999));
    }

    @Test
    public void filterRuleTypesAndRegexValidation() {
        assertNull(FilterRule.create(FilterRule.TEXT_REGEX, "", "^广告.*$", "广告").validate());
        assertNotNull(FilterRule.create(FilterRule.TEXT_REGEX, "", "[", "坏正则").validate());
        assertNull(FilterRule.create(FilterRule.EXACT_TEXT,
                "com.tencent.mm", "升级", "推广").validate());
        assertEquals(5, FilterRule.TYPES.length);
        assertEquals("文本正则", FilterRule.typeLabel(FilterRule.TEXT_REGEX));
        assertEquals("控件 ID", FilterRule.typeLabel(FilterRule.VIEW_ID));
        for (String t : FilterRule.TYPES) {
            List<FilterRule> round = FilterRule.decode(FilterRule.encode(
                    Collections.singletonList(FilterRule.create(t, "", "x", "x"))));
            assertEquals("type " + t + " must survive the codec", 1, round.size());
            assertEquals(t, round.get(0).type);
        }
    }

    @Test
    public void repeatedControlAdviceIsRealNotDemo() {
        List<ScreenFilter.Seen> seen = new ArrayList<>();
        seen.add(new ScreenFilter.Seen("com.foo", "id:banner", "广告条", 3, false, 1L));
        List<ScreenFilter.Advice> a =
                ScreenFilter.advice(seen, Collections.<String>emptyList());
        assertEquals(1, a.size());
        assertEquals(FilterRule.VIEW_ID, a.get(0).rule.type);
        assertEquals("com.foo|id:banner",
                ScreenFilter.ignoredKey(a.get(0).seen.pkg, a.get(0).seen.key));
        assertTrue(a.get(0).reason.contains("广告条"));
        assertEquals(0, ScreenFilter.advice(seen,
                Collections.singletonList("com.foo|id:banner")).size());
    }
'''
        idx = qt.rfind("\n}")
        qt = qt[:idx] + "\n\n" + tests + "}\n"
        write("app/src/test/java/com/samo/quizlite/QuizLogicTest.java", qt)
        print("QuizLogicTest: 3 tests added")

    # ------------------------------------------- 4. real Chromium tests
    rt = read("tools/webui_runtime_check.js")
    if "v0.12.11:" not in rt:
        anchor = "  // ---- 5. no runtime errors ------------------------------------------------"
        block = '''  // ---- 4j. v0.12.11 THREE REPORTED REGRESSIONS -------------------------
  const tk = await page.evaluate(() => {
    window.__fresh({ ragTopK: 5, ragTopKOptions: [3, 5, 8, 12] });
    document.getElementById('kbRag').click();
    const rows = Array.from(document.querySelectorAll('#sheetOpts .opt3'))
      .map(e => e.dataset.val);
    const twelve = document.querySelector('#sheetOpts .opt3[data-val="12"]');
    if (twelve) twelve.click();
    return { rows, topK: window.__STATE.ragTopK,
      acts: window.__acts.filter(a => a.n === 'rag_topk') };
  });
  ok('v0.12.11: topK 12 is offered AND survives the native clamp',
     tk.rows.includes('3') && tk.rows.includes('12') && tk.topK === 12 &&
     tk.acts.some(a => a.p.value === 12), JSON.stringify(tk));

  const rf = await page.evaluate(() => {
    window.__fresh({ ruleTypes: [
      { value: 'text_regex', label: '文本正则', hint: '支持正则' },
      { value: 'exact_text', label: '精确文本', hint: '完全相同' },
      { value: 'view_id', label: '控件 ID', hint: '资源 ID' },
      { value: 'class_name', label: '控件类名', hint: '类名' },
      { value: 'package', label: '包名', hint: '包名' }
    ], suggestions: [] });
    document.getElementById('newRule').click();
    const types = Array.from(document.querySelectorAll('#sheetOpts [data-ruletype]'))
      .map(e => e.dataset.ruletype);
    const savedAct = window.QL.act;
    window.__acts = [];
    window.QL.act = (n, p) => {
      const pl = JSON.parse(p || '{}');
      window.__acts.push({ n, p: pl });
      if (n === 'rule_add') return JSON.stringify({ ok: false, msg: '正则表达式不合法' });
      return JSON.stringify({ ok: true, msg: 'ok' });
    };
    document.querySelector('#sheetOpts [data-ruletype="view_id"]').click();
    document.getElementById('qlRuleText').value = '[';
    document.querySelector('#sheetOpts [data-rule-add]').click();
    const stillOpen = window.__visible('sheet');
    const add = window.__acts.filter(a => a.n === 'rule_add');
    window.QL.act = savedAct;
    return { types, stillOpen, add };
  });
  ok('v0.12.11: rule editor exposes all 5 types',
     rf.types.length === 5 && rf.types.includes('text_regex') &&
     rf.types.includes('view_id') && rf.types.includes('package'),
     JSON.stringify(rf.types));
  ok('v0.12.11: invalid regex keeps the form open with the chosen type',
     rf.stillOpen && rf.add.length === 1 &&
     rf.add[0].p.type === 'view_id' && rf.add[0].p.pattern === '[',
     JSON.stringify(rf));

  const sg = await page.evaluate(() => {
    window.__fresh({ suggestions: [
      { id: 'com.foo|id:banner', pattern: 'banner', typeLabel: '控件 ID',
        reason: '在 3 次读屏里重复出现' }
    ] });
    document.querySelector('[data-sub="filter"]').click();
    const visible = window.__visible('suggestCard');
    const title = window.__txt('suggestTitle');
    const desc = window.__txt('suggestDesc');
    window.__acts = [];
    document.getElementById('acceptSuggest').click();
    const accept = window.__acts.filter(a => a.n === 'rule_accept');
    return { visible, title, desc, accept };
  });
  ok('v0.12.11: suggestion card is REAL data and accept is wired',
     sg.visible && /banner/.test(sg.title) && /3 次/.test(sg.desc) &&
     sg.accept.length === 1 && sg.accept[0].p.id === 'com.foo|id:banner',
     JSON.stringify(sg));

  const im = await page.evaluate(() => {
    window.__fresh({ plugin: { installed: true, version: '1.5.5', enabled: true } });
    window.__acts = [];
    window.QL.act = (n, p) => {
      const pl = JSON.parse(p || '{}');
      window.__acts.push({ n, p: pl });
      if (n === 'kb_pick') {
        window.__ql_cb(pl.cbId, JSON.stringify({
          ok: true, name: 'a.xlsx', text: '预览文本', msg: '已解析',
          importId: 'imp42', fullChars: 12345, truncated: true,
          engine: 'enhanced'
        }));
      }
      return JSON.stringify({ ok: true, msg: 'ok' });
    };
    document.querySelector('[data-sub="knowledge"]').click();
    document.getElementById('kbImport').click();
    const note = document.querySelector('#sheetOpts .opt3[data-val="file"] .d').textContent;
    const file = document.querySelector('#sheetOpts .opt3[data-val="file"]');
    if (file) file.click();
    const hidden = document.getElementById('kbFImportId').value;
    const cap = window.__txt('sheetCap');
    // Saving must forward the staged id so native can persist the FULL text.
    document.querySelector('#sheetOpts [data-kb-save]').click();
    const save = window.__acts.filter(a => a.n === 'kb_add');
    return { note, hidden, cap, save };
  });
  ok('v0.12.11: enhanced import keeps the FULL text (staged id flows to save)',
     /64 MB/.test(im.note) && im.hidden === 'imp42' &&
     /全文 12345/.test(im.cap) && im.save.length === 1 &&
     im.save[0].p.importId === 'imp42', JSON.stringify(im));

'''
        rt = rep(rt, anchor, block + anchor, "runtime 4j")
        write("tools/webui_runtime_check.js", rt)
        print("webui_runtime_check: 5 tests added")

    # ------------------------------------------- 5. version + README
    bg = read("app/build.gradle")
    bg = rep(bg, "versionCode 42", "versionCode 43", "versionCode")
    bg = rep(bg, "versionName '0.12.10'", "versionName '0.12.11'", "versionName")
    write("app/build.gradle", bg)

    rm = read("README.md")
    header = '''> **v0.12.11（2026-12-10）· 检索片段数对齐 / 增强解析真正生效 / 过滤规则补全**
>
> 三处都是「接线断了」，不是样式问题，也不靠改设计稿解决：
>
> - **检索片段数 12 对不上**：WebUI 硬编码 `[3,5,8,12]`，`QuizPrefs` 却 clamp 到 `1..10`，选 12 实际存 10。现在 `RAG_TOP_K_OPTIONS` 是唯一来源，`state().ragTopKOptions` 渲染它、`clampRagTopK()` 由同一数组派生；顺便扫了尺寸 / 超时 / 自动收起三组选项与各自 clamp，均无越界。
> - **装了增强解析插件，导入 xlsx 文本仍不干净**：v0.12.5 删掉原生页面时，把 `EnhancedParser.parseToFile` / `parse()` 的调用链整个丢了，`handleFile` 一直只走内置纯 JDK 解析器。现在恢复三档：Rust 流式 `parseToFile` → 旧插件 `parse()` → 内置 `DocumentParser`；SAF 内容先流式暂存私有文件、结果按行净化，未编辑预览时保存的是**全文**而不是 8000 字预览（`importId` 暂存机制）。导入上限提示也跟随插件状态（64 MB / 12 MB）。
> - **过滤规则不完整**：`rule_add` 被写死成 `TEXT_REGEX`，没有类型、备注和正则校验；「建议屏蔽」卡是原型假文案，点「添加规则」会凭空建一条「底部广告条」。现在五类规则（文本正则 / 精确文本 / 控件 ID / 控件类名 / 包名）由 `FilterRule.TYPES` 下发，保存前 `validate()` 拦截错误正则并保留表单；建议来自真实 `FilterStatsStore` + `ScreenFilter.advice()`，「添加 / 忽略」写回统计库，不再只是隐藏一个 div。
>
> - **验证**：preflight / 契约 / 表面审计 / 举一反三审计；真实 Chromium 新增 5 条（12 真的存进去、5 类规则可选、坏正则不丢表单、建议卡来自真实数据、全文暂存 id 流到保存）；JVM 单测 +3；CI 三 job；`versionCode 43 / versionName 0.12.11`，main 仍为 v0.11.9。
>
> ⚠️ **边界**：「推进屏蔽」按「推荐 / 建议屏蔽」理解（仓库与历史代码均无「推进屏蔽」字样）；若你指的是别的机制，告诉我具体行为。插件解析质量取决于 xberg 1.5.5 的 Rust 产物，真机（BRA-AL00）仍需你导入一次 xlsx 确认；CI 的 AOSP 模拟器没有该插件的 native 库可加载，只能证明调用链与回退逻辑存在。
>
'''
    rm = rep(rm, "> **v0.12.10（2026-12-10）", header + "> **v0.12.10（2026-12-10）", "README header")
    write("README.md", rm)
    print("version + README updated")
    print("PATCH_V01211_VERIFY_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
