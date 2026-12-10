#!/usr/bin/env python3
"""v0.12.6 verification patch: keep old guards honest, add new ones."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CT = os.path.join(ROOT, "tools/ui_contract.py")
AU = os.path.join(ROOT, "tools/audit_surface.py")
RT = os.path.join(ROOT, "tools/webui_runtime_check.js")
QT = os.path.join(ROOT, "app/src/test/java/com/samo/quizlite/QuizLogicTest.java")


def rep(src, old, new, label):
    if old not in src:
        raise SystemExit("PATCH_MISSING " + label)
    return src.replace(old, new, 1)


def main():
    # ---------------------------------------------------------- ui_contract
    c = open(CT, encoding="utf-8").read()
    if "v0.12.6" not in c:
        c = rep(c,
'''check("kbPluginProgressText" in j3 and "box.classList.add(r.ok ? 'ok' : 'err')" in j3,
      "install result must stay on screen (success AND failure)")
check("setText('kbPluginProgressText'" in j3,
      "install must show a progress message, not only a toast")''',
'''check("function taskProgress(which, opt)" in j3
      and "state: r.ok ? 'ok' : 'err'" in j3,
      "install result must stay on screen (success AND failure)")
check("taskProgress('kbPluginProgress'" in j3 and "'__progress'" in j3,
      "install must show a REAL byte-level progress stream, not only a toast")''',
            "ui_contract plugin assertions")

        marker = "# ------------------------------- 18. v0.12.4 POST-MORTEM HARDENING"
        if marker not in c:
            raise SystemExit("PATCH_MISSING section 18 marker")
        block = r'''# ------------------------------- 20. v0.12.6 UX FIXES
# These are BEHAVIOUR guards, not "the string exists" guards: where possible
# they assert the structural mechanism that makes the behaviour work.
j26 = read("app/src/main/assets/webui/bridge.js")
d26 = read("design/ui-v5.html")
h26 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
e26 = read("app/src/main/java/com/samo/quizlite/EnhancedParser.java")
w26 = read("app/src/main/java/com/samo/quizlite/WebUiActivity.java")
dp26 = read("app/src/main/java/com/samo/quizlite/DocumentParser.java")

# #1 tap the dimmed area closes the overlay
check("#scrim" in j26 and "scrimEl.addEventListener('click'" in j26
      and "closeOverlays()" in j26,
      "scrim must be a real dismiss target, not just a switch case")
check(".scrim.show{cursor:pointer" in d26,
      "dimmed area must look clickable")

# #2 the tab bar can never move with the page
check("byId(HOME[view] || 'view-answer')" in j26
      and "byId('homeViews')" not in j26.split("function applyDrag")[1].split("function clearDrag")[0],
      "drag transform must target the active .view, NOT #homeViews")
check(".seg{position:sticky;top:0" in d26
      and "#homeViews{transform:none!important" in d26,
      "tab bar must be sticky and its container must never be transformed")

# #3 import: magic-byte detection, no binary laundering, friendly picker
check("if (isZip(bytes))" in dp26 and "looksLikeBinary(bytes)" in dp26
      and "r.text = sanitize(r.text)" in dp26,
      "format must be detected by magic bytes; binary head refused; text sanitized")
check("EXTRA_LOCAL_ONLY" in w26 and "EXTRA_MIME_TYPES" in w26
      and "getContentUri(" in w26,
      "system picker must be narrowed, local-only and land in Downloads")
check("value: 'paste'" in j26 and "value: 'file'" in j26
      and "value: 'snapshot'" in j26 and "导入资料', opts(" in j26,
      "import must offer an in-app friendly chooser, not just a raw picker")
check("kbImportProgress" in d26 and "taskProgress('kbImportProgress'" in j26,
      "file import must show its own full-width progress state")

# #4 full-width linear determinate progress driven by real bytes
check("class=\"task-progress\"" in d26 and "tp-track" in d26
      and "role=\"progressbar\"" in d26 and "aria-valuenow" in d26,
      "progress must be a full-width labelled ARIA linear indicator")
check("function taskProgress(which, opt)" in j26
      and "box.setAttribute('aria-valuenow'" in j26
      and "tabular-nums" in d26,
      "progress must expose live values and use tabular numerals")
check("public interface Progress" in e26
      and "getContentLengthLong()" in e26
      and 'callback.deliver("__progress"' in h26,
      "progress must come from REAL download bytes over the JS bridge")
check("installing) {" in j26 and "state: r.ok ? 'ok' : 'err'" in j26,
      "success/error states must persist with a mandatory message")
check("prefers-reduced-motion" in d26.split("v0.12.6")[1],
      "progress animation must degrade under reduced motion")

'''
        c = c.replace(marker, block + marker, 1)
        open(CT, "w", encoding="utf-8").write(c)
        print("ui_contract: §20 v0.12.6 guards added")
    else:
        print("ui_contract §20 already present")

    # ---------------------------------------------------------- audit_surface
    a = open(AU, encoding="utf-8").read()
    if "v0.12.6" not in a:
        anchor = '    rec("TRUST", "ConnTrust exists"'
        if anchor not in a:
            raise SystemExit("PATCH_MISSING audit anchor")
        extra = r'''    # ---------------------------------------------- 5b v0.12.6 UX guards
    rec("ASYNC", "progress is a full-width labelled component",
        "function taskProgress(which, opt)" in b and
        "'__progress'" in b and "aria-valuenow" in b)
    rec("ASYNC", "import chooser + own progress surface",
        "value: 'paste'" in b and "taskProgress('kbImportProgress'" in b)
    rec("ASYNC", "scrim dismiss is wired",
        "scrimEl.addEventListener('click'" in b and "#scrim" in b)
    rec("ASYNC", "drag never moves the tab container",
        "byId(HOME[view] || 'view-answer')" in b)

'''
        a = a.replace(anchor, extra + anchor, 1)
        open(AU, "w", encoding="utf-8").write(a)
        print("audit_surface: 4 v0.12.6 guards added")
    else:
        print("audit_surface already updated")

    # ---------------------------------------------------------- runtime checks
    r = open(RT, encoding="utf-8").read()
    if "v0.12.6" not in r:
        anchor = "  // ---- 5. no runtime errors ------------------------------------------------"
        if anchor not in r:
            raise SystemExit("PATCH_MISSING runtime anchor")
        block = r'''  // ---- 4f. v0.12.6 UX FIXES -------------------------------------------
  await page.evaluate(() => window.__fresh({}));

  // #1 tap the dimmed area dismisses the sheet
  const scrimClose = await page.evaluate(() => {
    window.__fresh({});
    document.querySelector('[data-sheet="dismiss"]').click();
    const before = document.getElementById('sheet').classList.contains('show');
    document.getElementById('scrim').click();
    return { before, after: document.getElementById('sheet').classList.contains('show'),
             scrim: document.getElementById('scrim').classList.contains('show') };
  });
  ok('v0.12.6 #1: tapping the dimmed area closes the dropdown',
     scrimClose.before === true && scrimClose.after === false && scrimClose.scrim === false,
     JSON.stringify(scrimClose));

  // #2 the tab bar is fixed while the page slides
  const fixedTab = await page.evaluate(() => {
    window.__fresh({});
    const seg = document.querySelector('.seg');
    const cs = getComputedStyle(seg);
    const hv = document.getElementById('homeViews');
    const baseX = seg.getBoundingClientRect().left;
    // Synthesise a horizontal drag on the scroll host.
    const host = document.getElementById('scroll');
    const mk = (type, x, y) => {
      const t = new Touch({ identifier: 1, target: host, clientX: x, clientY: y });
      return new TouchEvent(type, { touches: type === 'touchend' ? [] : [t],
        changedTouches: [t], bubbles: true, cancelable: true });
    };
    host.dispatchEvent(mk('touchstart', 300, 500));
    host.dispatchEvent(mk('touchmove', 220, 502));
    const during = seg.getBoundingClientRect().left;
    const viewTf = getComputedStyle(document.getElementById('view-answer')).transform;
    const hvTf = getComputedStyle(hv).transform;
    host.dispatchEvent(mk('touchend', 220, 502));
    return { position: cs.position, baseX, during, viewTf, hvTf,
             after: seg.getBoundingClientRect().left };
  });
  ok('v0.12.6 #2: tab bar stays fixed (sticky, container never transformed)',
     fixedTab.position === 'sticky' &&
     Math.abs(fixedTab.during - fixedTab.baseX) < 0.6 &&
     Math.abs(fixedTab.after - fixedTab.baseX) < 0.6 &&
     (fixedTab.hvTf === 'none' || fixedTab.hvTf === 'matrix(1, 0, 0, 1, 0, 0)'),
     JSON.stringify(fixedTab));

  // #3 friendly import chooser (no raw system picker on first tap)
  const importChooser = await page.evaluate(() => {
    window.__fresh({});
    document.querySelector('[data-sub="knowledge"]').click();
    window.__acts.length = 0;
    document.getElementById('kbImport').click();
    const labels = Array.from(document.querySelectorAll('#sheetOpts .opt3 .t'))
      .map(e => e.textContent.trim());
    const calledPicker = window.__acts.some(a => a && a.n === 'kb_pick');
    return { labels, calledPicker,
             progress: window.__visible('kbImportProgress') };
  });
  ok('v0.12.6 #3: import shows an in-app chooser before any system picker',
     importChooser.labels.length === 3 && importChooser.calledPicker === false &&
     /从手机选择文件/.test(importChooser.labels.join(' ')) &&
     /直接粘贴文字/.test(importChooser.labels.join(' ')),
     JSON.stringify(importChooser));
  const pastePath = await page.evaluate(() => {
    const opts = Array.from(document.querySelectorAll('#sheetOpts .opt3'));
    opts.find(o => /直接粘贴文字/.test(o.textContent)).click();
    window.__acts.length = 0;
    return { form: !!document.getElementById('kbFText'),
             picker: window.__acts.some(a => a && a.n === 'kb_pick') };
  });
  ok('v0.12.6 #3: paste path opens a form without the system picker',
     pastePath.form === true && pastePath.picker === false, JSON.stringify(pastePath));

  // #4 full-width real progress bar
  const bar = await page.evaluate(() => {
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
  });
  ok('v0.12.6 #4: a full-width horizontal determinate bar shows 42%',
     bar.inRow === false && bar.width > 260 && bar.width >= bar.card - 60 &&
     bar.pct === '42%' && bar.aria === '42' && /3.8 MB/.test(bar.detail) &&
     /正在下载/.test(bar.label), JSON.stringify(bar));
  const barDone = await page.evaluate(() => {
    window.__ql_cb('__progress', JSON.stringify({ stage: '安装完成', pct: 100 }));
    window.__fresh({});
    document.querySelector('[data-sub="knowledge"]').click();
    document.getElementById('kbPluginMain').click();
    return { busy: document.getElementById('kbPluginMain').disabled };
  });
  ok('v0.12.6 #4: install starts with a live in-flight state',
     barDone.busy === true, JSON.stringify(barDone));

'''
        r = r.replace(anchor, block + anchor, 1)
        open(RT, "w", encoding="utf-8").write(r)
        print("webui_runtime_check: 6 v0.12.6 cases added")
    else:
        print("runtime_check already updated")

    # ---------------------------------------------------------- JVM unit tests
    q = open(QT, encoding="utf-8").read()
    if "v0.12.6" not in q:
        anchor = "    @Test\n    public void unsupportedOrEmptyFileFailsGracefully() {"
        if anchor not in q:
            raise SystemExit("PATCH_MISSING QuizLogicTest anchor")
        block = '''    // ---------------------------------------------------------- v0.12.6
    @Test
    public void binaryHeadIsRefusedInsteadOfTurningIntoMojibake() {
        // OEM/HarmonyOS document providers often strip the extension from
        // DISPLAY_NAME. A binary container must NOT be decoded as text.
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        for (int i = 0; i < 256; i++) b.write(i % 2 == 0 ? 0x00 : 0x9B);
        b.write('A'); b.write('B'); b.write('C');
        DocumentParser.Result r = DocumentParser.parse("表格", b.toByteArray());
        assertEquals(DocumentParser.Quality.FAILED, r.quality);
        assertTrue("must be empty, not garbage: " + r.text, r.text.isEmpty());
        assertTrue(r.note.contains("二进制") || r.note.contains("另存为"));
    }

    @Test
    public void magicBytesBeatAMisleadingExtension() throws Exception {
        // An xlsx whose SAF display name claims to be .txt must still parse
        // as a spreadsheet, not as a wall of ZIP-header mojibake.
        Map<String, String> parts = new LinkedHashMap<>();
        parts.put("xl/workbook.xml", "<workbook/>");
        parts.put("xl/sharedStrings.xml", "<sst><si><t>题目</t></si>"
                + "<si><t>1+1=?</t></si></sst>");
        parts.put("xl/worksheets/sheet1.xml", "<worksheet><sheetData>"
                + "<row r=\\"1\\"><c r=\\"A1\\" t=\\"s\\"><v>0</v></c></row>"
                + "<row r=\\"2\\"><c r=\\"A2\\" t=\\"s\\"><v>1</v></c></row>"
                + "</sheetData></worksheet>");
        DocumentParser.Result r = DocumentParser.parse("sheet.txt", zip(parts),
                TestXmlEvents.FACTORY);
        assertEquals("note=" + r.note, DocumentParser.Quality.GOOD, r.quality);
        assertEquals("XLSX", r.detected);
        assertTrue(r.text.contains("题目: 1+1=?"));
    }

    @Test
    public void sanitizeStripsBomControlsAndReplacementChars() {
        assertEquals("第一行\\n第二行",
                DocumentParser.sanitize("\\uFEFF\\u0001\\u0002第一行\\n\\uFFFD第二行\\u0007"));
        assertEquals("# 标题\\n- 条目",
                DocumentParser.sanitize("# 标题\\n- 条目"));
    }

    @Test
    public void utf16TextIsNotMistakenForBinary() {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        b.write(0xFF); b.write(0xFE);
        byte[] u16 = "中文题目".getBytes(Charset.forName("UTF-16LE"));
        b.write(u16, 0, u16.length);
        DocumentParser.Result r = DocumentParser.parse("utf16.txt", b.toByteArray());
        assertTrue("note=" + r.note, r.text.contains("中文题目"));
    }

'''
        q = q.replace(anchor, block + anchor, 1)
        open(QT, "w", encoding="utf-8").write(q)
        print("QuizLogicTest: 4 v0.12.6 tests added")
    else:
        print("QuizLogicTest already updated")

    print("PATCH_VERIFICATION_V0126_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
