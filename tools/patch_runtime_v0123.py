#!/usr/bin/env python3
"""Extend webui_runtime_check.js with the v0.12.3 real-device regressions."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "tools", "webui_runtime_check.js")


def main():
    s = open(P, encoding="utf-8").read()

    def rep(a, b, label, count=1):
        nonlocal s
        n = s.count(a)
        if n < count:
            raise SystemExit("PATCH_MISSING %s (found %d)" % (label, n))
        s = s.replace(a, b, count)

    # ---- mock state: new fields + honest accent label ----------------------
    rep("""    version: '0.12.1', appearance: 'system', effectiveDark: false,
    accent: 'wallpaper', accentLabel: '跟随壁纸', shapeLabel: '圆形',""",
        """    version: '0.12.3', appearance: 'system', effectiveDark: false,
    accent: 'wallpaper', accentLabel: '跟随主题', shapeLabel: '圆形',
    configComplete: false, connOk: false, connTested: false,""", "mock state fields")

    # ---- mock QL: record calls, mutate state, async plugin install ---------
    rep("""    window.QL = {
      state: () => JSON.stringify(window.__STATE),
      act: () => JSON.stringify({ ok: true, msg: 'ok' }),
      actAsync: (n, p, id) => window.__ql_cb(id, JSON.stringify({ ok: true, msg: 'ok' })),
      log: (m) => { (window.__logs = window.__logs || []).push(m); }
    };""",
        """    window.QL = {
      state: () => JSON.stringify(window.__STATE),
      act: (n, p) => {
        const pl = JSON.parse(p || '{}');
        (window.__acts = window.__acts || []).push({ n, p: pl });
        if (n === 'accent' && pl.value) window.__STATE.accentLabel = pl.value;
        if (n === 'alpha' && pl.value) window.__STATE.alpha = pl.value;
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
    };""", "mock QL")

    marker = "  // ---- 5. no runtime errors"
    if marker not in s:
        raise SystemExit("PATCH_MISSING runtime marker")
    block = r'''  // ---- 4d. v0.12.3 REAL-DEVICE REGRESSIONS ------------------------------
  // Everything below is measured on the SHIPPED asset in real Chromium:
  // visibility, computed styles, DOM text and the actual QL bridge calls.
  await page.evaluate(() => {
    window.__fresh = (o) => { window.__STATE = Object.assign({
      version: '0.12.3', appearance: 'system', effectiveDark: false,
      accent: 'wallpaper', accentLabel: '跟随主题', shapeLabel: '圆形',
      alpha: 217, autoDismiss: 20, triggerSize: 56, timeout: 30,
      enabled: true, knowledgeEnabled: true, filterEnabled: true,
      floatingTrigger: true, volumeTrigger: true, a11y: true, overlay: true,
      configComplete: false, connOk: false, connTested: false,
      engine: { ready: false, docs: 0, terms: 0, restored: false, message: '' },
      kb: { count: 0, enabled: 0, chunks: 0 }, knowledgeList: [],
      rules: { count: 0, enabled: 0 }, rulesList: [],
      history: { count: 0 }, historyList: [],
      plugin: { installed: false, version: '', enabled: false },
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
  ok('tab click applies a real CSS animation class',
     /ql-swipe-(next|prev)/.test(anim.cls) &&
     /ql-swipe-(next|prev)/.test(anim.name), JSON.stringify(anim));
  const keyframes = await page.evaluate(() => {
    let found = false;
    for (const ss of document.styleSheets) {
      try {
        for (const r of ss.cssRules) {
          if (r.type === CSSRule.KEYFRAMES_RULE && /ql-swipe/.test(r.name)) found = true;
        }
      } catch (e) {}
    }
    return found;
  });
  ok('keyframes exist in CSS (works without Element.animate)', keyframes, String(keyframes));

  // --- E. ACCENT CHIPS: every label maps to a native mode -----------------
  const accents = await page.evaluate(() => {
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
     accents.out[accents.out.length - 1].on === true, JSON.stringify(accents.out));

  // --- F. PREVIEW reflects size / shape / colour / opacity ----------------
  await page.evaluate(() => window.__fresh({
    configComplete: true, connOk: true, triggerSize: 64, shapeLabel: '圆角方形',
    accentLabel: '青绿', alpha: 128
  }));
  const pv = await page.evaluate(() => {
    const t = document.querySelector('.stage .trigger');
    const a = document.querySelector('.stage .answer');
    const cs = getComputedStyle(t);
    return {
      w: Math.round(parseFloat(cs.width)), h: Math.round(parseFloat(cs.height)),
      radius: cs.borderRadius, bg: cs.backgroundColor,
      answerOpacity: getComputedStyle(a).opacity,
      curSize: window.__txt('sizeCur'), alphaLabel: window.__txt('alphaLabel')
    };
  });
  ok('preview trigger follows size / shape / colour',
     pv.w === 64 && pv.h === 64 && parseFloat(pv.radius) >= 10 &&
     pv.bg === 'rgb(44, 140, 122)', JSON.stringify(pv));
  ok('preview answer card follows opacity (trigger stays opaque)',
     Math.abs(parseFloat(pv.answerOpacity) - 128 / 255) < 0.03 &&
     pv.curSize === '64 dp' && pv.alphaLabel === '50%', JSON.stringify(pv));

  // Live slider preview + explicit apply button.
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
     apply.acts.includes('apply_appearance'), JSON.stringify(apply.acts));

  // --- G. PLUGIN INSTALL: visible progress, no silent failure -------------
  const plug = await page.evaluate(async () => {
    window.__fresh({});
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
     plug.during.progressVisible && /正在下载/.test(plug.during.text) &&
     /安装中/.test(plug.during.button) && plug.during.disabled === true,
     JSON.stringify(plug.during));
  ok('install result stays ON SCREEN and re-enables the button',
     /完成/.test(plug.after.text) && /ok/.test(plug.after.cls) &&
     plug.after.disabled === false, JSON.stringify(plug.after));

  const plugFail = await page.evaluate(async () => {
    window.__fresh({});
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

'''
    s = s.replace(marker, block + marker, 1)
    open(P, "w", encoding="utf-8").write(s)
    print("PATCH_RUNTIME_OK bytes=%d" % len(s.encode()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
