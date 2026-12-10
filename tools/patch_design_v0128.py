#!/usr/bin/env python3
"""v0.12.8: 举一反三 M4 —— 补一个跨页面始终可见的任务状态面。

根因：asyncBegin/asyncEnd 一律把状态写进 kbPluginProgress，而它只存在于
「资料 → 知识库」子页。在「连接设置」里点测试连接、或在别处触发异步任务时，
那份持久结果写在用户根本看不到的 DOM 上 —— 和「进度挤成竖列/看不见」
是同一类问题。
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DES = os.path.join(ROOT, "design", "ui-v5.html")

CSS = r'''
/* ==========================================================================
   v0.12.8 — analogue sweep M4: ONE always-visible task surface.
   Absolute (not a flex child) so showing/hiding it never reflows the page;
   pointer-events:none so it never steals a tap from the back bar underneath.
   ========================================================================== */
.global-task{position:absolute;left:0;right:0;top:38px;z-index:19;
  margin:0;padding:9px 20px 10px;background:var(--surface);
  border-bottom:1px solid var(--line);
  box-shadow:0 6px 16px rgba(22,27,46,.09);pointer-events:none}
/* detail / sub pages show the back bar too: drop below it, never cover it. */
#backbar.show ~ .global-task{top:76px}
.global-task .tp-head{margin:0 0 6px}
.global-task .tp-track{height:5px}
.global-task .tp-detail{margin:4px 0 0;white-space:nowrap;overflow:hidden;
  text-overflow:ellipsis}
/* [hidden] must beat the component's display:block (UA hidden style loses). */
.task-progress[hidden]{display:none!important}
'''

BAR = (
    '<div class="task-progress global-task" id="globalTaskProgress" hidden '
    'role="progressbar" aria-label="后台任务状态" aria-valuemin="0" '
    'aria-valuemax="100">'
    '<div class="tp-head"><span class="tp-label" id="globalTaskProgressText">准备中…</span>'
    '<span class="tp-pct" id="globalTaskProgressPct">0%</span></div>'
    '<div class="tp-track"><div class="tp-fill" id="globalTaskProgressFill"></div></div>'
    '<div class="tp-detail" id="globalTaskProgressDetail"></div></div>'
)


def main():
    s = open(DES, encoding="utf-8").read()
    if "v0.12.8 — analogue sweep M4" not in s:
        s = s.replace("</style>", CSS + "\n</style>", 1)
        print("global task CSS added")

    if 'id="globalTaskProgress"' not in s:
        m = re.search(r'(<div class="backbar" id="backbar">.*?</div>)\s*'
                      r'(<div class="scroll" id="scroll">)', s, re.S)
        if not m:
            raise SystemExit("PATCH_MISSING backbar/scroll anchor")
        s = s[:m.start(2)] + BAR + "\n          " + s[m.start(2):]
        print("global task bar inserted between backbar and scroll")
    else:
        print("global task bar already present")

    open(DES, "w", encoding="utf-8").write(s)
    print("PATCH_DESIGN_V0128_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
