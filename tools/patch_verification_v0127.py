#!/usr/bin/env python3
"""v0.12.7 verification: DOM integrity, scoped snapshot, clipped sheet,
mirror source policy. Guards the exact post-mortem that caused the regression."""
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


BALANCE = r'''
# ------------------------------- 21. v0.12.7 DOM INTEGRITY + MIRRORS
# POST-MORTEM: v0.12.6 inserted one `</div>` and swallowed another while
# moving the plugin progress out of `.plugin-row`. That closed `#subView`
# early (快照 leaked to every tab) and pushed `.sheet` out of `.phone`
# (hidden picker visible on overscroll). These guards make that class of
# mistake impossible to ship silently.
d27 = read("design/ui-v5.html")
i27 = read("app/src/main/assets/webui/index.html")
h27 = read("app/src/main/assets/webui/host.css")
j27 = read("app/src/main/assets/webui/bridge.js")
e27 = read("app/src/main/java/com/samo/quizlite/EnhancedParser.java")
ps27 = read("app/src/main/java/com/samo/quizlite/PluginSources.java")
hy27 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")

import re as _re27
from html.parser import HTMLParser as _HP27

class _Bal27(_HP27):
    VOID = {"br", "img", "input", "meta", "link", "hr", "use", "path",
            "source", "area", "col", "circle", "rect", "line", "polyline",
            "polygon", "stop"}
    def __init__(self):
        super().__init__(); self.stack = []; self.bad = []
    def handle_starttag(self, t, a):
        if t not in self.VOID: self.stack.append(t)
    def handle_startendtag(self, t, a): pass
    def handle_endtag(self, t):
        if t in self.VOID: return
        if not self.stack or self.stack[-1] != t: self.bad.append(t)
        else: self.stack.pop()

_b27 = _re27.search(r"<body[^>]*>.*?</body>", i27, _re27.S).group(0)
_b27 = _re27.sub(r"<script>.*?</script>", "", _b27, flags=_re27.S)
_chk27 = _Bal27(); _chk27.feed(_b27)
check(not _chk27.stack and not _chk27.bad,
      "shipped DOM must be BALANCED (unclosed=%d mismatched=%d)"
      % (len(_chk27.stack), len(_chk27.bad)))
check(d27.count("<div class=\"group-title\">快照</div>") == 1,
      "the 快照 section must exist exactly once")
_ksec27 = _re27.search(
    r'<section class="subpage" id="sub-knowledge".*?</section>', i27, _re27.S)
check(_ksec27 is not None and 'id="kbExport"' in _ksec27.group(0)
      and 'id="kbImportSnap"' in _ksec27.group(0),
      "导出/导入快照 must live INSIDE sub-knowledge, not in #scroll")
check("[hidden]{display:none!important}" in d27,
      "author display rules must not override the hidden attribute")
check(".sheet{visibility:hidden" in d27 and ".sheet.show{visibility:visible" in d27,
      "hidden bottom sheet must be visibility-gated, not just translated")
check(".wrap{" in h27 and "overflow: hidden !important" in h27
      and "height: 100dvh !important" in h27,
      "outer wrapper must be clipped so overscroll cannot reveal the sheet")

# Mirror download source (#2)
for m27 in ('"https://ghproxy.net/"', '"https://gh-proxy.com/"',
            '"https://ghfast.top/"'):
    check(m27 in ps27, "mirror pool missing: " + m27)
check("candidateBasesFor(" in ps27 and "OFFICIAL_BASE" in ps27
      and "MIRROR_PREFIXES" in e27,
      "mirror policy must be a pure-JDK pool with official fallback")
check("final boolean primary" in e27 and "pct, detail) ->" in e27,
      "failover must NOT rewind determinate progress (indeterminate instead)")
check("所有下载源均失败" in e27 and "SHA256" in e27,
      "every source must still verify SHA256 and report aggregate failure")
check('case "plugin_source":' in hy27
      and 'put("source", EnhancedParser.source(app))' in hy27,
      "native must expose a switchable download source in state + dispatch")
check("function openPluginSource()" in j27 and "act('plugin_source'" in j27
      and "自动镜像（推荐）" in j27,
      "WebUI must offer the mirror source picker")
check("sourceLabel" in j27 and "当前：" in j27,
      "plugin panel must display the currently active source")

'''


