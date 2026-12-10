#!/usr/bin/env python3
"""v0.12.5 bridge.js patch (idempotent).

1/6  compositor-only tab + page transitions, transform indicator, drag follow
2    unified opt3 sheet options for EVERY dropdown
3    跟随主题 / 自定义 + self-contained colour picker
4    opacity preview also affects the "答" trigger
5    every appearance change applies live, no apply button
7    radio fix, textarea prompt, per-row red delete icon + confirm dialog
+    knowledge base fully HTML (no native page), SAF import/snapshot
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "app/src/main/assets/webui/bridge.js")


def main():
    s = open(P, encoding="utf-8").read()
    if "v0.12.5" in s:
        print("bridge.js already v0.12.5")
        return 0

    def rep(a, b, label):
        nonlocal s
        if a not in s:
            raise SystemExit("PATCH_MISSING " + label)
        s = s.replace(a, b, 1)

    # ================================================================= 0 header
    rep("(function () {\n  'use strict';", """(function () {\n  'use strict';
  /* v0.12.5 — researched animation practice (web.dev / MDN):
     animate ONLY transform+opacity, transitions (retargetable) instead of
     restarting keyframes, will-change only during the animation, no forced
     synchronous layout, prefers-reduced-motion degradation. */""", "header")

    # ====================================================== 1 showView + seg ind
    rep("""    var sc = byId('scroll'); if (sc) { sc.scrollTop = 0; }
    if (swipeDir && HOME[v]) { animateSwipeIn(byId(HOME[v]), swipeDir); }
  }""",
        """    var sc = byId('scroll'); if (sc) { sc.scrollTop = 0; }
    updateSegIndicator(v);
    if (HOME[v]) { animateViewTransition(byId(HOME[v]), swipeDir || 0); }
  }""", "showView tail")

    old_anim = """  function animateSwipeIn(el, dir) {
    // CSS classes, NOT Web Animations API: several OEM / HarmonyOS WebViews
    // ship without Element.animate, which made tab switching feel instant.
    // host.css declares the keyframes; a forced reflow restarts the animation
    // on consecutive switches, and the classes are removed afterwards.
    if (!el) { return; }
    var cls = dir > 0 ? 'ql-swipe-next' : 'ql-swipe-prev';
    el.classList.remove('ql-swipe-next', 'ql-swipe-prev');
    void el.offsetWidth;
    el.classList.add(cls);
    setTimeout(function () { el.classList.remove('ql-swipe-next', 'ql-swipe-prev'); }, 260);
  }"""
    new_anim = """  /* One transform-driven indicator for ALL three tabs. Tapping a tab and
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
  }"""
    rep(old_anim, new_anim, "animateSwipeIn -> transition")

    # ============================================================ 2 drag follow
    rep("""    function move(x, y, ev) {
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
    function cancel() { st = null; }""",
        """    /* Live drag feedback: the content and the SAME indicator follow the
       finger with a damped transform (compositor-only). On release the CSS
       transition snaps back or the new page slides in. */
    function applyDrag(dx) {
      var host = byId('homeViews'), ind = byId('segInd');
      var d = Math.max(-52, Math.min(52, dx * 0.26));
      if (host) {
        host.classList.add('ql-drag');
        host.style.transform = 'translate3d(' + d + 'px,0,0)';
      }
      if (ind) {
        var order = tabOrder(), i = order.indexOf(view);
        ind.style.transform = 'translate3d(calc(' + (i * 100) + '% + ' +
          (dx * 0.10) + 'px),0,0)';
      }
    }
    function clearDrag() {
      var host = byId('homeViews');
      if (host) { host.classList.remove('ql-drag'); host.style.transform = ''; }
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
    function cancel() { st = null; clearDrag(); }""", "drag follow")

    # ============================================================== 3 overlays
    rep("""  function openSheet(title, html, onPick) {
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
  }""",
        """  function openSheet(title, html, onPick, cap) {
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
  }""", "opts -> opt3")

    # ============================================================== 4 accent
    rep("""  var ACCENT_RGB = {
    '跟随主题': 'var(--brand)', '靛蓝': '#3B54C4', '青绿': '#2C8C7A',
    '珊瑚': '#C0584C', '紫罗兰': '#7361B8'
  };
  function accentColor(label) {
    return ACCENT_RGB[label] || 'var(--brand)';
  }""",
        """  var COLOR_PRESETS = ['#3B54C4', '#5C6BC0', '#00897B', '#EF6C5A',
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
  }""", "accent helpers")

    rep("""        tr.style.background = accentColor(S.accentLabel);
        tr.style.opacity = '1';
        tr.style.bottom = (100 + (px - 48)) + 'px';
      }
    }
    var dc = byId('dismissCur');""",
        """        tr.style.background = accentColor(S.accentLabel);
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
    var dc = byId('dismissCur');""", "renderAppearance accent + trigger opacity")

    # ========================================================= 5 sheetFor
    rep("""  function sheetFor(kind) {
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
  }""",
        """  function sheetFor(kind) {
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
  }""", "sheetFor current value")

    # ============================================== 6 colour picker + kb editors
    marker = "  function openPluginPanel() {"
    helpers = r'''  /* Self-contained colour panel: no <input type=color> (its WebView popup is
     unstyleable and absent on several OEM builds). SV square + hue strip +
     hex field + presets, all computed in JS and persisted via accent_custom. */
  var cp = { h: 230 / 360, s: .64, v: .77, hex: '#3B54C4' };
  function cpPaint() {
    var hex = hsvToHex(cp.h, cp.s, cp.v);
    cp.hex = hex;
    var sv = byId('cpSv');
    if (sv) {
      sv.style.background = 'linear-gradient(to top,#000,transparent),' +
        'linear-gradient(to right,#fff,hsl(' + Math.round(cp.h * 360) + ' 100% 50%))';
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
    if (sv) {
      var svMove = function (e) {
        var t = e.touches ? e.touches[0] : e;
        if (e.cancelable) { e.preventDefault(); }
        var r = sv.getBoundingClientRect();
        cp.s = Math.max(0, Math.min(1, (t.clientX - r.left) / r.width));
        cp.v = 1 - Math.max(0, Math.min(1, (t.clientY - r.top) / r.height));
        cpPaint();
      };
      sv.addEventListener('touchstart', svMove, { passive: false });
      sv.addEventListener('touchmove', svMove, { passive: false });
      sv.addEventListener('mousedown', function (e) {
        svMove(e);
        var mm = function (ev) { svMove(ev); };
        var up = function () {
          document.removeEventListener('mousemove', mm);
          document.removeEventListener('mouseup', up);
        };
        document.addEventListener('mousemove', mm);
        document.addEventListener('mouseup', up);
      });
    }
    if (hue) {
      var hMove = function (e) {
        var t = e.touches ? e.touches[0] : e;
        if (e.cancelable) { e.preventDefault(); }
        var r = hue.getBoundingClientRect();
        cp.h = Math.max(0, Math.min(1, (t.clientX - r.left) / r.width));
        cpPaint();
      };
      hue.addEventListener('touchstart', hMove, { passive: false });
      hue.addEventListener('touchmove', hMove, { passive: false });
      hue.addEventListener('mousedown', function (e) {
        hMove(e);
        var mm = function (ev) { hMove(ev); };
        var up = function () {
          document.removeEventListener('mousemove', mm);
          document.removeEventListener('mouseup', up);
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
        var r = act(id ? 'kb_update' : 'kb_add', {
          id: id, name: name.trim(), packages: pkg.trim(), content: text,
          enabled: true
        });
        if (!r.ok) { toast(r.msg || '保存失败'); return false; }
        closeOverlays(); refresh(); toast(id ? '已更新资料' : '已添加资料');
        return true;
      }, cap || '编辑后保存，索引会自动增量更新');
  }
  function openKbEditor(id) {
    var r = act('kb_get', { id: id });
    if (!r.ok) { toast(r.msg || '读取失败'); return; }
    kbForm('编辑资料', r.entry, null, '修改后保存');
  }
  function openKbNew() { kbForm('新建资料', null, null, '填写内容与分组'); }
  function openKbImport() {
    asyncBegin('正在打开文件选择器…');
    actAsync('kb_import_file', {}, function (res) {
      asyncEnd(res.ok, res.msg || (res.ok ? '已解析文件' : '导入失败'));
      if (!res.ok) { toast(res.msg || '导入失败'); return; }
      // Parsed text is shown for review before it ever enters the store.
      kbForm('确认导入', {
        name: res.name || '导入的资料', packages: '', content: res.text || ''
      }, null, '来自 ' + (res.name || '文件') + ' · 可改名后再保存');
    });
  }
  function openRagOptions() {
    openSheet('检索片段数', opts([3, 5, 8, 12].map(function (v) {
      return { value: String(v), label: v + ' 个片段', note: '每次答题参考的资料片段上限' };
    }), String(S.ragTopK || 5)), function (v) {
      var r = act('rag_topk', { value: parseInt(v, 10) });
      if (r.ok) { refresh(); toast('已设为 ' + v + ' 个片段'); }
      else { toast(r.msg || '设置失败'); }
    }, '单选，立即生效');
  }
  function kbClear() {
    openDialog('清空知识库？',
      '本机 ' + (S.kb ? S.kb.count : 0) + ' 个资料库与本地索引都会被删除，此操作不可恢复。',
      '清空', function () {
        var r = act('kb_clear', {});
        if (r.ok) { refresh(); toast('知识库与索引已清空'); }
        else { toast(r.msg || '清空失败'); }
      });
  }

'''
    rep(marker, helpers + marker, "colour picker + kb helpers")

    # ============================================================ 7 profiles
    rep("""        '<div class="d">' + esc(c.baseUrl) + ' · ' + esc(c.model) + '</div></div></div>';
    }).join('');""",
        """        '<div class="d">' + esc(c.baseUrl) + ' · ' + esc(c.model) + '</div></div>' +
        '<button class="icon-del" data-del-profile="' + esc(c.id) +
        '" aria-label="删除 ' + esc(c.name) + '">' + qlUse('trash') + '</button></div>';
    }).join('');""", "profile row red delete icon")

    # ================================================================ 8 bind
    rep("""      if (ds.val !== undefined && el.classList.contains('opt')) {""",
        """      if (ds.val !== undefined && el.classList.contains('opt3')) {""", "opt3 pick")

    rep("""      if (ds.sheet) {
        openSheet('选择', sheetFor(ds.sheet), function (v) { sheetValue(ds.sheet, v); }); return;
      }""",
        """      if (ds.sheet) {
        var SHEET_TITLES = { size: '悬浮按钮尺寸', timeout: '请求超时', dismiss: '自动收起' };
        openSheet(SHEET_TITLES[ds.sheet] || '选择', sheetFor(ds.sheet),
          function (v) { sheetValue(ds.sheet, v); },
          '单选，立即生效并刷新悬浮窗');
        return;
      }""", "sheet titles")

    rep("""          { value: 'toggle', label: '启用 / 停用', note: '切换是否参与检索' },
          { value: 'edit', label: '在原生页编辑', note: '可改名称、绑定 App 与全文' }
        ]), function (v) {
          if (v === 'toggle') {
            var t = act('kb_toggle', { id: kbId }); if (t.ok) { refresh(); }
          } else if (v === 'edit') {
            nativeOnly('资料编辑', 'knowledge', '');
          }
        });
        return;""",
        """          { value: 'edit', label: '编辑资料', note: '改名称、绑定 App 与全文' },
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
        return;""", "kb row actions")

    rep("""      if (ds.chip === 'color') {
        var c = act('accent', { value: el.textContent.trim() });
        if (c.ok) { refresh(); } else { toast(c.msg || '设置失败'); }
        return;
      }""",
        """      if (ds.chip === 'color') {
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
      }""", "color chips + picker + delete actions")

    rep("""      if (ds.plugin !== undefined) { openPluginPanel(); return; }
      if (ds.kbgroup) { nativeOnly('知识库', 'knowledge', ''); return; }
      if (ds.profile) { openDetail(ds.profile); return; }""",
        """      if (ds.plugin !== undefined) { openPluginPanel(); return; }
      if (ds.kbgroup) { openRagOptions(); return; }
      if (ds.profile) { openDetail(ds.profile); return; }""", "no native page")

    # ---- switch cases
    rep("""        case 'delProfile':
          openDialog('删除配置？', '「' + (S.active.name || '') + '」将从本机移除，知识库与历史不受影响。',
            '删除', function () {
              var d = act('config_delete', { id: editingId });
              if (d.ok) { refresh(); showView(lastHome); toast('已删除'); }
              else { toast(d.msg || '删除失败'); }
            });
          break;""",
        """        case 'delProfile':   // legacy anchor; per-row delete is data-del-profile
          break;""", "delProfile legacy")

    rep("""        case 'kbImport': nativeOnly('导入资料', 'knowledge', 'import_file'); break;
        case 'kbExport': nativeOnly('导出快照', 'knowledge', 'export_snapshot'); break;
        case 'kbImportSnap': nativeOnly('导入快照', 'knowledge', 'import_snapshot'); break;
        case 'kbNewGroup': nativeOnly('新建分组', 'knowledge', 'new_group'); break;""",
        """        case 'kbImport': openKbImport(); break;
        case 'kbExport':
          asyncBegin('正在选择快照保存位置…');
          actAsync('kb_export_snapshot', {}, function (r) {
            asyncEnd(r.ok, r.msg || (r.ok ? '快照已导出' : '导出失败'));
            refresh(); toast(r.msg || (r.ok ? '已导出' : '导出失败'));
          }); break;
        case 'kbImportSnap':
          asyncBegin('正在选择快照文件…');
          actAsync('kb_import_snapshot', {}, function (r) {
            asyncEnd(r.ok, r.msg || (r.ok ? '快照已导入' : '导入失败'));
            refresh(); toast(r.msg || (r.ok ? '已导入' : '导入失败'));
          }); break;
        case 'kbNewGroup': openKbNew(); break;
        case 'kbClear': kbClear(); break;
        case 'kbRag': openRagOptions(); break;""", "kb cases HTML")

    # ---- alpha live + remove apply button binding
    rep("""      ai.addEventListener('input', function () {
        var pct = Math.max(40, Math.min(100, parseInt(ai.value, 10) || 78));
        setText('alphaLabel', pct + '%');
        var an = document.querySelector('.stage .answer');
        if (an) { an.style.opacity = String(pct / 100); }
      });
      ai.addEventListener('change', function () {
        var pct = Math.max(40, Math.min(100, parseInt(ai.value, 10) || 78));
        var r = act('alpha', { value: Math.round(pct * 255 / 100) });
        if (r.ok) { refresh(); toast('已写入，点「应用到悬浮窗」立即刷新'); }
        else { toast(r.msg || '设置失败'); }
      });
    }
    var ap = byId('applyAppearance');
    if (ap) {
      ap.addEventListener('click', function () {
        var r = act('apply_appearance', {});
        toast(r.ok ? '已应用到悬浮按钮与答案卡' : (r.msg || '应用失败'));
        refresh();
      });
    }""",
        """      ai.addEventListener('input', function () {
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
    }""", "alpha live + no apply button")

    # ---- click handler: sheetPick must not auto-close for custom forms
    rep("""      if (ds.val !== undefined && el.classList.contains('opt3')) {
        var pick = sheetPick; closeOverlays(); if (pick) { pick(ds.val); } return;
      }""",
        """      if (ds.val !== undefined && el.classList.contains('opt3')) {
        var pick = sheetPick; closeOverlays(); if (pick) { pick(ds.val); } return;
      }""", "kbSave delegate (dup-safe)")

    # -- remove the now-unused nativeOnly helper entirely
    rep("""  function nativeOnly(label, activity, action) {
    var r = act('open_native', { activity: activity, action: action || '' });
    toast(r.ok ? (r.msg || ('已打开' + label)) : (r.msg || '无法打开'));
  }
""", "", "nativeOnly removal")

    # ---- TARGET additions
    rep("""    '#kbRebuild, #kbExport, #kbImportSnap, #kbImport, #kbNewGroup';""",
        """    '#kbRebuild, #kbExport, #kbImportSnap, #kbImport, #kbNewGroup', ' +
    '[data-cp-preset], [data-cp-apply], [data-kb-save], ' +
    '[data-del-profile], [data-hist-del]';""", "TARGET additions")

    # ---- bootstrap: open a sub view when launched from the overlay shortcut
    rep("""    render(); showView('answer'); bind();
    document.documentElement.classList.add('ql-ready');""",
        """    render(); showView('answer'); bind();
    var qm = /[?&]view=([a-z]+)/.exec(location.search);
    var qv = qm ? qm[1] : null;
    if (qv && TITLES[qv]) { openSub(qv); }
    document.documentElement.classList.add('ql-ready');""", "ql_view deep link")

    open(P, "w", encoding="utf-8").write(s)
    print("PATCH_BRIDGE_V0125_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
