#!/usr/bin/env python3
"""v0.12.5 design-baseline patch (idempotent).

Applies the researched animation best practices and the UI rework:
  * compositor-only CSS transitions (no keyframes restart, no WAAPI)
  * transform-driven segmented-tab indicator; remove tap/focus shadow residue
  * unified select3 rows + opt3 option list (all dropdowns, 举一反三)
  * two-chip accent (跟随主题 / 自定义) + swatch/hex row
  * no "应用到悬浮窗" button; textarea prompt; radio ::before
  * custom colour picker styles
  * Lucide trash-2 vendored + registered
"""
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DES = os.path.join(ROOT, "design", "ui-v5.html")
LUC = os.path.join(ROOT, "design", "lucide")

CSS = r'''
/* ==========================================================================
   v0.12.5 — researched animation + component refresh
   Sources: web.dev animations guide, MDN CSS transitions, Lucide docs.
   Only transform/opacity are animated; they stay on the compositor thread.
   ========================================================================== */

/* -- segmented tabs: transform-driven indicator, NO per-button shadow ------ */
.seg{position:relative;isolation:isolate}
.seg-ind{position:absolute;z-index:0;top:4px;bottom:4px;left:4px;
  width:calc((100% - 8px)/3);border-radius:var(--r-pill);
  background:var(--surface);border:1px solid var(--line);
  transform:translate3d(0,0,0);pointer-events:none;
  transition:transform .24s cubic-bezier(.22,.61,.36,1);
  will-change:transform;backface-visibility:hidden}
.seg button{position:relative;z-index:1;background:transparent;
  transition:color .18s ease-out;-webkit-tap-highlight-color:transparent}
.seg button.on{background:transparent;color:var(--brand);box-shadow:none}
.seg button:focus,.seg button:active,.seg button:focus-visible{
  outline:none;box-shadow:none;background:transparent}
.seg button:not(.on):hover{background:transparent;color:var(--text)}

/* -- page transitions: CSS transition, interruptible / retargetable --------
   A CSS transition retargets mid-flight; @keyframes restarts from zero on
   every class change, which is what made rapid tab switching feel jerky.
   will-change is added ONLY for the duration of the animation.              */
#homeViews > .view{transform:translate3d(0,0,0);opacity:1;
  transition:transform .22s cubic-bezier(.22,.61,.36,1),opacity .16s ease-out;
  backface-visibility:hidden;-webkit-backface-visibility:hidden}
#homeViews > .view.ql-prep,#homeViews > .view.ql-drag{transition:none!important}
#homeViews > .view.ql-from-next{transform:translate3d(8%,0,0);opacity:.3}
#homeViews > .view.ql-from-prev{transform:translate3d(-8%,0,0);opacity:.3}
#homeViews > .view.ql-run{transform:translate3d(0,0,0);opacity:1}
#homeViews > .view.ql-will{will-change:transform,opacity}
@media (prefers-reduced-motion:reduce){
  #homeViews > .view,.seg-ind{transition-duration:.01ms!important}
  #homeViews > .view.ql-from-next,#homeViews > .view.ql-from-prev{transform:none;opacity:.85}
}

/* -- select3: one clean row, used by ALL three dropdowns ------------------ */
.select3{width:100%;min-height:52px;display:flex;align-items:center;
  justify-content:space-between;gap:12px;padding:10px 0;
  border:0;border-bottom:1px solid var(--line);background:transparent;
  color:var(--text);font-family:inherit;text-align:left;cursor:pointer;
  -webkit-tap-highlight-color:transparent}
.card .field:last-child .select3{border-bottom:0}
.select3 .sel3-lab{font-size:14px;font-weight:600;color:var(--text)}
.select3 .sel3-val{display:inline-flex;align-items:center;gap:8px;
  min-height:34px;padding:0 10px 0 14px;border-radius:var(--r-pill);
  background:var(--brand-soft);color:var(--brand);font-size:13px;font-weight:700;
  border:1px solid transparent;transition:border-color .16s ease-out}
.select3:hover .sel3-val{border-color:var(--brand)}
.select3 .sel3-val svg.i{width:14px;height:14px;flex:none}
.select3:active .sel3-val{transform:scale(.97)}

/* -- opt3: one option-row style for EVERY bottom sheet ------------------- */
.opt3{width:100%;min-height:56px;display:flex;align-items:center;gap:12px;
  margin-bottom:4px;padding:8px 12px;border:0;border-radius:14px;
  background:transparent;color:var(--text);font-family:inherit;text-align:left;
  cursor:pointer;-webkit-tap-highlight-color:transparent;
  transition:background .16s ease-out}
.opt3:hover{background:var(--surface-2)}
.opt3.on{background:var(--brand-soft)}
.opt3-radio{width:18px;height:18px;flex:none;border-radius:50%;
  border:2px solid var(--line);box-sizing:border-box}
.opt3.on .opt3-radio{border-color:var(--brand);
  background:radial-gradient(circle,var(--brand) 0 4px,transparent 5px)}
.opt3-body{flex:1;display:flex;flex-direction:column;gap:2px;min-width:0}
.opt3 .t{font-size:14px;font-weight:600}
.opt3 .d{font-size:12px;color:var(--text-3)}
.opt3.on .t{color:var(--brand)}
.opt3-check{width:18px;height:18px;flex:none;color:var(--brand)}
.opt3-check svg.i{width:18px;height:18px}

/* -- accent: two chips + swatch ------------------------------------------ */
.color-row{display:flex;align-items:center;gap:10px;margin-top:10px}
.color-swatch{width:22px;height:22px;border-radius:8px;flex:none;
  border:2px solid var(--surface);box-shadow:0 0 0 1px var(--line);
  background:var(--brand)}
.color-hex{font-size:12px;font-weight:700;color:var(--text-2);
  font-variant-numeric:tabular-nums;letter-spacing:.4px}
.color-hint{font-size:11px;color:var(--text-3);margin-left:auto}

/* -- colour picker (self-contained: no <input type=color> WebView gaps) --- */
.cp{padding:2px 0 4px}
.cp-sv{position:relative;height:170px;border-radius:16px;overflow:hidden;
  border:1px solid var(--line);touch-action:none;cursor:crosshair;
  background:linear-gradient(to top,#000,transparent),
             linear-gradient(to right,#fff,hsl(230 100% 50%))}
.cp-knob{position:absolute;width:18px;height:18px;border-radius:50%;
  border:2px solid #fff;box-shadow:0 0 0 1px rgba(0,0,0,.35),0 2px 6px rgba(0,0,0,.25);
  transform:translate3d(-50%,-50%,0);pointer-events:none}
.cp-hue{position:relative;height:16px;margin-top:14px;border-radius:999px;
  touch-action:none;cursor:ew-resize;border:1px solid var(--line);
  background:linear-gradient(to right,#f00 0%,#ff0 17%,#0f0 33%,#0ff 50%,
             #00f 67%,#f0f 83%,#f00 100%)}
.cp-hknob{position:absolute;top:-4px;width:12px;height:22px;border-radius:6px;
  border:2px solid #fff;box-shadow:0 0 0 1px rgba(0,0,0,.3);
  transform:translate3d(-50%,0,0);pointer-events:none}
.cp-foot{display:flex;align-items:center;gap:10px;margin-top:16px}
.cp-prev{width:38px;height:38px;border-radius:12px;flex:none;
  border:1px solid var(--line);background:#3B54C4}
.cp-hex{flex:1;min-height:40px;border:1px solid var(--line);border-radius:12px;
  background:var(--surface);color:var(--text);padding:8px 12px;font-size:14px;
  font-family:inherit;font-weight:700;outline:none;text-transform:uppercase}
.cp-hex:focus{border-color:var(--brand)}
.cp-presets{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}
.cp-dot{width:28px;height:28px;border-radius:9px;border:2px solid transparent;
  cursor:pointer;padding:0;flex:none}
.cp-dot.on{border-color:var(--brand);box-shadow:0 0 0 2px var(--surface)}
.cp-apply{width:100%;margin-top:16px}

/* -- multiline prompt ---------------------------------------------------- */
.field textarea.input{display:block;min-height:92px;resize:vertical;
  line-height:1.5;padding:11px 14px}

/* -- radio: pseudo-element so it renders even with an empty <button> ------ */
.radio::before{content:"";display:block;width:20px;height:20px;border-radius:50%;
  border:2px solid var(--line);box-sizing:border-box}
.radio.on::before{border-color:var(--brand);
  background:radial-gradient(circle,var(--brand) 0 5px,transparent 6px)}
.radio:hover::before{border-color:var(--brand)}
.radio i{display:none}

/* -- destructive row action ---------------------------------------------- */
.icon-del{width:34px;height:34px;flex:none;margin-left:8px;padding:0;border:0;
  border-radius:10px;background:rgba(192,88,76,.10);color:#C0584C;
  display:grid;place-items:center;cursor:pointer;
  -webkit-tap-highlight-color:transparent;transition:background .16s}
.icon-del svg.i{width:17px;height:17px}
.icon-del:hover{background:rgba(192,88,76,.20)}
[data-theme="dark"] .icon-del{background:rgba(224,120,108,.14);color:#E0786C}
'''