def main():
    # ---------------------------------------------------------- ui_contract
    c = open(CT, encoding="utf-8").read()
    if "21. v0.12.7 DOM INTEGRITY" not in c:
        marker = "# ------------------------------- 18. v0.12.4 POST-MORTEM HARDENING"
        if marker not in c:
            raise SystemExit("PATCH_MISSING section 18 marker")
        c = c.replace(marker, BALANCE + marker, 1)
        open(CT, "w", encoding="utf-8").write(c)
        print("ui_contract: §21 DOM integrity + mirror guards added")
    else:
        print("ui_contract §21 already present")

    # ---------------------------------------------------------- audit_surface
    a = open(AU, encoding="utf-8").read()
    if "v0.12.7 DOM" not in a:
        anchor = '    rec("ASYNC", "drag never moves the tab container",'
        if anchor not in a:
            raise SystemExit("PATCH_MISSING audit anchor")
        extra = '''    rec("DOM", "v0.12.7 DOM balanced / snapshot scoped",
        body.count('<div class="group-title">快照</div>') == 1 and
        'id="sub-knowledge"' in body and
        'id="sheet"' in body)
    rec("DOM", "hidden attribute cannot be overridden",
        "[hidden]{display:none!important}" in css)
    rec("DOM", "sheet is visibility-gated",
        ".sheet{visibility:hidden" in css and ".sheet.show{visibility:visible" in css)
    rec("ASYNC", "mirror download source is switchable",
        "function openPluginSource()" in b and "act('plugin_source'" in b)
'''
        a = a.replace(anchor, extra + anchor, 1)
        open(AU, "w", encoding="utf-8").write(a)
        print("audit_surface: 4 v0.12.7 guards added")
    else:
        print("audit_surface already updated")

    # ---------------------------------------------------------- runtime checks
    r = open(RT, encoding="utf-8").read()
    if "v0.12.7 DOM" not in r:
        anchor = "  // ---- 5. no runtime errors ------------------------------------------------"
        if anchor not in r:
            raise SystemExit("PATCH_MISSING runtime anchor")
        block = r'''  // ---- 4g. v0.12.7 DOM INTEGRITY + MIRROR SOURCE -----------------------
  const dom27 = await page.evaluate(() => {
    window.__fresh({});
    const counts = {};
    for (const t of ['answer', 'data', 'appearance']) {
      document.querySelector('[data-view="' + t + '"]').click();
      counts[t] = (document.getElementById('scroll').innerText.match(/快照/g) || []).length;
    }
    document.querySelector('[data-sub="knowledge"]').click();
    counts.knowledge = (document.getElementById('scroll').innerText.match(/快照/g) || []).length;
    const sec = document.getElementById('sub-knowledge');
    const sh = document.getElementById('sheet');
    const wrap = document.querySelector('.wrap');
    return {
      counts,
      inSection: !!sec.querySelector('#kbExport') && !!sec.querySelector('#kbImportSnap'),
      sheetParent: sh.parentElement.id,
      scrimParent: document.getElementById('scrim').parentElement.id,
      sheetVisibility: getComputedStyle(sh).visibility,
      sheetPointer: getComputedStyle(sh).pointerEvents,
      wrapOverflow: getComputedStyle(wrap).overflow,
      wrapScrollable: wrap.scrollHeight > wrap.clientHeight + 2,
      hiddenLeaks: [...document.querySelectorAll('[hidden]')]
        .filter(e => getComputedStyle(e).display !== 'none').map(e => e.id || e.className)
    };
  });
  ok('v0.12.7 #1: 快照 appears ONLY in the knowledge page, never in any tab',
     dom27.counts.answer === 0 && dom27.counts.data === 0 &&
     dom27.counts.appearance === 0 && dom27.counts.knowledge >= 1 &&
     dom27.inSection === true, JSON.stringify(dom27.counts));
  ok('v0.12.7 #3: hidden picker is clipped inside the phone frame',
     dom27.sheetParent === 'phone' && dom27.scrimParent === 'phone' &&
     dom27.sheetVisibility === 'hidden' && dom27.sheetPointer === 'none' &&
     dom27.wrapOverflow === 'hidden' && dom27.wrapScrollable === false &&
     dom27.hiddenLeaks.length === 0,
     JSON.stringify({p: dom27.sheetParent, v: dom27.sheetVisibility,
       pe: dom27.sheetPointer, ov: dom27.wrapOverflow, leaks: dom27.hiddenLeaks}));

  const src27 = await page.evaluate(() => {
    window.__fresh({});
    document.querySelector('[data-sub="knowledge"]').click();
    document.querySelector('[data-plugin]').click();
    const panel = [...document.querySelectorAll('#sheetOpts .opt3 .t')]
      .map(e => e.textContent.trim());
    const entry = [...document.querySelectorAll('#sheetOpts .opt3')]
      .find(o => /下载源/.test(o.textContent));
    if (!entry) return { panel, err: 'no source entry' };
    entry.click();
    const opts = [...document.querySelectorAll('#sheetOpts .opt3 .t')]
      .map(e => e.textContent.trim());
    window.__acts.length = 0;
    const pick = [...document.querySelectorAll('#sheetOpts .opt3')]
      .find(o => /gh-proxy\.com/.test(o.textContent));
    if (pick) pick.click();
    const act = window.__acts.filter(a => a.n === 'plugin_source').slice(-1)[0] || null;
    document.getElementById('dlgCancel').click();
    return { panel, opts, act };
  });
  ok('v0.12.7 #2: plugin sheet exposes a mirror download-source picker',
     src27.panel.includes('下载源') && src27.opts.length === 5 &&
     src27.opts.some(x => /ghproxy\.net/.test(x)) &&
     src27.opts.some(x => /GitHub 官方直连/.test(x)),
     JSON.stringify({panel: src27.panel, opts: src27.opts}));
  ok('v0.12.7 #2: picking a mirror persists it through the native action',
     !!src27.act && src27.act.p.value === 'https://gh-proxy.com/',
     JSON.stringify(src27.act));

'''
        r = r.replace(anchor, block + anchor, 1)
        open(RT, "w", encoding="utf-8").write(r)
        print("webui_runtime_check: 4 v0.12.7 cases added")
    else:
        print("runtime_check already updated")

    # ---------------------------------------------------------- JVM unit tests
    q = open(QT, encoding="utf-8").read()
    if "pluginSourcePolicy" not in q:
        anchor = "    @Test\n    public void unsupportedOrEmptyFileFailsGracefully() {"
        if anchor not in q:
            raise SystemExit("PATCH_MISSING QuizLogicTest anchor")
        block = '''    // ---------------------------------------------------------- v0.12.7
    @Test
    public void pluginSourcePolicy() {
        String official = PluginSources.OFFICIAL_BASE;
        assertTrue(official.startsWith("https://github.com/"));
        assertEquals(official, PluginSources.mirrorUrl("", official));
        assertEquals("https://ghproxy.net/" + official,
                PluginSources.mirrorUrl("https://ghproxy.net/", official));
        assertEquals("https://ghfast.top/" + official,
                PluginSources.mirrorUrl("https://ghfast.top", official)); // adds slash

        List<String> auto = PluginSources.candidateBasesFor("auto", "");
        assertEquals(4, auto.size());                    // 3 mirrors + official
        assertTrue(auto.get(0).startsWith("https://ghproxy.net/https://github.com/"));
        assertTrue(auto.get(1).startsWith("https://gh-proxy.com/https://github.com/"));
        assertTrue(auto.get(2).startsWith("https://ghfast.top/https://github.com/"));
        assertEquals(official, auto.get(3));             // official is last resort
        assertEquals("ghproxy.net", PluginSources.hostOf(auto.get(0)));

        assertEquals(1, PluginSources.candidateBasesFor("official", "").size());
        assertEquals(official, PluginSources.candidateBasesFor("official", "").get(0));
        List<String> pinned = PluginSources.candidateBasesFor("https://gh-proxy.com/", "");
        assertEquals(2, pinned.size());                  // pinned mirror + fallback
        assertEquals(official, pinned.get(1));

        List<String> custom = PluginSources.candidateBasesFor("auto", "https://my.cdn/base");
        assertEquals(1, custom.size());
        assertEquals("https://my.cdn/base/", custom.get(0));

        assertEquals("自动镜像（推荐）", PluginSources.sourceLabel("auto"));
        assertEquals("GitHub 官方直连", PluginSources.sourceLabel("official"));
        assertEquals("镜像 · ghproxy.net", PluginSources.sourceLabel("https://ghproxy.net/"));
        assertTrue(PluginSources.validSource("https://ghproxy.net/"));
        assertFalse(PluginSources.validSource("javascript:alert(1)"));
    }

'''
        q = q.replace(anchor, block + anchor, 1)
        open(QT, "w", encoding="utf-8").write(q)
        print("QuizLogicTest: pluginSourcePolicy added")
    else:
        print("QuizLogicTest already updated")

    print("PATCH_VERIFICATION_V0127_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
