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
    version: '0.12.12', appearance: 'system', effectiveDark: false,
    importMaxMb: 64,
    accent: 'wallpaper', accentLabel: '跟随主题', shapeLabel: '圆形',
    accentIsCustom: false, accentCustom: '#3B54C4', ragTopK: 5,
    ragTopKOptions: [3, 5, 8, 12], ruleTypes: [], suggestions: [],
    configComplete: false, connOk: false, connTested: false, hasApiKey: false,
    alpha: 217, autoDismiss: 20, triggerSize: 56, timeout: 30,
    dismissLabel: '20 秒后自动收起', fileRecovery: '',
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
    plugin: { installed: true, version: '1.5.5', enabled: true,
      usable: true, sizeLabel: '8.6 MB' },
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
    window.__acts = [];
    window.QL = {
      state: () => JSON.stringify(window.__STATE),
      act: (n, p) => {
        const pl = JSON.parse(p || '{}');
        (window.__acts = window.__acts || []).push({ n, p: pl });
        if (n === 'accent' && pl.value) {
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
        });
        if (n === 'setting') {
          if (pl.trigger_size) window.__STATE.triggerSize = Number(pl.trigger_size);
          if (pl.trigger_shape) window.__STATE.shapeLabel = pl.trigger_shape;
        }
        if (n === 'test_connection') return JSON.stringify({ ok: true, msg: '网关可达' });
        return JSON.stringify({ ok: true, msg: 'applied' });
      },
      actAsync: (n, p, id) => {
        // A real install downloads ~9 MB. Keep it async so the "安装中…"
        // intermediate state can actually be asserted.
        if (n === 'plugin_install' || n === 'plugin_update') {
          setTimeout(() => window.__ql_cb(id,
            JSON.stringify({ ok: true, msg: '已安装并校验 v1.5.5' })), 120);
        } else {
          window.__ql_cb(id, JSON.stringify({ ok: true, msg: 'ok' }));
        }
      },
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
  ok('all 16 Lucide symbols resolve to non-zero geometry',
     prov.rows.length === 16 && prov.rows.every(r => r.bbox && r.bbox.w > 0 && r.bbox.h > 0),
     JSON.stringify(prov.rows.filter(r => !r.bbox || !r.bbox.w)));
  ok('every symbol names its upstream Lucide icon',
     prov.withSource === 16, JSON.stringify({ withSource: prov.withSource }));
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

  // ---- 4d. v0.12.3 REAL-DEVICE REGRESSIONS ------------------------------
  // Everything below is measured on the SHIPPED asset in real Chromium:
  // visibility, computed styles, DOM text and the actual QL bridge calls.
  await page.evaluate(() => {
    window.__acts = window.__acts || [];
    window.__fresh = (o) => { window.__STATE = Object.assign({
      version: '0.12.12', appearance: 'system', effectiveDark: false,
    importMaxMb: 64,
      accent: 'wallpaper', accentLabel: '跟随主题', shapeLabel: '圆形',
      accentIsCustom: false, accentCustom: '#3B54C4', ragTopK: 5,
    ragTopKOptions: [3, 5, 8, 12], ruleTypes: [], suggestions: [],
      alpha: 217, autoDismiss: 20, triggerSize: 56, timeout: 30,
      enabled: true, knowledgeEnabled: true, filterEnabled: true,
      floatingTrigger: true, volumeTrigger: true, a11y: true, overlay: true,
      configComplete: false, connOk: false, connTested: false, hasApiKey: false,
      engine: { ready: false, docs: 0, terms: 0, restored: false, message: '' },
      kb: { count: 0, enabled: 0, chunks: 0 }, knowledgeList: [],
      rules: { count: 0, enabled: 0 }, rulesList: [],
      history: { count: 0 }, historyList: [],
      plugin: { installed: false, version: '', enabled: false,
        usable: false, sizeLabel: '' },
      active: { id: 'p1', name: '默认配置', baseUrl: '', apiKey: '', model: '', active: true },
      configs: []
    }, o || {}); window.__qlReady(JSON.stringify(window.__STATE)); };
    window.__txt = (id) => (document.getElementById(id) || {}).textContent;
    window.__visible = (id) => {
      const e = document.getElementById(id);
      return !!e && !e.hidden && getComputedStyle(e).display !== 'none' &&
             e.getBoundingClientRect().width > 0;
    };
  });

  // --- A. EMPTY INSTALL: no invented documents / counts --------------------
  await page.evaluate(() => window.__fresh({}));
  const empty = await page.evaluate(() => ({
    kbNav: window.__txt('kbNavDesc'), ruleNav: window.__txt('ruleNavDesc'),
    histNav: window.__txt('histNavDesc'), kbCount: window.__txt('kbOverviewCount'),
    kbDesc: window.__txt('kbOverviewDesc'), kbPill: window.__txt('kbOverviewPill'),
    ruleCount: window.__txt('ruleCount'), plugin: window.__txt('kbPluginLine'),
    bodyText: document.getElementById('scroll').innerText
  }));
  ok('empty install: nav rows show honest empty copy',
     empty.kbNav === '暂无资料' && empty.ruleNav === '暂无规则' &&
     empty.histNav === '暂无记录', JSON.stringify(empty));
  ok('empty install: knowledge overview is 0 / 0',
     empty.kbCount === '0 个库 · 0 片段' && empty.kbDesc === '尚未导入资料' &&
     empty.kbPill === '待导入', JSON.stringify(empty));
  ok('empty install: rule count is zero', empty.ruleCount === '0 条 · 0 条启用', empty.ruleCount);
  ok('empty install: plugin reads 未安装', /未安装/.test(empty.plugin), empty.plugin);
  const bait = ['4 个库', '23 片段', '128 条', '员工手册.docx', '产品术语表.md',
                '已安装 v1.5.5', '索引已就绪 · 2 分钟前'];
  const leaked = bait.filter(x => empty.bodyText.includes(x));
  ok('empty install: NO demo data leaks into the visible UI',
     leaked.length === 0, JSON.stringify(leaked));
  const emptyLists = await page.evaluate(() => ({
    kb: document.getElementById('kbList').innerText.trim(),
    rule: document.getElementById('ruleList').innerText.trim(),
    hist: document.getElementById('histList').innerText.trim()
  }));
  ok('empty install: all three lists show an empty state',
     /暂无资料/.test(emptyLists.kb) && /暂无规则/.test(emptyLists.rule) &&
     /暂无记录/.test(emptyLists.hist), JSON.stringify(emptyLists));

  // --- B. MODEL TRI-STATE --------------------------------------------------
  const m0 = await page.evaluate(() => ({
    pill: window.__txt('modelPill'), dot: document.getElementById('modelDot').className,
    strip: document.getElementById('modelStrip').className
  }));
  ok('unconfigured model is NOT green and NOT 生效中',
     m0.pill === '未配置' && /off/.test(m0.dot) && /off/.test(m0.strip), JSON.stringify(m0));

  await page.evaluate(() => window.__fresh({
    configComplete: true, connOk: false,
    active: { id: 'p1', name: '默认配置', baseUrl: 'https://api.deepseek.com/v1',
              apiKey: '', model: 'deepseek-chat', active: true },
    configs: [{ id: 'p1', name: '默认配置', baseUrl: 'https://api.deepseek.com/v1',
                model: 'deepseek-chat', active: true }]
  }));
  const m1 = await page.evaluate(() => ({
    pill: window.__txt('modelPill'), pillCls: document.getElementById('modelPill').className,
    meta: window.__txt('modelMeta'), strip: document.getElementById('modelStrip').className,
    detailPill: window.__txt('detailPill'), detailTitle: window.__txt('detailStatusTitle'),
    profiles: document.getElementById('profileList').innerText
  }));
  ok('configured-but-UNTESTED model reads 待验证, never 生效中',
     m1.pill === '待验证' && /warn/.test(m1.pillCls) && /pending/.test(m1.strip) &&
     /未验证/.test(m1.meta) && m1.detailPill === '待验证' &&
     !/生效中/.test(m1.profiles), JSON.stringify(m1));

  await page.evaluate(() => window.__fresh({
    configComplete: true, connOk: true, connTested: true,
    engine: { ready: true, docs: 3, terms: 40, restored: true, message: '' },
    active: { id: 'p1', name: '默认配置', baseUrl: 'https://api.deepseek.com/v1',
              apiKey: 'sk-x', model: 'deepseek-chat', active: true },
    configs: [{ id: 'p1', name: '默认配置', baseUrl: 'https://api.deepseek.com/v1',
                model: 'deepseek-chat', active: true }]
  }));
  const m2 = await page.evaluate(() => ({
    pill: window.__txt('modelPill'), meta: window.__txt('modelMeta'),
    detailPill: window.__txt('detailPill'), profiles: document.getElementById('profileList').innerText
  }));
  ok('verified model may claim 生效中 / 已连通',
     m2.pill === '生效中' && /已连通/.test(m2.meta) &&
     m2.detailPill === '生效中' && /生效中/.test(m2.profiles), JSON.stringify(m2));

  // --- C. TAB BAR ONLY ON HOME --------------------------------------------
  await page.evaluate(() => { window.__fresh({}); document.querySelector('[data-sub="knowledge"]').click(); });
  const subBars = await page.evaluate(() => ({
    seg: window.__visible('seg'), homeViews: window.__visible('homeViews'),
    sub: window.__visible('subView'), back: getComputedStyle(document.getElementById('backbar')).display
  }));
  ok('knowledge subpage has NO tab bar, only the back bar',
     !subBars.seg && !subBars.homeViews && subBars.sub === true &&
     subBars.back !== 'none', JSON.stringify(subBars));
  await page.click('#backBtn');

  await page.evaluate(() => { document.getElementById('openConn').click(); });
  const detBars = await page.evaluate(() => ({
    seg: window.__visible('seg'), homeViews: window.__visible('homeViews'),
    detail: window.__visible('detailView')
  }));
  ok('model settings page has NO tab bar',
     !detBars.seg && !detBars.homeViews && detBars.detail === true, JSON.stringify(detBars));
  await page.click('#backBtn');

  // --- D. CSS ANIMATION (no WAAPI dependency) -----------------------------
  const anim = await page.evaluate(() => {
    const v = document.getElementById('view-data');
    const before = getComputedStyle(v).animationName;
    document.querySelector('[data-view="data"]').click();
    const cls = v.className;
    const name = getComputedStyle(v).animationName;
    document.querySelector('[data-view="answer"]').click();
    return { before, cls, name };
  });
  ok('tab click uses a retargetable CSS TRANSITION (not restarting keyframes)',
     /ql-(from-next|from-prev|prep|run)/.test(anim.cls) &&
     anim.name === 'none', JSON.stringify(anim));
  const designCss = fs.readFileSync(path.join(ROOT, 'design/ui-v5.html'), 'utf8');
  ok('compositor-only transform transition (no WAAPI, no keyframes)',
     /transition:transform \.22s cubic-bezier/.test(designCss) &&
     /#homeViews > \.view\.ql-from-next/.test(designCss) &&
     /translate3d/.test(designCss) && !/@keyframes\s+ql-swipe/.test(designCss),
     'design CSS transition missing or legacy keyframes left');
  ok('one transform-driven seg indicator, no per-tab shadow',
     /\.seg-ind\{/.test(designCss) &&
     /\.seg button\.on\{background:transparent;color:var\(--brand\);box-shadow:none\}/.test(designCss) &&
     /-webkit-tap-highlight-color:transparent/.test(designCss));

  // --- E. ACCENT CHIPS: every label maps to a native mode -----------------
  const accents = await page.evaluate(() => {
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
  });

  // --- F. PREVIEW reflects size / shape / colour / opacity ----------------
  await page.evaluate(() => window.__fresh({
    configComplete: true, connOk: true, triggerSize: 64, shapeLabel: '圆角方形',
    accentIsCustom: true, accentCustom: '#2C8C7A', alpha: 128
  }));
  const pv = await page.evaluate(() => {
    const t = document.querySelector('.stage .trigger');
    const a = document.querySelector('.stage .answer');
    const cs = getComputedStyle(t);
    return {
      w: Math.round(parseFloat(cs.width)), h: Math.round(parseFloat(cs.height)),
      radius: cs.borderRadius, bg: cs.backgroundColor,
      answerOpacity: getComputedStyle(a).opacity,
      triggerOpacity: cs.opacity,
      curSize: window.__txt('sizeCur'), alphaLabel: window.__txt('alphaLabel')
    };
  });
  ok('preview trigger follows size / shape / colour',
     pv.w === 64 && pv.h === 64 && parseFloat(pv.radius) >= 10 &&
     pv.bg === 'rgb(44, 140, 122)', JSON.stringify(pv));
  ok('v0.12.5 #4: BOTH the answer card AND the 答 trigger follow opacity',
     Math.abs(parseFloat(pv.answerOpacity) - 128 / 255) < 0.03 &&
     Math.abs(parseFloat(pv.triggerOpacity) - 128 / 255) < 0.03 &&
     pv.curSize === '64 dp' && pv.alphaLabel === '50%', JSON.stringify(pv));

  // v0.12.5 #5: NO apply button; the slider write itself is live.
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
     JSON.stringify(apply));

  // --- G. PLUGIN INSTALL: visible progress, no silent failure -------------
  const plug = await page.evaluate(async () => {
    window.__fresh({});
    document.querySelector('[data-sub="knowledge"]').click();  // plugin lives here
    const main = document.getElementById('kbPluginMain');
    main.click();                       // installed=false -> plugin_install
    const during = {
      progressVisible: window.__visible('kbPluginProgress'),
      text: window.__txt('kbPluginProgressText'),
      button: main.textContent.trim(), disabled: main.disabled
    };
    await new Promise(r => setTimeout(r, 260));
    return {
      during,
      after: {
        text: window.__txt('kbPluginProgressText'),
        cls: document.getElementById('kbPluginProgress').className,
        button: main.textContent.trim(), disabled: main.disabled
      }
    };
  });
  ok('install shows an immediate "安装中…" progress state',
     plug.during.progressVisible && /检查版本|正在下载/.test(plug.during.text) &&
     !/正在下载/.test(plug.during.text) &&
     /安装中/.test(plug.during.button) && plug.during.disabled === true,
     JSON.stringify(plug.during));
  // v0.12.13: success is expressed by the RESULT, not a permanent
  // "完成 · ..." banner. The bar is still visible at 260 ms (NN/g: users
  // need to see the outcome), then retires itself; see the dismissal case.
  ok('install result shows the REAL outcome (no "完成" boilerplate) and re-enables the button',
     /已安装|已是最新版|已更新/.test(plug.after.text) &&
     !/完成 ·/.test(plug.after.text) && /ok/.test(plug.after.cls) &&
     plug.after.disabled === false, JSON.stringify(plug.after));

  const plugFail = await page.evaluate(async () => {
    window.__fresh({});
    document.querySelector('[data-sub="knowledge"]').click();
    const saved = window.QL.actAsync;
    window.QL.actAsync = (n, p, id) => setTimeout(() => window.__ql_cb(id,
      JSON.stringify({ ok: false, msg: '网络不可达' })), 30);
    document.getElementById('kbPluginMain').click();
    await new Promise(r => setTimeout(r, 120));
    window.QL.actAsync = saved;
    return {
      text: window.__txt('kbPluginProgressText'),
      cls: document.getElementById('kbPluginProgress').className
    };
  });
  ok('install FAILURE is visible with its reason, not a vanishing toast',
     /失败/.test(plugFail.text) && /网络不可达/.test(plugFail.text) &&
     /err/.test(plugFail.cls), JSON.stringify(plugFail));

  // Leave the page in a clean state for the error check.
  await page.evaluate(() => window.__fresh({}));

  // ---- 4e2. v0.12.5 REGRESSIONS -----------------------------------------
  const v5 = await page.evaluate(() => {
    window.__fresh({ configs: [{ id: 'p1', name: '默认配置', baseUrl: '', model: '', active: true }] });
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
    // v0.12.6: an in-app chooser precedes the system picker.
    const chooser = Array.from(document.querySelectorAll('#sheetOpts .opt3'))
      .find(o => /从手机选择文件/.test(o.textContent));
    if (chooser) chooser.click();
    const importActs = window.__acts.slice(before).map(a => a.n);
    // Simulate the SAF callback returning parsed text -> HTML review form.
    const cbId = (window.__acts.slice(before).filter(a => a.n === 'kb_pick')[0] || {}).p;
    if (cbId && cbId.cbId) {
      window.__ql_cb(cbId.cbId, JSON.stringify({
        ok: true, name: '题库.xlsx', text: '题目: 1+1=?', detected: 'XLSX' }));
    }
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

  // ---- 4e. v0.12.4 POST-MORTEM REGRESSIONS ------------------------------
  // These prove the four residuals found by the cross-cutting sweep are gone
  // in a REAL browser, including the state BEFORE the native bridge runs.
  const freshPage = await browser.newPage({ viewport: { width: 412, height: 900 } });
  const freshErrors = [];
  freshPage.on('pageerror', e => freshErrors.push(String(e)));
  await freshPage.goto('file://' + HTML, { waitUntil: 'load' });
  // Deliberately DO NOT inject QL / call __qlReady.
  const preBridge = await freshPage.evaluate(() => {
    const txt = document.getElementById('scroll').innerText;
    const form = ['fName', 'fUrl', 'fKey', 'fModel', 'fPrompt'].map(id => ({
      id, value: (document.getElementById(id) || {}).value || ''
    }));
    return {
      txt, form,
      permTitle: (document.getElementById('permTitle') || {}).textContent,
      permPill: (document.getElementById('permPill') || {}).textContent,
      permRows: Array.from(document.querySelectorAll('[data-permstate]'))
        .map(e => e.textContent.trim()),
      onSwitches: document.querySelectorAll('#view-answer .sw.on').length,
      toast: (document.getElementById('toast') || {}).textContent
    };
  });
  const claims = ['2 项已就绪', '员工手册.docx', '4 个库', '23 片段',
                  '已安装 v1.5.5', 'api.deepseek.com · 已连接'];
  ok('PRE-BRIDGE DOM contains NO demo value or success claim',
     !claims.some(c => preBridge.txt.includes(c)),
     JSON.stringify(claims.filter(c => preBridge.txt.includes(c))));
  ok('PRE-BRIDGE permission header is neutral, not "已就绪"',
     /正在检查/.test(preBridge.permTitle) && preBridge.permPill.includes('—') &&
     preBridge.permRows.every(t => t === '待检查'), JSON.stringify(preBridge.permRows));
  ok('PRE-BRIDGE all five form fields are EMPTY (no fake endpoint/key/model)',
     preBridge.form.every(f => f.value === ''), JSON.stringify(preBridge.form));
  ok('PRE-BRIDGE no switch claims ON before prefs are read',
     preBridge.onSwitches === 0, String(preBridge.onSwitches));
  ok('PRE-BRIDGE toast is empty', preBridge.toast.trim() === '', preBridge.toast);
  ok('PRE-BRIDGE page has no JS errors', freshErrors.length === 0,
     JSON.stringify(freshErrors));
  await freshPage.close();

  // --- plaintext key never reaches the WebView, empty means "keep stored" ---
  const keyTests = await page.evaluate(() => {
    window.__fresh({
      configComplete: true, connOk: false, hasApiKey: true,
      active: { id: 'p1', name: '默认配置', baseUrl: 'https://api.deepseek.com/v1',
                model: 'deepseek-chat', hasApiKey: true, active: true },
      configs: [{ id: 'p1', name: '默认配置', baseUrl: 'https://api.deepseek.com/v1',
                  model: 'deepseek-chat', active: true }]
    });
    document.getElementById('openConn').click();
    const fk = document.getElementById('fKey');
    const withStored = { value: fk.value, placeholder: fk.placeholder };

    // save with empty key -> payload must NOT contain apiKey
    window.__acts.length = 0;
    document.getElementById('saveEdit').click();
    const emptySave = JSON.parse(JSON.stringify(
      window.__acts.filter(a => a.n === 'config_save').slice(-1)[0] || {}));

    // typed key -> transmitted, but never stored back into the DOM by render
    window.__fresh({
      configComplete: true, connOk: false, hasApiKey: false,
      active: { id: 'p1', name: '默认配置', baseUrl: 'https://api.deepseek.com/v1',
                model: 'deepseek-chat', active: true },
      configs: [{ id: 'p1', name: '默认配置', baseUrl: 'https://api.deepseek.com/v1',
                  model: 'deepseek-chat', active: true }]
    });
    document.getElementById('openConn').click();
    const fk2 = document.getElementById('fKey');
    fk2.value = 'sk-typed-by-user';
    window.__acts.length = 0;
    document.getElementById('saveEdit').click();
    const typedSave = window.__acts.filter(a => a.n === 'config_save').slice(-1)[0];
    return { withStored, emptySave, typedSave };
  });
  ok('stored key is NEVER placed in the DOM; placeholder says "keep stored"',
     keyTests.withStored.value === '' && /留空|不修改/.test(keyTests.withStored.placeholder),
     JSON.stringify(keyTests.withStored));
  ok('saving with an empty key does NOT transmit an apiKey field',
     keyTests.emptySave.p && !('apiKey' in keyTests.emptySave.p),
     JSON.stringify(keyTests.emptySave.p || {}));
  ok('a user-typed key IS transmitted (no functionality lost)',
     keyTests.typedSave && keyTests.typedSave.p.apiKey === 'sk-typed-by-user',
     JSON.stringify(keyTests.typedSave || {}));

  // --- EVERY async action: in-flight state + persistent result -------------
  const asyncMatrix = await page.evaluate(async () => {
    window.__fresh({});
    document.querySelector('[data-sub="knowledge"]').click();
    const out = [];
    const saved = window.QL.actAsync;
    // pluginAction is private to the bridge IIFE, so drive rebuild through
    // its real button; plugin_* feedback is covered by the install tests +
    // the static contract's LABELS/asyncEnd assertions.
    const cases = [
      { label: 'rebuild', fire: () => document.getElementById('kbRebuild').click() }
    ];
    for (const c of cases) {
      window.QL.actAsync = (n, p, id) => setTimeout(() => window.__ql_cb(id,
        JSON.stringify({ ok: false, msg: '模拟失败原因' })), 40);
      c.fire();
      const during = (document.getElementById('kbPluginProgressText') || {}).textContent;
      await new Promise(r => setTimeout(r, 110));
      const after = (document.getElementById('kbPluginProgressText') || {}).textContent;
      const cls = (document.getElementById('kbPluginProgress') || {}).className;
      out.push({ label: c.label, during, after, cls });
    }
    window.QL.actAsync = saved;
    return out;
  });
  const rebuildWired = await page.evaluate(async () => {
    window.__fresh({});
    document.querySelector('[data-sub="knowledge"]').click();
    window.__acts.length = 0;
    const saved = window.QL.actAsync;
    window.QL.actAsync = (n, p, id) => setTimeout(() => window.__ql_cb(id,
      JSON.stringify({ ok: true, msg: '索引重建完成' })), 30);
    document.getElementById('kbRebuild').click();
    const names = window.__acts.map(a => a.n);
    // async actions go through actAsync, which the mock records separately
    await new Promise(r => setTimeout(r, 90));
    window.QL.actAsync = saved;
    return { names, progress: (document.getElementById('kbPluginProgressText') || {}).textContent };
  });
  ok('rebuild act really fires (clickable div row is wired)',
     /完成/.test(rebuildWired.progress || ''), JSON.stringify(rebuildWired));

  ok('index rebuild shows in-flight state AND a persistent failure reason',
     /正在/.test(asyncMatrix[0].during) && /失败/.test(asyncMatrix[0].after) &&
     /模拟失败原因/.test(asyncMatrix[0].after) && /err/.test(asyncMatrix[0].cls),
     JSON.stringify(asyncMatrix[0]));

  // connection test: connResult card is persistent, progress surface also set
  const conn = await page.evaluate(async () => {
    window.__fresh({ configComplete: true, connOk: false });
    document.getElementById('openConn').click();
    const saved = window.QL.actAsync;
    window.QL.actAsync = (n, p, id) => setTimeout(() => window.__ql_cb(id,
      JSON.stringify({ ok: false, msg: 'HTTP 401' })), 40);
    document.getElementById('testConn').click();
    const during = (document.getElementById('connResultT') || {}).textContent;
    await new Promise(r => setTimeout(r, 110));
    window.QL.actAsync = saved;
    return {
      during,
      title: (document.getElementById('connResultT') || {}).textContent,
      detail: (document.getElementById('connResultD') || {}).textContent,
      errCls: (document.getElementById('connResult') || {}).className,
      progress: (document.getElementById('kbPluginProgressText') || {}).textContent
    };
  });
  ok('connection test shows 测试中… then a PERSISTENT failure card',
     /测试中/.test(conn.during) && /HTTP 401/.test(conn.detail) &&
     /err/.test(conn.errCls) && /失败/.test(conn.progress), JSON.stringify(conn));

  // Leave the main page in the clean state expected by the error check.
  await page.evaluate(() => window.__fresh({}));

  // ---- 4f. v0.12.6 UX FIXES -------------------------------------------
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

  // #4 full-width real progress bar. v0.12.8: __progress is now gated by the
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
  });
  ok('v0.12.6 #4: a full-width horizontal determinate bar shows 42%',
     progBar.ignored === true && progBar.inRow === false &&
     progBar.width > 260 && progBar.width >= progBar.card - 60 &&
     progBar.pct === '42%' && progBar.aria === '42' && /3.8 MB/.test(progBar.detail) &&
     /正在下载/.test(progBar.label), JSON.stringify(progBar));
  const barDone = await page.evaluate(() => {
    window.__ql_cb('__progress', JSON.stringify({ stage: '安装完成', pct: 100 }));
    window.__fresh({});
    document.querySelector('[data-sub="knowledge"]').click();
    document.getElementById('kbPluginMain').click();
    return { busy: document.getElementById('kbPluginMain').disabled };
  });
  ok('v0.12.6 #4: install starts with a live in-flight state',
     barDone.busy === true, JSON.stringify(barDone));

  // ---- 4g. v0.12.7 DOM INTEGRITY + MIRROR SOURCE -----------------------
  const dom27 = await page.evaluate(() => {
    // Previous cases leave sheets open; __fresh() re-renders state but does
    // NOT tear down overlay state. Isolate this measurement explicitly.
    document.getElementById('dlgCancel').click();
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

  // ---- 4h. v0.12.8 ANALOGUE SWEEP --------------------------------------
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
    // The earlier install case schedules a 120ms plugin_install callback.
    // Drain it before measuring the global status surface, otherwise a late
    // result overwrites the connection-test failure we are asserting here.
    await new Promise(r => setTimeout(r, 200));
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

  // ---- 4i. v0.12.10 VERSION GATE + ENGINE BACKEND ------------------------
  const latest = await page.evaluate(() => {
    window.__fresh({});
    document.querySelector('[data-sub="knowledge"]').click();
    const saved = window.QL.actAsync;
    window.QL.actAsync = (n, p, id) => setTimeout(() => window.__ql_cb(id,
      JSON.stringify({ ok: true, alreadyLatest: true,
        msg: '已是最新版 v1.5.5，无需更新' })), 15);
    document.getElementById('kbPluginMain').click();
    // Mocked actAsync replies on a timer, so this read is genuinely IN-FLIGHT.
    const during = { label: window.__txt('kbPluginProgressText'),
                     pct: window.__txt('kbPluginProgressPct'),
                     detail: window.__txt('kbPluginProgressDetail') };
    return new Promise(r => setTimeout(() => {
      window.QL.actAsync = saved;
      r({ during: during, label: window.__txt('kbPluginProgressText'),
          detail: window.__txt('kbPluginProgressDetail') });
    }, 90));
  });
  ok('v0.12.10: version check never fakes a download in-flight',
     /检查版本/.test(latest.during.label)
     && !/正在下载/.test(latest.during.label)
     && latest.during.pct === '…', JSON.stringify(latest.during));
  ok('v0.12.10: identical version says 已是最新版 without faking a download',
     /已是最新版/.test(latest.label) && /未下载任何文件/.test(latest.detail),
     JSON.stringify(latest));

  const engUi = await page.evaluate(() => {
    window.__fresh({ engine: { ready: true, backend: 'js', restored: false,
                              docs: 2, terms: 9, message: '' },
                     kb: { count: 1, enabled: 1, chunks: 2 } });
    return { desc: window.__txt('kbOverviewDesc'), pill: window.__txt('kbOverviewPill') };
  });
  ok('v0.12.10: the knowledge page names the active engine backend',
     /JS 兼容引擎/.test(engUi.desc) && engUi.pill === '就绪',
     JSON.stringify(engUi));

  // ---- 4j. v0.12.11 THREE REPORTED REGRESSIONS -------------------------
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
    window.__fresh({ importMaxMb: 64,
      plugin: { installed: true, version: '1.5.5', enabled: true,
                usable: true, sizeLabel: '8.6 MB' } });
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

  // ---- 4k. v0.12.12 A/C/D SWEEP ----------------------------------------
  const a1 = await page.evaluate(() => {
    window.__fresh({
      knowledgeList: [{ id: 7, name: '大文件.xlsx', packages: '', chars: 42000, enabled: true }]
    });
    const savedAct = window.QL.act;
    window.__acts = [];
    window.QL.act = (n, p) => {
      const pl = JSON.parse(p || '{}');
      window.__acts.push({ n, p: pl });
      if (n === 'kb_get') return JSON.stringify({ ok: true, entry: {
        id: 7, name: '大文件.xlsx', packages: '', enabled: true,
        content: '预览正文', hasFullText: true, fullChars: 42000,
        previewTruncated: true } });
      return JSON.stringify({ ok: true, msg: 'ok' });
    };
    document.querySelector('[data-sub="knowledge"]').click();
    const rowEl = document.querySelector('#kbList [data-kbid="7"]');
    if (rowEl) rowEl.click();
    const edit = document.querySelector('#sheetOpts .opt3[data-val="edit"]');
    if (edit) edit.click();
    const meta = {
      orig: (document.getElementById('kbFOrigText') || {}).value,
      hasFull: (document.getElementById('kbFHasFull') || {}).value,
      fullChars: (document.getElementById('kbFFullChars') || {}).value,
      cap: window.__txt('sheetCap')
    };
    // 1) save WITHOUT touching the textarea
    const save1 = document.querySelector('#sheetOpts [data-kb-save]');
    if (save1) save1.click();
    // 2) a successful save closes the sheet, so REOPEN the editor, change
    //    the body, then save again.
    const row2 = document.querySelector('#kbList [data-kbid="7"]');
    if (row2) row2.click();
    const edit2 = document.querySelector('#sheetOpts .opt3[data-val="edit"]');
    if (edit2) edit2.click();
    const ta = document.getElementById('kbFText');
    if (ta) { ta.value = '用户改过的正文'; }
    const save2 = document.querySelector('#sheetOpts [data-kb-save]');
    if (save2) save2.click();
    const saves = window.__acts.filter(a => a.n === 'kb_update');
    window.QL.act = savedAct;
    return { meta, saves };
  });
  ok('v0.12.12 A1: editor marks the preview and an UNCHANGED save preserves full text',
     a1.meta.orig === '预览正文' && a1.meta.hasFull === '1'
     && a1.meta.fullChars === '42000' && /全文 42000/.test(a1.meta.cap)
     && a1.saves.length >= 1 && a1.saves[0].p.contentUnchanged === true
     && a1.saves[0].p.hasFullText === true, JSON.stringify(a1));
  ok('v0.12.12 A1: an EDITED body is reported as changed, never silently kept',
     a1.saves.length >= 2 && a1.saves[1].p.contentUnchanged === false
     && a1.saves[1].p.content === '用户改过的正文', JSON.stringify(a1.saves));

  const a2 = await page.evaluate(() => {
    window.__fresh({
      active: { id: 'p1', name: '默认配置', baseUrl: '', apiKey: '', model: '',
                active: true, fullEndpoint: true },
      configs: [{ id: 'p1', name: '默认配置', baseUrl: '', model: '',
                  active: true, fullEndpoint: true }]
    });
    window.__acts = [];
    document.getElementById('openConn').click();
    const before = document.getElementById('fFullEndpoint')
      .classList.contains('on');
    document.getElementById('fFullEndpoint').click();
    const after = document.getElementById('fFullEndpoint')
      .classList.contains('on');
    document.getElementById('saveEdit').click();
    const saved = window.__acts.filter(a => a.n === 'config_save');
    return { before, after, saved };
  });
  ok('v0.12.12 A2: fullEndpoint is shown, toggled and persisted',
     a2.before === true && a2.after === false
     && a2.saved.length === 1 && a2.saved[0].p.fullEndpoint === false,
     JSON.stringify(a2));

  const a4 = await page.evaluate(() => {
    window.__fresh({ importMaxMb: 12 });
    window.QL.act = (n, p) => {
      const pl = JSON.parse(p || '{}');
      if (n === 'kb_pick') {
        window.__ql_cb(pl.cbId, JSON.stringify({
          ok: true, name: 'scan.pdf', text: '正文', msg: '已解析',
          importId: 'imp77', fullChars: 900, truncated: false,
          engine: 'builtin', quality: 'BEST_EFFORT',
          qualityLabel: '! 尽力解析（质量不保证）',
          verdict: '文字层正常', metrics: '有效字符 900 · 乱码 0',
          tables: 2, note: '内置解析：PDF 文字层', detected: 'PDF'
        }));
      }
      return JSON.stringify({ ok: true, msg: 'ok' });
    };
    document.querySelector('[data-sub="knowledge"]').click();
    document.getElementById('kbImport').click();
    const file = document.querySelector('#sheetOpts .opt3[data-val="file"]');
    if (file) file.click();
    return { detail: window.__txt('kbImportProgressDetail'),
             cap: window.__txt('sheetCap') };
  });
  ok('v0.12.12 A4: quality verdict / metrics / engine are visible, not just returned',
     /尽力解析/.test(a4.detail) && /有效字符 900/.test(a4.detail)
     && /2 张表格/.test(a4.detail) && /尽力解析/.test(a4.cap),
     JSON.stringify(a4));

  const c12 = await page.evaluate(() => {
    window.__fresh({ version: '0.12.12', importMaxMb: 64,
      plugin: { installed: true, version: '1.5.5', enabled: true,
                usable: true, sizeLabel: '8.6 MB' } });
    const ver = window.__txt('appVersionNote');
    const pluginLine = window.__txt('kbPluginLine');
    document.querySelector('[data-sub="knowledge"]').click();
    document.getElementById('kbImport').click();
    const note = document.querySelector('#sheetOpts .opt3[data-val="file"] .d');
    return { ver, pluginLine: pluginLine || '', note: note ? note.textContent : '' };
  });
  ok('v0.12.12 C1: version from state() is displayed',
     /v0\.12\.12/.test(c12.ver) && /所有改动实时写入/.test(c12.ver),
     JSON.stringify(c12));
  ok('v0.12.12 C2/A5: real plugin size and ONE import limit',
     /8\.6 MB/.test(c12.pluginLine) && !/9\.0 MB/.test(c12.pluginLine)
     && /64 MB/.test(c12.note), JSON.stringify(c12));

  const d1 = await page.evaluate(() => {
    const src = document.querySelector('script[src="bridge.js"]');
    return { ok: true };
  });
  ok('v0.12.12 D1: no JS runtime errors after removing dead branches',
     d1.ok && errors.length === 0, JSON.stringify(errors.slice(0, 3)));

  // ---- 4m. v0.12.13 AUTO-INDEX + TRANSIENT RESULT + INP ----------------
  const idx13 = await page.evaluate(() => {
    window.__fresh({ engine: { ready: true, docs: 0, terms: 0, backend: 'js' },
                     kb: { count: 1, chunks: 0 } });
    let reads = 0;
    const saved = window.QL.state;
    window.QL.state = function () { reads++; return saved.apply(this, arguments); };
    window.__ql_cb('__index', JSON.stringify({
      ok: true, chunks: 42, indexing: false, msg: '索引重建完成，共 42 个片段'
    }));
    const out = { reads, nav: window.__txt('kbNavDesc'),
                  overview: window.__txt('kbOverviewCount') };
    window.QL.state = saved;
    return out;
  });
  ok('v0.12.13: auto-index callback updates the visible count WITHOUT a full refresh',
     idx13.reads === 0 && /42 片段/.test(idx13.nav) && /42 片段/.test(idx13.overview),
     JSON.stringify(idx13));

  const retire13 = await page.evaluate(async () => {
    // The local progress surface lives INSIDE the knowledge subpage; open it
    // first, otherwise its ancestors are hidden and __visible() reads false.
    document.querySelector('[data-sub="knowledge"]').click();
    // A completed success bar must retire itself; a failure must stay.
    window.__qlDiag.taskProgress('kbPluginProgress', { state: 'ok', label: '已安装并校验 v1.5.5' });
    const immediate = window.__visible('kbPluginProgress');
    await new Promise(r => setTimeout(r, 1150));
    const afterOk = window.__visible('kbPluginProgress');
    window.__qlDiag.taskProgress('kbPluginProgress', { state: 'err', label: '网络不可达' });
    await new Promise(r => setTimeout(r, 1150));
    return { immediate, afterOk, afterErr: window.__visible('kbPluginProgress'),
             text: window.__txt('kbPluginProgressText') };
  });
  ok('v0.12.13: success banner retires, failure reason persists',
     retire13.immediate === true && retire13.afterOk === false &&
     retire13.afterErr === true && /网络不可达/.test(retire13.text),
     JSON.stringify(retire13));

  const notice13 = await page.evaluate(() => {
    window.__qlDiag.taskProgress('globalTaskProgress', null);
    window.__qlDiag.persistNotice(true, '已保存');
    return window.__visible('globalTaskProgress');
  });
  ok('v0.12.13: a successful operation leaves NO permanent global banner',
     notice13 === false, JSON.stringify({ notice13: notice13 }));

  const coalesce13 = await page.evaluate(async () => {
    let reads = 0;
    const saved = window.QL.state;
    window.QL.state = function () { reads++; return saved.apply(this, arguments); };
    window.__qlDiag.scheduleRefresh(); window.__qlDiag.scheduleRefresh();
    window.__qlDiag.scheduleRefresh();
    await new Promise(r => setTimeout(r, 40));
    window.QL.state = saved;
    return reads;
  });
  ok('v0.12.13: a burst of refreshes collapses into ONE state() read',
     coalesce13 === 1, JSON.stringify({ coalesce13: coalesce13 }));

  const memo13 = await page.evaluate(() => {
    const kb = document.getElementById('kbList');
    const first = kb.firstElementChild;
    window.__qlDiag.render(); window.__qlDiag.render();
    return first === kb.firstElementChild;
  });
  ok('v0.12.13: identical state does NOT rebuild heavy list DOM',
     memo13 === true, JSON.stringify({ memo13: memo13 }));

  const zeroLayout13 = await page.evaluate(() => {
    // Static invariant is enforced by ui_contract §27; here we assert the
    // runtime helper is cheap to call repeatedly.
    const t0 = performance.now();
    for (let i = 0; i < 200; i++) { window.__qlDiag.surfaceVisible('kbPluginProgress'); }
    return performance.now() - t0;
  });
  ok('v0.12.13: 200 visibility probes stay under one frame budget',
     zeroLayout13 < 16, JSON.stringify({ ms: zeroLayout13 }));

  // ---- 4b. v0.12.15 F6: a dismissed rule draft must come back ----------
  const f6 = await page.evaluate(() => {
    window.__qlRefresh(JSON.stringify(Object.assign({}, window.__STATE, {
      ruleTypes: [
        { value: 'text_regex', label: '文本正则', hint: 'h' },
        { value: 'exact_text', label: '精确文本', hint: 'h' },
        { value: 'view_id', label: '控件 ID', hint: 'h' },
        { value: 'class_name', label: '控件类名', hint: 'h' },
        { value: 'package', label: '包名', hint: 'h' }
      ]
    })));
    document.getElementById('newRule').click();
    document.querySelector('[data-ruletype="exact_text"]').click();
    document.querySelector('[data-rulegroup="app"]').click();
    document.getElementById('qlRulePkg').value = 'com.tencent.mm';
    document.getElementById('qlRuleText').value = '^广告.*$';
    document.getElementById('qlRuleLabel').value = '底部广告';
    const typed = {
      type: document.querySelector('[data-ruletype].on').dataset.ruletype,
      group: document.querySelector('[data-rulegroup].on').dataset.rulegroup,
      pkg: document.getElementById('qlRulePkg').value,
      pattern: document.getElementById('qlRuleText').value,
      label: document.getElementById('qlRuleLabel').value
    };
    // Scrim tap = the path that used to discard everything.
    document.getElementById('scrim').click();
    const closed = !document.getElementById('sheet').classList.contains('show');
    document.getElementById('newRule').click();
    const back = {
      type: document.querySelector('[data-ruletype].on').dataset.ruletype,
      group: document.querySelector('[data-rulegroup].on').dataset.rulegroup,
      pkg: document.getElementById('qlRulePkg').value,
      pattern: document.getElementById('qlRuleText').value,
      label: document.getElementById('qlRuleLabel').value,
      pkgFieldShown: !document.getElementById('qlRulePkgField').hidden
    };
    document.getElementById('scrim').click();
    return { typed, closed, back };
  });
  ok('v0.12.15 F6: scrim dismiss keeps the rule draft',
     f6.closed && JSON.stringify(f6.typed) === JSON.stringify({
       type: f6.back.type, group: f6.back.group, pkg: f6.back.pkg,
       pattern: f6.back.pattern, label: f6.back.label
     }) && f6.back.type === 'exact_text' && f6.back.group === 'app' &&
     f6.back.pkg === 'com.tencent.mm' && f6.back.pattern === '^广告.*$' &&
     f6.back.label === '底部广告' && f6.back.pkgFieldShown,
     JSON.stringify(f6));

  // ---- 4c. v0.12.16 #2: a failed global banner must be dismissable -----
  const dismiss16 = await page.evaluate(() => {
    const box = document.getElementById('globalTaskProgress');
    const close = document.getElementById('globalTaskClose');
    if (!box || !close) return { hasClose: false };
    // Reproduce the exact state an actAsync FAILURE leaves behind: an
    // absolutely-positioned, err-classed banner covering the content.
    box.hidden = false;
    box.style.display = 'block';
    box.classList.add('err');
    const before = !box.hidden && box.classList.contains('err');
    const pointer = getComputedStyle(close).pointerEvents;
    close.click();                       // the path the user actually taps
    return { hasClose: true, before, pointer,
             hidden: box.hidden,
             after: box.hidden || getComputedStyle(box).display === 'none' };
  });
  ok('v0.12.16 #2: a failed 401 banner can actually be closed',
     dismiss16.hasClose && dismiss16.pointer === 'auto' &&
     dismiss16.before && dismiss16.after,
     JSON.stringify(dismiss16));

  // ---- 4d. v0.12.17: control VISIBILITY + one-action-one-popup ---------
  const vis17 = await page.evaluate(() => {
    const orig = window.QL.actAsync;
    // A successful /models reply. The harness's default returns no model
    // list, which would make "did not open the picker" vacuously true.
    window.QL.actAsync = function (n, p, id) {
      window.__ql_cb(id, JSON.stringify({
        ok: true, msg: '网关可达', models: ['model-a', 'model-b']
      }));
    };
    const sheet = document.getElementById('sheet');
    // v0.12.19 #1: the fixed bottom bar is GONE. 保存 is an inline .btnrow
    // inside the connection card, hidden until 测试连接 succeeds.
    const row = document.getElementById('saveRow');
    const btn = document.getElementById('saveEdit');
    const oldBar = document.getElementById('savebar');

    document.getElementById('openConn').click();   // enter detail editor
    const initial = {
      noFixedBar: oldBar === null,
      hidden: row.hidden,
      position: getComputedStyle(row).position,
      label: btn.textContent.trim(),
      w: Math.round(btn.getBoundingClientRect().width)
    };

    document.getElementById('testConn').click();  // 测试连接 (fake: success)
    const testOpened = sheet.classList.contains('show');
    const afterTest = {
      hidden: row.hidden,
      w: Math.round(btn.getBoundingClientRect().width),
      result: window.__txt('connResultT')
    };
    document.getElementById('scrim').click();     // reset any overlay

    document.getElementById('fetchModels').click(); // 获取列表
    const fetchOpened = sheet.classList.contains('show');
    const fetchTitle = document.getElementById('sheetTitle').textContent;
    document.getElementById('scrim').click();     // dismiss

    const afterClose = { hidden: row.hidden };
    document.getElementById('backBtn').click();   // leave editor
    const homeHidden = row.hidden;

    window.QL.actAsync = orig;
    return { initial, testOpened, afterTest, fetchOpened, fetchTitle,
             afterClose, homeHidden };
  });
  ok('v0.12.19 #1: no fixed bottom bar; inline 保存 is gated by a passing test',
     vis17.initial.noFixedBar && vis17.initial.hidden &&
     vis17.initial.position !== 'fixed' && vis17.initial.label === '保存' &&
     vis17.initial.w === 0 && !vis17.afterTest.hidden &&
     vis17.afterTest.w > 60 && /连接成功/.test(vis17.afterTest.result) &&
     // 获取列表 is also a passing test_connection, so 保存 remains visible.
     vis17.afterClose.hidden === false && vis17.homeHidden,
     JSON.stringify(vis17));
  ok('v0.12.17 #1: test connection must NOT open the model picker',
     !vis17.testOpened && vis17.fetchOpened &&
     /选择模型/.test(vis17.fetchTitle) && vis17.homeHidden,
     JSON.stringify(vis17));

  // ---- 4e. v0.12.18 analogue sweep ----------------------------------
  const sweep18 = await page.evaluate(() => {
    const out = {};

    // R1: native NEVER calls back. Jump the idle clock and fire the watchdog.
    try {
      const origQL = window.QL.actAsync;
      const origNow = Date.now;
      const origST = window.setTimeout;
      let t = origNow();
      const held = [];
      Date.now = () => t;
      window.setTimeout = (fn, ms) => {
        if (ms >= 30000) { held.push(fn); return 0; }
        return origST(fn, ms);
      };
      window.QL.actAsync = () => {};                 // simulate a lost callback
      document.getElementById('testConn').click();
      t += 200000;                                  // past ASYNC_IDLE_MS
      held.forEach(fn => { try { fn(); } catch (e) {} });
      window.setTimeout = origST;
      Date.now = origNow;
      window.QL.actAsync = origQL;
      const g = document.getElementById('globalTaskProgress');
      out.timeout = { cls: g.className,
                      text: window.__txt('globalTaskProgressText'),
                      shown: !g.hidden && getComputedStyle(g).display !== 'none' };
    } catch (e) { out.timeout = { error: String(e) }; }

    // R2: a persisted file result is replayed on the rebuilt page.
    try {
      window.__qlFileRecovery(JSON.stringify({ ok: true, name: 'recovered.xlsx',
        msg: '已解析' }));
      const k = document.getElementById('kbImportProgress');
      out.recovery = { shown: !k.hidden,
                       text: window.__txt('kbImportProgressText') };
    } catch (e) { out.recovery = { error: String(e) }; }

    // R3: drive the REAL err path (asyncEnd -> taskProgress) so the
    // dismiss listener is actually bound, then tap the failed strip.
    try {
      const orig = window.QL.actAsync;
      window.QL.actAsync = (n, p, id) => window.__ql_cb(id,
        JSON.stringify({ ok: false, msg: '测试失败原因' }));
      document.getElementById('kbPluginMain').click();
      window.QL.actAsync = orig;
      const k = document.getElementById('kbPluginProgress');
      const before = k.classList.contains('err') &&
                     getComputedStyle(k).display !== 'none';
      k.click();
      out.strip = { before, after: k.hidden ||
                    getComputedStyle(k).display === 'none' };
    } catch (e) { out.strip = { error: String(e) }; }

    // R9: leaving the detail editor hides the previous connection result.
    try {
      document.getElementById('openConn').click();
      const cr = document.getElementById('connResult');
      cr.hidden = false; cr.style.display = 'block';
      document.getElementById('backBtn').click();
      out.conn = { hidden: cr.hidden ||
                   getComputedStyle(cr).display === 'none' };
    } catch (e) { out.conn = { error: String(e) }; }

    // R8: the save toast is native's real message, not a hardcoded claim.
    try {
      const orig = window.QL.act;
      window.QL.act = (n, p) => n === 'config_save'
        ? JSON.stringify({ ok: true, msg: '已保存，配置已生效（真实消息）' })
        : orig(n, p);
      document.getElementById('openConn').click();
      document.getElementById('saveEdit').click();
      out.toast = { text: window.__txt('toast') };
      window.QL.act = orig;
      document.getElementById('backBtn').click();
    } catch (e) { out.toast = { error: String(e) }; }
    return out;
  });
  ok('v0.12.18 R1: a lost native callback ends as an ERROR, not a stuck bar',
     /err/.test(sweep18.timeout.cls || '') &&
     /超时/.test(sweep18.timeout.text || '') && sweep18.timeout.shown,
     JSON.stringify(sweep18.timeout));
  ok('v0.12.18 R2: replayed file result is visible',
     sweep18.recovery.shown && /recovered\.xlsx/.test(sweep18.recovery.text || ''),
     JSON.stringify(sweep18.recovery));
  ok('v0.12.18 R3: page-level failure strip can be dismissed',
     sweep18.strip.before && sweep18.strip.after, JSON.stringify(sweep18.strip));
  ok('v0.12.18 R9: stale connection result is hidden',
     sweep18.conn.hidden === true, JSON.stringify(sweep18.conn));
  ok('v0.12.18 R8: save toast uses the native message',
     /真实消息/.test(sweep18.toast.text || ''), JSON.stringify(sweep18.toast));

  // ---- 4f. v0.12.19: test OK -> save -> service strip turns 生效中 ----
  const v19 = await page.evaluate(() => {
    const row = document.getElementById('saveRow');
    const out = {};
    // Start from a CONFIGURED but UNVERIFIED state (the exact complaint).
    window.__fresh({
      configComplete: true, connOk: false,
      active: { id: 'p1', name: '默认配置', baseUrl: 'https://api.deepseek.com/v1',
                model: 'deepseek-chat', active: true },
      configs: [{ id: 'p1', name: '默认配置',
                  baseUrl: 'https://api.deepseek.com/v1',
                  model: 'deepseek-chat', active: true }]
    });
    out.before = window.__txt('modelPill');

    document.getElementById('openConn').click();
    out.gateBeforeTest = row.hidden;

    // A SUCCESSFUL 测试连接 must reveal the inline 保存 button.
    const origAsync = window.QL.actAsync;
    window.__asyncCalls = [];
    window.QL.actAsync = (n, p, id) => {
      window.__asyncCalls.push({ n: n, p: JSON.parse(p || '{}') });
      window.__ql_cb(id, JSON.stringify({
        ok: true, msg: '当前表单可连通；点「保存」后生效' }));
    };
    document.getElementById('testConn').click();
    out.gateAfterTest = !row.hidden;
    out.probeId = (window.__asyncCalls.filter(
      a => a.n === 'test_connection').slice(-1)[0] || {}).p;

    // Editing the form must retract the button (stale test protection).
    const f = document.getElementById('fUrl');
    f.value = f.value + '?edited';
    f.dispatchEvent(new Event('input', { bubbles: true }));
    out.gateAfterEdit = row.hidden;

    // Test again, then save. The fake native bridge flips connOk exactly as
    // ConnTrust.adopt() does, so refresh() must repaint the service strip.
    document.getElementById('testConn').click();
    const origAct = window.QL.act;
    window.QL.act = (n, p) => {
      if (n === 'config_save') {
        window.__STATE.connOk = true;
        window.__STATE.configComplete = true;
        return JSON.stringify({ ok: true, msg: '已保存，配置已生效' });
      }
      return origAct(n, p);
    };
    document.getElementById('saveEdit').click();
    out.after = window.__txt('modelPill');
    out.detailAfter = window.__txt('detailPill');
    out.toast = window.__txt('toast');
    out.gateAfterSave = row.hidden;
    window.QL.act = origAct;
    window.QL.actAsync = origAsync;
    return out;
  });
  ok('v0.12.19 #1: inline save gate',
     v19.gateBeforeTest === true && v19.gateAfterTest === true &&
     v19.gateAfterEdit === true && v19.gateAfterSave === true &&
     v19.probeId && typeof v19.probeId.id === 'string' && v19.probeId.id.length > 0,
     JSON.stringify(v19));
  ok('v0.12.19 #2: save turns the service strip green',
     /待验证|未配置/.test(v19.before) && /生效中/.test(v19.after) &&
     /生效中/.test(v19.detailAfter) && /已保存/.test(v19.toast),
     JSON.stringify(v19));

  // ---- 4g. v0.12.20: COMPLETE user-visible sequences -----------------
  const s20 = await page.evaluate(() => {
    const out = {};
    const origAct = window.QL.act;
    const origAsync = window.QL.actAsync;
    const row = () => document.getElementById('saveRow');
    const pill = () => window.__txt('modelPill');
    const baseCfg = {
      configComplete: true, connOk: false,
      active: { id: 'p1', name: '默认配置', baseUrl: 'https://api.x/v1',
                model: 'model-a', active: true },
      configs: [{ id: 'p1', name: '默认配置', baseUrl: 'https://api.x/v1',
                  model: 'model-a', active: true },
                { id: 'p2', name: '本地', baseUrl: 'http://192.168.1.8:11434',
                  model: 'qwen', active: false }]
    };

    // (a) a FAILED test must never reveal 保存.
    window.__fresh(Object.assign({}, baseCfg));
    document.getElementById('openConn').click();
    window.QL.actAsync = (n, p, id) => window.__ql_cb(id,
      JSON.stringify({ ok: false, msg: 'HTTP 401' }));
    document.getElementById('testConn').click();
    out.failGate = row().hidden;
    out.failResult = window.__txt('connResultT');

    // (b) S4: a successful test opens the gate; picking a model from the
    // REAL sheet option must retract it through the shared input path.
    window.QL.actAsync = (n, p, id) => window.__ql_cb(id,
      JSON.stringify({ ok: true, msg: '网关可达',
                       models: ['model-a', 'model-b'] }));
    document.getElementById('testConn').click();
    out.beforePick = !row().hidden;
    document.getElementById('fetchModels').click();
    const opt = document.querySelector('#sheetOpts .opt3[data-val="model-b"]');
    if (opt) { opt.click(); }
    out.afterPick = row().hidden;
    out.pickToast = window.__txt('toast');
    document.getElementById('scrim').click();
    window.QL.actAsync = origAsync;

    // (c) S3/native: saving WITHOUT any test stays 待验证 (no lying strip).
    window.__fresh(Object.assign({}, baseCfg));
    document.getElementById('openConn').click();
    window.QL.act = (n, p) => n === 'config_save'
      ? JSON.stringify({ ok: true, msg: '已保存' }) : origAct(n, p);
    document.getElementById('saveEdit').click();
    out.noTestPill = pill();
    out.noTestToast = window.__txt('toast');

    // (d) S3: saving an UNCHANGED, already-verified profile keeps 生效中.
    // The fake native bridge mirrors ConnTrust.resolveTrust(empty probe,
    // wasOk=true, same key) => true. The point of this case is that the JS
    // refresh() actually repaints the service strip in the SAME frame.
    window.__fresh(Object.assign({}, baseCfg, { connOk: true }));
    window.QL.act = (n, p) => n === 'config_save'
      ? JSON.stringify({ ok: true, msg: '已保存，配置已生效' }) : origAct(n, p);
    document.getElementById('openConn').click();
    document.getElementById('saveEdit').click();
    out.unchangedPill = pill();
    out.unchangedToast = window.__txt('toast');

    // (e) switching the active profile must refresh the service strip.
    window.__fresh(Object.assign({}, baseCfg, { connOk: true }));
    window.QL.act = (n, p) => {
      if (n === 'config_active') {
        window.__STATE.active = { id: 'p2', name: '本地',
          baseUrl: 'http://192.168.1.8:11434', model: 'qwen', active: true };
        window.__STATE.connOk = false;
        return JSON.stringify({ ok: true, msg: '' });
      }
      return origAct(n, p);
    };
    const radio = document.querySelector('[data-activate="p2"]');
    if (radio) { radio.click(); }
    out.afterSwitch = pill();
    window.QL.act = origAct;
    return out;
  });
  ok('v0.12.20 S9: a failed test never reveals 保存',
     s20.failGate === true && /失败|获取失败/.test(s20.failResult),
     JSON.stringify({ gate: s20.failGate, result: s20.failResult }));
  ok('v0.12.20 S4: picking a model retracts 保存',
     s20.beforePick === true && s20.afterPick === true &&
     /重新测试连接/.test(s20.pickToast), JSON.stringify(s20));
  ok('v0.12.20 S3: saving without a test stays 待验证',
     /待验证/.test(s20.noTestPill) && /已保存/.test(s20.noTestToast),
     JSON.stringify({ pill: s20.noTestPill, toast: s20.noTestToast }));
  ok('v0.12.20 S3: an unchanged save keeps 生效中',
     /生效中/.test(s20.unchangedPill) && /已保存/.test(s20.unchangedToast),
     JSON.stringify({ pill: s20.unchangedPill, toast: s20.unchangedToast }));
  ok('v0.12.20 S9: switching profile refreshes the service strip',
     /待验证/.test(s20.afterSwitch), JSON.stringify({ pill: s20.afterSwitch }));

  // ---- 4h. v0.12.21: a DISABLED library stays disabled -----------------
  const k21 = await page.evaluate(() => {
    const orig = window.QL.act;
    const out = {};

    // ---- K3: editing a disabled library must NOT silently re-enable it.
    window.__fresh({
      kb: { count: 1, enabled: 0, chunks: 0 },
      knowledgeList: [{ id: 7, name: '术语表', packages: '', chars: 120,
                        enabled: false }]
    });
    window.__acts = [];
    window.QL.act = (n, p) => {
      const pl = JSON.parse(p || '{}');
      (window.__acts = window.__acts || []).push({ n: n, p: pl });
      if (n === 'kb_get') return JSON.stringify({ ok: true, entry: {
        id: 7, name: '术语表', packages: '', enabled: false,
        content: '预览正文', hasFullText: false, fullChars: 120,
        previewTruncated: false } });
      return JSON.stringify({ ok: true, msg: 'ok' });
    };
    document.querySelector('[data-sub="knowledge"]').click();
    const row = document.querySelector('#kbList [data-kbid="7"]');
    if (row) row.click();
    const edit = document.querySelector('#sheetOpts .opt3[data-val="edit"]');
    if (edit) edit.click();
    out.hiddenEnabled = (document.getElementById('kbFEnabled') || {}).value;
    const save = document.querySelector('#sheetOpts [data-kb-save]');
    if (save) save.click();
    const saves = window.__acts.filter(a => a.n === 'kb_update');
    out.savedEnabled = saves.length ? saves[0].p.enabled : 'NO_SAVE';

    // ---- K5: toggling updates both the visible switch and the chunk count.
    window.__fresh({
      kb: { count: 1, enabled: 1, chunks: 2 },
      knowledgeList: [{ id: 7, name: '术语表', packages: '', chars: 120,
                        enabled: true }]
    });
    window.__acts = [];
    window.QL.act = (n, p) => {
      const pl = JSON.parse(p || '{}');
      window.__acts.push({ n: n, p: pl });
      if (n === 'kb_toggle') {
        // Mirror what native does: the async rebuild drops the chunks.
        window.__STATE.kb = { count: 1, enabled: 0, chunks: 0 };
        window.__STATE.knowledgeList = [{ id: 7, name: '术语表',
          packages: '', chars: 120, enabled: false }];
        return JSON.stringify({ ok: true, msg: '' });
      }
      return orig(n, p);
    };
    document.querySelector('[data-sub="knowledge"]').click();
    out.countBefore = window.__txt('kbOverviewCount');
    const sw = document.querySelector('#kbList [data-sw="kb:7"]');
    if (sw) sw.click();
    out.countAfter = window.__txt('kbOverviewCount');
    const sw2 = document.querySelector('#kbList [data-sw="kb:7"]');
    out.switchOff = !!sw2 && !sw2.classList.contains('on');
    out.toggleSent = window.__acts.some(a => a.n === 'kb_toggle');
    window.QL.act = orig;
    return out;
  });
  ok('v0.12.21 K3: editing a disabled library keeps it disabled',
     k21.hiddenEnabled === '0' && k21.savedEnabled === false,
     JSON.stringify({ hidden: k21.hiddenEnabled, saved: k21.savedEnabled }));
  ok('v0.12.21 K5: toggling a library updates the chunk count',
     /2 片段/.test(k21.countBefore) && /0 片段/.test(k21.countAfter) &&
     k21.switchOff && k21.toggleSent, JSON.stringify(k21));

  // ---- 4i. v0.12.22: filter-switch analogues G1..G3 --------------------
  const g22 = await page.evaluate(() => {
    const orig = window.QL.act;
    const out = {};

    // ---- G2: master switch OFF -> honest counts in nav row + group title.
    window.__fresh({ filterEnabled: false, rules: { count: 2, enabled: 2 },
      suggestions: [], rulesList: [
        { id: 'r1', type: 'text_regex', typeLabel: '文本正则', scopePkg: '',
          pattern: '^广告.*$', label: '^广告.*$', enabled: true },
        { id: 'r2', type: 'exact_text', typeLabel: '精确文本',
          scopePkg: 'com.tencent.mm', pattern: '升级', label: '升级', enabled: false }
      ] });
    document.querySelector('[data-sub="filter"]').click();
    out.nav = window.__txt('ruleNavDesc');
    out.group = window.__txt('ruleCount');

    // ---- G1 + G3: a DISABLED rule must no longer suppress its suggestion,
    // and accept must forward the native message (added / re-enabled / refused).
    window.__fresh({ filterEnabled: true, rules: { count: 1, enabled: 0 },
      rulesList: [
        { id: 'r1', type: 'exact_text', typeLabel: '精确文本', scopePkg: '',
          pattern: '首页', label: '首页', enabled: false }
      ],
      suggestions: [{ id: 'com.foo|id:btn_home', pattern: '首页',
        typeLabel: '精确文本', reason: '在 3 次读屏里内容始终是「首页」' }] });
    window.__acts = [];
    window.QL.act = (n, p) => {
      const pl = JSON.parse(p || '{}');
      (window.__acts = window.__acts || []).push({ n: n, p: pl });
      if (n === 'rule_accept') return JSON.stringify({ ok: true, msg: '已启用已有规则' });
      return orig(n, p);
    };
    document.querySelector('[data-sub="filter"]').click();
    out.suggestVisible = !document.getElementById('suggestCard').hidden;
    const btn = document.getElementById('acceptSuggest');
    if (btn) btn.click();
    out.acceptSent = window.__acts.some(a => a.n === 'rule_accept' &&
      a.p.id === 'com.foo|id:btn_home');
    out.toast = window.__txt('toast');
    window.QL.act = orig;
    return out;
  });
  ok('v0.12.22 G2: counts say 已暂停 when the master switch is off',
     /已暂停/.test(g22.nav) && /读屏过滤已关闭/.test(g22.group),
     JSON.stringify({ nav: g22.nav, group: g22.group }));
  ok('v0.12.22 G1: a disabled rule no longer suppresses the suggestion',
     g22.suggestVisible && g22.acceptSent, JSON.stringify(g22));
  ok('v0.12.22 G3: accept forwards the native message',
     g22.toast === '已启用已有规则', JSON.stringify(g22));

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
