#!/usr/bin/env python3
"""v0.12.5 design patch B: drag transition, KB buttons, hints (idempotent)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DES = os.path.join(ROOT, "design", "ui-v5.html")

CSS = r'''
/* -- #homeViews follows the finger during a swipe ------------------------ */
#homeViews{transform:translate3d(0,0,0);
  transition:transform .22s cubic-bezier(.22,.61,.36,1);
  backface-visibility:hidden}
#homeViews.ql-drag{transition:none}
@media (prefers-reduced-motion:reduce){
  #homeViews{transition-duration:.01ms!important}
}
/* -- sheets carrying forms ---------------------------------------------- */
.sheet .field{margin:10px 0}
.sheet .field textarea.input{min-height:104px}
'''


def main():
    s = open(DES, encoding="utf-8").read()
    if "#homeViews follows the finger" not in s:
        s = s.replace("</style>", CSS + "\n</style>", 1)

    def rep(a, b, label):
        nonlocal s
        if a not in s:
            raise SystemExit("PATCH_MISSING " + label)
        s = s.replace(a, b, 1)

    rep('<button class="btn secondary" id="kbNewGroup">新建分组</button>',
        '<button class="btn secondary" id="kbNewGroup">新建资料</button>', "kbNew label")
    rep('<div class="row" id="kbRebuild" style="cursor:pointer">',
        '<div class="row" id="kbRag" style="cursor:pointer"><div class="body">'
        '<div class="t">检索片段数</div><div class="d" id="kbRagCur">每次参考 5 个片段</div></div>'
        '<span class="chev"><svg class="i" viewBox="0 0 24 24" aria-hidden="true">'
        '<use href="#i-chev-right"></use></svg></span></div>\n'
        '          <div class="row" id="kbRebuild" style="cursor:pointer">', "kbRag row")
    rep('<div style="height:30px"></div>\n        </section>',
        '<div class="btnrow"><button class="btn text" id="kbClear" '
        'style="color:#C0584C">清空知识库与索引</button></div>\n'
        '          <div style="height:30px"></div>\n        </section>', "kbClear button")
    rep('点配置前面的圆圈即可切换生效；点配置名称进入编辑。',
        '点圆圈切换生效，点名称进入编辑，点右侧红色删除图标移除配置。', "profile hint")
    rep('<p id="dlgBody">「工作配置」将从本机移除，知识库与历史不受影响。</p>',
        '<p id="dlgBody"></p>', "dialog neutral body")
    rep('<h3 id="dlgTitle">删除配置？</h3>', '<h3 id="dlgTitle">确认操作</h3>', "dialog neutral title")
    open(DES, "w", encoding="utf-8").write(s)
    print("PATCH_DESIGN_V0125B_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
