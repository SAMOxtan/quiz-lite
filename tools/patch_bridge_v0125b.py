#!/usr/bin/env python3
"""v0.12.5 bridge patch B: SAF picker wiring, history delete, RAG label."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "app/src/main/assets/webui/bridge.js")


def main():
    s = open(P, encoding="utf-8").read()
    if "function pickFile(kind, cb)" in s:
        print("bridge patch B already applied")
        return 0

    def rep(a, b, label):
        nonlocal s
        if a not in s:
            raise SystemExit("PATCH_MISSING " + label)
        s = s.replace(a, b, 1)

    # ---- 1. SAF picker: synchronous act('kb_pick') + pending callback -----
    anchor = "  // ---------------------------------------------------------------- actions"
    helper = '''  /* SAF file pickers are SYSTEM Activities. The host launches them and
     delivers the result through the SAME window.__ql_cb channel as every
     other async operation -- there is no native page in between. */
  function pickFile(kind, cb) {
    var id = 'cb' + (++seq);
    pending[id] = cb || function (r) { asyncEnd(r.ok, r.msg || '已取消'); };
    var r = act('kb_pick', { kind: kind, cbId: id });
    if (!r.ok) { delete pending[id]; cb && cb(r); }
  }

'''
    rep(anchor, helper + anchor, "pickFile helper")

    # ---- 2. import: use pickFile, not actAsync ---------------------------
    rep("""  function openKbImport() {
    asyncBegin('正在打开文件选择器…');
    actAsync('kb_import_file', {}, function (res) {""",
        """  function openKbImport() {
    asyncBegin('正在打开文件选择器…');
    pickFile('kb_import_file', function (res) {""", "import via pickFile")

    rep("""        case 'kbExport':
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
          }); break;""",
        """        case 'kbExport':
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
          }); break;""", "snapshot via pickFile")

    # ---- 3. history row: per-record delete --------------------------------
    rep("""          '<div class="d">' + esc(h.knowledge || '未命中资料') + ' · ' + (h.ok ? '成功' : '失败') +
          '</div></div><span class="chev">' + qlUse('chev-down') + '</span></div></div>';""",
        """          '<div class="d">' + esc(h.knowledge || '未命中资料') + ' · ' + (h.ok ? '成功' : '失败') +
          '</div></div><button class="icon-del" data-hist-del="' + esc(h.id) +
          '" aria-label="删除这条记录">' + qlUse('trash') + '</button>' +
          '<span class="chev">' + qlUse('chev-down') + '</span></div></div>';""",
        "history delete icon")

    # ---- 4. RAG topK current label -----------------------------------------
    rep("""    var tc = byId('timeoutCur'); if (tc) { tc.textContent = S.timeout + ' 秒'; }""",
        """    var tc = byId('timeoutCur'); if (tc) { tc.textContent = S.timeout + ' 秒'; }
    var rc2 = byId('kbRagCur');
    if (rc2) { rc2.textContent = '每次参考 ' + (S.ragTopK || 5) + ' 个片段'; }""",
        "RAG label")

    open(P, "w", encoding="utf-8").write(s)
    print("PATCH_BRIDGE_V0125B_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
