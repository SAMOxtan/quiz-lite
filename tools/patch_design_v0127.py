#!/usr/bin/env python3
"""v0.12.7 design-baseline repair (idempotent).

POST-MORTEM of the v0.12.6 regression
-------------------------------------
The previous patch inserted an extra `</div>` and swallowed another one while
moving the plugin progress out of `.plugin-row`. That broke the div balance:

  * `#subView` was closed 50 lines early, so the 快照/清空 block fell out of
    `sub-knowledge` and showed at the bottom of EVERY tab (user report #1);
  * an orphan `</section>` and an extra `</div>` shifted `.sheet/.scrim/
    .dialog` OUT of `.phone`, so `.phone{overflow:hidden}` no longer clipped
    the hidden bottom sheet -- swiping up from the bottom exposed the option
    picker (user report #3).

This patch restores the clean v0.12.5 DOM from the saved baseline and rebuilds
the v0.12.6 features WITHOUT touching any `</div>` balance: the progress
block is appended AFTER the (unchanged) plugin-row close, and the import
progress is one fully-paired new div.

It also hardens the whole document against the same class of bug:
  * `[hidden]{display:none!important}` -- author `display:block` rules can no
    longer override the UA hidden style (`.task-progress` was affected);
  * `.sheet` gains visibility/pointer-events gating on top of translateY;
  * `.wrap` is clipped to the viewport in host.css, so the page itself can
    never be scrolled past the phone frame.
"""
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DES = os.path.join(ROOT, "design", "ui-v5.html")
BASELINE = "/tmp/ui-v5-before-v0126.html"
HOST = os.path.join(ROOT, "app/src/main/assets/webui/host.css")

CSS = r'''
/* ==========================================================================
   v0.12.7 — DOM integrity / fixed tab bar / horizontal task progress
   ========================================================================== */

/* GLOBAL GUARD: an author `display:block` rule must never resurrect an
   element that carries the `hidden` attribute. This is what made the two
   task-progress strips appear before any state was applied. */
[hidden]{display:none!important}

/* #1 dimmed area is a real dismiss target. */
.scrim.show{cursor:pointer;-webkit-tap-highlight-color:transparent}
.scrim{pointer-events:none}
.scrim.show{pointer-events:auto}

/* #3 A hidden bottom sheet must be unreachable even if an OEM WebView
   overscrolls the frame. visibility is delayed until the slide-out
   transition has finished, so the animation is still visible. */
.sheet{visibility:hidden;pointer-events:none;
  transition:transform .24s cubic-bezier(.2,.8,.2,1),visibility 0s linear .24s}
.sheet.show{visibility:visible;pointer-events:auto;
  transition:transform .24s cubic-bezier(.2,.8,.2,1),visibility 0s}

/* #2 the tab bar MUST NOT move with the page. Only the active .view is
   transformed during a drag (see bridge.js applyDrag). */
.seg{position:sticky;top:0;z-index:6}
#homeViews{transform:none!important;transition:none!important}

/* #4 full-width LINEAR progress. M3 / SAP Fiori anatomy: 1-line label with
   % at the end ABOVE a fixed track, determinate 0->100 fill (transform
   only), supporting detail with units BELOW, mandatory success/error text. */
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


def restore():
    if not os.path.isfile(BASELINE):
        raise SystemExit("BASELINE_MISSING " + BASELINE)
    shutil.copyfile(BASELINE, DES)
    print("restored clean v0.12.5 DOM baseline")


def main():
    s = open(DES, encoding="utf-8").read()
    if "v0.12.7 — DOM integrity" not in s:
        # This is the broken v0.12.6 file (or a partially patched one).
        restore()
        s = open(DES, encoding="utf-8").read()
    else:
        print("already repaired")
        return 0

    # ---- 1. CSS: append the clean block, remove the obsolete container drag CSS
    start = s.find("/* -- #homeViews follows the finger during a swipe")
    if start >= 0:
        end = s.find("/* -- sheets carrying forms", start)
        if end < 0:
            raise SystemExit("PATCH_MISSING homeViews CSS end marker")
        s = s[:start] + s[end:]
        print("removed obsolete #homeViews drag-transform CSS")
    s = s.replace("</style>", CSS + "\n</style>", 1)

    # ---- 2. plugin progress: keep the plugin-row div balance EXACTLY.
    row_start = s.find('<div class="row plugin-row">')
    row_end = s.find('<div class="row" id="kbRag"', row_start)
    if row_start < 0 or row_end < 0:
        raise SystemExit("PATCH_MISSING plugin-row fragment")
    row = s[row_start:row_end]
    plug = re.search(
        r'\s*<div class="plug-progress"[^>]*>.*?</div>', row, re.S)
    if not plug:
        raise SystemExit("PATCH_MISSING plug-progress")
    # Remove ONLY the progress div. The row's own </div> stays untouched.
    clean_row = row[:plug.start()] + row[plug.end():]
    progress = tp_block('kbPluginProgress', '增强解析插件安装进度',
                        '约 9 MB · 下载后校验 SHA256')
    s = s[:row_start] + clean_row + progress + s[row_end:]
    print("plugin progress moved AFTER plugin-row (div balance unchanged)")

    # ---- 3. import progress: one fully-paired new div after the btnrow
    m = re.search(r'(<div class="btnrow"><button class="btn primary" id="kbImport">'
                  r'导入资料</button>\s*<button class="btn secondary" id="kbNewGroup">'
                  r'新建资料</button></div>)', s)
    if not m:
        raise SystemExit("PATCH_MISSING import btnrow")
    s = s[:m.end()] + '\n          ' + tp_block(
        'kbImportProgress', '资料导入进度',
        'xlsx / docx / csv / txt / md / pdf · 单个文件 ≤ 12 MB') + s[m.end():]
    print("import progress block added")

    open(DES, "w", encoding="utf-8").write(s)

    # ---- 4. host.css: the outer wrapper must never be scrollable.
    h = open(HOST, encoding="utf-8").read()
    if "v0.12.7 clip wrapper" not in h:
        h += '''
/* v0.12.7 clip wrapper: the phone frame owns ALL scrolling. Without this,
   an OEM WebView can scroll the outer .wrap and reveal the hidden bottom
   sheet (translateY(105%)) below the frame. */
.wrap {
  height: 100dvh !important;
  max-height: 100dvh !important;
  overflow: hidden !important;
}
'''
        open(HOST, "w", encoding="utf-8").write(h)
        print("host.css: .wrap clipped to viewport")

    print("PATCH_DESIGN_V0127_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
