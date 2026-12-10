#!/usr/bin/env python3
"""v0.12.8 举一反三修复（JS 侧）。

M1: 系统返回键 + Esc 统一走 dismissOrBack()，overlay 优先级最高，
    且被消费时返回 '1'（Activity 收到 '0' 会 finish() 直接退出 App）。
M3: 导入回来的 SAF 显示名做净化，避免乱码/控制符进入资料名。
M4: 跨页面全局任务状态面、失败不谎报 100%、__progress 状态机 guard、
    高风险同步失败给持久反馈而不只是 2 秒 toast。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BR = os.path.join(ROOT, "app/src/main/assets/webui/bridge.js")


def rep(s, a, b, label):
    if a not in s:
        raise SystemExit("PATCH_MISSING " + label)
    return s.replace(a, b, 1)


def main():
    s = open(BR, encoding="utf-8").read()
    if "v0.12.8 analogue sweep" in s:
        print("bridge.js already at v0.12.8")
        return 0

    # ------------------------------------------------------------ state
    s = rep(s,
'''  var seq = 0, pending = {}, dlgOk = null, sheetPick = null, editingId = null;''',
'''  var seq = 0, pending = {}, dlgOk = null, sheetPick = null, editingId = null;
  // v0.12.8 analogue sweep: a late "__progress" event must never overwrite
  // the final ok/err result of an install that has already finished.
  var installRunning = false;''', "state")

    # ------------------------------------------------- M4 __progress guard
    s = rep(s,
'''    if (id === '__progress') {
      var q = parse(json, {});''',
'''    if (id === '__progress') {
      if (!installRunning) { return; }
      var q = parse(json, {});''', "guard")

    # ------------------------------------------------------------ M1 back
    s = rep(s,
'''  window.__qlBack = function () {
    if (view === 'detail' || view === 'sub') { goBack(); return '1'; }
    closeOverlays();
    return '0';
  };''',
'''  /* ONE dismissal path for the system back key AND the Escape key.
     Priority: an open overlay > a detail/sub page > "let the Activity finish".
     The old code closed the overlay but returned '0', so pressing BACK with a
     dropdown open EXITED THE APP instead of just dismissing it -- the same
     "close path not unified" root cause as the scrim bug. */
  function dismissOrBack() {
    if (overlaysOpen()) { closeOverlays(); return '1'; }
    if (view === 'detail' || view === 'sub') { goBack(); return '1'; }
    return '0';
  }
  window.__qlBack = function () { return dismissOrBack(); };''', "back")

    # --------------------------------------------- M4 global surface helpers
    s = rep(s,
'''  function refresh() { if (window.QL) { S = parse(QL.state(), S); render(); } }''',
'''  function refresh() { if (window.QL) { S = parse(QL.state(), S); render(); } }
  /* The knowledge subpage already has its own in-card progress surfaces.
     Everywhere else the ONLY visible status surface is the global bar, so an
     async result must never be written into a DOM node the user cannot see. */
  function globalWanted() { return !(view === 'sub' && sub === 'knowledge'); }
  function mirrorTask(opt) {
    taskProgress('kbPluginProgress', opt);
    taskProgress('globalTaskProgress', globalWanted() ? opt : null);
  }
  function persistNotice(ok, msg) {
    taskProgress('globalTaskProgress', {
      state: ok ? 'ok' : 'err',
      label: msg || (ok ? '操作完成' : '操作失败'),
      detail: ok ? '' : '操作未完成，请检查后重试'
    });
  }
  function cleanName(x) {
    var t = String(x == null ? '' : x)
      .replace(/[\\u0000-\\u001F\\u007F-\\u009F\\uFFFD\\uFEFF]/g, '').trim();
    return t.slice(0, 120) || '导入的资料';
  }
  function surfaceVisible(id) {
    var e = byId(id);
    return !!e && !e.hidden && e.getBoundingClientRect().width > 0;
  }''', "helpers")

    # ------------------------------------- hide the global bar on the KB page
    s = rep(s,
'''    updateSegIndicator(v);
    if (HOME[v]) { animateViewTransition(byId(HOME[v]), swipeDir || 0); }''',
'''    updateSegIndicator(v);
    if (HOME[v]) { animateViewTransition(byId(HOME[v]), swipeDir || 0); }
    // Never show the SAME status twice on the knowledge page.
    if (!globalWanted()) { taskProgress('globalTaskProgress', null); }''', "showView")

    # ------------------------------------------------ M4 ARIA honesty + guard
    s = rep(s,
'''    if (st === 'ok' || st === 'err') {
      box.classList.add(st);
      box.setAttribute('aria-valuenow', '100');
      if (lab) { lab.textContent = (st === 'ok' ? '完成 · ' : '失败 · ') + (opt.label || ''); }
      if (fill) { fill.style.transform = 'scaleX(1)'; }
      if (det) { det.textContent = opt.detail || (st === 'err' ? '请检查后重试' : ''); }
      return;
    }''',
'''    if (st === 'ok' || st === 'err') {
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
      if (lab) { lab.textContent = (st === 'ok' ? '完成 · ' : '失败 · ') + (opt.label || ''); }
      if (fill) { fill.style.transform = 'scaleX(1)'; }
      if (det) { det.textContent = opt.detail || (st === 'err' ? '请检查后重试' : ''); }
      return;
    }
    box.removeAttribute('aria-valuetext');''', "aria")

    # ------------------------------------------------ M4 mirror asyncBegin/End
    s = rep(s,
'''  function asyncBegin(text) { taskProgress('kbPluginProgress', { label: text, pct: null }); }
  function asyncEnd(ok, msg) {
    taskProgress('kbPluginProgress', {
      state: ok ? 'ok' : 'err', label: msg || '未知原因',
      detail: ok ? '' : '操作未完成，请检查后重试'
    });
  }''',
'''  function asyncBegin(text) { mirrorTask({ label: text, pct: null }); }
  function asyncEnd(ok, msg) {
    mirrorTask({
      state: ok ? 'ok' : 'err', label: msg || '未知原因',
      detail: ok ? '' : '操作未完成，请检查后重试'
    });
  }''', "mirror")

    # ------------------------------------------------ install state machine
    s = rep(s,
'''    var main = byId('kbPluginMain'), en = byId('kbPluginEnable');
    if (installing) {
      if (main) { main.dataset.busy = '1'; main.disabled = true; main.textContent = '安装中…'; }''',
'''    var main = byId('kbPluginMain'), en = byId('kbPluginEnable');
    if (installing) {
      installRunning = true;
      if (main) { main.dataset.busy = '1'; main.disabled = true; main.textContent = '安装中…'; }''', "install begin")

    s = rep(s,
'''    actAsync(name, {}, function (r) {
      if (installing) {
        if (main) { delete main.dataset.busy; main.disabled = false; }''',
'''    actAsync(name, {}, function (r) {
      if (installing) {
        installRunning = false;   // close the gate BEFORE writing the result
        if (main) { delete main.dataset.busy; main.disabled = false; }''', "install end")

    # ------------------------------------------------------ M3 clean SAF name
    s = rep(s,
'''        taskProgress('kbImportProgress', {
          state: 'ok', label: '已解析 ' + (res.name || '文件'),
          detail: '请在下方核对内容后保存；不会自动写入知识库'
        });
        kbForm('确认导入', {
          name: res.name || '导入的资料', packages: '', content: res.text || ''
        }, null, '来自 ' + (res.name || '文件') + ' · 可改名后再保存');''',
'''        var safeName = cleanName(res.name);
        taskProgress('kbImportProgress', {
          state: 'ok', label: '已解析 ' + safeName,
          detail: '请在下方核对内容后保存；不会自动写入知识库'
        });
        kbForm('确认导入', {
          name: safeName, packages: '', content: res.text || ''
        }, null, '来自 ' + safeName + ' · 可改名后再保存');''', "cleanName")

    # ------------------------------- M4 persistent feedback for sync failures
    s = rep(s,
'''    if (r.ok) { refresh(); toast('已切换生效配置'); } else { toast(r.msg || '切换失败'); }''',
'''    if (r.ok) { refresh(); toast('已切换生效配置'); }
    else { var m = r.msg || '切换失败'; toast(m); persistNotice(false, m); }''', "setActive")

    s = rep(s,
'''    if (r.ok) { refresh(); toast('已保存并启用'); showView('answer'); }
    else { toast(r.msg || '保存失败'); }''',
'''    if (r.ok) { refresh(); toast('已保存并启用'); showView('answer'); }
    else { var m = r.msg || '保存失败'; toast(m); persistNotice(false, m); }''', "saveForm")

    s = rep(s,
'''      if (r.ok) { refresh(); toast('已设为 ' + v + ' 个片段'); }
      else { toast(r.msg || '设置失败'); }''',
'''      if (r.ok) { refresh(); toast('已设为 ' + v + ' 个片段'); }
      else { var m = r.msg || '设置失败'; toast(m); persistNotice(false, m); }''', "rag")

    s = rep(s,
'''        if (r.ok) { refresh(); toast('知识库与索引已清空'); }
        else { toast(r.msg || '清空失败'); }''',
'''        if (r.ok) { refresh(); toast('知识库与索引已清空'); }
        else { var m = r.msg || '清空失败'; toast(m); persistNotice(false, m); }''', "kbClear")

    s = rep(s,
'''      if (r.ok) { refresh(); toast('已清空'); } else { toast(r.msg || '清空失败'); }''',
'''      if (r.ok) { refresh(); toast('已清空'); }
      else { var m = r.msg || '清空失败'; toast(m); persistNotice(false, m); }''', "clearHistory")

    # ------------------------------------------------------------ M1 Esc
    s = rep(s,
'''    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { closeOverlays(); }
    });''',
'''    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { dismissOrBack(); }
    });''', "esc")

    open(BR, "w", encoding="utf-8").write(s)
    print("PATCH_BRIDGE_V0128_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
