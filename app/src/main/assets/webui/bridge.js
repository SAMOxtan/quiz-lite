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

  var $ = function (s) { return document.querySelector(s); };
  var $$ = function (s) { return Array.prototype.slice.call(document.querySelectorAll(s)); };
  var byId = function (id) { return document.getElementById(id); };
  var S = null;
  var view = 'answer', sub = 'knowledge', lastHome = 'answer';
  var kbFilter = 'all', ruleFilter = 'all', histFilter = 'all';
  var seq = 0, pending = {}, dlgOk = null, sheetPick = null, editingId = null;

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
    // .backbar, .scrim, .sheet and .dialog are all CSS state-driven
    // (display/transform/opacity + `.show`), not attribute-driven.
    if (el.classList.contains('backbar') || el.classList.contains('scrim') ||
        el.classList.contains('sheet') || el.classList.contains('dialog')) {
      el.classList.toggle('show', !!on);
    }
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
    pending[id] = cb || function (r) { toast(r.msg || '完成'); };
    if (window.QL) { QL.actAsync(name, JSON.stringify(payload || {}), id); }
    else { window.__ql_cb(id, JSON.stringify({ ok: false, msg: '原生桥未就绪' })); }
  }
  window.__ql_cb = function (id, json) {
    var cb = pending[id]; delete pending[id];
    var r = parse(json, { ok: false, msg: '空响应' });
    if (cb) { cb(r); } else { toast(r.msg || '完成'); }
  };
  window.__qlApplyTheme = function (dark) {
    document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
    if (S) { S.effectiveDark = !!dark; }
  };
  window.__qlRefresh = function (json) { S = parse(json, S); render(); };
  window.__qlBack = function () {
    if (view === 'detail' || view === 'sub') { goBack(); return '1'; }
    closeOverlays();
    return '0';
  };
  function refresh() { if (window.QL) { S = parse(QL.state(), S); render(); } }

  // ---------------------------------------------------------------- views
  var HOME = { answer: 'view-answer', data: 'view-data', appearance: 'view-appearance' };
  var SUBS = { knowledge: 'sub-knowledge', filter: 'sub-filter', history: 'sub-history' };
  var TITLES = { knowledge: '知识库', filter: '读屏过滤规则', history: '历史问答' };

  function showView(v, swipeDir) {
    view = v;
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
    var sc = byId('scroll'); if (sc) { sc.scrollTop = 0; }
    if (swipeDir && HOME[v]) { animateSwipeIn(byId(HOME[v]), swipeDir); }
  }
  function openSub(name) { sub = name; showView('sub'); render(); }
  function openDetail(id) {
    editingId = id || S.active.id;
    var c = null;
    (S.configs || []).forEach(function (x) { if (x.id === editingId) c = x; });
    fillForm(c || S.active);
    showView('detail'); renderProfiles();
  }
  function goBack() { showView(lastHome); }

  // ---------------------------------------------------------------- overlays
  function openSheet(title, html, onPick) {
    sheetPick = onPick;
    byId('sheetTitle').textContent = title;
    byId('sheetOpts').innerHTML = html;
    show(byId('sheet'), true); show(byId('scrim'), true);
  }
  function opts(list) {
    return list.map(function (o) {
      return '<button class="opt" data-val="' + esc(o.value) + '">' +
        '<span>' + esc(o.label) + '</span>' +
        (o.note ? '<span class="d">' + esc(o.note) + '</span>' : '') + '</button>';
    }).join('');
  }
  function openDialog(title, body, okLabel, onOk) {
    dlgOk = onOk;
    byId('dlgTitle').textContent = title;
    byId('dlgBody').textContent = body;
    byId('dlgOk').textContent = okLabel || '确定';
    show(byId('dialog'), true); show(byId('scrim'), true);
  }
  function closeOverlays() {
    show(byId('sheet'), false); show(byId('dialog'), false); show(byId('scrim'), false);
    dlgOk = null; sheetPick = null;
  }

  // ---------------------------------------------------------------- render
  function render() {
    if (!S) { return; }
    window.__qlApplyTheme(S.effectiveDark);
    renderPerm(); renderModel(); renderAppearance(); renderPlugin();
    renderCounts(); renderLists();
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
  function renderModel() {
    var a = S.active || {};
    var n = byId('modelName'); if (n) { n.textContent = a.name || '未配置'; }
    var m = byId('modelMeta');
    if (m) { m.textContent = (a.baseUrl || '—') + ' · ' + (a.model || '—'); }
    var p = byId('modelPill'); if (p) { p.textContent = '生效中'; }
    var l = byId('activeLabel');
    if (l) { l.textContent = (a.name || '未配置') + ' · ' + (a.model || '—'); }
    var d = byId('modelDot');
    if (d) { d.classList.toggle('off', !(S.engine && S.engine.ready)); }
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
    var stage = document.querySelector('.stage');
    if (stage) {
      var op = String(Math.max(0.4, Math.min(1, S.alpha / 255)));
      $$('.stage .answer, .stage .trigger').forEach(function (c) { c.style.opacity = op; });
    }
    var dc = byId('dismissCur'); if (dc) { dc.textContent = S.autoDismiss + ' 秒'; }
    var sc = byId('sizeCur'); if (sc) { sc.textContent = S.triggerSize + ' dp'; }
    var tc = byId('timeoutCur'); if (tc) { tc.textContent = S.timeout + ' 秒'; }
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
      line.textContent = p.installed ? '已安装 v' + (p.version || '?') + ' · 9.0 MB'
        : '未安装 · 安装后可解析 PDF / Office';
    }
    var en = byId('kbPluginEnable'); if (en) { en.textContent = p.enabled ? '停用' : '启用'; }
    var main = byId('kbPluginMain');
    if (main) { main.textContent = p.installed ? '更新' : '安装'; }
  }
  function renderCounts() {
    var rc = byId('ruleCount');
    if (rc) { rc.textContent = S.rules.count + ' 条 · ' + S.rules.enabled + ' 条启用'; }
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
          '<div class="d">' + esc(r.typeLabel || r.type) + '</div></div>' +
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
          '</div></div><span class="chev">' + qlUse('chev-down') + '</span></div></div>';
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
        '<div class="t">' + esc(c.name) + (c.active ? ' · 生效中' : '') + '</div>' +
        '<div class="d">' + esc(c.baseUrl) + ' · ' + esc(c.model) + '</div></div></div>';
    }).join('');
  }
  function fillForm(c) {
    var map = { fName: 'name', fUrl: 'baseUrl', fKey: 'apiKey', fModel: 'model', fPrompt: 'systemPrompt' };
    Object.keys(map).forEach(function (id) {
      var el = byId(id); if (el) { el.value = c[map[id]] || ''; }
    });
  }

  // ---------------------------------------------------------------- actions
  function setActive(id) {
    var r = act('config_active', { id: id });
    if (r.ok) { refresh(); toast('已切换生效配置'); } else { toast(r.msg || '切换失败'); }
  }
  function saveForm() {
    var payload = { id: editingId };
    var map = { fName: 'name', fUrl: 'baseUrl', fKey: 'apiKey', fModel: 'model', fPrompt: 'systemPrompt' };
    Object.keys(map).forEach(function (id) {
      payload[map[id]] = (byId(id) || {}).value || '';
    });
    var r = act('config_save', payload);
    if (r.ok) { refresh(); toast('已保存并启用'); showView('answer'); }
    else { toast(r.msg || '保存失败'); }
  }
  function testConnection() {
    var box = byId('connResult'), t = byId('connResultT'), d = byId('connResultD');
    show(box, true); t.textContent = '测试中…'; d.textContent = '正在连接网关';
    actAsync('test_connection', {}, function (r) {
      t.textContent = r.ok ? '连接成功' : '获取失败，可手动填写';
      d.textContent = r.msg || ''; box.classList.toggle('err', !r.ok);
      if (r.ok && r.models && r.models.length) {
        openSheet('选择模型', opts(r.models.map(function (m) { return { value: m, label: m }; })),
          function (v) { var el = byId('fModel'); if (el) { el.value = v; } toast('已填入 ' + v); });
      }
    });
  }
  function pluginAction(name) {
    actAsync(name, {}, function (r) { if (r.ok) { refresh(); } toast(r.msg || (r.ok ? '完成' : '失败')); });
  }
  function openPluginPanel() {
    var p = S.plugin || {};
    openSheet('增强解析插件', opts([
      { value: 'plugin_probe', label: '自检', note: '检查插件与 native 库是否可加载' },
      { value: 'plugin_install', label: p.installed ? '更新到新版本' : '安装插件' },
      { value: 'plugin_toggle', label: p.enabled ? '停用' : '启用' },
      { value: 'plugin_uninstall', label: '卸载' }
    ]), function (v) { pluginAction(v); });
  }
  function openRuleForm() {
    openSheet('新建读屏过滤规则',
      '<div class="field"><label>匹配文字</label><input class="input" id="qlRuleText" placeholder="例如 底部广告条"></div>' +
      '<div class="field"><label>按 App 包名（留空=全部 App）</label>' +
      '<input class="input" id="qlRulePkg" placeholder="例如 com.tencent.mm"></div>' +
      '<button class="btn primary full" data-rule-add="1">添加规则</button>',
      null);
  }
  function clearHistory() {
    openDialog('清空历史？', '本机 ' + S.history.count + ' 条问答记录将被删除，不可恢复。', '清空', function () {
      var r = act('history_clear', {});
      if (r.ok) { refresh(); toast('已清空'); } else { toast(r.msg || '清空失败'); }
    });
  }
  function nativeOnly(label, activity, action) {
    var r = act('open_native', { activity: activity, action: action || '' });
    toast(r.ok ? (r.msg || ('已打开' + label)) : (r.msg || '无法打开'));
  }
  function markChips(sel, val) {
    $$(sel).forEach(function (b) {
      var v = b.dataset.kbfilter || b.dataset.rulefilter || b.dataset.hfilter;
      b.classList.toggle('on', v === val);
    });
  }
  function sheetFor(kind) {
    if (kind === 'size') {
      return opts([44, 48, 56, 64].map(function (v) { return { value: String(v), label: v + ' dp' }; }));
    }
    if (kind === 'timeout') {
      return opts([10, 20, 30, 60].map(function (v) { return { value: String(v), label: v + ' 秒' }; }));
    }
    if (kind === 'dismiss') {
      return opts([0, 10, 20, 30, 60].map(function (v) {
        return { value: String(v), label: v === 0 ? '常驻' : v + ' 秒' };
      }));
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
    '[data-plugin], [data-kbgroup], [data-profile], [data-perm], [data-swp], ' +
    '[data-sheet], [data-chip], [data-kbfilter], [data-rulefilter], [data-hfilter], ' +
    '[data-rule-del], [data-rule-add], [data-theme], [data-val], [data-kbid]';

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

  function animateSwipeIn(el, dir) {
    // WAAPI leaves no inline-style residue and degrades to "no animation" on
    // WebViews without Element.animate. Decoration must never break a tab switch.
    if (!el || typeof el.animate !== 'function') { return; }
    try {
      el.animate([
        { transform: 'translateX(' + (dir * 28) + 'px)', opacity: 0.55 },
        { transform: 'translateX(0)', opacity: 1 }
      ], { duration: 190, easing: 'cubic-bezier(.2,.8,.2,1)' });
    } catch (e) { /* decoration only */ }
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
    function move(x, y, ev) {
      if (!st) { return; }
      var dx = x - st.x, dy = y - st.y;
      // A clearly vertical drag is page scrolling, abort early.
      if (Math.abs(dy) > 12 && Math.abs(dy) > Math.abs(dx) * 1.15) { st.dead = true; }
      // Desktop only: stop text selection once the drag is clearly horizontal.
      if (ev && ev.type === 'mousemove' && Math.abs(dx) > 10 &&
          typeof ev.preventDefault === 'function') { ev.preventDefault(); }
    }
    function end(x, y) {
      if (!st) { return; }
      var s = st; st = null;
      if (s.dead) { return; }
      commitSwipe(x - s.x, y - s.y, Date.now() - s.t);
    }
    function cancel() { st = null; }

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
    document.addEventListener('click', function (e) {
      var el = e.target.closest(TARGET);
      if (!el) { return; }
      var ds = el.dataset || {};

      // Sheet option ----------------------------------------------------
      if (ds.val !== undefined && el.classList.contains('opt')) {
        var pick = sheetPick; closeOverlays(); if (pick) { pick(ds.val); } return;
      }
      if (ds.ruleAdd) {
        var text = (byId('qlRuleText') || {}).value || '';
        var pkg = (byId('qlRulePkg') || {}).value || '';
        if (!text.trim()) { toast('请填写匹配文字'); return; }
        var ra = act('rule_add', { scopePkg: pkg.trim(), pattern: text.trim() });
        closeOverlays();
        if (ra.ok) { refresh(); toast('已添加规则'); } else { toast(ra.msg || '添加失败'); }
        return;
      }
      if (ds.view) { showView(ds.view); return; }
      if (ds.sub) { openSub(ds.sub); return; }
      if (ds.sheet) {
        openSheet('选择', sheetFor(ds.sheet), function (v) { sheetValue(ds.sheet, v); }); return;
      }
      if (ds.kbid) {
        var kbId = ds.kbid;
        openSheet('资料操作', opts([
          { value: 'toggle', label: '启用 / 停用', note: '切换是否参与检索' },
          { value: 'edit', label: '在原生页编辑', note: '可改名称、绑定 App 与全文' }
        ]), function (v) {
          if (v === 'toggle') {
            var t = act('kb_toggle', { id: kbId }); if (t.ok) { refresh(); }
          } else if (v === 'edit') {
            nativeOnly('资料编辑', 'knowledge', '');
          }
        });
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
        var c = act('accent', { value: el.textContent.trim() });
        if (c.ok) { refresh(); } else { toast(c.msg || '设置失败'); }
        return;
      }
      if (ds.chip === 'shape') {
        var sh = act('setting', { trigger_shape: el.textContent.trim() });
        if (sh.ok) { refresh(); } else { toast(sh.msg || '设置失败'); }
        return;
      }
      if (ds.chip === 'theme') { el.classList.toggle('on'); return; }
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
        if (sw.ok) { refresh(); } else { toast(sw.msg || '设置失败'); }
        return;
      }
      if (ds.plugin !== undefined) { openPluginPanel(); return; }
      if (ds.kbgroup) { nativeOnly('知识库', 'knowledge', ''); return; }
      if (ds.profile) { openDetail(ds.profile); return; }
      if (ds.ruletype || ds.rulegroup || ds.rulegroupNew || ds.ruleon !== undefined) {
        el.classList.toggle('on'); return;
      }

      switch (el.id) {
        case 'backBtn': goBack(); break;
        case 'modelStrip': case 'openConn': openDetail(S.active.id); break;
        case 'saveEdit': saveForm(); break;
        case 'cancelEdit': showView(lastHome); break;
        case 'newProfile':
          var np = act('config_new', {});
          if (np.ok) { refresh(); editingId = np.id; fillForm(np.config || {}); showView('detail'); renderProfiles(); }
          else { toast(np.msg || '新建失败'); }
          break;
        case 'delProfile':
          openDialog('删除配置？', '「' + (S.active.name || '') + '」将从本机移除，知识库与历史不受影响。',
            '删除', function () {
              var d = act('config_delete', { id: editingId });
              if (d.ok) { refresh(); showView(lastHome); toast('已删除'); }
              else { toast(d.msg || '删除失败'); }
            });
          break;
        case 'testConn': case 'fetchModels': testConnection(); break;
        case 'goKnowledge': openSub('knowledge'); break;
        case 'goFilter': openSub('filter'); break;
        case 'goHistory': openSub('history'); break;
        case 'kbImport': nativeOnly('导入资料', 'knowledge', 'import_file'); break;
        case 'kbExport': nativeOnly('导出快照', 'knowledge', 'export_snapshot'); break;
        case 'kbImportSnap': nativeOnly('导入快照', 'knowledge', 'import_snapshot'); break;
        case 'kbNewGroup': nativeOnly('新建分组', 'knowledge', 'new_group'); break;
        case 'kbRebuild':
          toast('正在增量重建…');
          actAsync('rebuild', {}, function (r) { refresh(); toast(r.msg || (r.ok ? '重建完成' : '重建失败')); });
          break;
        case 'kbPluginEnable': pluginAction('plugin_toggle'); break;
        case 'kbPluginMain': pluginAction(S.plugin && S.plugin.installed ? 'plugin_update' : 'plugin_install'); break;
        case 'newRule': case 'saveRule': openRuleForm(); break;
        case 'acceptSuggest':
          var ar = act('rule_add', { scopePkg: '', pattern: '底部广告条' });
          if (ar.ok) { refresh(); toast('已添加规则'); }
          show(byId('suggestCard'), false);
          break;
        case 'ignoreSuggest': show(byId('suggestCard'), false); break;
        case 'clearHist': clearHistory(); break;
        case 'dlgOk': var ok = dlgOk; closeOverlays(); if (ok) { ok(); } break;
        case 'dlgCancel': closeOverlays(); break;
        case 'scrim': closeOverlays(); break;
        case 'themeBtn': window.__qlApplyTheme(!S.effectiveDark); break;
        default: break;
      }
    });

    var hs = byId('histSearch');
    if (hs) {
      hs.addEventListener('input', function () {
        var kw = hs.value.trim().toLowerCase();
        $$('#histList .hist').forEach(function (r) {
          r.style.display = !kw || r.textContent.toLowerCase().indexOf(kw) >= 0 ? '' : 'none';
        });
      });
    }
    var ai = byId('alphaInput');
    if (ai) {
      ai.addEventListener('change', function () {
        var pct = Math.max(40, Math.min(100, parseInt(ai.value, 10) || 78));
        var r = act('alpha', { value: Math.round(pct * 255 / 100) });
        if (r.ok) { refresh(); } else { toast(r.msg || '设置失败'); }
      });
    }
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { closeOverlays(); }
    });
    setupTabSwipe();
  }

  // ---------------------------------------------------------------- bootstrap
  window.__qlReady = function (json) {
    S = parse(json, null);
    if (!S) { if (window.QL) { QL.log('__qlReady: unparsable state'); } return; }
    render(); showView('answer'); bind();
    document.documentElement.classList.add('ql-ready');
    if (window.QL) { QL.log('WEBUI_READY view=' + view); }
  };
})();
