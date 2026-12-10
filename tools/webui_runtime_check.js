#!/usr/bin/env node
/**
 * Headless rendering check for the shipped WebUI asset.
 *
 * Static contracts cannot prove a tab is actually VISIBLE or that a progress
 * bar is not display:none. This loads app/src/main/assets/webui/index.html in
 * a real Chromium, injects a fake native QL bridge, and asserts geometry and
 * computed styles -- the same four regressions reported from a real device.
 *
 *   node tools/webui_runtime_check.js
 *   (CI uses the in-WebView SELFTEST_JS probe instead; see WebUiActivity.)
 */
const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

const ROOT = path.resolve(__dirname, '..');
const HTML = path.join(ROOT, 'app/src/main/assets/webui/index.html');

function state(overrides) {
  const base = {
    version: '0.12.1', appearance: 'system', effectiveDark: false,
    accent: 'wallpaper', accentLabel: '跟随壁纸', shapeLabel: '圆形',
    alpha: 217, autoDismiss: 20, triggerSize: 56, timeout: 30,
    enabled: true, knowledgeEnabled: true, filterEnabled: true,
    floatingTrigger: true, volumeTrigger: true,
    a11y: true, overlay: false,
    engine: { ready: true, docs: 23, terms: 400, restored: true, message: '' },
    kb: { count: 4, enabled: 4, chunks: 23 },
    knowledgeList: [
      { id: 1, name: '员工手册.docx', packages: '', chars: 1200, enabled: true },
      { id: 2, name: '报销细则.xlsx', packages: 'com.tencent.mm', chars: 800, enabled: true }
    ],
    rules: { count: 2, enabled: 2 },
    rulesList: [
      { id: 'r1', type: 'text_regex', typeLabel: '文本正则', scopePkg: '', pattern: '^广告.*$', label: '^广告.*$', enabled: true },
      { id: 'r2', type: 'exact_text', typeLabel: '精确文本', scopePkg: 'com.tencent.mm', pattern: '升级', label: '升级', enabled: true }
    ],
    history: { count: 2 },
    historyList: [
      { id: 1, question: '单笔上限？', answer: 'B · 42 元', ok: true, knowledge: '通用组 · 员工手册' },
      { id: 2, question: '无资料题', answer: '未找到', ok: false, knowledge: '' }
    ],
    plugin: { installed: true, version: '1.5.5', enabled: true },
    active: { id: 'p1', name: '默认配置', baseUrl: 'https://api.deepseek.com/v1',
      apiKey: '', model: 'deepseek-chat', systemPrompt: '', active: true },
    configs: [
      { id: 'p1', name: '默认配置', baseUrl: 'https://api.deepseek.com/v1', model: 'deepseek-chat', active: true },
      { id: 'p2', name: '本地 Ollama', baseUrl: 'http://192.168.1.8:11434', model: 'qwen2.5', active: false }
    ]
  };
  return Object.assign(base, overrides || {});
}

const results = [];
function ok(name, cond, detail) {
  results.push({ name, pass: !!cond, detail: detail || '' });
}

