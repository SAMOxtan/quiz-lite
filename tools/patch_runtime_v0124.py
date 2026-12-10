#!/usr/bin/env python3
"""Add v0.12.4 runtime regressions to webui_runtime_check.js (idempotent)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "tools", "webui_runtime_check.js")


def main():
    s = open(P, encoding="utf-8").read()
    if "v0.12.4 POST-MORTEM REGRESSIONS" in s:
        print("runtime v0.12.4 already patched")
        return 0

    # mock state needs hasApiKey so the key placeholder branch is exercised
    a = """    configComplete: false, connOk: false, connTested: false,"""
    b = """    configComplete: false, connOk: false, connTested: false, hasApiKey: false,"""
    if a not in s:
        raise SystemExit("PATCH_MISSING mock state header")
    s = s.replace(a, b, 1)
    a2 = """      configComplete: false, connOk: false, connTested: false,
      engine:"""
    b2 = """      configComplete: false, connOk: false, connTested: false, hasApiKey: false,
      engine:"""
    if a2 not in s:
        raise SystemExit("PATCH_MISSING __fresh header")
    s = s.replace(a2, b2, 1)

    marker = "  // ---- 5. no runtime errors"
    if marker not in s:
        raise SystemExit("PATCH_MISSING runtime marker")
    block = r'''  // ---- 4e. v0.12.4 POST-MORTEM REGRESSIONS ------------------------------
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

'''
    s = s.replace(marker, block + marker, 1)
    open(P, "w", encoding="utf-8").write(s)
    print("PATCH_RUNTIME_V0124_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
