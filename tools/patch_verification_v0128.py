#!/usr/bin/env python3
"""v0.12.8 举一反三：把新发现的不变量写进每一层验证。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CT = os.path.join(ROOT, "tools/ui_contract.py")
AU = os.path.join(ROOT, "tools/audit_surface.py")
RT = os.path.join(ROOT, "tools/webui_runtime_check.js")
QT = os.path.join(ROOT, "app/src/test/java/com/samo/quizlite/QuizLogicTest.java")


def rep(s, a, b, label):
    if a not in s:
        raise SystemExit("PATCH_MISSING " + label)
    return s.replace(a, b, 1)


def main():
    # ------------------------------------------------------------ ui_contract
    c = open(CT, encoding="utf-8").read()
    if "v0.12.8" not in c:
        c = rep(c,
'''check("EXTRA_LOCAL_ONLY" in w26 and "EXTRA_MIME_TYPES" in w26
      and "getContentUri(" in w26,
      "system picker must be narrowed, local-only and land in Downloads")''',
'''check("EXTRA_MIME_TYPES" in w26 and "getContentUri(" in w26
      and "application/octet-stream" in w26
      and "putExtra(Intent.EXTRA_LOCAL_ONLY" not in w26,
      "picker must be narrowed + octet-stream fallback + Downloads, WITHOUT "
      "EXTRA_LOCAL_ONLY (that forbids cloud-drive files)")''', "§20 picker")

        marker = "# ------------------------------- 21. v0.12.7 DOM INTEGRITY + MIRRORS"
        if marker not in c:
            raise SystemExit("PATCH_MISSING §21 marker")
        block = r'''# ------------------------------- 22. v0.12.8 ANALOGUE SWEEP
# The four user-reported regressions were SYMPTOMS of four reusable root-cause
# patterns. tools/audit_analogues.py scans all of them on every run; this
# section makes the concrete fixes non-removable.
j28 = read("app/src/main/assets/webui/bridge.js")
d28 = read("design/ui-v5.html")
w28 = read("app/src/main/java/com/samo/quizlite/WebUiActivity.java")
dp28 = read("app/src/main/java/com/samo/quizlite/DocumentParser.java")
ox28 = read("app/src/main/java/com/samo/quizlite/OoxmlReader.java")
hb28 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
aud28 = "tools/audit_analogues.py"

check(os.path.isfile(os.path.join(ROOT, aud28)),
      "the reusable analogue audit must exist as a checked-in tool")

# M1: one dismissal path for back key AND Escape; overlay has priority.
check("function dismissOrBack()" in j28
      and "if (overlaysOpen()) { closeOverlays(); return '1'; }" in j28
      and "window.__qlBack = function () { return dismissOrBack(); }" in j28,
      "BACK with an open overlay must be CONSUMED ('1'), not finish the Activity")
check("if (e.key === 'Escape') { dismissOrBack(); }" in j28,
      "Escape and BACK must share one dismissal path")
check('!"1".equals(v)' in w28 and 'value.contains("1")' not in w28,
      "native back must parse the returned JSON string exactly")

# M2: unchanged from v0.12.6, re-asserted so a future patch cannot regress it.
check("byId(HOME[view] || 'view-answer')" in j28
      and "#homeViews{transform:none!important" in d28
      and ".seg{position:sticky;top:0" in d28,
      "tab bar stays fixed; only the active .view is transformed")
check(d28.rfind(".seg{position:sticky") > d28.rfind(".seg{position:relative"),
      "the LAST .seg position rule must be sticky, not relative")

# M3: untrusted input, end to end.
check("static char sniffDelimiter(String raw)" in dp28
      and "rows.size() < 2" in dp28 and "row.size() != cols" in dp28,
      "extension-less CSV/TSV must be detected by CONTENT, strictly")
check('re.search(r\'"\\[\'', "")  # placeholder, replaced below
check(not __import__("re").search(r'return\s*"\[', ox28),
      "cell resolver must not inject bracketed debug strings into KB text")
check("private static String sanitizeName(" in hb28
      and "DocumentParser.sanitize(n)" in hb28 and "MAX_NAME" in hb28,
      "SAF display name must be sanitized + capped before becoming a title")
check("cleanName(res.name)" in j28 and "name: safeName" in j28,
      "JS side also cleans the imported name (defence in depth)")
check(all(t in w28 for t in ["application/msword",
                             "text/tab-separated-values",
                             "application/octet-stream"]),
      "import MIMEs must cover .doc / .tsv and the octet-stream OEM fallback")
check('new String[]{"application/octet-stream"}' in w28
      and 'setType("*/*")' not in w28,
      "snapshot picker must not fall back to */* provider enumeration")
check("putExtra(Intent.EXTRA_LOCAL_ONLY" not in w28,
      "never trade cloud-drive access for a faster picker")

# M4: visible, honest, stateful feedback.
check('id="globalTaskProgress"' in d28 and "global-task" in d28
      and "taskProgress('globalTaskProgress'" in j28,
      "an always-visible task surface must exist for non-knowledge pages")
check("function mirrorTask(opt)" in j28 and "function surfaceVisible(id)" in j28
      and "if (!globalWanted()) { taskProgress('globalTaskProgress', null); }" in j28,
      "status must be mirrored to the visible surface, never shown twice")
check("box.removeAttribute('aria-valuenow')" in j28
      and "aria-valuetext', '失败：" in j28,
      "a FAILED task must not claim aria-valuenow=100")
check("installRunning" in j28 and "if (!installRunning) { return; }" in j28
      and "installRunning = false;   // close the gate" in j28,
      "late __progress events must not overwrite a finished install result")
check(j28.count("persistNotice(false, m)") >= 4,
      "high-risk synchronous failures need persistent feedback, not only a toast")
check("taskProgress[hidden]{display:none!important}" in d28,
      "[hidden] must beat .task-progress{display:block}")

'''
        # remove the accidental placeholder line
        block = block.replace('check(\'re.search(r\'"\\[\'', "")  # noqa
        block = "\n".join(l for l in block.split("\n") if "placeholder" not in l
                          and "re.search(r'\"\\\\['" not in l)
        c = c.replace(marker, block + marker, 1)
        open(CT, "w", encoding="utf-8").write(c)
        print("ui_contract: §22 analogue-sweep guards added")
    else:
        print("ui_contract §22 already present")

    # ----------------------------------------------------------- audit_surface
    a = open(AU, encoding="utf-8").read()
    if "v0.12.8" not in a:
        anchor = '    rec("TRUST", "ConnTrust exists"'
        if anchor not in a:
            raise SystemExit("PATCH_MISSING audit anchor")
        extra = r'''    # ------------------------------------------- 5c v0.12.8 analogue sweep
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

'''
        a = a.replace(anchor, extra + anchor, 1)
        open(AU, "w", encoding="utf-8").write(a)
        print("audit_surface: 5 analogue guards added")
    else:
        print("audit_surface already updated")

    # ---------------------------------------------------------- runtime_check
    r = open(RT, encoding="utf-8").read()
    if "v0.12.8" not in r:
        old = '''  // #4 full-width real progress bar
  const progBar = await page.evaluate(() => {
    window.__fresh({});
    document.querySelector('[data-sub="knowledge"]').click();
    const box = document.getElementById('kbPluginProgress');
    const track = box.querySelector('.tp-track');
    window.__ql_cb('__progress', JSON.stringify({
      stage: '正在下载增强解析插件', pct: 42, detail: '3.8 MB / 9.0 MB' }));
    const fill = box.querySelector('.tp-fill');
    const r = track.getBoundingClientRect();
    return {
      width: r.width, card: box.parentElement.getBoundingClientRect().width,
      pct: window.__txt('kbPluginProgressPct'), label: window.__txt('kbPluginProgressText'),
      detail: window.__txt('kbPluginProgressDetail'),
      aria: box.getAttribute('aria-valuenow'),
      fillTf: getComputedStyle(fill).transform,
      inRow: !!box.closest('.plugin-row'),
      flexRow: getComputedStyle(box).display
    };
  });'''
        new = '''  // #4 full-width real progress bar. v0.12.8: __progress is now gated by the
  // install state machine, so drive it through a REAL install start.
  const progBar = await page.evaluate(() => {
    window.__fresh({});
    document.querySelector('[data-sub="knowledge"]').click();
    const box = document.getElementById('kbPluginProgress');
    // A stray event outside an install must be ignored (no state overwrite).
    window.__ql_cb('__progress', JSON.stringify({
      stage: '乱入事件', pct: 77, detail: 'should be ignored' }));
    const ignored = window.__txt('kbPluginProgressPct') !== '77%';
    document.getElementById('kbPluginMain').click();   // installRunning = true
    window.__ql_cb('__progress', JSON.stringify({
      stage: '正在下载增强解析插件', pct: 42, detail: '3.8 MB / 9.0 MB' }));
    const track = box.querySelector('.tp-track');
    const r = track.getBoundingClientRect();
    return {
      ignored,
      width: r.width, card: box.parentElement.getBoundingClientRect().width,
      pct: window.__txt('kbPluginProgressPct'), label: window.__txt('kbPluginProgressText'),
      detail: window.__txt('kbPluginProgressDetail'),
      aria: box.getAttribute('aria-valuenow'),
      inRow: !!box.closest('.plugin-row')
    };
  });'''
        r = rep(r, old, new, "runtime progress case")
        r = rep(r,
'''     progBar.inRow === false && progBar.width > 260 && progBar.width >= progBar.card - 60 &&
     progBar.pct === '42%' && progBar.aria === '42' && /3.8 MB/.test(progBar.detail) &&
     /正在下载/.test(progBar.label), JSON.stringify(progBar));''',
'''     progBar.ignored === true && progBar.inRow === false &&
     progBar.width > 260 && progBar.width >= progBar.card - 60 &&
     progBar.pct === '42%' && progBar.aria === '42' && /3.8 MB/.test(progBar.detail) &&
     /正在下载/.test(progBar.label), JSON.stringify(progBar));''', "runtime assertion")

        anchor = "  // ---- 5. no runtime errors ------------------------------------------------"
        if anchor not in r:
            raise SystemExit("PATCH_MISSING runtime anchor")
        block = r'''  // ---- 4h. v0.12.8 ANALOGUE SWEEP --------------------------------------
  await page.evaluate(() => window.__fresh({}));

  // M1: BACK with an open overlay is consumed, and BACK/Esc share one path.
  const backPath = await page.evaluate(() => {
    window.__fresh({});
    document.querySelector('[data-sub="knowledge"]').click();
    document.getElementById('kbRag').click();
    const wasOpen = document.getElementById('sheet').classList.contains('show');
    const ret = window.__qlBack();
    const closed = !document.getElementById('sheet').classList.contains('show');
    // Escape must use the same dismissal path.
    document.getElementById('kbRag').click();
    document.dispatchEvent(new KeyboardEvent('keydown',
      { key: 'Escape', bubbles: true, cancelable: true }));
    const escClosed = !document.getElementById('sheet').classList.contains('show');
    // detail page -> back; HOME with no overlay -> let the Activity finish.
    document.getElementById('openConn').click();
    const retDetail = window.__qlBack();
    const retHome = window.__qlBack();
    return { wasOpen, ret, closed, escClosed, retDetail, retHome };
  });
  ok('v0.12.8 M1: BACK closes the overlay and is CONSUMED (never exits the app)',
     backPath.wasOpen && backPath.ret === '1' && backPath.closed
     && backPath.escClosed && backPath.retDetail === '1'
     && backPath.retHome === '0', JSON.stringify(backPath));

  // M4: status must be visible on a page WITHOUT the knowledge progress bar.
  const surf = await page.evaluate(async () => {
    window.__fresh({});
    document.getElementById('openConn').click();      // detail page
    const saved = window.QL.actAsync;
    window.QL.actAsync = (n, p, id) => setTimeout(() => window.__ql_cb(id,
      JSON.stringify({ ok: false, msg: 'HTTP 401' })), 20);
    document.getElementById('testConn').click();
    const during = window.__visible('globalTaskProgress');
    await new Promise(r => setTimeout(r, 90));
    window.QL.actAsync = saved;
    const g = document.getElementById('globalTaskProgress');
    return {
      during, after: window.__visible('globalTaskProgress'),
      text: window.__txt('globalTaskProgressText'),
      ariaNow: g.getAttribute('aria-valuenow'),
      ariaText: g.getAttribute('aria-valuetext'),
      localVisible: window.__visible('kbPluginProgress')
    };
  });
  ok('v0.12.8 M4: detail-page status is VISIBLE and a failure never claims 100%',
     surf.during === true && surf.after === true && /HTTP 401/.test(surf.text)
     && surf.ariaNow === null && /失败/.test(surf.ariaText || '')
     && surf.localVisible === false, JSON.stringify(surf));

  // M4: synchronous high-risk failures get a persistent surface, not a toast.
  const notice = await page.evaluate(() => {
    window.__fresh({});
    document.querySelector('[data-sub="knowledge"]').click();
    const saved = window.QL.act;
    window.QL.act = (n, p) => n === 'rag_topk'
      ? JSON.stringify({ ok: false, msg: '模拟同步失败' }) : saved(n, p);
    document.getElementById('kbRag').click();
    document.querySelector('#sheetOpts .opt3').click();
    window.QL.act = saved;
    return { visible: window.__visible('globalTaskProgress'),
             text: window.__txt('globalTaskProgressText') };
  });
  ok('v0.12.8 M4: a synchronous failure persists on screen',
     notice.visible === true && /模拟同步失败/.test(notice.text),
     JSON.stringify(notice));

  // M3: an OEM display name with BOM / control / replacement chars is cleaned.
  const cleanNm = await page.evaluate(() => {
    window.__fresh({});
    document.querySelector('[data-sub="knowledge"]').click();
    const saved = window.QL.act;
    window.QL.act = (n, p) => {
      const pl = JSON.parse(p || '{}');
      if (n === 'kb_pick') {
        window.__ql_cb(pl.cbId, JSON.stringify({
          ok: true, name: '\uFEFF\u0001题库\uFFFD.xlsx', text: '题目: 1+1=?' }));
        return JSON.stringify({ ok: true });
      }
      return saved(n, p);
    };
    document.getElementById('kbImport').click();
    Array.from(document.querySelectorAll('#sheetOpts .opt3'))
      .find(o => /从手机选择文件/.test(o.textContent)).click();
    window.QL.act = saved;
    const v = (document.getElementById('kbFName') || {}).value || '';
    return { value: v, hasBom: /\uFEFF/.test(v), hasCtl: /\u0001/.test(v),
             hasRepl: /\uFFFD/.test(v) };
  });
  ok('v0.12.8 M3: imported title is cleaned of BOM / control / U+FFFD',
     cleanNm.value === '题库.xlsx' && !cleanNm.hasBom
     && !cleanNm.hasCtl && !cleanNm.hasRepl, JSON.stringify(cleanNm));

'''
        r = r.replace(anchor, block + anchor, 1)
        open(RT, "w", encoding="utf-8").write(r)
        print("webui_runtime_check: 1 case updated + 4 analogue cases added")
    else:
        print("runtime_check already updated")

    # ------------------------------------------------------------ JVM tests
    q = open(QT, encoding="utf-8").read()
    if "v0.12.8" not in q:
        q = rep(q,
'''        assertTrue(OoxmlReader.resolve("e", "#DIV/0!", "", shared).contains("错误"));
        assertTrue(OoxmlReader.resolve("d", "2026-12-07", "", shared).contains("ISO8601"));
        assertEquals("42", OoxmlReader.resolve("n", "42", "", shared)); // never a guessed date
        assertTrue(OoxmlReader.resolve("str", "", "SUM(A1:A2)", shared)
                .contains("公式未缓存"));
        assertEquals("结果文本", OoxmlReader.resolve("str", "结果文本", "", shared));''',
'''        // v0.12.8: real sheet values pass through, bracketed debug placeholders
        // must NEVER be written into knowledge-base text.
        assertEquals("#DIV/0!", OoxmlReader.resolve("e", "#DIV/0!", "", shared));
        assertEquals("2026-12-07", OoxmlReader.resolve("d", "2026-12-07", "", shared));
        assertEquals("42", OoxmlReader.resolve("n", "42", "", shared)); // never a guessed date
        assertEquals("", OoxmlReader.resolve("str", "", "SUM(A1:A2)", shared));
        assertEquals("", OoxmlReader.resolve("s", "999", "", shared)); // out of range
        assertEquals("结果文本", OoxmlReader.resolve("str", "结果文本", "", shared));
        assertEquals("[错误: x]", OoxmlReader.resolve("inlineStr", "[错误: x]", "", shared));''',
            "resolve assertions")

        anchor = "    @Test\n    public void unsupportedOrEmptyFileFailsGracefully() {"
        if anchor not in q:
            raise SystemExit("PATCH_MISSING QuizLogicTest anchor")
        block = '''    // ---------------------------------------------------------- v0.12.8
    @Test
    public void noBracketedDiagnosticsLeakIntoImportedText() throws Exception {
        Map<String, String> parts = new LinkedHashMap<>();
        parts.put("xl/workbook.xml", "<workbook/>");
        parts.put("xl/sharedStrings.xml", "<sst><si><t>题目</t></si></sst>");
        parts.put("xl/worksheets/sheet1.xml", "<worksheet><sheetData>"
                + "<row r=\\"1\\"><c r=\\"A1\\" t=\\"s\\"><v>0</v></c></row>"
                + "<row r=\\"2\\"><c r=\\"A2\\" t=\\"s\\"><v>999</v></c></row>"
                + "<row r=\\"3\\"><c r=\\"A3\\" t=\\"e\\"><v>#DIV/0!</v></c></row>"
                + "<row r=\\"4\\"><c r=\\"A4\\" t=\\"str\\"><f>SUM(A1:A2)</f><v/></c></row>"
                + "</sheetData></worksheet>");
        DocumentParser.Result r = DocumentParser.parse("题库.xlsx", zip(parts),
                TestXmlEvents.FACTORY);
        assertEquals("note=" + r.note, DocumentParser.Quality.GOOD, r.quality);
        assertFalse("debug placeholder leaked: " + r.text, r.text.contains("[共享字符串"));
        assertFalse("debug placeholder leaked: " + r.text, r.text.contains("[公式未缓存"));
        assertFalse("debug placeholder leaked: " + r.text, r.text.contains("[错误:"));
        assertFalse("debug placeholder leaked: " + r.text, r.text.contains("[日期"));
        assertTrue(r.text.contains("#DIV/0!"));       // real content still kept
    }

    @Test
    public void extensionLessCsvIsDetectedByContent() {
        // OEM providers strip the extension: a real table must still become
        // "表头: 值" text instead of being dumped as raw prose.
        DocumentParser.Result r = DocumentParser.parse("表格",
                utf8("题目,答案\\n1+1=?,2\\n3*3,9"));
        assertEquals(DocumentParser.Quality.GOOD, r.quality);
        assertTrue("note=" + r.note, r.note.contains("按内容识别为表格"));
        assertTrue(r.text.contains("题目: 1+1=?"));
    }

    @Test
    public void extensionLessTsvIsDetectedByContent() {
        DocumentParser.Result r = DocumentParser.parse("表格",
                utf8("题目\\t答案\\n1+1=?\\t2"));
        assertTrue(r.note.contains("按内容识别为表格"));
        assertTrue(r.text.contains("答案: 2"));
    }

    @Test
    public void plainProseIsNeverMistakenForASpreadsheet() {
        DocumentParser.Result r = DocumentParser.parse("notes",
                utf8("第一行\\n第二行\\n第三行"));
        assertEquals(DocumentParser.Quality.GOOD, r.quality);
        assertFalse("prose misdetected as CSV: " + r.note,
                r.note.contains("按内容识别为表格"));
        assertTrue(r.text.contains("第一行"));
    }

    @Test
    public void sniffDelimiterIsStrict() {
        assertEquals(0, DocumentParser.sniffDelimiter("只有一行,两列"));
        assertEquals(0, DocumentParser.sniffDelimiter("a,b\\n1\\n2,3"));   // ragged
        assertEquals(0, DocumentParser.sniffDelimiter("中文，句子\\n另一句，在这里"));
        assertEquals(',', DocumentParser.sniffDelimiter("a,b\\n1,2"));
        assertEquals('\\t', DocumentParser.sniffDelimiter("a\\tb\\n1\\t2"));
    }

    @Test
    public void sanitizeAlsoCleansDisplayNameMaterial() {
        // HybridBridge.sanitizeName() delegates here before capping to 120 chars.
        assertEquals("题库.xlsx",
                DocumentParser.sanitize("\\uFEFF\\u0001题库\\uFFFD.xlsx"));
        assertEquals("", DocumentParser.sanitize("\\u0000\\u0007\\uFFFD"));
    }

'''
        q = q.replace(anchor, block + anchor, 1)
        open(QT, "w", encoding="utf-8").write(q)
        print("QuizLogicTest: 1 updated + 6 analogue tests added")
    else:
        print("QuizLogicTest already updated")

    print("PATCH_VERIFICATION_V0128_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