(async () => {
  if (!fs.existsSync(HTML)) { console.error('MISSING_ASSET', HTML); process.exit(1); }
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH || '/usr/local/bin/chromium',
    args: ['--no-sandbox', '--disable-dev-shm-usage']
  });
  const page = await browser.newPage({ viewport: { width: 412, height: 900 } });
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });

  await page.goto('file://' + HTML, { waitUntil: 'load' });

  // Inject a fake native bridge. __qlReady binds events and renders.
  await page.evaluate((s) => {
    window.__STATE = s;
    window.QL = {
      state: () => JSON.stringify(window.__STATE),
      act: () => JSON.stringify({ ok: true, msg: 'ok' }),
      actAsync: (n, p, id) => window.__ql_cb(id, JSON.stringify({ ok: true, msg: 'ok' })),
      log: (m) => { (window.__logs = window.__logs || []).push(m); }
    };
    window.__qlReady(JSON.stringify(window.__STATE));
  }, state());

  const vis = async (id) => page.evaluate((x) => {
    const e = document.getElementById(x);
    if (!e) return { visible: false, why: 'missing' };
    return {
      visible: !e.hidden && getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().width > 0,
      hiddenAttr: e.hidden,
      display: getComputedStyle(e).display,
      width: Math.round(e.getBoundingClientRect().width)
    };
  }, id);

  // ---- 1. tab switching actually shows other pages ------------------------
  let a = await vis('view-answer');
  ok('service page initially visible', a.visible, JSON.stringify(a));
  let d0 = await vis('view-data');
  ok('data page initially hidden', !d0.visible, JSON.stringify(d0));

  await page.click('[data-view="data"]');
  const d = await vis('view-data');
  ok('data page VISIBLE after tab click', d.visible, JSON.stringify(d));

  await page.click('[data-view="appearance"]');
  const ap = await vis('view-appearance');
  ok('appearance page VISIBLE after tab click', ap.visible, JSON.stringify(ap));

  await page.click('[data-view="answer"]');
  a = await vis('view-answer');
  ok('service page restored', a.visible, JSON.stringify(a));

  await page.click('[data-view="data"]');   // the sub-page entries live here
  await page.click('#goKnowledge');
  const sub = await vis('subView');
  const subK = await vis('sub-knowledge');
  const back = await vis('backbar');
  ok('sub page visible', sub.visible, JSON.stringify(sub));
  ok('knowledge subpage visible', subK.visible, JSON.stringify(subK));
  ok('back bar visible (display flex)', back.visible && back.display === 'flex', JSON.stringify(back));
  await page.click('#backBtn');
  await page.click('[data-view="answer"]');

  // ---- 2. permission progress bar -----------------------------------------
  const bar = await page.evaluate(() => {
    const p = document.getElementById('permFill');
    const b = document.getElementById('permBar');
    return { display: getComputedStyle(p).display, width: p.style.width,
             pct: p.getAttribute('data-pct'), miss: b.classList.contains('miss') };
  });
  ok('permission fill NOT hidden', bar.display !== 'none', JSON.stringify(bar));
  ok('permission width = 50% with 1/2 granted', bar.width === '50%', JSON.stringify(bar));
  ok('permission bar in warning state', bar.miss === true, JSON.stringify(bar));

  const labels = await page.evaluate(() =>
    Array.prototype.map.call(document.querySelectorAll('[data-permstate]'),
      e => ({ text: e.textContent, display: getComputedStyle(e).display })));
  ok('permission row labels visible', labels.length === 2 && labels.every(x => x.display !== 'none'),
     JSON.stringify(labels));

  // ---- 3. overlay permission gate on the floating answer button ------------
  const gateLocked = await page.evaluate(() => {
    const sw = document.querySelector('#view-answer [data-sw="floatingTrigger"]');
    const row = sw && sw.closest('.row');
    return {
      disabled: sw ? sw.classList.contains('disabled') : null,
      aria: sw ? sw.getAttribute('aria-disabled') : null,
      on: sw ? sw.classList.contains('on') : null,
      icon: row ? (row.querySelector('.ricon use') || {}).getAttribute('href') : null,
      desc: row ? row.querySelector('.d').textContent : null,
      opacity: sw ? getComputedStyle(sw).opacity : null
    };
  });
  ok('switch greyed without overlay permission', gateLocked.disabled === true &&
     gateLocked.aria === 'true' && parseFloat(gateLocked.opacity) < 1, JSON.stringify(gateLocked));
  ok('switch is OFF while locked', gateLocked.on === false, JSON.stringify(gateLocked));
  ok('lock icon shown while locked', gateLocked.icon === '#i-lock', JSON.stringify(gateLocked));
  ok('locked hint text shown', /悬浮窗权限/.test(gateLocked.desc || ''), JSON.stringify(gateLocked));

  // Grant permission -> bridge should un-gate and (via host state) auto-enable.
  await page.evaluate((s) => {
    window.__STATE = s;
    window.__qlRefresh(JSON.stringify(s));
  }, state({ overlay: true, floatingTrigger: true }));

  const gateFree = await page.evaluate(() => {
    const sw = document.querySelector('#view-answer [data-sw="floatingTrigger"]');
    const row = sw && sw.closest('.row');
    const p = document.getElementById('permFill');
    return {
      disabled: sw ? sw.classList.contains('disabled') : null,
      on: sw ? sw.classList.contains('on') : null,
      icon: row ? (row.querySelector('.ricon use') || {}).getAttribute('href') : null,
      desc: row ? row.querySelector('.d').textContent : null,
      permWidth: p.style.width,
      permMiss: document.getElementById('permBar').classList.contains('miss')
    };
  });
  ok('switch un-gated after permission', gateFree.disabled === false, JSON.stringify(gateFree));
  ok('switch auto-ON after permission', gateFree.on === true, JSON.stringify(gateFree));
  ok('trigger icon restored', gateFree.icon === '#i-trigger', JSON.stringify(gateFree));
  ok('original hint text restored', !/需先开启/.test(gateFree.desc || ''), JSON.stringify(gateFree));
  ok('permission bar reaches 100%', gateFree.permWidth === '100%' && gateFree.permMiss === false,
     JSON.stringify(gateFree));

  // ---- 4. semantic SVG icons ----------------------------------------------
  const icons = await page.evaluate(() => {
    const svgs = document.querySelectorAll('.ricon svg.i');
    const first = svgs[0];
    const use = first && first.querySelector('use');
    let bbox = null;
    try { bbox = use ? use.getBBox() : null; } catch (e) {}
    return {
      count: svgs.length,
      riconCount: document.querySelectorAll('.ricon').length,
      riconNoSvg: Array.prototype.filter.call(
        document.querySelectorAll('.ricon'), e => !e.querySelector('svg.i')).length,
      width: first ? getComputedStyle(first).width : null,
      stroke: first ? getComputedStyle(first).stroke : null,
      sprite: !!document.getElementById('i-a11y'),
      symbols: document.querySelectorAll('.icon-sprite symbol').length,
      bbox: bbox ? { w: Math.round(bbox.width), h: Math.round(bbox.height) } : null,
      glyphs: Array.prototype.map.call(
        document.querySelectorAll('.ricon'), e => e.textContent.trim())
        .filter(t => t.length === 1)
    };
  });
  // Lists are re-rendered from real data, so the absolute count varies;
  // what matters is that EVERY icon slot is an SVG, with no unicode leftovers.
  ok('every .ricon is an SVG (no glyph slots)', icons.riconNoSvg === 0 &&
     icons.riconCount >= 10 && icons.count >= 10, JSON.stringify(icons));
  ok('icon sized 18px + stroked', icons.width === '18px' && icons.stroke !== 'none', JSON.stringify(icons));
  ok('SVG sprite resolves (<use> has bbox)', icons.sprite && icons.bbox && icons.bbox.w > 0,
     JSON.stringify(icons));
  ok('no abstract unicode glyphs left', icons.glyphs.length === 0, JSON.stringify(icons.glyphs));

  // ---- 4b. Lucide provenance: every symbol resolves to REAL geometry -----
  const prov = await page.evaluate(() => {
    const symbols = Array.prototype.slice.call(
      document.querySelectorAll('.icon-sprite symbol'));
    const rows = symbols.map(sym => {
      const id = sym.id;
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', '0 0 24 24');
      svg.style.cssText = 'position:absolute;width:24px;height:24px;opacity:0';
      const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
      use.setAttribute('href', '#' + id);
      svg.appendChild(use);
      document.body.appendChild(svg);
      let bb = null;
      try { bb = use.getBBox(); } catch (e) {}
      svg.remove();
      // icon-source comment sits immediately before each <symbol>; skip the
      // whitespace text nodes produced by the pretty-printed sprite.
      let prev = sym.previousSibling, comment = '';
      while (prev) {
        if (prev.nodeType === 8) { comment = prev.textContent.trim(); break; }
        if (prev.nodeType === 3 && /^\s*$/.test(prev.textContent)) { prev = prev.previousSibling; continue; }
        break;
      }
      return {
        id,
        shapes: sym.querySelectorAll('path,rect,circle,line,polyline,polygon').length,
        bbox: bb ? { w: Math.round(bb.width), h: Math.round(bb.height) } : null,
        source: comment
      };
    });
    return {
      rows,
      strokeWidth: getComputedStyle(document.querySelector('.ricon svg.i')).strokeWidth,
      withSource: rows.filter(r => /^icon-source: Lucide\//.test(r.source)).length
    };
  });
  ok('all 15 Lucide symbols resolve to non-zero geometry',
     prov.rows.length === 15 && prov.rows.every(r => r.bbox && r.bbox.w > 0 && r.bbox.h > 0),
     JSON.stringify(prov.rows.filter(r => !r.bbox || !r.bbox.w)));
  ok('every symbol names its upstream Lucide icon',
     prov.withSource === 15, JSON.stringify({ withSource: prov.withSource }));
  ok('every symbol has official path data (no empty shells)',
     prov.rows.every(r => r.shapes >= 1), JSON.stringify(prov.rows.filter(r => r.shapes < 1)));
  ok('stroke width matches Lucide 2px grid',
     prov.strokeWidth === '2px', JSON.stringify({ strokeWidth: prov.strokeWidth }));

  // ---- 4c. HORIZONTAL TAB SWIPE -------------------------------------------
  // Both channels must work: touch (the real device path) and mouse (desktop
  // prototype). Guards are exercised too -- a swipe feature that hijacks
  // scrolling or fires from a switch is worse than no swipe at all.
  await page.evaluate(() => {
    window.__swipe = {
      current: () => (document.querySelector('#seg .on') || {}).dataset.view,
      visible: (id) => {
        const e = document.getElementById(id);
        return !!e && !e.hidden && getComputedStyle(e).display !== 'none' &&
               e.getBoundingClientRect().width > 0;
      },
      touch: (x0, y0, x1, y1, target) => {
        const el = target || document.getElementById('scroll');
        const mk = (type, x, y) => {
          const t = new Touch({ identifier: 7, target: el, clientX: x, clientY: y });
          return new TouchEvent(type, {
            bubbles: true, cancelable: true,
            touches: type === 'touchend' ? [] : [t],
            targetTouches: type === 'touchend' ? [] : [t],
            changedTouches: [t]
          });
        };
        el.dispatchEvent(mk('touchstart', x0, y0));
        el.dispatchEvent(mk('touchmove', (x0 + x1) / 2, (y0 + y1) / 2));
        el.dispatchEvent(mk('touchend', x1, y1));
        return window.__swipe.current();
      },
      mouse: (x0, y0, x1, y1) => {
        const el = document.getElementById('scroll');
        el.dispatchEvent(new MouseEvent('mousedown',
          { bubbles: true, cancelable: true, button: 0, clientX: x0, clientY: y0 }));
        document.dispatchEvent(new MouseEvent('mousemove',
          { bubbles: true, cancelable: true, clientX: (x0 + x1) / 2, clientY: y0 }));
        document.dispatchEvent(new MouseEvent('mouseup',
          { bubbles: true, cancelable: true, clientX: x1, clientY: y1 }));
        return window.__swipe.current();
      }
    };
  });
  const swipe = async (fn, ...args) => page.evaluate(
    ({ fn, args }) => window.__swipe[fn](...args), { fn, args });
  const cur = () => page.evaluate(() => window.__swipe.current());

  ok('swipe check starts on the service tab', (await cur()) === 'answer', await cur());

  // Left swipe -> next tab (data), with the seg indicator following.
  let c = await swipe('touch', 320, 420, 120, 424);
  ok('TOUCH left swipe switches answer -> data', c === 'data', JSON.stringify(c));
  let v = await page.evaluate(() => ({ data: window.__swipe.visible('view-data'),
                                       answer: window.__swipe.visible('view-answer') }));
  ok('left swipe shows the data view and hides the service view',
     v.data === true && v.answer === false, JSON.stringify(v));

  // Right swipe -> previous tab (answer).
  c = await swipe('mouse', 100, 420, 320, 424);
  ok('MOUSE right swipe switches data -> answer', c === 'answer', JSON.stringify(c));

  // Left twice -> appearance, then a further left at the last tab does nothing.
  await swipe('touch', 320, 420, 120, 424);
  c = await swipe('touch', 320, 420, 120, 424);
  ok('second left swipe reaches appearance', c === 'appearance', JSON.stringify(c));
  c = await swipe('mouse', 320, 420, 100, 424);
  ok('no wrap-around past the last tab', c === 'appearance', JSON.stringify(c));

  // Back to the first tab, then a right swipe at the boundary does nothing.
  await swipe('touch', 100, 420, 320, 424);
  await swipe('touch', 100, 420, 320, 424);
  ok('back at the service tab', (await cur()) === 'answer', await cur());
  c = await swipe('mouse', 100, 420, 320, 424);
  ok('no wrap-around before the first tab', c === 'answer', JSON.stringify(c));

  // Guards ------------------------------------------------------------------
  c = await swipe('touch', 300, 300, 305, 520);
  ok('vertical drag does NOT change tab (normal scrolling preserved)',
     c === 'answer', JSON.stringify(c));

  c = await page.evaluate(() => {
    const el = document.querySelector('#view-answer .sw') ||
               document.querySelector('#view-answer button');
    return window.__swipe.touch(320, 420, 100, 424, el);
  });
  ok('swipe starting on a switch does NOT change tab', c === 'answer', JSON.stringify(c));

  c = await page.evaluate(() => {
    // The real bridge uses the `.show` class (CSS-driven), so mimic that state
    // exactly -- forcing display:block alone would not represent an open sheet.
    ['sheet', 'scrim'].forEach(id => {
      const e = document.getElementById(id);
      if (e) { e.hidden = false; e.style.display = ''; e.classList.add('show'); }
    });
    const before = window.__swipe.current();
    const after = window.__swipe.touch(320, 420, 100, 424);
    ['sheet', 'scrim'].forEach(id => {
      const e = document.getElementById(id);
      if (e) { e.classList.remove('show'); e.hidden = true; e.style.display = 'none'; }
    });
    return { before, after };
  });
  ok('swipe does nothing while a sheet is open',
     c.before === 'answer' && c.after === 'answer', JSON.stringify(c));

  // Detail / sub pages keep back-button semantics (HOME views only).
  const deep = await page.evaluate(() => {
    document.querySelector('[data-view="data"]').click();
    document.getElementById('goKnowledge').click();
    const before = window.__swipe.current();
    window.__swipe.touch(320, 420, 100, 424);
    return {
      before,
      after: window.__swipe.current(),
      subVisible: window.__swipe.visible('subView'),
      homeVisible: window.__swipe.visible('view-data')
    };
  });
  ok('swipe does NOT fire on a sub page',
     deep.subVisible === true && deep.homeVisible === false &&
     deep.after === deep.before, JSON.stringify(deep));
  await page.click('#backBtn');
  await page.click('[data-view="answer"]');

  const finalCur = await cur();
  ok('swipe guards leave the UI on a usable tab', finalCur === 'answer', finalCur);

  // ---- 5. no runtime errors ------------------------------------------------
  ok('no JS runtime errors', errors.length === 0, JSON.stringify(errors.slice(0, 3)));

  await browser.close();

  let failed = 0;
  for (const r of results) {
    console.log((r.pass ? 'PASS ' : 'FAIL ') + r.name + (r.pass ? '' : '  << ' + r.detail));
    if (!r.pass) failed++;
  }
  console.log('WEBUI_RUNTIME_%s %d/%d' , failed ? 'FAILED' : 'OK',
              results.length - failed, results.length);
  process.exit(failed ? 1 : 0);
})().catch(e => { console.error('WEBUI_RUNTIME_CRASH', e); process.exit(1); });