def main():
    s = open(DES, encoding="utf-8").read()
    if "v0.12.5 — researched animation" not in s:
        s = s.replace("</style>", CSS + "\n</style>", 1)

    def rep(a, b, label):
        nonlocal s
        if a not in s:
            raise SystemExit("PATCH_MISSING " + label)
        s = s.replace(a, b, 1)

    # ------------------------------------------------------------ 1. seg
    rep('<div class="seg" id="seg">\n          <button class="on" data-view="answer">服务</button>',
        '<div class="seg" id="seg">\n'
        '          <span class="seg-ind" id="segInd"></span>\n'
        '          <button class="on" data-view="answer">服务</button>', "seg indicator")

    # ------------------------------------------------- 2. three select rows
    pat = re.compile(
        r'<button class="select2" data-sheet="(?P<kind>dismiss|size|timeout)">'
        r'<span class="sel-ic">.*?</span>'
        r'<span class="sel-body"><span class="sel-lab">(?P<lab>[^<]+)</span>'
        r'<span class="cur" id="(?P<cur>[^"]+)">(?P<val>[^<]+)</span></span>'
        r'<span class="sel-chev">.*?</span></button>', re.S)
    def sel3(m):
        d = m.groupdict()
        return ('<button class="select3" data-sheet="%s">'
                '<span class="sel3-lab">%s</span>'
                '<span class="sel3-val"><span class="cur" id="%s">%s</span>'
                '<svg class="i" viewBox="0 0 24 24" aria-hidden="true">'
                '<use href="#i-chev-down"></use></svg></span></button>'
                % (d["kind"], d["lab"], d["cur"], d["val"]))
    s, n = pat.subn(sel3, s)
    if n != 3:
        raise SystemExit("PATCH_MISSING select3 rows (found %d)" % n)

    # ------------------------------------------------------ 3. accent chips
    rep('<div class="chips"><button class="chip" data-chip="color">跟随主题</button>\n'
        '                <button class="chip" data-chip="color">靛蓝</button>\n'
        '                <button class="chip" data-chip="color">青绿</button>\n'
        '                <button class="chip" data-chip="color">珊瑚</button>\n'
        '                <button class="chip" data-chip="color">紫罗兰</button></div>',
        '<div class="chips"><button class="chip" data-chip="color">跟随主题</button>\n'
        '                <button class="chip" data-chip="color" id="colorCustom">自定义</button></div>\n'
        '              <div class="color-row" id="colorRow">'
        '<span class="color-swatch" id="colorSwatch"></span>'
        '<span class="color-hex" id="colorHex">#3B54C4</span>'
        '<span class="color-hint">点「自定义」打开取色面板</span></div>', "accent chips")

    # ------------------------------------------- 4. remove the apply button
    rep(' <div class="btnrow" style="margin-top:12px">'
        '<button class="btn primary full" id="applyAppearance">应用到悬浮窗</button></div>'
        ' <p class="perm-note" id="applyHint" style="margin-top:8px">'
        '改动即时写入；点此刷新已显示的悬浮按钮与答案卡。</p>\n  ',
        ' <p class="perm-note" style="margin-top:8px">'
        '所有改动实时写入并立即刷新悬浮按钮与答案卡，无需额外操作。</p>\n  ',
        "apply button removal")

    # ------------------------------------------------------ 5. prompt textarea
    rep('<input class="input" id="fPrompt" placeholder="可选：自定义系统提示词">',
        '<textarea class="input" id="fPrompt" rows="3" '
        'placeholder="可选：自定义系统提示词"></textarea>', "prompt textarea")

    # ------------------------------------------- 6. drop bottom delete button
    rep('        <div class="btnrow"><button class="btn text" id="delProfile">删除配置</button></div>\n',
        '', "bottom delete button")

    # --------------------------------------------------- 7. vendored icon
    os.makedirs(LUC, exist_ok=True)
    dst = os.path.join(LUC, "trash-2.svg")
    if not os.path.isfile(dst):
        data = (b'<!-- @license lucide-static v1.89.0 - ISC -->\n'
                b'<svg\n  class="lucide lucide-trash-2"\n'
                b'  xmlns="http://www.w3.org/2000/svg"\n'
                b'  width="24"\n  height="24"\n'
                b'  viewBox="0 0 24 24"\n  fill="none"\n'
                b'  stroke="currentColor"\n  stroke-width="2"\n'
                b'  stroke-linecap="round"\n  stroke-linejoin="round"\n>\n'
                b'  <path d="M10 11v6" />\n'
                b'  <path d="M14 11v6" />\n'
                b'  <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6" />\n'
                b'  <path d="M3 6h18" />\n'
                b'  <path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />\n'
                b'</svg>\n')
        open(dst, "wb").write(data)
    lic = os.path.join(LUC, "LICENSE.txt")
    t = open(lic, encoding="utf-8").read()
    if "i-trash" not in t:
        t = t.replace("i-chev-down  <- chevron-down",
                      "i-trash      <- trash-2                 删除配置（红色危险操作）\n"
                      "i-chev-down  <- chevron-down", 1)
        open(lic, "w", encoding="utf-8").write(t)

    open(DES, "w", encoding="utf-8").write(s)
    print("PATCH_DESIGN_V0125_OK select3=%d" % n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
