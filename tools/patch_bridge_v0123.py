#!/usr/bin/env python3
"""v0.12.3 bridge.js patch. All replacements are exact-string and asserted."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "app", "src", "main", "assets", "webui", "bridge.js")


def main():
    s = open(P, encoding="utf-8").read()

    def rep(a, b, label, count=1):
        nonlocal s
        n = s.count(a)
        if n < count:
            raise SystemExit("PATCH_MISSING %s (found %d)" % (label, n))
        s = s.replace(a, b, count)

    def insert_before(marker, block, label):
        nonlocal s
        if marker not in s:
            raise SystemExit("PATCH_MISSING " + label)
        s = s.replace(marker, block + marker, 1)

    # ---------------------------------------------- 1. setText helper
    insert_before("  function qlUse(id) {",
                  "  function setText(id, txt) {\n"
                  "    var e = byId(id); if (e) { e.textContent = txt; }\n"
                  "  }\n", "setText helper")

    # ---------------------------------------------- 2. HOME-only tab bar + CSS animation
    rep("""  function showView(v, swipeDir) {
    view = v;
    ['view-answer', 'view-data', 'view-appearance', 'detailView', 'subView'].forEach(function (id) {
      show(byId(id), false);
    });""",
        """  function showView(v, swipeDir) {
    view = v;
    var isHome = !!HOME[v];
    // The segmented tab bar belongs to the three HOME views ONLY. Detail and
    // sub pages get the back bar instead; leaving #homeViews visible was the
    // "model settings page still has tabs" regression.
    show(byId('homeViews'), isHome);
    ['view-answer', 'view-data', 'view-appearance', 'detailView', 'subView'].forEach(function (id) {
      show(byId(id), false);
    });""", "showView homeViews")

    # --------------------------- 3. CSS-class animation (no WAAPI dependency)
    rep("""  function animateSwipeIn(el, dir) {
    // WAAPI leaves no inline-style residue and degrades to "no animation" on
    // WebViews without Element.animate. Decoration must never break a tab switch.
    if (!el || typeof el.animate !== 'function') { return; }
    try {
      el.animate([
        { transform: 'translateX(' + (dir * 28) + 'px)', opacity: 0.55 },
        { transform: 'translateX(0)', opacity: 1 }
      ], { duration: 190, easing: 'cubic-bezier(.2,.8,.2,1)' });
    } catch (e) { /* decoration only */ }
  }""",
        """  function animateSwipeIn(el, dir) {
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
  }""", "css animation")

    # --------------------------- 4. tab CLICK also animates
    rep("""      if (ds.view) { showView(ds.view); return; }""",
        """      if (ds.view) {
        var order = tabOrder(), from = order.indexOf(view), to = order.indexOf(ds.view);
        showView(ds.view, to > from ? 1 : (to < from ? -1 : 0));
        return;
      }""", "click animation")

    # --------------------------- 5. render() also syncs detail strip
    rep("""    window.__qlApplyTheme(S.effectiveDark);
    renderPerm(); renderModel(); renderAppearance(); renderPlugin();
    renderCounts(); renderLists();""",
        """    window.__qlApplyTheme(S.effectiveDark);
    renderPerm(); renderModel(); renderAppearance(); renderPlugin();
    renderCounts(); renderLists(); renderDetailStatus();""", "render detail")

    # --------------------------- 6. renderModel tri-state
    old_model = """  function renderModel() {
    var a = S.active || {};
    var n = byId('modelName'); if (n) { n.textContent = a.name || '未配置'; }
    var m = byId('modelMeta');
    if (m) { m.textContent = (a.baseUrl || '—') + ' · ' + (a.model || '—'); }
    var p = byId('modelPill'); if (p) { p.textContent = '生效中'; }
    var l = byId('activeLabel');
    if (l) { l.textContent = (a.name || '未配置') + ' · ' + (a.model || '—'); }
    var d = byId('modelDot');
    if (d) { d.classList.toggle('off', !(S.engine && S.engine.ready)); }
  }"""
    new_model = """  // "生效中" is a CLAIM, not a label. It is only shown when the active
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
  }"""
    rep(old_model, new_model, "renderModel")

    # --------------------------- 7. renderCounts: ALL hardcoded copy is live
    old_counts = """  function renderCounts() {
    var rc = byId('ruleCount');
    if (rc) { rc.textContent = S.rules.count + ' 条 · ' + S.rules.enabled + ' 条启用'; }
  }"""
    new_counts = """  function renderCounts() {
    // Every number the prototype used to hardcode is derived from state().
    // A fresh install must read "暂无资料 / 0 条 / 暂无记录", never "4 个库".
    var k = S.kb || {}, r = S.rules || {}, h = S.history || {}, eng = S.engine || {};
    var kc = k.count || 0, chunks = k.chunks || 0;
    var rc = r.count || 0, ren = r.enabled || 0, hc = h.count || 0;
    setText('kbNavDesc', kc ? (kc + ' 个库 · ' + chunks + ' 片段') : '暂无资料');
    setText('ruleNavDesc', rc ? (ren + ' 条启用 · 共 ' + rc + ' 条') : '暂无规则');
    setText('histNavDesc', hc ? ('共 ' + hc + ' 条记录') : '暂无记录');
    setText('kbOverviewCount', kc + ' 个库 · ' + chunks + ' 片段');
    setText('kbOverviewDesc', !kc ? '尚未导入资料'
      : (eng.ready ? ('索引已就绪' + (eng.restored ? ' · 已从快照恢复' : '')) : '尚未重建索引'));
    var kp = byId('kbOverviewPill');
    if (kp) {
      kp.textContent = !kc ? '待导入' : (eng.ready ? '就绪' : '待重建');
      kp.className = 'pill ' + (eng.ready && kc ? '' : 'off');
    }
    setText('ruleCount', rc + ' 条 · ' + ren + ' 条启用');
  }"""
    rep(old_counts, new_counts, "renderCounts")

    # --------------------------- 8. renderProfiles: no unconditional 生效中
    rep("""        '<div class="t">' + esc(c.name) + (c.active ? ' · 生效中' : '') + '</div>' +""",
        """        '<div class="t">' + esc(c.name) +
          (c.active ? (S.connOk && S.configComplete ? ' · 生效中' : ' · 待验证') : '') + '</div>' +""",
        "profile label")

    # --------------------------- 9. full preview sync
    old_stage = """    var stage = document.querySelector('.stage');
    if (stage) {
      var op = String(Math.max(0.4, Math.min(1, S.alpha / 255)));
      $$('.stage .answer, .stage .trigger').forEach(function (c) { c.style.opacity = op; });
    }"""
    new_stage = """    // The preview must reflect EVERY trigger/card setting, not just opacity.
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
        tr.style.opacity = '1';
        tr.style.bottom = (100 + (px - 48)) + 'px';
      }
    }"""
    rep(old_stage, new_stage, "stage sync")

    insert_before("  function renderAppearance() {",
                  "  var ACCENT_RGB = {\n"
                  "    '跟随主题': 'var(--brand)', '靛蓝': '#3B54C4', '青绿': '#2C8C7A',\n"
                  "    '珊瑚': '#C0584C', '紫罗兰': '#7361B8'\n"
                  "  };\n"
                  "  function accentColor(label) {\n"
                  "    return ACCENT_RGB[label] || 'var(--brand)';\n"
                  "  }\n", "accentColor helper")

    # --------------------------- 10. renderPlugin also gates the buttons
    rep("""    var en = byId('kbPluginEnable'); if (en) { en.textContent = p.enabled ? '停用' : '启用'; }
    var main = byId('kbPluginMain');
    if (main) { main.textContent = p.installed ? '更新' : '安装'; }""",
        """    var en = byId('kbPluginEnable');
    if (en) { en.textContent = p.enabled ? '停用' : '启用'; en.disabled = !p.installed; }
    var main = byId('kbPluginMain');
    // Do not stomp on the "安装中…" state while an install is in flight.
    if (main && !main.dataset.busy) { main.textContent = p.installed ? '更新' : '安装'; }""",
        "renderPlugin buttons")

    # --------------------------- 11. plugin progress
    rep("""  function pluginAction(name) {
    actAsync(name, {}, function (r) { if (r.ok) { refresh(); } toast(r.msg || (r.ok ? '完成' : '失败')); });
  }""",
        """  function pluginAction(name) {
    var installing = name === 'plugin_install' || name === 'plugin_update';
    var main = byId('kbPluginMain'), en = byId('kbPluginEnable');
    var box = byId('kbPluginProgress'), txt = byId('kbPluginProgressText');
    if (installing) {
      if (main) { main.dataset.busy = '1'; main.disabled = true; main.textContent = '安装中…'; }
      if (en) { en.disabled = true; }
      if (box) { show(box, true); box.classList.remove('err', 'ok'); }
      setText('kbPluginProgressText', '正在下载插件（约 9 MB）并校验，请保持网络畅通…');
    }
    actAsync(name, {}, function (r) {
      if (installing) {
        if (main) { delete main.dataset.busy; main.disabled = false; }
        if (en) { en.disabled = false; }
        if (box) {
          box.classList.add(r.ok ? 'ok' : 'err');
          // Keep the result ON SCREEN. A 2-second toast made failures look
          // like "the button did nothing".
          setText('kbPluginProgressText', r.ok
            ? ('完成 · ' + (r.msg || '插件已安装'))
            : ('失败 · ' + (r.msg || '未知原因，请检查网络后重试')));
        }
      }
      refresh();
      if (!installing) { toast(r.msg || (r.ok ? '完成' : '失败')); }
    });
  }""", "plugin progress")

    # --------------------------- 12. test connection refreshes HOME status
    rep("""      t.textContent = r.ok ? '连接成功' : '获取失败，可手动填写';
      d.textContent = r.msg || ''; box.classList.toggle('err', !r.ok);""",
        """      t.textContent = r.ok ? '连接成功' : '获取失败，可手动填写';
      d.textContent = r.msg || ''; box.classList.toggle('err', !r.ok);
      // The host persists the result, so the service-page strip must leave
      // "待验证" immediately instead of waiting for a full restart.
      refresh();""", "test refresh")

    # --------------------------- 13. dead duplicate theme branch
    rep("""      if (ds.chip === 'theme') { el.classList.toggle('on'); return; }
""", "", "dead theme branch")

    # --------------------------- 14. alpha: live preview + explicit apply
    rep("""    var ai = byId('alphaInput');
    if (ai) {
      ai.addEventListener('change', function () {
        var pct = Math.max(40, Math.min(100, parseInt(ai.value, 10) || 78));
        var r = act('alpha', { value: Math.round(pct * 255 / 100) });
        if (r.ok) { refresh(); } else { toast(r.msg || '设置失败'); }
      });
    }""",
        """    var ai = byId('alphaInput');
    if (ai) {
      // Live preview while dragging (no native call on every tick).
      ai.addEventListener('input', function () {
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
    }""", "alpha + apply")

    open(P, "w", encoding="utf-8").write(s)
    print("PATCH_BRIDGE_OK bytes=%d" % len(s.encode()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
