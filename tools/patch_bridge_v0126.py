#!/usr/bin/env python3
"""v0.12.6 behaviour patch (idempotent).

#1 tap the dimmed scrim closes sheet/dialog
#2 drag transform applies to the ACTIVE .view only, never to #homeViews
   (which contains the tab bar); tab bar is additionally position:sticky
#3 friendly in-app import chooser + progress feedback
#4 full-width determinate linear progress driven by REAL download bytes
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BR = os.path.join(ROOT, "app/src/main/assets/webui/bridge.js")


def rep(src, old, new, label):
    if old not in src:
        raise SystemExit("PATCH_MISSING " + label)
    return src.replace(old, new, 1)


def main():
    s = open(BR, encoding="utf-8").read()
    if "v0.12.6 task progress" in s:
        print("bridge.js already at v0.12.6")
        return 0

    # ------------------------------------------------ #4 real progress events
    s = rep(s,
'''  window.__ql_cb = function (id, json) {
    var cb = pending[id]; delete pending[id];
    var r = parse(json, { ok: false, msg: '空响应' });
    if (cb) { cb(r); } else { toast(r.msg || '完成'); }
  };''',
'''  window.__ql_cb = function (id, json) {
    // v0.12.6 task progress: the native download emits a stream of
    // "__progress" events on the SAME bridge channel. pct<0 means the
    // server did not send Content-Length -> indeterminate bar.
    if (id === '__progress') {
      var q = parse(json, {});
      taskProgress('kbPluginProgress', {
        label: q.stage || '正在安装增强解析插件',
        pct: (q.pct == null || q.pct < 0) ? null : q.pct,
        detail: q.detail || ''
      });
      return;
    }
    var cb = pending[id]; delete pending[id];
    var r = parse(json, { ok: false, msg: '空响应' });
    if (cb) { cb(r); } else { toast(r.msg || '完成'); }
  };''', "__ql_cb")

    # ------------------------------------------- #4 shared task-progress API
    s = rep(s,
'''  function asyncBegin(text) {
    var box = byId('kbPluginProgress');
    if (box) { show(box, true); box.classList.remove('err', 'ok'); }
    setText('kbPluginProgressText', text);
  }
  function asyncEnd(ok, msg) {
    var box = byId('kbPluginProgress');
    if (box) { box.classList.add(ok ? 'ok' : 'err'); }
    setText('kbPluginProgressText', (ok ? '完成 · ' : '失败 · ') + (msg || '未知原因'));
  }''',
'''  /* ONE full-width horizontal progress component, used by plugin install,
     file import, snapshot IO and index rebuild. Anatomy follows the M3 /
     SAP Fiori linear-progress guidance: 1-line label with % at the end
     ABOVE a fixed track, a determinate 0->100 fill (transform only), a
     supporting detail with units BELOW, and MANDATORY success/error text.
     Success/error never show a percentage. ARIA values are kept live. */
  function taskProgress(which, opt) {
    var box = byId(which);
    if (!box) { return; }
    if (!opt) { show(box, false); return; }
    show(box, true);
    box.classList.remove('ok', 'err', 'indeterminate');
    var lab = byId(which + 'Text'), pctEl = byId(which + 'Pct');
    var fill = byId(which + 'Fill'), det = byId(which + 'Detail');
    var st = opt.state || 'active';
    if (st === 'ok' || st === 'err') {
      box.classList.add(st);
      box.setAttribute('aria-valuenow', '100');
      if (lab) { lab.textContent = (st === 'ok' ? '完成 · ' : '失败 · ') + (opt.label || ''); }
      if (fill) { fill.style.transform = 'scaleX(1)'; }
      if (det) { det.textContent = opt.detail || (st === 'err' ? '请检查后重试' : ''); }
      return;
    }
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
  function asyncBegin(text) { taskProgress('kbPluginProgress', { label: text, pct: null }); }
  function asyncEnd(ok, msg) {
    taskProgress('kbPluginProgress', {
      state: ok ? 'ok' : 'err', label: msg || '未知原因',
      detail: ok ? '' : '操作未完成，请检查后重试'
    });
  }''', "asyncBegin/asyncEnd")

    # ------------------------------------------------ #4 plugin install flow
    s = rep(s,
'''    var main = byId('kbPluginMain'), en = byId('kbPluginEnable');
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
      }''',
'''    var main = byId('kbPluginMain'), en = byId('kbPluginEnable');
    if (installing) {
      if (main) { main.dataset.busy = '1'; main.disabled = true; main.textContent = '安装中…'; }
      if (en) { en.disabled = true; }
      taskProgress('kbPluginProgress', {
        label: '正在下载增强解析插件', pct: 0,
        detail: '约 9 MB · 准备连接…'
      });
    }
    actAsync(name, {}, function (r) {
      if (installing) {
        if (main) { delete main.dataset.busy; main.disabled = false; }
        if (en) { en.disabled = false; }
        // Result stays on screen, with NO percentage in the final state.
        taskProgress('kbPluginProgress', {
          state: r.ok ? 'ok' : 'err',
          label: r.msg || (r.ok ? '插件已安装' : '未知原因，请检查网络后重试'),
          detail: r.ok ? '已校验 SHA256 并解包 native 库' : '下载或校验未完成，插件未改动'
        });
      }''', "pluginAction install")

    # ------------------------------------------- #3 friendly import chooser
    s = rep(s,
'''  function openKbImport() {
    asyncBegin('正在打开文件选择器…');
    pickFile('kb_import_file', function (res) {
      asyncEnd(res.ok, res.msg || (res.ok ? '已解析文件' : '导入失败'));
      if (!res.ok) { toast(res.msg || '导入失败'); return; }
      // Parsed text is shown for review before it ever enters the store.
      kbForm('确认导入', {
        name: res.name || '导入的资料', packages: '', content: res.text || ''
      }, null, '来自 ' + (res.name || '文件') + ' · 可改名后再保存');
    });
  }''',
'''  /* The bare system file picker felt unfriendly and slow. Present an
     in-app choice first: a guided file pick, a no-picker paste path, or a
     snapshot restore. All three show the same full-width progress state. */
  function openKbImport() {
    openSheet('导入资料', opts([
      { value: 'file', label: '从手机选择文件',
        note: 'xlsx / docx / csv / txt / md / pdf · 单个 ≤ 12 MB' },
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
        detail: '选好文件后自动读取并解析，可中途取消'
      });
      pickFile('kb_import_file', function (res) {
        if (!res.ok) {
          taskProgress('kbImportProgress', {
            state: 'err', label: res.msg || '导入失败',
            detail: '也可以改用「直接粘贴文字」'
          });
          return;
        }
        taskProgress('kbImportProgress', {
          state: 'ok', label: '已解析 ' + (res.name || '文件'),
          detail: '请在下方核对内容后保存；不会自动写入知识库'
        });
        kbForm('确认导入', {
          name: res.name || '导入的资料', packages: '', content: res.text || ''
        }, null, '来自 ' + (res.name || '文件') + ' · 可改名后再保存');
      });
    }, '选一种方式，内容确认后才会写入知识库');
  }''', "openKbImport")

    # --------------------------------------------- #3 pickFile default callback
    s = rep(s,
'''    pending[id] = cb || function (r) { asyncEnd(r.ok, r.msg || '已取消'); };''',
'''    pending[id] = cb || function (r) {
      taskProgress('kbImportProgress', {
        state: r.ok ? 'ok' : 'err', label: r.msg || '已取消'
      });
    };''', "pickFile default")

    # ------------------------------------------------ #1 scrim dismiss target
    s = rep(s,
'''    '[data-del-profile], [data-hist-del]';''',
'''    '[data-del-profile], [data-hist-del], #scrim';''', "TARGET scrim")

    s = rep(s,
'''  function bind() {
    document.addEventListener('click', function (e) {''',
'''  function bind() {
    // #1 A dedicated listener, not just TARGET: the dimmed area is a plain
    // DIV with no dataset, and a click on it must dismiss the overlay even
    // when the tap lands on a padding gap inside the phone frame.
    var scrimEl = byId('scrim');
    if (scrimEl) {
      scrimEl.addEventListener('click', function (e) {
        e.stopPropagation(); closeOverlays();
      });
    }
    document.addEventListener('click', function (e) {''', "bind scrim")

    # ------------------------------------- #2 never transform the tab container
    s = rep(s,
'''    function applyDrag(dx) {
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
    }''',
'''    function applyDrag(dx) {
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
    }''', "applyDrag/clearDrag")

    open(BR, "w", encoding="utf-8").write(s)
    print("PATCH_BRIDGE_V0126_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
