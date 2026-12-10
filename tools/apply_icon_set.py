#!/usr/bin/env python3
"""Replace the prototype's abstract Unicode glyphs with one coherent SVG set.

This edits design/ui-v5.html ITSELF (the visual baseline). Then
tools/build_webui_asset.py re-generates the shipped asset from it, so the
byte-identical contract in tools/ui_contract.py still holds.

Icons are 24x24 stroked Lucide-style paths delivered from an inline <symbol>
sprite + <use href>. Every .ricon / .chev keeps its existing CSS box.
Re-runnable: detects an already-applied icon set and exits cleanly.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "design", "ui-v5.html")

# id -> inner SVG markup (24x24 viewBox; stroke/fill are supplied by CSS)
ICONS = {
    "a11y": '<circle cx="12" cy="12" r="3"/><path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12Z"/>',
    "overlay": '<rect x="3" y="4" width="18" height="16" rx="2"/><rect x="11" y="11" width="7" height="6" rx="1"/>',
    "trigger": '<path d="M13 2 4 14h7l-1 8 9-12h-7l1-8Z"/>',
    "book": '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2Z"/>',
    "filter": '<path d="M22 3H2l8 9.5V19l4 2v-8.5L22 3Z"/>',
    "kb": '<path d="M20 20H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2Z"/>',
    "rules": '<path d="M4 7h16M4 12h16M4 17h10"/><circle cx="18" cy="17" r="2"/>',
    "history": '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/>',
    "check": '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
    "radio": '<circle cx="12" cy="12" r="9"/>',
    "file": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6"/><path d="M8 13h8M8 17h6"/>',
    "spark": '<path d="m12 3 1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3Z"/>',
    "lock": '<rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
    "chev-right": '<path d="m9 5 7 7-7 7"/>',
    "chev-down": '<path d="m5 9 7 7 7-7"/>',
}

# Semantic mapping for the 16 .ricon slots, IN DOM ORDER.
RICON_ORDER = [
    "a11y",      # 无障碍读取
    "overlay",   # 悬浮窗权限
    "trigger",   # 悬浮「答」按钮
    "book",      # 资料参与检索
    "filter",    # 读屏过滤
    "kb",        # 知识库
    "rules",     # 读屏过滤规则
    "history",   # 历史问答
    "check",     # 工作配置 · 使用中
    "radio",     # 本地 Ollama
    "radio",     # 备用网关
    "file",      # 员工手册.docx
    "file",      # 产品术语表.md
    "file",      # 微信 · 报销细则.xlsx
    "file",      # 其他 · 设备速查.pdf
    "spark",     # 建议过滤
]

CSS = """
/* ---- shared SVG icon set (stroke drawn by currentColor) ---- */
.icon-sprite{position:absolute;width:0;height:0;overflow:hidden}
.ricon svg.i,.chev svg.i{width:18px;height:18px;display:block;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
.chev svg.i{width:14px;height:14px}
"""


def use(icon_id):
    return ('<svg class="i" viewBox="0 0 24 24" aria-hidden="true">'
            '<use href="#i-%s"></use></svg>' % icon_id)


def sprite():
    parts = ['<svg class="icon-sprite" aria-hidden="true" '
             'xmlns="http://www.w3.org/2000/svg"><defs>']
    for name, body in ICONS.items():
        parts.append('<symbol id="i-%s" viewBox="0 0 24 24">%s</symbol>'
                     % (name, body))
    parts.append('</defs></svg>')
    return "\n".join(parts)


def main():
    if not os.path.isfile(SRC):
        print("ICON_SET_MISSING_SOURCE", SRC)
        return 1
    src = open(SRC, encoding="utf-8").read()

    if '<svg class="icon-sprite"' in src:
        print("ICON_SET_ALREADY_APPLIED")
        return 0

    # 1. CSS for the icon carriers.
    if "</style>" not in src:
        print("ICON_SET_MISSING_STYLE_CLOSE")
        return 1
    src = src.replace("</style>", CSS + "</style>", 1)

    # 2. Sprite at the very top of <body>.
    body_tag = re.search(r"<body[^>]*>", src)
    if not body_tag:
        print("ICON_SET_MISSING_BODY")
        return 1
    src = src[:body_tag.end()] + "\n" + sprite() + src[body_tag.end():]

    # 3. Replace every .ricon glyph, in DOM order.
    order = iter(RICON_ORDER)
    replaced = [0]

    def ricon_sub(m):
        try:
            icon_id = next(order)
        except StopIteration:
            icon_id = "file"
        replaced[0] += 1
        return '<span class="ricon"%s>%s</span>' % (m.group(1), use(icon_id))

    src, n_ricon = re.subn(r'<span class="ricon"([^>]*)>.*?</span>',
                           ricon_sub, src, flags=re.S)
    if n_ricon != len(RICON_ORDER):
        print("ICON_SET_RICON_COUNT_MISMATCH expected=%d got=%d"
              % (len(RICON_ORDER), n_ricon))
        return 1

    # 4. Chevron glyphs.
    src, n_right = re.subn(r'(<span class="chev"[^>]*>)›(</span>)',
                           lambda m: m.group(1) + use("chev-right") + m.group(2),
                           src)
    src, n_down = re.subn(r'(<span class="chev"[^>]*>)⌄(</span>)',
                          lambda m: m.group(1) + use("chev-down") + m.group(2),
                          src)

    # 5. Sanity: no abstract glyphs remain in an icon slot.
    leftovers = re.findall(r'class="ricon"[^>]*>\s*([^<\s])\s*</span>', src)
    if leftovers:
        print("ICON_SET_LEFTOVER_GLYPHS", leftovers)
        return 1

    open(SRC, "w", encoding="utf-8").write(src)
    print("ICON_SET_OK ricon=%d chev_right=%d chev_down=%d symbols=%d"
          % (n_ricon, n_right, n_down, len(ICONS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
