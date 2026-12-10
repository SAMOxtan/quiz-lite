#!/usr/bin/env python3
"""v0.12.5 runtime test patch (idempotent)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "tools/webui_runtime_check.js")


def main():
    s = open(P, encoding="utf-8").read()
    if "v0.12.5 REGRESSIONS" in s:
        print("runtime tests already v0.12.5")
        return 0

    def rep(a, b, label):
        nonlocal s
        if a not in s:
            raise SystemExit("PATCH_MISSING " + label)
        s = s.replace(a, b, 1)

    # ------------------------------------------------------------- mock state
    rep("""    version: '0.12.3', appearance: 'system', effectiveDark: false,
    accent: 'wallpaper', accentLabel: '跟随主题', shapeLabel: '圆形',
    configComplete: false, connOk: false, connTested: false, hasApiKey: false,""",
        """    version: '0.12.5', appearance: 'system', effectiveDark: false,
    accent: 'wallpaper', accentLabel: '跟随主题', shapeLabel: '圆形',
    accentIsCustom: false, accentCustom: '#3B54C4', ragTopK: 5,
    configComplete: false, connOk: false, connTested: false, hasApiKey: false,""",
        "state() base")

    rep("""        if (n === 'accent' && pl.value) window.__STATE.accentLabel = pl.value;
        if (n === 'alpha' && pl.value) window.__STATE.alpha = pl.value;""",
        """        if (n === 'accent' && pl.value) {
          window.__STATE.accentLabel = pl.value;
          window.__STATE.accentIsCustom = false;
        }
        if (n === 'accent_custom' && pl.hex) {
          window.__STATE.accentIsCustom = true;
          window.__STATE.accentCustom = pl.hex;
        }
        if (n === 'alpha' && pl.value) window.__STATE.alpha = pl.value;
        if (n === 'rag_topk') window.__STATE.ragTopK = Number(pl.value);
        if (n === 'kb_pick') {
          // No real SAF picker in headless: deliver a parsed file result.
          window.__ql_cb(pl.cbId, JSON.stringify({
            ok: true, name: 'demo.txt', text: '示例资料内容', msg: '已解析'
          }));
        }
        if (n === 'kb_get') return JSON.stringify({
          ok: true, entry: { id: pl.id, name: '示例资料', packages: '', content: '内容', enabled: true }
        });""", "mock act")

    rep("""      version: '0.12.3', appearance: 'system', effectiveDark: false,
      accent: 'wallpaper', accentLabel: '跟随主题', shapeLabel: '圆形',
      alpha: 217, autoDismiss: 20, triggerSize: 56, timeout: 30,""",
        """      version: '0.12.5', appearance: 'system', effectiveDark: false,
      accent: 'wallpaper', accentLabel: '跟随主题', shapeLabel: '圆形',
      accentIsCustom: false, accentCustom: '#3B54C4', ragTopK: 5,
      alpha: 217, autoDismiss: 20, triggerSize: 56, timeout: 30,""", "__fresh base")

    # ------------------------------------------------------------- animation
    rep("""  ok('tab click applies a real CSS animation class',
     /ql-swipe-(next|prev)/.test(anim.cls) &&
     /ql-swipe-(next|prev)/.test(anim.name), JSON.stringify(anim));
  // file:// blocks cross-file cssRules enumeration, so read the shipped CSS
  // itself. The computed animationName above proves the classes resolve.
  const hostCss = fs.readFileSync(path.join(ROOT,
    'app/src/main/assets/webui/host.css'), 'utf8');
  ok('keyframes exist in CSS (works without Element.animate)',
     /@keyframes\\s+ql-swipe-next/.test(hostCss) &&
     /@keyframes\\s+ql-swipe-prev/.test(hostCss) &&
     /\\.ql-swipe-next\\s*\\{/.test(hostCss), 'host.css keyframes missing');""",
        """  ok('tab click uses a retargetable CSS TRANSITION (not restarting keyframes)',
     /ql-(from-next|from-prev|prep|run)/.test(anim.cls) &&
     anim.name === 'none', JSON.stringify(anim));
  const designCss = fs.readFileSync(path.join(ROOT, 'design/ui-v5.html'), 'utf8');
  ok('compositor-only transform transition (no WAAPI, no keyframes)',
     /transition:transform \\.22s cubic-bezier/.test(designCss) &&
     /#homeViews > \\.view\\.ql-from-next/.test(designCss) &&
     /translate3d/.test(designCss) && !/@keyframes\\s+ql-swipe/.test(designCss),
     'design CSS transition missing or legacy keyframes left');
  ok('one transform-driven seg indicator, no per-tab shadow',
     /\\.seg-ind\\{/.test(designCss) &&
     /\\.seg button\\.on\\{background:transparent;color:var\\(--brand\\);box-shadow:none\\}/.test(designCss) &&
     /-webkit-tap-highlight-color:transparent/.test(designCss));""", "animation tests")

    # ------------------------------------------------------------- accent chips
    rep("""  const accents = await page.evaluate(() => {
    window.__fresh({});
    const NATIVE = ['跟随主题', '靛蓝', '青绿', '珊瑚', '紫罗兰'];
    const chips = Array.from(document.querySelectorAll('[data-chip="color"]'));
    const labels = chips.map(c => c.textContent.trim());
    const out = [];
    chips.forEach(c => {
      const before = window.__acts.length;
      c.click();
      out.push({
        label: c.textContent.trim(),
        called: window.__acts.length > before,
        action: window.__acts.length > before ? window.__acts[window.__acts.length - 1].n : null,
        on: c.classList.contains('on')
      });
    });
    return { labels, NATIVE, out };
  });
  ok('accent chips use exactly the native TriggerStyle labels',
     JSON.stringify(accents.labels.slice().sort()) === JSON.stringify(accents.NATIVE.slice().sort()),
     JSON.stringify(accents.labels));
  ok('EVERY accent chip is clickable and calls the accent action',
     accents.out.every(o => o.called && o.action === 'accent'),
     JSON.stringify(accents.out));
  ok('clicking an accent chip highlights THAT chip (state round-trip)',
     accents.out[accents.out.length - 1].on === true, JSON.stringify(accents.out));""",
        """  const accents = await page.evaluate(() => {
    window.__fresh({});
    const chips = Array.from(document.querySelectorAll('[data-chip="color"]'));
    const labels = chips.map(c => c.textContent.trim());
    const out = [];
    chips.forEach(c => {
      const before = window.__acts.length;
      c.click();
      out.push({
        label: c.textContent.trim(),
        called: window.__acts.length > before,
        action: window.__acts.length > before ? window.__acts[window.__acts.length - 1].n : null,
        on: c.classList.contains('on')
      });
    });
    return { labels, out };
  });
  ok('accent offers exactly 跟随主题 / 自定义',
     JSON.stringify(accents.labels) === JSON.stringify(['跟随主题', '自定义']),
     JSON.stringify(accents.labels));
  ok('跟随主题 calls the native accent action',
     accents.out[0].called && accents.out[0].action === 'accent',
     JSON.stringify(accents.out));
  ok('自定义 does NOT jump to a native page (panel checked below)',
     accents.out.length === 2 && !accents.out[1].called,
     JSON.stringify(accents.out));
  // close the colour panel before the next block
  await page.evaluate(() => {
    const sc = document.getElementById('scrim');
    if (sc) sc.click();
  });""", "accent chips")

    # ------------------------------------------------------------- preview
    rep("""  await page.evaluate(() => window.__fresh({
    configComplete: true, connOk: true, triggerSize: 64, shapeLabel: '圆角方形',
    accentLabel: '青绿', alpha: 128
  }));""",
        """  await page.evaluate(() => window.__fresh({
    configComplete: true, connOk: true, triggerSize: 64, shapeLabel: '圆角方形',
    accentIsCustom: true, accentCustom: '#2C8C7A', alpha: 128
  }));""", "preview state")

    rep("""      answerOpacity: getComputedStyle(a).opacity,
      curSize: window.__txt('sizeCur'), alphaLabel: window.__txt('alphaLabel')""",
        """      answerOpacity: getComputedStyle(a).opacity,
      triggerOpacity: cs.opacity,
      curSize: window.__txt('sizeCur'), alphaLabel: window.__txt('alphaLabel')""",
        "triggerOpacity read")

    rep("""  ok('preview answer card follows opacity (trigger stays opaque)',
     Math.abs(parseFloat(pv.answerOpacity) - 128 / 255) < 0.03 &&
     pv.curSize === '64 dp' && pv.alphaLabel === '50%', JSON.stringify(pv));""",
        """  ok('v0.12.5 #4: BOTH the answer card AND the 答 trigger follow opacity',
     Math.abs(parseFloat(pv.answerOpacity) - 128 / 255) < 0.03 &&
     Math.abs(parseFloat(pv.triggerOpacity) - 128 / 255) < 0.03 &&
     pv.curSize === '64 dp' && pv.alphaLabel === '50%', JSON.stringify(pv));""",
        "trigger opacity assertion")

    # --------------------------------------------------- live apply, no button
    rep("""  // Live slider preview + explicit apply button.
  const apply = await page.evaluate(() => {
    const ai = document.getElementById('alphaInput');
    ai.value = '90';
    ai.dispatchEvent(new Event('input', { bubbles: true }));
    const live = {
      label: window.__txt('alphaLabel'),
      preview: getComputedStyle(document.querySelector('.stage .answer')).opacity
    };
    ai.dispatchEvent(new Event('change', { bubbles: true }));
    const before = window.__acts.length;
    document.getElementById('applyAppearance').click();
    const acts = window.__acts.slice(before).map(a => a.n);
    return { live, acts };
  });
  ok('slider previews live on input',
     apply.live.label === '90%' && Math.abs(parseFloat(apply.live.preview) - 0.9) < 0.02,
     JSON.stringify(apply.live));
  ok('alpha change writes to native AND apply button rebuilds the overlay',
     apply.acts.includes('apply_appearance'), JSON.stringify(apply.acts));""",
        """  // v0.12.5 #5: NO apply button; the slider write itself is live.
  const apply = await page.evaluate(() => {
    const ai = document.getElementById('alphaInput');
    ai.value = '90';
    ai.dispatchEvent(new Event('input', { bubbles: true }));
    const live = {
      label: window.__txt('alphaLabel'),
      answer: getComputedStyle(document.querySelector('.stage .answer')).opacity,
      trigger: getComputedStyle(document.querySelector('.stage .trigger')).opacity
    };
    const before = window.__acts.length;
    ai.dispatchEvent(new Event('change', { bubbles: true }));
    return {
      live,
      acts: window.__acts.slice(before).map(a => a.n),
      hasApplyButton: !!document.getElementById('applyAppearance')
    };
  });
  ok('slider previews live on input for BOTH surfaces',
     apply.live.label === '90%' &&
     Math.abs(parseFloat(apply.live.answer) - 0.9) < 0.02 &&
     Math.abs(parseFloat(apply.live.trigger) - 0.9) < 0.02,
     JSON.stringify(apply.live));
  ok('v0.12.5 #5: change writes natively and the apply button is GONE',
     apply.acts.includes('alpha') && !apply.hasApplyButton,
     JSON.stringify(apply));""", "live apply")

    # ------------------------------------------- new v0.12.5 regression block
    marker = "  // ---- 4e. v0.12.4 POST-MORTEM REGRESSIONS"
    block = r'''  // ---- 4e2. v0.12.5 REGRESSIONS -----------------------------------------
  const v5 = await page.evaluate(() => {
    window.__fresh({});
    const st = {
      select3: document.querySelectorAll('.select3').length,
      select2: document.querySelectorAll('.select2').length,
      promptTag: (document.getElementById('fPrompt') || {}).tagName,
      applyBtn: !!document.getElementById('applyAppearance'),
      radioPseudo: getComputedStyle(document.querySelector('#profileList .radio'),
        '::before').content,
      radioCircle: getComputedStyle(document.querySelector('#profileList .radio'),
        '::before').width
    };
    // one dropdown opens the unified opt3 row
    document.querySelector('[data-sheet="dismiss"]').click();
    st.opt3 = document.querySelectorAll('#sheetOpts .opt3').length;
    st.optLegacy = document.querySelectorAll('#sheetOpts .opt').length;
    document.getElementById('dlgCancel') && document.getElementById('dlgCancel').click();
    // colour panel
    const custom = Array.from(document.querySelectorAll('[data-chip="color"]'))
      .find(c => c.textContent.trim() === '自定义');
    custom.click();
    st.cpSv = !!document.getElementById('cpSv');
    st.cpHue = !!document.getElementById('cpHue');
    st.cpHex = (document.getElementById('cpHex') || {}).value;
    const preset = document.querySelector('[data-cp-preset]');
    preset.click();
    document.querySelector('[data-cp-apply]').click();
    st.customActs = window.__acts.slice(-3).map(a => a.n);
    document.getElementById('dlgCancel') && document.getElementById('dlgCancel').click();
    // per-row red delete icon + named confirmation
    window.__fresh({ configs: [{ id: 'p1', name: '工作配置', baseUrl: '', model: '', active: true }] });
    const del = document.querySelector('[data-del-profile]');
    st.delIcon = !!del && !!del.querySelector('svg.i');
    st.delColor = del ? getComputedStyle(del).color : '';
    const before = window.__acts.length;
    del.click();
    st.dialogTitle = window.__txt('dlgTitle');
    st.dialogBody = window.__txt('dlgBody');
    st.dialogVisible = window.__visible('dialog');
    document.getElementById('dlgOk').click();
    st.deleteActs = window.__acts.slice(before).map(a => a.n);
    document.getElementById('dlgCancel') && document.getElementById('dlgCancel').click();
    return st;
  });
  ok('v0.12.5 #2: ALL THREE dropdowns use select3, opt3 options only',
     v5.select3 === 3 && v5.select2 === 0 && v5.opt3 >= 5 && v5.optLegacy === 0,
     JSON.stringify(v5));
  ok('v0.12.5 #7: system prompt is a multiline textarea',
     v5.promptTag === 'TEXTAREA', v5.promptTag);
  ok('v0.12.5 #5: no apply button exists', !v5.applyBtn, String(v5.applyBtn));
  ok('v0.12.5 #7: radio circle is VISIBLE via a pseudo-element',
     v5.radioPseudo !== 'none' && parseFloat(v5.radioCircle) >= 16,
     JSON.stringify({ c: v5.radioPseudo, w: v5.radioCircle }));
  ok('v0.12.5 #3: 自定义 opens a real colour panel and persists a hex',
     v5.cpSv && v5.cpHue && /^#[0-9A-F]{6}$/.test(v5.cpHex || '') &&
     v5.customActs.includes('accent_custom'), JSON.stringify(v5));
  ok('v0.12.5 #7: each config has a RED delete icon on the right',
     v5.delIcon && /rgb\(192, 88, 76\)|rgb\(224, 120, 108\)/.test(v5.delColor),
     JSON.stringify({ icon: v5.delIcon, color: v5.delColor }));
  ok('v0.12.5 #7: delete asks for confirmation by NAME',
     v5.dialogVisible && /删除/.test(v5.dialogTitle) &&
     v5.dialogBody.indexOf('工作配置') >= 0 &&
     v5.deleteActs.includes('config_delete'),
     JSON.stringify({ t: v5.dialogTitle, b: v5.dialogBody, a: v5.deleteActs }));

  // Knowledge base is 100% HTML: no native page, every action on the bridge.
  const kb = await page.evaluate(() => {
    window.__fresh({});
    document.querySelector('[data-sub="knowledge"]').click();
    const before = window.__acts.length;
    document.getElementById('kbImport').click();
    const importActs = window.__acts.slice(before).map(a => a.n);
    const form = !!document.getElementById('kbFName');
    document.getElementById('dlgCancel') && document.getElementById('dlgCancel').click();
    document.getElementById('kbNewGroup').click();
    const newForm = !!document.getElementById('kbFText');
    document.getElementById('dlgCancel') && document.getElementById('dlgCancel').click();
    document.getElementById('kbRag').click();
    const ragOpts = document.querySelectorAll('#sheetOpts .opt3').length;
    document.getElementById('dlgCancel') && document.getElementById('dlgCancel').click();
    return { importActs, form, newForm, ragOpts,
      nativeOnly: /nativeOnly|open_native/.test(document.body.innerHTML) };
  });
  ok('knowledge base import goes through the HTML SAF picker, not a native page',
     kb.importActs.includes('kb_pick') && kb.form && !kb.nativeOnly,
     JSON.stringify(kb));
  ok('knowledge base create / RAG settings are HTML forms',
     kb.newForm && kb.ragOpts >= 4, JSON.stringify(kb));

  // ---- 4e. v0.12.4 POST-MORTEM REGRESSIONS'''
    rep(marker, block, "v0.12.5 regressions")

    open(P, "w", encoding="utf-8").write(s)
    print("PATCH_TESTS_V0125_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
