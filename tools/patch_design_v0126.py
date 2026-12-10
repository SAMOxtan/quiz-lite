#!/usr/bin/env python3
"""v0.12.6 design-baseline patch (idempotent).

#1 bottom sheet / dialog can be dismissed by tapping the dimmed area
#2 segmented tab bar must stay FIXED while the page slides
#4 long horizontal, determinate, labelled task progress (M3 / SAP Fiori
   progress-indicator guidance), shared by plugin install and file import
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DES = os.path.join(ROOT, "design", "ui-v5.html")

CSS = r'''
/* ==========================================================================
   v0.12.6 — fixed tab bar / dismissable scrim / horizontal task progress
   ========================================================================== */

/* #1: the dimmed area is a real, visible dismiss target. */
.scrim.show{cursor:pointer;-webkit-tap-highlight-color:transparent}

/* #2: the segmented tab bar MUST NOT move with the page. The slide/drag
   transform is applied to the active .view only (see bridge.js applyDrag).
   position:sticky also keeps it put while the content scrolls. ------------ */
.seg{position:sticky;top:0;z-index:6}
/* Hard structural guard: nothing may ever transform the tab container again. */
#homeViews{transform:none!important;transition:none!important}

/* #4: full-width LINEAR progress. Anatomy per Material 3 / SAP Fiori:
   label (1 line, % at end) ABOVE a fixed-width track, supporting detail
   BELOW with units; mandatory success/error message; tabular numerals keep
   the layout from jittering as 9% -> 10% -> 100%. Only transform is animated.
   -------------------------------------------------------------------------- */
.task-progress{display:block;width:100%;box-sizing:border-box;
  margin:10px 0 2px;padding:0;border:0;background:transparent;color:var(--text-2)}
.tp-head{display:flex;align-items:baseline;gap:10px;margin:0 0 8px}
.tp-label{flex:1;min-width:0;font-size:12.5px;font-weight:600;color:var(--text);
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tp-pct{flex:none;min-width:34px;text-align:right;font-size:12px;font-weight:700;
  color:var(--brand);font-variant-numeric:tabular-nums}
.tp-track{position:relative;width:100%;height:8px;border-radius:999px;
  background:var(--surface-3);overflow:hidden}
.tp-fill{position:absolute;inset:0;width:100%;border-radius:999px;
  background:var(--brand);transform:scaleX(0);transform-origin:left center;
  transition:transform .18s cubic-bezier(.22,.61,.36,1);will-change:transform}
.tp-detail{margin:6px 0 0;font-size:11px;color:var(--text-3);line-height:1.45;
  font-variant-numeric:tabular-nums;word-break:break-word}
.task-progress.ok .tp-fill{background:#2C8C7A;transform:scaleX(1)!important}
.task-progress.err .tp-fill{background:#C0584C;transform:scaleX(1)!important}
.task-progress.ok .tp-pct,.task-progress.err .tp-pct{display:none}
.task-progress.ok .tp-label{color:#2C8C7A}
.task-progress.err .tp-label{color:#C0584C}
.task-progress.indeterminate .tp-fill{transform:scaleX(.32)!important;
  animation:ql-tp-ind 1.15s cubic-bezier(.4,0,.2,1) infinite}
@keyframes ql-tp-ind{0%{transform:translateX(-110%) scaleX(.32)}
  100%{transform:translateX(320%) scaleX(.32)}}
@media (prefers-reduced-motion:reduce){
  .tp-fill,.task-progress.indeterminate .tp-fill{
    transition-duration:.01ms!important;animation:none!important}
}
'''


def tp_block(which, aria, detail):
    return (
        '<div class="task-progress" id="%s" hidden role="progressbar" '
        'aria-label="%s" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0">'
        '<div class="tp-head"><span class="tp-label" id="%sText">准备中…</span>'
        '<span class="tp-pct" id="%sPct">0%%</span></div>'
        '<div class="tp-track"><div class="tp-fill" id="%sFill"></div></div>'
        '<div class="tp-detail" id="%sDetail">%s</div></div>'
        % (which, aria, which, which, which, which, detail))


def main():
    s = open(DES, encoding="utf-8").read()
    if "v0.12.6 — fixed tab bar" not in s:
        s = s.replace("</style>", CSS + "\n</style>", 1)

    # ------------------------------------------------ #4 plugin progress OUT of the row
    old = ('<div class="plug-progress" id="kbPluginProgress" hidden>'
           '<span class="plug-spin"></span>'
           '<span id="kbPluginProgressText">准备中…</span></div>')
    new = ('</div> ' + tp_block('kbPluginProgress', '增强解析插件安装进度',
                                '约 9 MB · 下载后校验 SHA256'))
    if old in s:
        # The progress div was the LAST child of .plugin-row. Remove it from
        # the row and close the row before the full-width progress block.
        s = s.replace(old, new, 1)
        # The original row's own </div> now follows `new`; drop the duplicate.
        s = s.replace(new + ' </div>', new, 1)
        print("plugin progress moved out of plugin-row")
    elif 'class="task-progress" id="kbPluginProgress"' in s:
        print("plugin progress already restructured")
    else:
        raise SystemExit("PATCH_MISSING plug-progress block")

    # ------------------------------------------- #3/#4 import progress in knowledge card
    m = re.search(r'(<div class="btnrow"><button class="btn primary" id="kbImport">导入资料</button>\s*'
                  r'<button class="btn secondary" id="kbNewGroup">新建资料</button></div>)', s)
    if m and 'id="kbImportProgress"' not in s:
        s = s[:m.end()] + '\n          ' + tp_block(
            'kbImportProgress', '资料导入进度',
            'xlsx / docx / csv / txt / md / pdf · 单个文件 ≤ 12 MB') + s[m.end():]
        print("import progress block added")
    else:
        print("import progress already present")

    # ------------------------------------------------ #2 drop the old container transform
    start = s.find('/* -- #homeViews follows the finger during a swipe')
    if start >= 0:
        end = s.find('/* -- sheets carrying forms', start)
        if end < 0:
            raise SystemExit("PATCH_MISSING homeViews CSS end marker")
        s = s[:start] + s[end:]
        print("removed old #homeViews drag-transform CSS")
    else:
        print("old #homeViews drag CSS already gone")

    open(DES, "w", encoding="utf-8").write(s)
    print("PATCH_DESIGN_V0126_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
