/* ==========================================================================
   QuizLite WebUI bridge (v5 DOM, real native state)
   --------------------------------------------------------------------------
   design/ui-v5.html is the single source of truth: its <style> and <body>
   are shipped byte-identical (verified by tools/ui_contract.py). Only the
   prototype's self-contained DEMO script is replaced by this behaviour layer.

   Native injects "QL":
     String state()
     String act(String name, String payloadJson)
     void   actAsync(String name, String payloadJson, String cbId)
     void   log(String msg)
   Async results arrive at window.__ql_cb(cbId, json).
   ========================================================================== */
(function () {
  'use strict';
  /* v0.12.5 — researched animation practice (web.dev / MDN):
     animate ONLY transform+opacity, transitions (retargetable) instead of
     restarting keyframes, will-change only during the animation, no forced
     synchronous layout, prefers-reduced-motion degradation. */

  var $ = function (s) { return document.querySelector(s); };
  var $$ = function (s) { return Array.prototype.slice.call(document.querySelectorAll(s)); };
  var byId = function (id) { return document.getElementById(id); };
  var S = null;
  var view = 'answer', sub = 'knowledge', lastHome = 'answer';
  var kbFilter = 'all', ruleFilter = 'all', histFilter = 'all';
  /* F6: dismissing the rule sheet by tapping the scrim / Back / Esc used to
     throw away everything typed. Keep a draft across ANY dismiss path. */
  var ruleDraft = null;
  var seq = 0, pending = {}, dlgOk = null, sheetPick = null, editingId = null;
  /* v0.12.18 R1: EVERY async call owns an idle watchdog. The old code
     declared `asyncTimer` and only ever called clearTimeout() on it -- it was
     NEVER assigned, so a native callback that never arrived (hanging download,
     lost SAF result, process recycled) left a permanent "进行中" strip AND a
     leaked pending[id]. Progress events renew the idle clock. */
  var ASYNC_IDLE_MS = 120000;
  function armPending(id, cb, firstMs) {
    var entry = {
      cb: cb || function (r) { toast(r.msg || '完成'); },
      timer: null, last: Date.now(), isFile: false
    };
    var watchdog = function () {
      if (pending[id] !== entry) { return; }
      if (Date.now() - entry.last < ASYNC_IDLE_MS) {
        entry.timer = setTimeout(watchdog, 30000);
        return;
      }
      delete pending[id];
      var msg = '操作超时，请重试或检查网络';
      // Be honest: a hung task is an ERROR, never a fake 100%.
      taskProgress('globalTaskProgress', {
        state: 'err', label: msg, detail: '任务未在时限内返回结果'
      });
      entry.cb({ ok: false, msg: msg });
    };
    entry.timer = setTimeout(watchdog, firstMs || ASYNC_IDLE_MS);
    pending[id] = entry;
    return entry;
  }
  function disarmPending(id) {
    var e = pending[id];
    delete pending[id];
    if (e && e.timer) { clearTimeout(e.timer); }
    return e || null;
  }
  function renewPending() {
    Object.keys(pending).forEach(function (k) {
      if (pending[k]) { pending[k].last = Date.now(); }
    });
  }
  // v0.12.8 analogue sweep: a late "__progress" event must never overwrite
  // the final ok/err result of an install that has already finished.
  var installRunning = false;

  // ---------------------------------------------------------------- helpers
  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  // v0.12.0 regression: every view/subpage/detail block carries the HTML
  // `hidden` ATTRIBUTE. Setting style.display='' does NOT clear it, so the UA
  // rule [hidden]{display:none} kept the data/appearance/sub pages invisible.
  // .backbar additionally uses a `.show` class (none -> flex), not inline CSS.
  function show(el, on) {
    if (!el) { return; }
    el.hidden = !on;
    el.style.display = on ? '' : 'none';
    el.dataset.visible = on ? '1' : '';
    // .backbar, .scrim, .sheet and .dialog are all CSS state-driven
    // (display/transform/opacity + `.show`), not attribute-driven.
    if (el.classList.contains('backbar') || el.classList.contains('scrim') ||
        el.classList.contains('sheet') || el.classList.contains('dialog')) {
      el.classList.toggle('show', !!on);
    }
  }
  function setText(id, txt) {
    var e = byId(id); if (e) { e.textContent = txt; }
  }
  function qlUse(id) {
    return '<svg class="i" viewBox="0 0 24 24" aria-hidden="true">' +
      '<use href="#i-' + id + '"></use></svg>';
  }
  function parse(json, fallback) {
    try { return JSON.parse(json); } catch (e) { return fallback || { ok: false, msg: '桥返回解析失败' }; }
  }
  function toast(msg) {
    var t = byId('toast');
    if (!t) { return; }
    t.textContent = msg; t.classList.add('on');
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { t.classList.remove('on'); }, 2200);
  }
  function act(name, payload) {
    if (!window.QL) { return { ok: false, msg: '原生桥未就绪' }; }
    try { return parse(QL.act(name, JSON.stringify(payload || {})), { ok: false, msg: '空响应' }); }
    catch (e) { return { ok: false, msg: String(e) }; }
  }
  function actAsync(name, payload, cb) {
    var id = 'cb' + (++seq);
    armPending(id, cb);
    if (window.QL) { QL.actAsync(name, JSON.stringify(payload || {}), id); }
    else { window.__ql_cb(id, JSON.stringify({ ok: false, msg: '原生桥未就绪' })); }
  }
  window.__ql_cb = function (id, json) {
    // v0.12.13: the background index rebuild reports its REAL result here.
    // Previously it ran silently, so the on-screen chunk count never changed
    // and the user had to press "重建索引" manually just to see a number.
    // Update only the numbers, never a full refresh (INP: minimise DOM scope).
    if (id === '__index') {
      var ix = parse(json, {});
      if (S && S.engine) {
        S.engine.indexing = !!ix.indexing;
        if (ix.chunks != null) {
          S.engine.docs = ix.chunks;
          S.engine.ready = true;
          if (S.kb) { S.kb.chunks = ix.chunks; }
        }
      }
      if (typeof renderCounts === 'function') { renderCounts(); }
      if (ix.ok === false) { toast(ix.msg || '索引重建失败'); }
      return;
    }
    // v0.12.6 task progress: the native download emits a stream of
    // "__progress" events on the SAME bridge channel. pct<0 means the
    // server did not send Content-Length -> indeterminate bar.
    if (id === '__progress') {
      // A real byte-progress event means the task IS still alive; renew the
      // idle watchdog so a slow 9 MB download is not declared timed out.
      renewPending();
      if (!installRunning) { return; }
      var q = parse(json, {});
      taskProgress('kbPluginProgress', {
        label: q.stage || '正在安装增强解析插件',
        pct: (q.pct == null || q.pct < 0) ? null : q.pct,
        detail: q.detail || ''
      });
      return;
    }
    var entry = disarmPending(id);
    var r = parse(json, { ok: false, msg: '空响应' });
    // R2: a file result is ALSO persisted natively. Once the live callback
    // consumed it, clear the recovery copy so a later page rebuild does not
    // replay a stale result.
    if (entry && entry.isFile && window.QL) {
      try { QL.act('file_recovery_clear', '{}'); } catch (e) {}
    }
    if (entry) { entry.cb(r); } else { toast(r.msg || '完成'); }
  };
  window.__qlApplyTheme = function (dark) {
    document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
    if (S) { S.effectiveDark = !!dark; }
  };
  window.__qlRefresh = function (json) { S = parse(json, S); render(); };
  /* R2: SAF returns to an Activity, not to a WebView. If the process was
     recycled while the system picker was open, the JS `pending` map is gone;
     native persists the result and state() carries it back on the next load.
     We do NOT silently re-import: show an actionable strip and ask the user
     to pick again, so no half-parsed document ever reaches the KB. */
  window.__qlFileRecovery = function (json) {
    var r = parse(json, {});
    taskProgress('kbImportProgress', {
      state: r.ok ? 'ok' : 'err',
      label: r.ok ? ('上次文件已解析：' + cleanName(r.name))
                  : (r.msg || '上次文件处理未完成'),
      detail: r.ok ? '页面曾中断，请重新选择该文件并核对后保存'
                   : '操作未完成，请重新选择文件'
    });
    if (window.QL) { try { QL.act('file_recovery_clear', '{}'); } catch (e) {} }
  };
  /* ONE dismissal path for the system back key AND the Escape key.
     Priority: an open overlay > a detail/sub page > "let the Activity finish".
     The old code closed the overlay but returned '0', so pressing BACK with a
     dropdown open EXITED THE APP instead of just dismissing it -- the same
     "close path not unified" root cause as the scrim bug. */
  function dismissOrBack() {
    if (overlaysOpen()) { closeOverlays(); return '1'; }
    if (view === 'detail' || view === 'sub') { goBack(); return '1'; }
    return '0';
  }
  window.__qlBack = function () { return dismissOrBack(); };
  // Diagnostic surface for the automated browser checks. Pure function
  // references only; no internal state is exposed. Keeps the performance
  // invariants measurable without duplicating UI flows in the harness.
  window.__qlDiag = {
    taskProgress: taskProgress, persistNotice: persistNotice,
    scheduleRefresh: scheduleRefresh, render: render,
    surfaceVisible: surfaceVisible
  };
  function refresh() { if (window.QL) { S = parse(QL.state(), S); render(); } }
  // INP: coalesce bursts of refreshes (slider / chip / switch) into ONE
  // state() call and ONE render per frame.
  var refreshQueued = false;
  function scheduleRefresh() {
    if (refreshQueued) { return; }
    refreshQueued = true;
    (window.requestAnimationFrame || function (f) { setTimeout(f, 16); })(function () {
      refreshQueued = false; refresh();
    });
  }
  var renderSig = {};
  function changed(key, value) {
    var v = JSON.stringify(value === undefined ? null : value);
    if (renderSig[key] === v) { return false; }
    renderSig[key] = v; return true;
  }
  /* The knowledge subpage already has its own in-card progress surfaces.
     Everywhere else the ONLY visible status surface is the global bar, so an
     async result must never be written into a DOM node the user cannot see. */
  function globalWanted() {
    if (view === 'sub' && sub === 'knowledge') return false;
    // Even on other pages, never duplicate a surface that is already on screen.
    return !surfaceVisible('kbPluginProgress');
  }
  function mirrorTask(opt) {
    taskProgress('kbPluginProgress', opt);
    taskProgress('globalTaskProgress', globalWanted() ? opt : null);
  }
  function persistNotice(ok, msg) {
    // v0.12.13: success no longer leaves a permanent "已完成" banner.
    // Only failures need a persistent, actionable surface.
    if (ok) { toast(msg || '已完成'); return; }
    taskProgress('globalTaskProgress', {
      state: 'err', label: msg || '操作失败',
      detail: '操作未完成，请检查后重试'
    });
  }
  function cleanName(x) {
    var t = String(x == null ? '' : x)
      .replace(/[\u0000-\u001F\u007F-\u009F\uFFFD\uFEFF]/g, '').trim();
    return t.slice(0, 120) || '导入的资料';
  }
  function surfaceVisible(id) {
    // v0.12.13 INP: a geometry read here used to force a synchronous layout
    // on EVERY showView / asyncBegin. show() already maintains hidden and
    // style.display, so this is a cheap property read with no layout flush.
    var e = byId(id);
    // Zero-layout: `show()` maintains hidden + style.display. An ancestor
    // view can be hidden without this node's own styles changing, so walk up
    // the (short) parent chain -- property reads only, no layout flush.
    if (!e || e.hidden || e.style.display === 'none') { return false; }
    var p = e.parentElement;
    while (p) {
      if (p.hidden || p.style.display === 'none') { return false; }
      p = p.parentElement;
    }
    return true;
  }

  // ---------------------------------------------------------------- views
  var HOME = { answer: 'view-answer', data: 'view-data', appearance: 'view-appearance' };
  var SUBS = { knowledge: 'sub-knowledge', filter: 'sub-filter', history: 'sub-history' };
  var TITLES = { knowledge: '知识库', filter: '读屏过滤规则', history: '历史问答' };

  function showView(v, swipeDir) {
    view = v;
    var isHome = !!HOME[v];
    // The segmented tab bar belongs to the three HOME views ONLY. Detail and
    // sub pages get the back bar instead; leaving #homeViews visible was the
    // "model settings page still has tabs" regression.
    show(byId('homeViews'), isHome);
    ['view-answer', 'view-data', 'view-appearance', 'detailView', 'subView'].forEach(function (id) {
      show(byId(id), false);
    });
    if (HOME[v]) {
      show(byId(HOME[v]), true); lastHome = v; show(byId('backbar'), false);
    } else if (v === 'detail') {
      show(byId('detailView'), true); show(byId('backbar'), true);
      byId('detailTitle').textContent = '连接设置';
    } else if (v === 'sub') {
      show(byId('subView'), true); show(byId('backbar'), true);
      byId('detailTitle').textContent = TITLES[sub] || '';
      Object.keys(SUBS).forEach(function (k) { show(byId(SUBS[k]), k === sub); });
    }
    $$('#seg [data-view]').forEach(function (b) {
      b.classList.toggle('on', b.dataset.view === (HOME[v] ? v : lastHome));
    });
    // v0.12.19 #1: there is NO fixed bottom bar. The inline 保存 row belongs
    // to the connection card and is gated by a SUCCESSFUL test, so every
    // page transition (including entering the editor) starts with it hidden.
    show(byId('saveRow'), false);
    // R9: a previous "HTTP 401 / 网关可达" result must not greet the user on
    // a different configuration or after returning to a home tab.
    show(byId('connResult'), false);
    var sc = byId('scroll'); if (sc) { sc.scrollTop = 0; }
    updateSegIndicator(v);
    if (HOME[v]) { animateViewTransition(byId(HOME[v]), swipeDir || 0); }
    // Never show the SAME status twice on the knowledge page.
    if (!globalWanted()) { taskProgress('globalTaskProgress', null); }
  }
  function openSub(name) { sub = name; showView('sub'); render(); }
  function openDetail(id) {
    editingId = id || S.active.id;
    var c = null;
    (S.configs || []).forEach(function (x) { if (x.id === editingId) c = x; });
    fillForm(c || S.active);
    show(byId('connResult'), false);
    showView('detail'); renderProfiles();
  }
  function goBack() { showView(lastHome); }

  // ---------------------------------------------------------------- overlays
  function openSheet(title, html, onPick, cap) {
    // F6: mark which sheet is a form so closeOverlays() knows to capture it.
    byId('sheet').dataset.form = '';
    sheetPick = onPick;
    byId('sheetTitle').textContent = title;
    byId('sheetCap').textContent = cap || '单选，立即生效';
    byId('sheetOpts').innerHTML = html;
    show(byId('sheet'), true); show(byId('scrim'), true);
  }
  /* ONE option-row style for EVERY bottom sheet (举一反三): same radio,
     same selected highlight, same check icon, same tap target. */
  function opts(list, current) {
    return list.map(function (o) {
      var on = String(o.value) === String(current);
      return '<button class="opt3' + (on ? ' on' : '') +
        '" data-val="' + esc(o.value) + '">' +
        '<span class="opt3-radio"></span>' +
        '<span class="opt3-body"><span class="t">' + esc(o.label) + '</span>' +
        (o.note ? '<span class="d">' + esc(o.note) + '</span>' : '') + '</span>' +
        (on ? '<span class="opt3-check">' + qlUse('check') + '</span>' : '') +
        '</button>';
    }).join('');
  }
  function openDialog(title, body, okLabel, onOk) {
    dlgOk = onOk;
    byId('dlgTitle').textContent = title;
    byId('dlgBody').textContent = body;
    byId('dlgOk').textContent = okLabel || '确定';
    show(byId('dialog'), true); show(byId('scrim'), true);
  }
  function captureRuleDraft() {
    var sheet = byId('sheet');
    if (!sheet || sheet.dataset.form !== 'rule' ||
        sheet.hidden || sheet.style.display === 'none') { return; }
    var t = document.querySelector('[data-ruletype].on');
    var g = document.querySelector('[data-rulegroup].on');
    ruleDraft = {
      type: t ? t.dataset.ruletype : 'text_regex',
      group: g ? g.dataset.rulegroup : 'all',
      pkg: (byId('qlRulePkg') || {}).value || '',
      pattern: (byId('qlRuleText') || {}).value || '',
      label: (byId('qlRuleLabel') || {}).value || ''
    };
  }
  function dismissGlobalTask() {
    // v0.12.16 #2: give the user an immediate way to clear a failed banner.
    clearTimeout(taskDoneTimers['globalTaskProgress']);
    taskProgress('globalTaskProgress', null);
  }
  function closeOverlays() {
    // F6: capture BEFORE the sheet is hidden, for scrim / Back / Esc alike.
    captureRuleDraft();
    show(byId('sheet'), false); show(byId('dialog'), false); show(byId('scrim'), false);
    dlgOk = null; sheetPick = null;
  }

  // ---------------------------------------------------------------- render
  function render() {
    if (!S) { return; }
    window.__qlApplyTheme(S.effectiveDark);
    // Light scalar blocks are cheap. The three heavy innerHTML rebuilds are
    // memoised by their data signature: changing one switch no longer
    // replaces every knowledge / rule / history / profile row in the DOM.
    renderPerm(); renderModel(); renderAppearance(); renderPlugin();
    renderCounts();
    if (changed('lists', [S.knowledgeList, S.rulesList, S.historyList,
                          S.configs, S.suggestions, S.active,
                          S.connOk, S.configComplete,
                          kbFilter])) { renderLists(); }
    renderDetailStatus();
    if (changed('suggestions', S.suggestions)) { renderSuggestions(); }
    // C1/D2: version is read, not just written; it comes from BuildConfig.
    setText('appVersionNote', '当前版本 v' + (S.version || '?')
      + ' · 所有改动实时写入并立即刷新悬浮按钮与答案卡，无需额外操作。');
  }
  function renderPerm() {
    var granted = (S.a11y ? 1 : 0) + (S.overlay ? 1 : 0);
    var pct = Math.round(granted / 2 * 100);
    var bar = byId('permBar');
    if (bar) { bar.classList.toggle('miss', granted < 2); }
    var fill = byId('permFill');
    if (fill) {
      fill.style.width = pct + '%';
      fill.setAttribute('data-pct', String(pct));
    }
    var pill = byId('permPill');
    if (pill) {
      pill.textContent = granted + ' / 2 已就绪'; pill.classList.toggle('warn', granted < 2);
    }
    var title = byId('permTitle');
    if (title) { title.textContent = granted === 2 ? '已就绪' : '需要授权'; }
    $$('[data-perm]').forEach(function (rowEl) {
      var on = rowEl.dataset.perm === 'a11y' ? S.a11y : S.overlay;
      var state = rowEl.querySelector('[data-permstate]');
      if (state) {
        state.textContent = on ? '已授权' : '去授权'; state.classList.toggle('warn', !on);
      }
    });
  }
  // "生效中" is a CLAIM, not a label. It is only shown when the active
  // profile is complete AND its endpoint was actually reached by a test.
  // An unconfigured or merely-saved profile must never look green/verified.
  function renderModel() {
    var a = S.active || {};
    var complete = !!S.configComplete;
    var verified = !!S.connOk && complete;
    var ok = complete && verified && !!(S.engine && S.engine.ready);
    setText('modelName', (a.name || '未配置') + (complete ? ' · ' + (a.model || '—') : ''));
    setText('modelMeta', !complete
      ? '请先在「管理模型配置」填写端点与模型'
      : (a.baseUrl || '—') + ' · ' + (verified ? '已连通' : '未验证连接'));
    var p = byId('modelPill');
    if (p) {
      p.textContent = !complete ? '未配置' : (verified ? '生效中' : '待验证');
      p.className = 'pill ' + (!complete ? 'off' : (verified ? '' : 'warn'));
    }
    var strip = byId('modelStrip');
    if (strip) {
      strip.classList.toggle('off', !complete);
      strip.classList.toggle('pending', complete && !verified);
    }
    var d = byId('modelDot'); if (d) { d.classList.toggle('off', !ok); }
    setText('activeLabel', (a.name || '未配置') + (complete ? ' · ' + (a.model || '—') : ''));
  }
  function renderDetailStatus() {
    var complete = !!S.configComplete, verified = !!S.connOk && complete;
    var st = byId('detailStatus');
    if (st) {
      st.classList.toggle('off', !complete);
      st.classList.toggle('pending', complete && !verified);
    }
    var dot = byId('detailDot'); if (dot) { dot.classList.toggle('off', !complete); }
    setText('detailStatusTitle', !complete ? '尚未配置' : (verified ? '当前生效' : '尚未验证'));
    var pill = byId('detailPill');
    if (pill) {
      pill.textContent = !complete ? '未配置' : (verified ? '生效中' : '待验证');
      pill.className = 'pill ' + (!complete ? 'off' : (verified ? '' : 'warn'));
    }
  }
  var COLOR_PRESETS = ['#3B54C4', '#5C6BC0', '#00897B', '#EF6C5A',
    '#7E57C2', '#C0584C', '#2C8C7A', '#7361B8'];
  function accentColor(label) {
    if (S && S.accentIsCustom && S.accentCustom) { return S.accentCustom; }
    return 'var(--brand)';
  }
  function hexToHsv(hex) {
    var m = /^#?([0-9a-f]{6})$/i.exec(hex || '');
    if (!m) { return { h: 230, s: .64, v: .77 }; }
    var n = parseInt(m[1], 16), r = (n >> 16) / 255,
        g = ((n >> 8) & 255) / 255, b = (n & 255) / 255;
    var mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn, h = 0;
    if (d) {
      h = mx === r ? ((g - b) / d + (g < b ? 6 : 0))
        : mx === g ? ((b - r) / d + 2) : ((r - g) / d + 4);
      h /= 6;
    }
    return { h: h, s: mx ? d / mx : 0, v: mx };
  }
  function hsvToHex(h, sat, v) {
    var i = Math.floor(h * 6), f = h * 6 - i;
    var p = v * (1 - sat), q = v * (1 - f * sat), t = v * (1 - (1 - f) * sat);
    var r = [v, q, p, p, t, v][i % 6], g = [t, v, v, q, p, p][i % 6],
        b = [p, p, t, v, v, q][i % 6];
    return '#' + [r, g, b].map(function (x) {
      return ('0' + Math.round(x * 255).toString(16)).slice(-2);
    }).join('').toUpperCase();
  }
  function renderAppearance() {
    var THEME_MODES = { '跟随系统': 'system', '浅色': 'light', '深色': 'dark' };
    $$('[data-chip="theme"]').forEach(function (b) {
      b.classList.toggle('on', THEME_MODES[b.textContent.trim()] === S.appearance);
    });
    var ai = byId('alphaInput');
    if (ai) {
      var pct = Math.round(S.alpha / 255 * 100);
      if (document.activeElement !== ai) { ai.value = String(pct); }
      var al = byId('alphaLabel'); if (al) { al.textContent = pct + '%'; }
    }
    // The preview must reflect EVERY trigger/card setting, not just opacity.
    // Otherwise changing size / shape / colour looks like "nothing happened".
    var stage = document.querySelector('.stage');
    if (stage) {
      var op = String(Math.max(0.4, Math.min(1, S.alpha / 255)));
      var an = stage.querySelector('.answer');
      if (an) { an.style.opacity = op; }
      var tr = stage.querySelector('.trigger');
      if (tr) {
        var px = Math.max(36, Math.min(72, S.triggerSize || 48));
        tr.style.width = px + 'px';
        tr.style.height = px + 'px';
        tr.style.borderRadius = S.shapeLabel === '圆角方形' ? '14px' : '50%';
        tr.style.background = accentColor(S.accentLabel);
        // v0.12.5 #4: the "答" trigger must visibly follow opacity too.
        // Previously it was pinned to opacity:1, so dragging the slider
        // looked like it did nothing to the button itself.
        tr.style.opacity = op;
        tr.style.bottom = (100 + (px - 48)) + 'px';
      }
    }
    // accent chips: 跟随主题 / 自定义, and the custom swatch + hex
    $$('[data-chip="color"]').forEach(function (b) {
      var custom = b.textContent.trim() === '自定义';
      b.classList.toggle('on', !!S.accentIsCustom === custom);
    });
    var sw = byId('colorSwatch');
    if (sw) { sw.style.background = accentColor(S.accentLabel); }
    var hx = byId('colorHex');
    if (hx) {
      hx.textContent = S.accentIsCustom && S.accentCustom
        ? S.accentCustom : '跟随主题';
    }
    // R13: OverlayStyle.dismissLabel() had JVM tests but ZERO production
    // callers. state().dismissLabel is now the single source for this text.
    var dc = byId('dismissCur');
    if (dc) { dc.textContent = S.dismissLabel || (S.autoDismiss + ' 秒'); }
    var sc = byId('sizeCur'); if (sc) { sc.textContent = S.triggerSize + ' dp'; }
    var tc = byId('timeoutCur'); if (tc) { tc.textContent = S.timeout + ' 秒'; }
    var rc2 = byId('kbRagCur');
    if (rc2) { rc2.textContent = '每次参考 ' + (S.ragTopK || 5) + ' 个片段'; }
    $$('#view-answer [data-sw]').forEach(function (b, i) {
      var keys = ['floatingTrigger', 'knowledge', 'filter'];
      var key = keys[i] || 'extra' + i;
      b.dataset.sw = key;
      var on = key === 'floatingTrigger' ? S.floatingTrigger
        : key === 'knowledge' ? S.knowledgeEnabled
        : key === 'filter' ? S.filterEnabled : false;
      if (key === 'floatingTrigger') {
        // Overlay permission is a HARD prerequisite: grey the switch out and
        // point it at the system setting until granted. The host auto-enables
        // it on the next state() once permission appears.
        var locked = !S.overlay;
        b.classList.toggle('disabled', locked);
        b.setAttribute('aria-disabled', locked ? 'true' : 'false');
        if (locked) { on = false; }
        var r = b.closest('.row');
        if (r) {
          r.classList.toggle('locked', locked);
          var ic = r.querySelector('.ricon use');
          if (ic) { ic.setAttribute('href', locked ? '#i-lock' : '#i-trigger'); }
          var d = r.querySelector('.d');
          if (d) {
            if (locked) {
              if (!d.dataset.orig) { d.dataset.orig = d.textContent; }
              d.textContent = '需先开启「悬浮窗权限」，开启后自动启用';
            } else if (d.dataset.orig) {
              d.textContent = d.dataset.orig;
            }
          }
        }
      }
      b.classList.toggle('on', !!on);
    });
    $$('[data-chip="color"]').forEach(function (b) {
      b.classList.toggle('on', b.textContent.trim() === S.accentLabel);
    });
    $$('[data-chip="shape"]').forEach(function (b) {
      b.classList.toggle('on', b.textContent.trim() === S.shapeLabel);
    });
  }
  function renderPlugin() {
    var p = S.plugin || {};
    var line = byId('kbPluginLine');
    if (line) {
      var src = p.sourceLabel ? ' · ' + p.sourceLabel : '';
      // C2: real size from the APK, never a hardcoded number.
      var sz = p.sizeLabel ? ' · ' + p.sizeLabel : '';
      var bad = (p.installed && p.usable === false) ? ' · 自检未通过' : '';
      line.textContent = p.installed
        ? '已安装 v' + (p.version || '?') + sz + bad + src
        : '未安装 · 安装后可解析 PDF / Office' + src;
    }
    var en = byId('kbPluginEnable');
    if (en) { en.textContent = p.enabled ? '停用' : '启用'; en.disabled = !p.installed; }
    var main = byId('kbPluginMain');
    // Do not stomp on the "安装中…" state while an install is in flight.
    if (main && !main.dataset.busy) { main.textContent = p.installed ? '更新' : '安装'; }
  }
  /* v0.12.11: the "推荐/建议屏蔽" card is data-driven. Previously it was
     the prototype's hardcoded demo copy and "添加规则" created a fake
     "底部广告条" rule regardless of what the user actually saw. */
  function renderSuggestions() {
    var card = byId('suggestCard');
    if (!card) { return; }
    var list = (S && S.suggestions) || [];
    show(card, list.length > 0);
    if (!list.length) { return; }
    var a = list[0] || {};
    setText('suggestTitle', a.pattern ? ('建议屏蔽「' + a.pattern + '」') : '建议屏蔽重复内容');
    setText('suggestDesc', a.reason || '该内容在多次读屏里重复出现且不变');
    setText('suggestMore', a.typeLabel
      ? (a.typeLabel + (list.length > 1 ? ' · 还有 ' + (list.length - 1) + ' 条建议' : ''))
      : '');
  }
  function renderCounts() {
    // Every number the prototype used to hardcode is derived from state().
    // A fresh install must read "暂无资料 / 0 条 / 暂无记录", never "4 个库".
    var k = S.kb || {}, r = S.rules || {}, h = S.history || {}, eng = S.engine || {};
    var kc = k.count || 0, chunks = k.chunks || 0;
    var rc = r.count || 0, ren = r.enabled || 0, hc = h.count || 0;
    setText('kbNavDesc', kc ? (kc + ' 个库 · ' + chunks + ' 片段') : '暂无资料');
    // G2: the master switch OFF means runOnce passes an EMPTY rule list, so
    // claiming "N 条启用" here is a lie. Say what actually happens.
    var filterOff = S.filterEnabled === false;
    setText('ruleNavDesc', rc
      ? (filterOff ? '已暂停 · 共 ' + rc + ' 条'
                   : ren + ' 条启用 · 共 ' + rc + ' 条') : '暂无规则');
    setText('histNavDesc', hc ? ('共 ' + hc + ' 条记录') : '暂无记录');
    setText('kbOverviewCount', kc + ' 个库 · ' + chunks + ' 片段');
    var engineMode = eng.backend === 'js' ? 'JS 兼容引擎'
      : (eng.backend === 'wasm' ? 'WasmGC 引擎' : '');
    var engineWhy = eng.message ? String(eng.message).slice(0, 40) : '';
    setText('kbOverviewDesc', !kc ? '尚未导入资料'
      : (eng.ready ? ('索引已就绪' + (engineMode ? ' · ' + engineMode : '')
          + (eng.restored ? ' · 已从快照恢复' : ''))
        : ('索引未就绪' + (engineWhy ? ' · ' + engineWhy : ''))));
    var kp = byId('kbOverviewPill');
    if (kp) {
      kp.textContent = !kc ? '待导入' : (eng.ready ? '就绪' : '待重建');
      kp.className = 'pill ' + (eng.ready && kc ? '' : 'off');
    }
    setText('ruleCount', rc + ' 条 · '
      + (filterOff ? '读屏过滤已关闭' : ren + ' 条启用'));
  }
  function row(title, desc, extra, iconId) {
    return '<div class="row"><span class="ricon">' + qlUse(iconId || 'file') +
      '</span><div class="body"><div class="t">' + esc(title) +
      '</div><div class="d">' + esc(desc) + '</div></div>' + (extra || '') + '</div>';
  }
  function renderLists() {
    var kb = byId('kbList');
    if (kb) {
      var list = (S.knowledgeList || []).filter(function (e) {
        return kbFilter === 'all' ? true : kbFilter === 'general' ? !e.packages : !!e.packages;
      });
      kb.innerHTML = list.length ? list.map(function (e) {
        return '<div class="row" data-kbid="' + esc(e.id) + '" style="cursor:pointer">' +
          '<span class="ricon">' + qlUse('file') + '</span>' +
          '<div class="body"><div class="t">' + esc(e.name) + '</div>' +
          '<div class="d">' + esc(e.packages || '通用组') + ' · ' + e.chars + ' 字</div></div>' +
          '<button class="sw' + (e.enabled ? ' on' : '') + '" data-sw="kb:' + esc(e.id) + '"></button>' +
          '<span class="chev">' + qlUse('chev-right') + '</span></div>';
      }).join('') : row('暂无资料', '点「导入资料」添加 PDF / Office / Markdown', '', 'kb');
    }
    var rl = byId('ruleList');
    if (rl) {
      var rules = (S.rulesList || []).filter(function (r) {
        return ruleFilter === 'all' ? true : !!r.scopePkg;
      });
      rl.innerHTML = rules.length ? rules.map(function (r) {
        return '<div class="row"><span class="rule-scope' + (r.scopePkg ? ' app' : '') + '">' +
          esc(r.scopePkg || '全部 App') + '</span>' +
          '<div class="body"><div class="t">' + esc(r.label || r.pattern) + '</div>' +
          '<div class="d">' + esc(r.typeLabel || r.type) + ' · ' +
          esc(r.pattern) + '</div></div>' +
          '<button class="sw' + (r.enabled ? ' on' : '') + '" data-sw="rule:' + esc(r.id) + '"></button>' +
          '<button class="mini" data-rule-del="' + esc(r.id) + '">删除</button></div>';
      }).join('') : row('暂无规则', '点「＋ 新建规则」添加', '', 'rules');
    }
    var hl = byId('histList');
    if (hl) {
      var hs = (S.historyList || []).filter(function (h) {
        return histFilter === 'all' ? true : histFilter === 'hit' ? !!h.knowledge : !h.knowledge;
      });
      hl.innerHTML = hs.length ? hs.map(function (h) {
        return '<div class="hist" data-hit="' + (h.knowledge ? '1' : '0') + '">' +
          '<div class="row" style="border:0;cursor:pointer" data-copy="' + esc(h.answer) + '" ' +
          'data-hist="' + esc(h.id) + '"><div class="body">' +
          '<div class="t">' + esc(h.question) + '</div>' +
          '<div class="d">' + esc(h.knowledge || '未命中资料') + ' · ' + (h.ok ? '成功' : '失败') +
          '</div></div><button class="icon-del" data-hist-del="' + esc(h.id) +
          '" aria-label="删除这条记录">' + qlUse('trash') + '</button>' +
          '<span class="chev">' + qlUse('chev-down') + '</span></div></div>';
      }).join('') : row('暂无记录', '答过题之后会出现在这里', '', 'history');
      show(byId('histEmpty'), hs.length === 0);
    }
    renderProfiles();
  }
  function renderProfiles() {
    var pl = byId('profileList');
    if (!pl || !S) { return; }
    pl.innerHTML = (S.configs || []).map(function (c) {
      return '<div class="row"><button class="radio' + (c.active ? ' on' : '') +
        '" data-activate="' + esc(c.id) + '"></button>' +
        '<div class="body" data-profile="' + esc(c.id) + '">' +
        '<div class="t">' + esc(c.name) +
          (c.active ? (S.connOk && S.configComplete ? ' · 生效中' : ' · 待验证') : '') + '</div>' +
        '<div class="d">' + esc(c.baseUrl) + ' · ' + esc(c.model) + '</div></div>' +
        '<button class="icon-del" data-del-profile="' + esc(c.id) +
        '" aria-label="删除 ' + esc(c.name) + '">' + qlUse('trash') + '</button></div>';
    }).join('');
  }
  function fillForm(c) {
    var map = { fName: 'name', fUrl: 'baseUrl', fModel: 'model', fPrompt: 'systemPrompt' };
    Object.keys(map).forEach(function (id) {
      var el = byId(id); if (el) { el.value = c[map[id]] || ''; }
    });
    // state() never carries the plaintext key. An empty field means "keep the
    // stored key" (native config_save falls back to profile.apiKey).
    // A2: profileJson exposes fullEndpoint; wire it into the form so a
    // complete /chat/completions URL can actually be enabled.
    var fe = byId('fFullEndpoint');
    if (fe) { fe.classList.toggle('on', !!c.fullEndpoint); }
    var fk = byId('fKey');
    if (fk) {
      fk.value = '';
      var hasKey = !!c.hasApiKey || !!(S.active && S.active.hasApiKey);
      fk.placeholder = hasKey ? '已保存密钥，留空表示不修改'
                                   : '请输入 API Key（可选）';
    }
  }

  /* SAF file pickers are SYSTEM Activities. The host launches them and
     delivers the result through the SAME window.__ql_cb channel as every
     other async operation -- there is no native page in between. */
  function pickFile(kind, cb) {
    var id = 'cb' + (++seq);
    // 5 min for the FIRST result: the user may browse the file manager.
    var e = armPending(id, cb || function (r) {
      taskProgress('kbImportProgress', {
        state: r.ok ? 'ok' : 'err', label: r.msg || '已取消'
      });
    }, 300000);
    e.isFile = true;
    var r = act('kb_pick', { kind: kind, cbId: id });
    if (!r.ok) { disarmPending(id); cb && cb(r); }
  }

  // ---------------------------------------------------------------- actions
  function setActive(id) {
    var r = act('config_active', { id: id });
    if (r.ok) { refresh(); toast('已切换生效配置'); }
    else { var m = r.msg || '切换失败'; toast(m); persistNotice(false, m); }
  }
  function saveForm() {
    var payload = { id: editingId };
    var map = { fName: 'name', fUrl: 'baseUrl', fModel: 'model', fPrompt: 'systemPrompt' };
    Object.keys(map).forEach(function (id) {
      payload[map[id]] = (byId(id) || {}).value || '';
    });
    // Only transmit a key the user actually typed; empty => keep stored key.
    var typedKey = (byId('fKey') || {}).value || '';
    if (typedKey) { payload.apiKey = typedKey; }
    var fe = byId('fFullEndpoint');
    payload.fullEndpoint = !!(fe && fe.classList.contains('on'));
    var r = act('config_save', payload);
    if (r.ok) {
      // v0.12.19 #2: refresh() re-reads state() AFTER native adopted the
      // successful test, so the service strip turns 生效中 in this same frame.
      show(byId('saveRow'), false);
      refresh(); toast(r.msg || '已保存'); showView('answer');
    } else { var m = r.msg || '保存失败'; toast(m); persistNotice(false, m); }
  }
  /** pickModels=false -> 测试连接只验证连通性，结果写在 #connResult；
      pickModels=true  -> 获取列表才弹「选择模型」选择器。
      v0.12.17 #1: these were merged in the HTML migration. */
  function testConnection(pickModels) {
    var box = byId('connResult'), t = byId('connResultT'), d = byId('connResultD');
    // v0.12.19 #1: a new test invalidates any previous success, so the
    // inline 保存 button must disappear until THIS test passes.
    show(byId('saveRow'), false);
    show(box, true); t.textContent = '测试中…'; d.textContent = '正在连接网关';
    asyncBegin('正在连接网关并拉取模型列表…');
    // v0.12.16 #2: the OLD call sent {} and native tested the SAVED profile,
    // so a freshly typed (correct) key was never used. Send the form values;
    // native probes them WITHOUT saving (testing is not saving).
    // v0.12.19 #2: the probe must carry the SAME profile id that save() will
    // write; ConnTrust.key() includes the id. Without this, editing a
    // non-active config could never transfer a successful test.
    var payload = { id: editingId || (S.active && S.active.id) || '' };
    var map = { fUrl: 'baseUrl', fModel: 'model', fPrompt: 'systemPrompt' };
    Object.keys(map).forEach(function (id) {
      var el = byId(id); if (el) { payload[map[id]] = el.value || ''; }
    });
    var typedKey = (byId('fKey') || {}).value || '';
    if (typedKey) { payload.apiKey = typedKey; }
    var fe = byId('fFullEndpoint');
    if (fe) { payload.fullEndpoint = fe.classList.contains('on'); }
    actAsync('test_connection', payload, function (r) {
      // v0.12.19 #1: 保存 appears INLINE below the result, only on success.
      // No fixed bottom bar, no 取消, and no misleading "enable" wording.
      show(byId('saveRow'), !!r.ok);
      t.textContent = r.ok ? '连接成功' : '获取失败，可手动填写';
      d.textContent = r.msg || ''; box.classList.toggle('err', !r.ok);
      // The host persists the result, so the service-page strip must leave
      // "待验证" immediately instead of waiting for a full restart.
      asyncEnd(r.ok, r.msg || (r.ok ? '网关可达' : '连接失败'));
      refresh();
      if (r.ok && r.models && r.models.length) {
        setText('fetchHint', '已获取 ' + r.models.length + ' 个模型，点「获取列表」选择');
        if (pickModels) {
          openSheet('选择模型', opts(r.models.map(function (m) { return { value: m, label: m }; })),
            function (v) {
              var el = byId('fModel');
              if (el) {
                el.value = v;
                // S4: model changed -> the previous test no longer describes
                // this form. Go through the SAME invalidation path as typing.
                el.dispatchEvent(new Event('input', { bubbles: true }));
              }
              toast('已选模型 ' + v + '，请重新测试连接');
            });
        } else {
          // 测试连接 = 只验证，不打断用户；告诉他列表已就绪即可。
          d.textContent = (d.textContent || '') + '\n获取到 ' + r.models.length +
            ' 个模型，点「获取列表」选择';
        }
      }
    });
  }
  // One shared status surface for ALL async work. v0.12.3 gave the plugin
  // install a progress strip but left rebuild/probe/toggle on a 2s toast --
  // the same "did nothing" symptom. Every actAsync path now reports both an
  // in-flight state and a PERSISTENT result (success AND failure).
  /* ONE full-width horizontal progress component, used by plugin install,
     file import, snapshot IO and index rebuild. Anatomy follows the M3 /
     SAP Fiori linear-progress guidance: 1-line label with % at the end
     ABOVE a fixed track, a determinate 0->100 fill (transform only), a
     supporting detail with units BELOW, and MANDATORY success/error text.
     Success/error never show a percentage. ARIA values are kept live. */
  var taskDoneTimers = {};
  function taskProgress(which, opt) {
    var box = byId(which);
    if (!box) { return; }
    if (!opt) {
      clearTimeout(taskDoneTimers[which]);
      show(box, false); return;
    }
    clearTimeout(taskDoneTimers[which]);
    // A new ACTIVE task supersedes a previous success bar.
    if (opt.state !== 'ok' && opt.state !== 'err') {
      box.classList.remove('ok', 'err');
    }
    show(box, true);
    box.classList.remove('ok', 'err', 'indeterminate');
    var lab = byId(which + 'Text'), pctEl = byId(which + 'Pct');
    var fill = byId(which + 'Fill'), det = byId(which + 'Detail');
    var st = opt.state || 'active';
    if (st === 'ok' || st === 'err') {
      box.classList.add(st);
      // A FAILED task must not claim 100%. Indeterminate/active states keep
      // a live value; the error state exposes a text description instead.
      if (st === 'ok') {
        box.setAttribute('aria-valuenow', '100');
        box.removeAttribute('aria-valuetext');
      } else {
        box.removeAttribute('aria-valuenow');
        box.setAttribute('aria-valuetext', '失败：' + (opt.label || '未知原因'));
      }
      if (lab) { lab.textContent = (st === 'ok' ? '' : '失败 · ') + (opt.label || ''); }
      if (fill) { fill.style.transform = 'scaleX(1)'; }
      if (det) { det.textContent = opt.detail || (st === 'err' ? '请检查后重试' : ''); }
      // Material 3 / NN/g: a completed indicator must NOT stay on screen.
      // v0.12.16 #2: an ERROR is not allowed to hover forever either. The
      // full reason stays in the page's own result area (connResult / the KB
      // progress strip); the GLOBAL overlay is only a brief heads-up, and it
      // also has an explicit × close for immediate dismissal.
      clearTimeout(taskDoneTimers[which]);
      if (st === 'ok') {
        taskDoneTimers[which] = setTimeout(function () {
          if (box && box.classList.contains('ok')) { show(box, false); }
        }, 1000);
      } else {
        // R3: v0.12.16 fixed ONLY the global strip. kbPluginProgress and
        // kbImportProgress kept the same "hover forever" failure state. The
        // byte-locked DOM has no × button for them, so the whole failed strip
        // becomes the dismiss target, plus the same 8 s retire timer.
        taskDoneTimers[which] = setTimeout(function () {
          if (box && box.classList.contains('err')) { show(box, false); }
        }, 8000);
        if (which !== 'globalTaskProgress' && !box.dataset.errTapBound) {
          box.dataset.errTapBound = '1';
          box.style.cursor = 'pointer';
          box.addEventListener('click', function (ev) {
            if (!box.classList.contains('err')) { return; }
            ev.stopPropagation();
            clearTimeout(taskDoneTimers[which]);
            show(box, false);
          });
        }
      }
      return;
    }
    box.removeAttribute('aria-valuetext');
    var pct = opt.pct == null ? null : Math.max(0, Math.min(100, Math.round(opt.pct)));
    if (pct == null) {
      box.classList.add('indeterminate');
      box.removeAttribute('aria-valuenow');
      if (pctEl) { pctEl.textContent = '…'; }
    } else {
      box.setAttribute('aria-valuenow', String(pct));
      if (pctEl) { pctEl.textContent = pct + '%'; }
      if (fill) { fill.style.transform = 'scaleX(' + (pct / 100) + ')'; }
    }
    if (lab) { lab.textContent = opt.label || '处理中…'; }
    if (det) { det.textContent = opt.detail || ''; }
  }
  // v0.12.6 task progress: keep the original signatures the surface audit
  // asserts, but route them through the single component above.
  function asyncBegin(text) {
    // An in-flight surface must be visible IMMEDIATELY (NN/g: >0.1 s needs
    // feedback). "Instant needs no indicator" is applied at the END instead:
    // a fast success never leaves a completion banner on screen.
    // R1: the idle watchdog lives in armPending(), not here.
    mirrorTask({ label: text, pct: null });
  }
  function asyncEnd(ok, msg) {
    // Optional 3rd argument via `arguments` keeps the shared 2-arg contract
    // intact while letting one caller supply a precise result detail.
    var detail = arguments.length > 2 ? arguments[2] : null;
    // Success retires after 1 s; an error retires after 8 s OR on the close
    // control / a tap on the failed strip. The full reason stays in the
    // page's own result area -- nothing is silently lost, nothing hovers.
    mirrorTask({
      state: ok ? 'ok' : 'err', label: msg || '未知原因',
      detail: detail || (ok ? '' : '操作未完成，请检查后重试')
    });
  }

  function pluginAction(name) {
    // v0.12.7 plugin source: a settings sub-sheet, NOT an async install.
    if (name === 'plugin_source') { openPluginSource(); return; }
    var installing = name === 'plugin_install' || name === 'plugin_update';
    var LABELS = {
      plugin_toggle: '正在切换插件启用状态…',
      plugin_uninstall: '正在卸载插件…',
      plugin_probe: '正在自检插件与 native 库…'
    };
    // v0.12.10: installing uses the SAME in-flight/result state machine as
    // every other async action, instead of writing a result to a surface that
    // never showed an in-flight state.
    asyncBegin(installing ? '正在检查版本并准备增强解析插件…'
      : (LABELS[name] || '正在处理…'));
    var main = byId('kbPluginMain'), en = byId('kbPluginEnable');
    if (installing) {
      installRunning = true;
      if (main) { main.dataset.busy = '1'; main.disabled = true; main.textContent = '安装中…'; }
      if (en) { en.disabled = true; }
      // The version gate runs BEFORE the plugin download. Do not claim a
      // download (or paint a fake 0% determinate bar) until native actually
      // emits a __progress event; an identical version never downloads.
      taskProgress('kbPluginProgress', {
        label: '正在检查版本并准备增强解析插件…', pct: null,
        detail: '先比对服务器版本，相同则不下载'
      });
    }
    actAsync(name, {}, function (r) {
      // Declare BEFORE the branch: `var` hoisting would otherwise leave this
      // undefined on the non-install path and rely on implicit coercion.
      var latest = !!r.alreadyLatest;
      if (installing) {
        installRunning = false;   // close the gate BEFORE writing the result
        if (main) { delete main.dataset.busy; main.disabled = false; }
        if (en) { en.disabled = false; }
        // v0.12.10: a version check that found no update is NOT a download.
        // Show the exact "已是最新版" wording instead of faking a 100% install.
        taskProgress('kbPluginProgress', {
          state: r.ok ? 'ok' : 'err',
          label: r.msg || (r.ok ? '插件已安装' : '未知原因，请检查网络后重试'),
          detail: latest ? '版本号与服务器一致，未下载任何文件'
            : (r.ok ? '已校验 SHA256 并解包 native 库' : '下载或校验未完成，插件未改动')
        });
      }
      var msg = r.msg || (r.ok ? '操作完成' : '操作失败');
      asyncEnd(r.ok, msg, latest ? '版本号与服务器一致，未下载任何文件'
        : (r.ok ? (installing ? '已校验 SHA256 并解包 native 库' : '')
          : '下载或校验未完成，插件未改动'));
      refresh();
      if (!installing) { toast(msg); }
    });
  }
  /* Self-contained colour panel: no <input type=color> (its WebView popup is
     unstyleable and absent on several OEM builds). SV square + hue strip +
     hex field + presets, all computed in JS and persisted via accent_custom. */
  var cp = { h: 230 / 360, s: .64, v: .77, hex: '#3B54C4' };
  function cpPaint() {
    var hex = hsvToHex(cp.h, cp.s, cp.v);
    cp.hex = hex;
    var sv = byId('cpSv');
    if (sv) {
      sv.style.background = 'linear-gradient(to top,#000,transparent),' +
        'linear-gradient(to right,#fff,hsl(' + Math.round(cp.h * 360) + ', 100%, 50%))';
      var k = byId('cpKnob');
      if (k) { k.style.left = (cp.s * 100) + '%'; k.style.top = ((1 - cp.v) * 100) + '%'; }
    }
    var hk = byId('cpHknob');
    if (hk) { hk.style.left = (cp.h * 100) + '%'; }
    var prev = byId('cpPrev');
    if (prev) { prev.style.background = hex; }
    var inp = byId('cpHex');
    if (inp && document.activeElement !== inp) { inp.value = hex; }
    $$('.cp-dot').forEach(function (d) {
      d.classList.toggle('on', d.dataset.cpPreset.toUpperCase() === hex);
    });
  }
  function cpFromHex(hex) {
    if (!/^#?[0-9a-f]{6}$/i.test(hex || '')) { return false; }
    var h = hex[0] === '#' ? hex : '#' + hex;
    cp.hex = h.toUpperCase(); var v = hexToHsv(h);
    cp.h = v.h; cp.s = v.s; cp.v = v.v; cpPaint(); return true;
  }
  function openColorPicker() {
    var start = S.accentIsCustom && S.accentCustom ? S.accentCustom : '#3B54C4';
    var html = '<div class="cp">' +
      '<div class="cp-sv" id="cpSv"><span class="cp-knob" id="cpKnob"></span></div>' +
      '<div class="cp-hue" id="cpHue"><span class="cp-hknob" id="cpHknob"></span></div>' +
      '<div class="cp-foot"><span class="cp-prev" id="cpPrev"></span>' +
      '<input class="cp-hex" id="cpHex" maxlength="7" spellcheck="false" aria-label="十六进制颜色"></div>' +
      '<div class="cp-presets">' + COLOR_PRESETS.map(function (c) {
        return '<button class="cp-dot" data-cp-preset="' + c +
          '" style="background:' + c + '" aria-label="' + c + '"></button>';
      }).join('') + '</div>' +
      '<button class="btn primary full cp-apply" data-cp-apply="1">应用自定义配色</button>' +
      '</div>';
    openSheet('自定义配色', html, null, '拖动取色，或直接输入 HEX');
    cpFromHex(start);
    var sv = byId('cpSv'), hue = byId('cpHue');
    // INP: reading a rect on every touchmove interleaves a layout read with
    // style writes. Cache geometry once per gesture instead.
    var svRect = null, hueRect = null;
    if (sv) {
      var svMove = function (e) {
        var t = e.touches ? e.touches[0] : e;
        if (e.cancelable) { e.preventDefault(); }
        var r = svRect || (svRect = sv.getBoundingClientRect());
        cp.s = Math.max(0, Math.min(1, (t.clientX - r.left) / r.width));
        cp.v = 1 - Math.max(0, Math.min(1, (t.clientY - r.top) / r.height));
        cpPaint();
      };
      sv.addEventListener('touchstart', function (e) {
        svRect = sv.getBoundingClientRect(); svMove(e);
      }, { passive: false });
      sv.addEventListener('touchmove', svMove, { passive: false });
      // R10: the cached rect must not survive a rotation, a sheet re-layout
      // or an interrupted system gesture. Tab swipe already had touchcancel;
      // the colour panel did not.
      ['touchend', 'touchcancel'].forEach(function (ev) {
        sv.addEventListener(ev, function () { svRect = null; }, { passive: true });
      });
      sv.addEventListener('mousedown', function (e) {
        svRect = sv.getBoundingClientRect();
        svMove(e);
        var mm = function (ev) { svMove(ev); };
        var up = function () {
          document.removeEventListener('mousemove', mm);
          document.removeEventListener('mouseup', up);
          svRect = null;
        };
        document.addEventListener('mousemove', mm);
        document.addEventListener('mouseup', up);
      });
    }
    if (hue) {
      var hMove = function (e) {
        var t = e.touches ? e.touches[0] : e;
        if (e.cancelable) { e.preventDefault(); }
        var r = hueRect || (hueRect = hue.getBoundingClientRect());
        cp.h = Math.max(0, Math.min(1, (t.clientX - r.left) / r.width));
        cpPaint();
      };
      hue.addEventListener('touchstart', function (e) {
        hueRect = hue.getBoundingClientRect(); hMove(e);
      }, { passive: false });
      hue.addEventListener('touchmove', hMove, { passive: false });
      ['touchend', 'touchcancel'].forEach(function (ev) {
        hue.addEventListener(ev, function () { hueRect = null; }, { passive: true });
      });
      hue.addEventListener('mousedown', function (e) {
        hueRect = hue.getBoundingClientRect();
        hMove(e);
        var mm = function (ev) { hMove(ev); };
        var up = function () {
          document.removeEventListener('mousemove', mm);
          document.removeEventListener('mouseup', up);
          hueRect = null;
        };
        document.addEventListener('mousemove', mm);
        document.addEventListener('mouseup', up);
      });
    }
    var hi = byId('cpHex');
    if (hi) {
      hi.addEventListener('input', function () {
        if (/^#?[0-9a-f]{6}$/i.test(hi.value)) { cpFromHex(hi.value); }
      });
    }
  }

  /* Knowledge base is now 100% HTML. No native page is ever opened. */
  function kbForm(title, e, onSave, cap) {
    var id = e && e.id ? e.id : '';
    var importId = e && e.importId ? e.importId : '';
    // A1: remember EXACTLY what the textarea was filled with, and whether a
    // private full-text file backs it. Static hidden nodes (in the shipped
    // DOM) keep the ids resolvable for the contract.
    var origText = (e && e.content != null) ? String(e.content) : '';
    var hasFull = !!(e && e.hasFullText);
    var fullChars = (e && e.fullChars) || 0;
    var hidden = byId('kbFImportId');
    if (hidden) { hidden.value = importId; }
    var ot = byId('kbFOrigText'); if (ot) { ot.value = origText; }
    var hf = byId('kbFHasFull'); if (hf) { hf.value = hasFull ? '1' : ''; }
    var fc = byId('kbFFullChars'); if (fc) { fc.value = String(fullChars); }
    // v0.12.21: round-trip the library's ON/OFF state. Saving used to
    // hardcode enabled:true, silently re-enabling a DISABLED library (and,
    // because kb_update rebuilds, putting its chunks back into the index).
    var ke = byId('kbFEnabled');
    if (ke) { ke.value = (e && e.enabled === false) ? '0' : '1'; }
    var editorCap = cap || '编辑后保存，索引会自动增量更新';
    if (hasFull && fullChars > 0) {
      editorCap = '全文 ' + fullChars + ' 字，下方为预览；不改动正文直接保存可保留全文，'
        + '修改正文则以编辑框内容为准';
    }
    openSheet(title,
      '<div class="field"><label>名称</label><input class="input" id="kbFName" ' +
        'value="' + esc(e ? e.name : '') + '" placeholder="例如：产品术语表"></div>' +
      '<div class="field"><label>绑定 App 包名</label><input class="input" id="kbFPkg" ' +
        'value="' + esc(e ? e.packages : '') + '" placeholder="留空=通用组，或 com.tencent.mm"></div>' +
      '<div class="field"><label>资料内容</label><textarea class="input" id="kbFText" rows="5" ' +
        'placeholder="粘贴文字，或用「导入资料」从文件提取">' +
        esc(e ? (e.content || '') : '') + '</textarea></div>' +
      '<button class="btn primary full" data-kb-save="1">保存资料</button>',
      function () {
        var name = (byId('kbFName') || {}).value || '';
        var pkg = (byId('kbFPkg') || {}).value || '';
        var text = (byId('kbFText') || {}).value || '';
        if (!name.trim()) { toast('请填写名称'); return false; }
        if (!text.trim()) { toast('资料内容不能为空'); return false; }
        // A1: an UNCHANGED editor preview must NOT be written back as the
        // full text (that silently truncated big documents to 8000 chars).
        var orig = (byId('kbFOrigText') || {}).value || '';
        var unchanged = !!id && text === orig;
        var hasFull = (byId('kbFHasFull') || {}).value === '1';
        var r = act(id ? 'kb_update' : 'kb_add', {
          id: id, name: name.trim(), packages: pkg.trim(), content: text,
          enabled: (byId('kbFEnabled') || {}).value !== '0',
          importId: (byId('kbFImportId') || {}).value || '',
          contentUnchanged: unchanged, hasFullText: hasFull
        });
        if (!r.ok) { toast(r.msg || '保存失败'); return false; }
        closeOverlays(); refresh();
        toast((id ? '已更新资料' : '已添加资料') + '，索引正在增量更新');
        return true;
      }, editorCap);
  }
  function openKbEditor(id) {
    var r = act('kb_get', { id: id });
    if (!r.ok) { toast(r.msg || '读取失败'); return; }
    kbForm('编辑资料', r.entry, null, '修改后保存');
  }
  function openKbNew() { kbForm('新建资料', null, null, '填写内容与分组'); }
  /* The bare system file picker felt unfriendly and slow. Present an
     in-app choice first: a guided file pick, a no-picker paste path, or a
     snapshot restore. All three show the same full-width progress state. */
  function openKbImport() {
    // With the enhanced plugin enabled the native stage limit is 64 MB, not
    // 12 MB. Same "UI says one bound, native uses another" class as the topK
    // bug -- derive the number from state instead of hardcoding it.
    // A5: ONE source. state().importMaxMb is derived from the SAME
    // EnhancedParser.usable() predicate that sets the native stage limit.
    var maxMb = (S && S.importMaxMb) || 12;
    openSheet('导入资料', opts([
      { value: 'file', label: '从手机选择文件',
        note: 'xlsx / docx / csv / txt / md / pdf · 单个 ≤ ' + maxMb + ' MB' },
      { value: 'paste', label: '直接粘贴文字',
        note: '不打开系统文件管理器，适合小段内容' },
      { value: 'snapshot', label: '导入索引快照',
        note: 'MSK3 · 恢复资料与本地索引' }
    ]), function (v) {
      if (v === 'paste') {
        kbForm('新建资料', { name: '粘贴的资料', packages: '', content: '' },
          null, '把文字粘贴到内容框里，再点保存');
        return;
      }
      if (v === 'snapshot') {
        taskProgress('kbImportProgress', {
          label: '正在选择快照文件…', pct: null, detail: '选择 .msk3 后会自动载入'
        });
        pickFile('kb_import_snapshot', function (r) {
          taskProgress('kbImportProgress', {
            state: r.ok ? 'ok' : 'err',
            label: r.msg || (r.ok ? '快照已导入' : '快照导入失败'),
            detail: r.ok ? '资料与索引已恢复' : '请选择由本应用导出的 .msk3 文件'
          });
          refresh();
        });
        return;
      }
      taskProgress('kbImportProgress', {
        label: '正在打开文件选择器…', pct: null,
        // B4 (cancel UI) is deliberately NOT implemented in this round; do
        // not claim a cancellation affordance that does not exist.
        detail: '单个 ≤ ' + maxMb + ' MB · 选好文件后自动读取并解析'
      });
      pickFile('kb_import_file', function (res) {
        if (!res.ok) {
          taskProgress('kbImportProgress', {
            state: 'err', label: res.msg || '导入失败',
            detail: '也可以改用「直接粘贴文字」'
          });
          return;
        }
        var safeName = cleanName(res.name);
        // A4: quality / engine / metrics were returned by native but never
        // shown. Surface them in the EXISTING progress detail -- no new card.
        var facts = [res.qualityLabel || res.quality || '',
          res.detected || '', res.verdict || '', res.metrics || '',
          (res.tables > 0 ? res.tables + ' 张表格' : ''), res.note || '']
          .filter(function (x) { return !!x; }).join(' · ');
        taskProgress('kbImportProgress', {
          state: 'ok', label: '已解析 ' + safeName,
          detail: facts || '请在下方核对内容后保存；不会自动写入知识库'
        });
        var cap = '来自 ' + safeName + ' · 可改名后再保存';
        if (res.importId && res.truncated) {
          cap = '来自 ' + safeName + ' · 全文 ' + (res.fullChars || 0) +
            ' 字，下方为预览；不改内容则保存完整文本';
        }
        if (res.engine === 'enhanced') { cap += ' · 已使用增强解析插件'; }
        if (res.qualityLabel) { cap += ' · ' + res.qualityLabel; }
        if (res.metrics) { cap += ' · ' + res.metrics; }
        kbForm('确认导入', {
          name: safeName, packages: '', content: res.text || '',
          importId: res.importId || ''
        }, null, cap);
      });
    }, '选一种方式，内容确认后才会写入知识库');
  }
  function openRagOptions() {
    // v0.12.11: options come from state().ragTopKOptions (QuizPrefs is the
    // single source of truth). A hardcoded [3,5,8,12] here used to disagree
    // with the native clamp of 1..10, so picking 12 silently stored 10.
    var list = (S && S.ragTopKOptions && S.ragTopKOptions.length)
      ? S.ragTopKOptions : [S.ragTopK || 5];
    openSheet('检索片段数', opts(list.map(function (v) {
      return { value: String(v), label: v + ' 个片段', note: '每次答题参考的资料片段上限' };
    }), String(S.ragTopK || 5)), function (v) {
      var r = act('rag_topk', { value: parseInt(v, 10) });
      if (r.ok) { refresh(); toast('已设为 ' + v + ' 个片段'); }
      else { var m = r.msg || '设置失败'; toast(m); persistNotice(false, m); }
    }, '单选，立即生效');
  }
  function kbClear() {
    openDialog('清空知识库？',
      '本机 ' + (S.kb ? S.kb.count : 0) + ' 个资料库与本地索引都会被删除，此操作不可恢复。',
      '清空', function () {
        var r = act('kb_clear', {});
        if (r.ok) { refresh(); toast('知识库与索引已清空'); }
        else { var m = r.msg || '清空失败'; toast(m); persistNotice(false, m); }
      });
  }

  function openPluginPanel() {
    var p = S.plugin || {};
    openSheet('增强解析插件', opts([
      { value: 'plugin_probe', label: '自检', note: '检查插件与 native 库是否可加载' },
      { value: 'plugin_install', label: p.installed ? '更新到新版本' : '安装插件' },
      { value: 'plugin_toggle', label: p.enabled ? '停用' : '启用' },
      { value: 'plugin_uninstall', label: '卸载' },
      { value: 'plugin_source', label: '下载源',
        note: '当前：' + (p.sourceLabel || '自动镜像（推荐）') }
    ]), function (v) { pluginAction(v); });
  }
  /* Mirror pool + official fallback. The native side owns the actual URL
     list; here we only persist a source id, so a dead mirror never requires
     an app update -- the user can pin another one in two taps. */
  function openPluginSource() {
    var cur = (S.plugin && S.plugin.source) || 'auto';
    openSheet('插件下载源', opts([
      { value: 'auto', label: '自动镜像（推荐）',
        note: '国内镜像优先，失败自动切换，最后回退 GitHub 官方' },
      { value: 'https://ghproxy.net/', label: '镜像 · ghproxy.net',
        note: '2026-09 单连接测速最快，失败仍回退官方' },
      { value: 'https://gh-proxy.com/', label: '镜像 · gh-proxy.com',
        note: '备用节点，失败仍回退官方' },
      { value: 'https://ghfast.top/', label: '镜像 · ghfast.top',
        note: '备用节点，失败仍回退官方' },
      { value: 'official', label: 'GitHub 官方直连',
        note: '境外网络或已配置代理时使用' }
    ], cur), function (v) {
      var r = act('plugin_source', { value: v });
      if (r.ok) { refresh(); toast('已切换：' + (r.msg || v)); }
      else { toast(r.msg || '切换失败'); }
    }, '单选 · 下次安装 / 更新时生效 · 下载后仍校验 SHA256');
  }
  function openRuleForm() {
    // v0.12.11: all five rule types + group + note are back. Types come from
    // state().ruleTypes (the same enum FilterRule.matches uses), so the editor
    // can never offer a type the engine does not understand.
    var types = (S && S.ruleTypes && S.ruleTypes.length) ? S.ruleTypes : [];
    var typeRows = types.map(function (t, i) {
      return '<button class="opt3' + (i === 0 ? ' on' : '') +
        '" data-ruletype="' + esc(t.value) + '">' +
        '<span class="opt3-radio"></span>' +
        '<span class="opt3-body"><span class="t">' + esc(t.label) + '</span>' +
        '<span class="d">' + esc(t.hint || '') + '</span></span></button>';
    }).join('');
    // F6: restore a previously dismissed draft instead of starting blank.
    var d = ruleDraft || {};
    openSheet('新建读屏过滤规则',
      '<div class="inner-title">匹配类型</div>' + typeRows +
      '<div class="inner-title" style="margin-top:14px">作用范围</div>' +
      '<div class="chips" style="margin-bottom:10px">' +
        '<button class="chip on" data-rulegroup="all">全部 App</button>' +
        '<button class="chip" data-rulegroup="app">按 App</button></div>' +
      '<div class="field" id="qlRulePkgField" hidden>' +
        '<label>App 包名</label><input class="input" id="qlRulePkg" ' +
        'placeholder="例如 com.tencent.mm"></div>' +
      '<div class="field"><label>匹配内容</label>' +
        '<input class="input" id="qlRuleText" placeholder="例如 ^广告.*$ 或 com.foo:id/btn_ad"></div>' +
      '<div class="field"><label>备注（可选）</label>' +
        '<input class="input" id="qlRuleLabel" placeholder="例如 底部广告条"></div>' +
      '<button class="btn primary full" data-rule-add="1">添加规则</button>',
      null, '正则会在保存前校验；写错的规则不会误删内容');
    byId('sheet').dataset.form = 'rule';
    if (d.type) {
      $$('[data-ruletype]').forEach(function (x) {
        x.classList.toggle('on', x.dataset.ruletype === d.type);
      });
    }
    if (d.group) {
      $$('[data-rulegroup]').forEach(function (x) {
        x.classList.toggle('on', x.dataset.rulegroup === d.group);
      });
      show(byId('qlRulePkgField'), d.group === 'app');
    }
    if (d.pkg) { byId('qlRulePkg').value = d.pkg; }
    if (d.pattern) { byId('qlRuleText').value = d.pattern; }
    if (d.label) { byId('qlRuleLabel').value = d.label; }
  }
  function clearHistory() {
    openDialog('清空历史？', '本机 ' + S.history.count + ' 条问答记录将被删除，不可恢复。', '清空', function () {
      var r = act('history_clear', {});
      if (r.ok) { refresh(); toast('已清空'); }
      else { var m = r.msg || '清空失败'; toast(m); persistNotice(false, m); }
    });
  }
  function markChips(sel, val) {
    $$(sel).forEach(function (b) {
      var v = b.dataset.kbfilter || b.dataset.rulefilter || b.dataset.hfilter;
      b.classList.toggle('on', v === val);
    });
  }
  function sheetFor(kind) {
    var cur = kind === 'size' ? String(S.triggerSize)
      : kind === 'timeout' ? String(S.timeout)
      : kind === 'dismiss' ? String(S.autoDismiss) : '';
    if (kind === 'size') {
      return opts([44, 48, 56, 64].map(function (v) {
        return { value: String(v), label: v + ' dp', note: '悬浮按钮边长' };
      }), cur);
    }
    if (kind === 'timeout') {
      return opts([10, 20, 30, 60].map(function (v) {
        return { value: String(v), label: v + ' 秒', note: '请求超时' };
      }), cur);
    }
    if (kind === 'dismiss') {
      return opts([0, 10, 20, 30, 60].map(function (v) {
        return { value: String(v), label: v === 0 ? '常驻' : v + ' 秒',
          note: v === 0 ? '答案卡不自动收起' : '答案卡显示时长' };
      }), cur);
    }
    return opts([{ value: 'ok', label: '确定' }]);
  }
  function sheetValue(kind, v) {
    var key = kind === 'size' ? 'trigger_size' : kind === 'timeout' ? 'timeout'
      : kind === 'dismiss' ? 'auto_dismiss' : '';
    if (!key) { return; }
    var payload = {}; payload[key] = v;
    var r = act('setting', payload);
    if (r.ok) { refresh(); toast('已更新'); } else { toast(r.msg || '设置失败'); }
  }

  // ---------------------------------------------------------------- binding
  var TARGET = 'button, [data-view], [data-sub], [data-activate], [data-copy], ' +
    '[data-plugin], [data-profile], [data-perm], ' +
    '[data-full-endpoint], ' +
    '[data-sheet], [data-chip], [data-kbfilter], [data-rulefilter], [data-hfilter], ' +
    '[data-rule-del], [data-rule-add], [data-ruletype], [data-rulegroup], ' +
    '[data-theme], [data-val], [data-kbid], ' +
    // Clickable .row DIVs (not <button>) need explicit id selectors;
    // otherwise e.target.closest(TARGET) returns null and the
    // switch(el.id) cases below are unreachable dead code.
    '#kbRebuild, #kbExport, #kbImportSnap, #kbImport, #kbNewGroup, ' +
    '#kbRag, #kbClear, ' +
    '[data-cp-preset], [data-cp-apply], [data-kb-save], ' +
    '[data-del-profile], [data-hist-del], #scrim, #globalTaskClose';

  // ---------------------------------------------------------------- tab swipe
  // Horizontal swipe switches the three top-level tabs. Touch is the primary
  // channel (broadest WebView support); a mouse-drag channel is added so the
  // standalone HTML prototype is usable on a desktop too. Both feed the same
  // commitSwipe(), so thresholds and guards cannot drift apart.
  //
  // Deliberately conservative:
  //   * HOME views only -- detail / sub pages keep their back-button semantics
  //   * never while a sheet/dialog/scrim is open
  //   * never from an interactive control (switch, slider, chip, input, row
  //     button ...) -- dragging the opacity slider must not change tabs
  //   * vertical intent (|dy| >> |dx|) cancels the gesture, so normal page
  //     scrolling still works; all listeners are passive, no preventDefault
  //   * no wrap-around at the first/last tab
  var SWIPE_MIN_PX = 56;      // ~14% of a typical 400dp viewport
  var SWIPE_MAX_MS = 800;
  var SWIPE_RATIO  = 1.3;     // |dx| must beat |dy| by this factor

  /* One transform-driven indicator for ALL three tabs. Tapping a tab and
     dragging both move the SAME element, so they can never disagree. */
  function updateSegIndicator(v) {
    var ind = byId('segInd');
    if (!ind) { return; }
    var order = tabOrder();
    var i = order.indexOf(HOME[v] ? v : lastHome);
    if (i < 0) { i = 0; }
    ind.style.transform = 'translate3d(' + (i * 100) + '%,0,0)';
  }

  /* CSS TRANSITION, not @keyframes: a transition retargets smoothly when a
     second tab is tapped mid-flight; a keyframe animation restarts from zero
     (that restart was the "not silky" jank). Two rAF frames replace the old
     forced reflow, and will-change is removed on transitionend. */
  function animateViewTransition(el, dir) {
    if (!el) { return; }
    var start = dir > 0 ? 'ql-from-next' : dir < 0 ? 'ql-from-prev' : '';
    el.classList.remove('ql-run', 'ql-from-next', 'ql-from-prev', 'ql-will');
    if (!start) { el.style.transform = ''; return; }
    el.classList.add('ql-prep', start, 'ql-will');
    var finish = function () {
      el.classList.remove('ql-run', 'ql-from-next', 'ql-from-prev',
        'ql-will', 'ql-prep');
      el.removeEventListener('transitionend', finish);
    };
    requestAnimationFrame(function () {
      requestAnimationFrame(function () {
        el.classList.remove('ql-prep', start);
        el.classList.add('ql-run');
        el.addEventListener('transitionend', finish);
        setTimeout(finish, 320);
      });
    });
  }

  function tabOrder() {
    // Read the DOM, not a hard-coded list: the seg bar stays the single source
    // of truth for both order and labels.
    return $$('#seg [data-view]').map(function (b) { return b.dataset.view; });
  }
  function overlaysOpen() {
    // DOM state, NOT geometry: .sheet/.dialog are always laid out (they are
    // merely translated / transparent), so a getBoundingClientRect() check
    // would report "overlay open" 100% of the time and block every swipe.
    return ['sheet', 'dialog', 'scrim'].some(function (id) {
      var e = byId(id);
      return !!e && e.classList.contains('show');
    });
  }
  function interactiveTarget(t) {
    if (!t || !t.closest) { return true; }
    // The seg buttons themselves are NOT a swipe surface: a drag there would
    // fire both the swipe AND the button's click, fighting each other. Swipe
    // from the content area instead; tapping a tab still works normally.
    return !!t.closest('input, textarea, select, button, .sw, .radio, .chip, ' +
      '.opt, .stage, .sheet, .dialog, .scrim, [contenteditable="true"], ' +
      '[data-sw], [data-chip], [data-profile], [data-kbid], [data-sub]');
  }
  function swipeAllowed(target) {
    return !!HOME[view] && !overlaysOpen() && !interactiveTarget(target);
  }
  function commitSwipe(dx, dy, dt) {
    if (dt > SWIPE_MAX_MS) { return false; }
    if (Math.abs(dx) < SWIPE_MIN_PX) { return false; }
    if (Math.abs(dx) < Math.abs(dy) * SWIPE_RATIO) { return false; }
    var order = tabOrder();
    var i = order.indexOf(view);
    var j = i + (dx < 0 ? 1 : -1);
    if (i < 0 || j < 0 || j >= order.length) { return false; }
    var from = view;
    showView(order[j], dx < 0 ? 1 : -1);
    if (window.QL) { QL.log('WEBUI_SWIPE_OK ' + from + ' -> ' + order[j]); }
    return true;
  }

  function setupTabSwipe() {
    var host = byId('scroll') || document.body;
    var st = null;

    function begin(x, y, target) {
      st = swipeAllowed(target) ? { x: x, y: y, t: Date.now(), dead: false } : null;
    }
    /* Live drag feedback: the content and the SAME indicator follow the
       finger with a damped transform (compositor-only). On release the CSS
       transition snaps back or the new page slides in. */
    function applyDrag(dx) {
      // #2 ONLY the active .view moves. #homeViews contains the segmented
      // tab bar -- transforming it made the tabs slide with the page.
      // The tab bar is also position:sticky in CSS, so it stays fixed
      // while the content scrolls and while this drag transform runs.
      var el = byId(HOME[view] || 'view-answer'), ind = byId('segInd');
      var d = Math.max(-52, Math.min(52, dx * 0.26));
      if (el) {
        el.classList.add('ql-drag');
        el.style.transform = 'translate3d(' + d + 'px,0,0)';
      }
      if (ind) {
        var order = tabOrder(), i = order.indexOf(view);
        ind.style.transform = 'translate3d(calc(' + (i * 100) + '% + ' +
          (dx * 0.10) + 'px),0,0)';
      }
    }
    function clearDrag() {
      var el = byId(HOME[view] || 'view-answer');
      if (el) { el.classList.remove('ql-drag'); el.style.transform = ''; }
      updateSegIndicator(view);
    }
    function move(x, y, ev) {
      if (!st) { return; }
      var dx = x - st.x, dy = y - st.y;
      // A clearly vertical drag is page scrolling, abort early.
      if (Math.abs(dy) > 12 && Math.abs(dy) > Math.abs(dx) * 1.15) {
        st.dead = true; clearDrag();
      }
      if (!st.dead && Math.abs(dx) > 8 && Math.abs(dx) > Math.abs(dy)) {
        st.horizontal = true; applyDrag(dx);
      }
      // Desktop only: stop text selection once the drag is clearly horizontal.
      if (ev && ev.type === 'mousemove' && Math.abs(dx) > 10 &&
          typeof ev.preventDefault === 'function') { ev.preventDefault(); }
    }
    function end(x, y) {
      if (!st) { return; }
      var s = st; st = null;
      clearDrag();
      if (s.dead) { return; }
      commitSwipe(x - s.x, y - s.y, Date.now() - s.t);
    }
    function cancel() { st = null; clearDrag(); }

    // --- touch (primary) ---
    host.addEventListener('touchstart', function (e) {
      if (e.touches.length !== 1) { st = null; return; }
      var t = e.touches[0];
      begin(t.clientX, t.clientY, e.target);
    }, { passive: true });
    host.addEventListener('touchmove', function (e) {
      if (!st || e.touches.length !== 1) { if (e.touches.length > 1) { st = null; } return; }
      var t = e.touches[0];
      move(t.clientX, t.clientY, null);
    }, { passive: true });
    host.addEventListener('touchend', function (e) {
      var t = e.changedTouches && e.changedTouches[0];
      if (t) { end(t.clientX, t.clientY); } else { st = null; }
    }, { passive: true });
    host.addEventListener('touchcancel', cancel, { passive: true });

    // --- mouse (desktop prototype / headless verification) ---
    host.addEventListener('mousedown', function (e) {
      if (e.button !== 0) { return; }
      begin(e.clientX, e.clientY, e.target);
    });
    document.addEventListener('mousemove', function (e) {
      if (!st) { return; }
      move(e.clientX, e.clientY, e);
    });
    document.addEventListener('mouseup', function (e) {
      if (st) { end(e.clientX, e.clientY); }
    });
  }

  function bind() {
    // Idempotent: __qlReady() can be called more than once (state refresh,
    // WebView restore, headless re-init). Without this guard every call adds
    // ANOTHER document click listener, and the second listener runs AFTER the
    // first one already cleared sheetPick -- silently swallowing the picker
    // callback. One listener is the correct model.
    if (window.__qlBound) { return; }
    window.__qlBound = true;
    // #1 A dedicated listener, not just TARGET: the dimmed area is a plain
    // DIV with no dataset, and a click on it must dismiss the overlay even
    // when the tap lands on a padding gap inside the phone frame.
    var scrimEl = byId('scrim');
    if (scrimEl) {
      scrimEl.addEventListener('click', function (e) {
        e.stopPropagation(); closeOverlays();
      });
    }
    document.addEventListener('click', function (e) {
      var el = e.target.closest(TARGET);
      if (!el) { return; }
      var ds = el.dataset || {};

      // Sheet option ----------------------------------------------------
      if (ds.val !== undefined && el.classList.contains('opt3')) {
        var pick = sheetPick; closeOverlays(); if (pick) { pick(ds.val); } return;
      }
      if (ds.ruleAdd) {
        var pattern = (byId('qlRuleText') || {}).value || '';
        var label = (byId('qlRuleLabel') || {}).value || '';
        var typeEl = document.querySelector('[data-ruletype].on');
        var groupEl = document.querySelector('[data-rulegroup].on');
        var appScoped = !!groupEl && groupEl.dataset.rulegroup === 'app';
        var pkg = appScoped ? ((byId('qlRulePkg') || {}).value || '') : '';
        var type = typeEl ? typeEl.dataset.ruletype : 'text_regex';
        if (!pattern.trim()) { toast('请填写匹配内容'); return; }
        if (appScoped && !pkg.trim()) { toast('请填写 App 包名'); return; }
        var ra = act('rule_add', {
          type: type, scopePkg: pkg.trim(),
          pattern: pattern.trim(), label: label.trim()
        });
        // Keep the sheet open on a validation error so the bad regex can be
        // fixed instead of silently discarded.
        if (!ra.ok) { toast(ra.msg || '添加失败'); return; }
        closeOverlays(); ruleDraft = null; refresh();
        // F2/F5: surface the host's honest note ("filter is off" / "no reads
        // of this App yet") instead of a blanket "已添加规则".
        toast(ra.msg || '已添加规则');
        return;
      }
      if (ds.fullEndpoint !== undefined) {
        el.classList.toggle('on');
        return;
      }
      if (ds.ruletype) {
        $$('[data-ruletype]').forEach(function (b) {
          b.classList.toggle('on', b === el);
        });
        return;
      }
      if (ds.rulegroup) {
        $$('[data-rulegroup]').forEach(function (b) {
          b.classList.toggle('on', b === el);
        });
        show(byId('qlRulePkgField'), ds.rulegroup === 'app');
        return;
      }
      if (ds.view) {
        var order = tabOrder(), from = order.indexOf(view), to = order.indexOf(ds.view);
        showView(ds.view, to > from ? 1 : (to < from ? -1 : 0));
        return;
      }
      if (ds.sub) { openSub(ds.sub); return; }
      if (ds.sheet) {
        var SHEET_TITLES = { size: '悬浮按钮尺寸', timeout: '请求超时', dismiss: '自动收起' };
        openSheet(SHEET_TITLES[ds.sheet] || '选择', sheetFor(ds.sheet),
          function (v) { sheetValue(ds.sheet, v); },
          '单选，立即生效并刷新悬浮窗');
        return;
      }
      if (ds.kbid) {
        var kbId = ds.kbid;
        openSheet('资料操作', opts([
          { value: 'edit', label: '编辑资料', note: '改名称、绑定 App 与全文' },
          { value: 'toggle', label: '启用 / 停用', note: '切换是否参与检索' },
          { value: 'delete', label: '删除资料', note: '从本机移除这条资料' }
        ]), function (v) {
          if (v === 'toggle') {
            var t = act('kb_toggle', { id: kbId }); if (t.ok) { refresh(); }
          } else if (v === 'edit') {
            openKbEditor(kbId);
          } else if (v === 'delete') {
            var k = act('kb_get', { id: kbId });
            var nm = k.ok && k.entry ? k.entry.name : '这条资料';
            openDialog('删除资料？', '「' + nm + '」将从本机移除，索引会同步更新。', '删除', function () {
              var d = act('kb_delete', { id: kbId });
              if (d.ok) { refresh(); toast('已删除'); } else { toast(d.msg || '删除失败'); }
            });
          }
        }, '选择要执行的操作');
        return;
      }
      if (ds.activate) { e.stopPropagation(); setActive(ds.activate); return; }
      if (ds.perm) { act('open_permission', { which: ds.perm }); return; }
      if (ds.permstate !== undefined) {
        var rowEl = el.closest('[data-perm]');
        act('open_permission', { which: rowEl ? rowEl.dataset.perm : 'a11y' }); return;
      }
      if (ds.ruleDel) {
        var rd = act('rule_delete', { id: ds.ruleDel });
        if (rd.ok) { refresh(); toast('已删除规则'); } else { toast(rd.msg || '删除失败'); }
        return;
      }
      if (ds.copy !== undefined) { act('copy', { text: ds.copy }); toast('已复制答案'); return; }
      if (ds.kbfilter) { kbFilter = ds.kbfilter; markChips('[data-kbfilter]', kbFilter); renderLists(); return; }
      if (ds.rulefilter) { ruleFilter = ds.rulefilter; markChips('[data-rulefilter]', ruleFilter); renderLists(); return; }
      if (ds.hfilter) { histFilter = ds.hfilter; markChips('[data-hfilter]', histFilter); renderLists(); return; }
      if (ds.chip === 'theme') {
        var MODES = { '跟随系统': 'system', '浅色': 'light', '深色': 'dark' };
        var mode = MODES[el.textContent.trim()] || 'system';
        var t = act('appearance', { mode: mode });
        if (t.ok) { refresh(); toast('已设为「' + el.textContent.trim() + '」'); }
        else { toast(t.msg || '设置失败'); }
        return;
      }
      if (ds.chip === 'color') {
        if (el.textContent.trim() === '自定义') { openColorPicker(); return; }
        var c = act('accent', { value: '跟随主题' });
        if (c.ok) { refresh(); toast('已跟随主题'); } else { toast(c.msg || '设置失败'); }
        return;
      }
      if (ds.cpPreset) { cpFromHex(ds.cpPreset); return; }
      if (ds.cpApply) {
        if (!cpFromHex((byId('cpHex') || {}).value || cp.hex)) {
          toast('请输入 6 位 HEX 颜色'); return;
        }
        var ccr = act('accent_custom', { hex: cp.hex });
        if (ccr.ok) { closeOverlays(); refresh(); toast('已应用自定义配色'); }
        else { toast(ccr.msg || '设置失败'); }
        return;
      }
      if (ds.kbSave) { if (sheetPick) { sheetPick(); } return; }
      if (ds.delProfile) {
        var dpId = ds.delProfile, dpName = '';
        (S.configs || []).forEach(function (c) { if (c.id === dpId) { dpName = c.name; } });
        openDialog('删除配置？',
          '「' + (dpName || '该配置') + '」将从本机移除，知识库与历史不受影响。',
          '删除', function () {
            var d = act('config_delete', { id: dpId });
            if (d.ok) { refresh(); toast('已删除'); } else { toast(d.msg || '删除失败'); }
          });
        return;
      }
      if (ds.histDel) {
        openDialog('删除这条记录？', '该问答记录将从本机移除。', '删除', function () {
          var d = act('history_delete', { id: ds.histDel });
          if (d.ok) { refresh(); toast('已删除'); } else { toast(d.msg || '删除失败'); }
        });
        return;
      }
      if (ds.chip === 'shape') {
        var sh = act('setting', { trigger_shape: el.textContent.trim() });
        if (sh.ok) { scheduleRefresh(); } else { toast(sh.msg || '设置失败'); }
        return;
      }
      if (ds.sw !== undefined && ds.sw !== '') {
        var key = ds.sw;
        if (key === 'floatingTrigger' && !S.overlay) {
          toast('请先开启「悬浮窗权限」');
          act('open_permission', { which: 'overlay' });
          return;
        }
        if (key.indexOf('kb:') === 0) {
          var kr = act('kb_toggle', { id: key.slice(3) }); if (kr.ok) { refresh(); } return;
        }
        if (key.indexOf('rule:') === 0) {
          var rr = act('rule_toggle', { id: key.slice(5) }); if (rr.ok) { refresh(); } return;
        }
        var sw = act('toggle', { key: key });
        if (sw.ok) { scheduleRefresh(); } else { toast(sw.msg || '设置失败'); }
        return;
      }
      if (ds.plugin !== undefined) { openPluginPanel(); return; }
      if (ds.profile) { openDetail(ds.profile); return; }

      switch (el.id) {
        case 'globalTaskClose': dismissGlobalTask(); break;
        case 'backBtn': goBack(); break;
        case 'modelStrip': case 'openConn': openDetail(S.active.id); break;
        case 'saveEdit': saveForm(); break;
        case 'newProfile':
          var np = act('config_new', {});
          if (np.ok) { refresh(); editingId = np.id; fillForm(np.config || {}); showView('detail'); renderProfiles(); }
          else { toast(np.msg || '新建失败'); }
          break;
        case 'testConn': testConnection(false); break;
        case 'fetchModels': testConnection(true); break;
        case 'goKnowledge': openSub('knowledge'); break;
        case 'goFilter': openSub('filter'); break;
        case 'goHistory': openSub('history'); break;
        case 'kbImport': openKbImport(); break;
        case 'kbExport':
          asyncBegin('正在选择快照保存位置…');
          pickFile('kb_export_snapshot', function (r) {
            asyncEnd(r.ok, r.msg || (r.ok ? '快照已导出' : '导出失败'));
            refresh(); toast(r.msg || (r.ok ? '已导出' : '导出失败'));
          }); break;
        case 'kbImportSnap':
          asyncBegin('正在选择快照文件…');
          pickFile('kb_import_snapshot', function (r) {
            asyncEnd(r.ok, r.msg || (r.ok ? '快照已导入' : '导入失败'));
            refresh(); toast(r.msg || (r.ok ? '已导入' : '导入失败'));
          }); break;
        case 'kbNewGroup': openKbNew(); break;
        case 'kbClear': kbClear(); break;
        case 'kbRag': openRagOptions(); break;
        case 'kbRebuild':
          asyncBegin('正在增量重建索引…');
          actAsync('rebuild', {}, function (r) {
            asyncEnd(r.ok, r.msg || (r.ok ? '索引重建完成' : '重建失败'));
            refresh(); toast(r.msg || (r.ok ? '重建完成' : '重建失败'));
          }); break;
        case 'kbPluginEnable': pluginAction('plugin_toggle'); break;
        case 'kbPluginMain': pluginAction(S.plugin && S.plugin.installed ? 'plugin_update' : 'plugin_install'); break;
        case 'newRule': openRuleForm(); break;
        case 'acceptSuggest': {
          var sugA = (S.suggestions || [])[0] || {};
          var ar = act('rule_accept', { id: sugA.id || '' });
          // G3: the native result knows whether it ADDED, RE-ENABLED or
          // refused. Never hardcode a success message the bridge did not send.
          if (ar.ok) { refresh(); toast(ar.msg || '已添加规则'); }
          else { toast(ar.msg || '添加失败'); }
          break;
        }
        case 'ignoreSuggest': {
          var sugI = (S.suggestions || [])[0] || {};
          var ig = act('rule_ignore', { id: sugI.id || '' });
          if (ig.ok) { refresh(); toast('已忽略建议'); }
          else { toast(ig.msg || '忽略失败'); }
          break;
        }
        case 'clearHist': clearHistory(); break;
        case 'dlgOk': var ok = dlgOk; closeOverlays(); if (ok) { ok(); } break;
        case 'dlgCancel': closeOverlays(); break;
        case 'scrim': closeOverlays(); break;
        default: break;
      }
    });

    var hs = byId('histSearch');
    if (hs) {
      // INP: a keystroke must not walk every row synchronously. 120 ms
      // debounce, and one batched write in a frame.
      var hsTimer = null;
      hs.addEventListener('input', function () {
        clearTimeout(hsTimer);
        hsTimer = setTimeout(function () {
          var kw = hs.value.trim().toLowerCase();
          $$('#histList .hist').forEach(function (r) {
            r.style.display = !kw || r.textContent.toLowerCase().indexOf(kw) >= 0 ? '' : 'none';
          });
        }, 120);
      });
    }
    var ai = byId('alphaInput');
    if (ai) {
      // Live preview while dragging (no native call on every tick).
      ai.addEventListener('input', function () {
        var pct = Math.max(40, Math.min(100, parseInt(ai.value, 10) || 78));
        setText('alphaLabel', pct + '%');
        var op = String(pct / 100);
        var an = document.querySelector('.stage .answer');
        if (an) { an.style.opacity = op; }
        // v0.12.5 #4: the trigger follows the SAME live preview.
        var tr = document.querySelector('.stage .trigger');
        if (tr) { tr.style.opacity = op; }
      });
      ai.addEventListener('change', function () {
        var pct = Math.max(40, Math.min(100, parseInt(ai.value, 10) || 78));
        var r = act('alpha', { value: Math.round(pct * 255 / 100) });
        // The native action itself rebuilds the overlay now (#5): no button.
        if (r.ok) { refresh(); toast('已实时应用'); }
        else { toast(r.msg || '设置失败'); }
      });
    }
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { dismissOrBack(); }
    });
    // v0.12.19: a test result is bound to the EXACT form values. Any edit
    // (including the 完整端点 toggle) must retract the 保存 button, otherwise
    // the user could change the URL after a passing test and still save it
    // as "verified". Native ConnTrust.adopt() is the second, authoritative
    // gate; this is the visible one.
    var invalidateSave = function () { show(byId('saveRow'), false); };
    ['fName', 'fUrl', 'fKey', 'fModel', 'fPrompt'].forEach(function (id) {
      var el = byId(id);
      if (el) { el.addEventListener('input', invalidateSave); }
    });
    var fe = byId('fFullEndpoint');
    if (fe) { fe.addEventListener('click', invalidateSave); }
    setupTabSwipe();
  }

  // ---------------------------------------------------------------- bootstrap
  window.__qlReady = function (json) {
    S = parse(json, null);
    if (!S) { if (window.QL) { QL.log('__qlReady: unparsable state'); } return; }
    render(); showView('answer'); bind();
    if (S.fileRecovery) { window.__qlFileRecovery(S.fileRecovery); }
    var qm = /[?&]view=([a-z]+)/.exec(location.search);
    var qv = qm ? qm[1] : null;
    if (qv && TITLES[qv]) { openSub(qv); }
    document.documentElement.classList.add('ql-ready');
    if (window.QL) { QL.log('WEBUI_READY view=' + view); }
  };
})();
