#!/usr/bin/env python3
"""Replace the sprite in design/ui-v5.html with LUCIDE's OFFICIAL SVG paths.

Why this exists
---------------
v0.12.1 shipped 15 hand-drawn SVG paths. That violates two things at once:
a hand-written icon can never be "a real icon from an icon library", and the
shapes were guessed rather than designed. This script vendors Lucide's actual
upstream icons/*.svg files (ISC licensed) and copies their path data VERBATIM
into inline <symbol> elements. No path is authored here.

Selection (researched, not guessed):
  * Lucide: 24x24 grid, 2px stroke, round caps/joins, fill:none,
    stroke:currentColor -> exactly the geometry the existing UI needs.
  * ISC license (plus MIT notice for Feather-derived icons): free for
    commercial use, no page attribution required, but the copyright +
    permission notice must travel with the copies. Both are kept in
    design/lucide/LICENSE.txt and in the HTML comment above the sprite.
  * ONE library only, no mixing. Fully offline: paths are inlined, there is
    no CDN, no font file, no npm dependency and no runtime network request.

Source of truth: design/lucide/*.svg, copied unchanged from
  https://github.com/lucide-icons/lucide/tree/main/icons
See design/lucide/LICENSE.txt for the semantic id -> upstream name manifest.

Run from repo root:
  python3 tools/apply_lucide_icons.py
  python3 tools/build_webui_asset.py
"""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UPSTREAM = os.path.join(ROOT, "design", "lucide")
DESIGN = os.path.join(ROOT, "design", "ui-v5.html")

# semantic id -> exact upstream Lucide icon filename (without .svg)
MAP = {
    "a11y":        "scan-text",
    "overlay":     "picture-in-picture-2",
    "trigger":     "mouse-pointer-click",
    "book":        "text-search",
    "filter":      "list-filter",
    "kb":          "library",
    "rules":       "sliders-horizontal",
    "history":     "rotate-ccw-clock",
    "check":       "circle-check",
    "radio":       "circle",
    "file":        "file-text",
    "spark":       "lightbulb",
    "lock":        "lock",
    "chev-right":  "chevron-right",
    "chev-down":   "chevron-down",
    "trash":       "trash-2",
}

CSS_OLD = ".ricon svg.i,.chev svg.i{width:18px;height:18px;display:block;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}"
CSS_NEW = ".ricon svg.i,.chev svg.i{width:18px;height:18px;display:block;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}"

NOTICE = """<!--
  ICON SET: Lucide — https://github.com/lucide-icons/lucide — ISC License.
  Copyright (c) 2026 Lucide Icons and Contributors.
  Feather-derived icons are MIT (c) 2013-present Cole Bemis.
  Full ISC + MIT notices: app/src/main/assets/webui/LICENSE-ICONS.txt
  (shipped inside the APK) and design/lucide/LICENSE.txt (repo copy).
  Paths below are copied VERBATIM from the official upstream icons/*.svg
  files (24x24 grid, 2px stroke, round caps/joins). No path is hand-drawn.
  One library only; fully offline, no font / CDN / npm dependency.
-->"""

SPRITE_OPEN = '<svg class="icon-sprite" aria-hidden="true" xmlns="http://www.w3.org/2000/svg"><defs>'
SPRITE_CLOSE = '</defs></svg>'


def upstream_inner(path):
    """Return the byte-preserving inner XML of an official Lucide SVG."""
    s = open(path, encoding="utf-8").read()
    m = re.search(r"<svg\b[^>]*>(.*?)</svg>", s, re.S)
    if not m:
        raise ValueError("not an SVG: " + path)
    attrs = re.search(r"<svg\b([^>]*)>", s, re.S).group(1)
    # Guard: only the known, uniform Lucide geometry is accepted.
    for required in ('viewBox="0 0 24 24"', 'fill="none"',
                     'stroke="currentColor"', 'stroke-width="2"',
                     'stroke-linecap="round"', 'stroke-linejoin="round"'):
        if required not in attrs:
            raise ValueError("%s is not a standard Lucide outline icon (%s missing)"
                             % (path, required))
    return m.group(1).strip("\n")


def build_sprite():
    parts = [NOTICE, SPRITE_OPEN]
    used = set()
    for semantic, name in MAP.items():
        p = os.path.join(UPSTREAM, name + ".svg")
        if not os.path.isfile(p):
            raise FileNotFoundError("missing vendored upstream icon: " + p)
        inner = upstream_inner(p)
        used.add(name)
        parts.append("<!-- icon-source: Lucide/%s (%s.svg) -->"
                     % (name, name))
        parts.append('<symbol id="i-%s" viewBox="0 0 24 24">%s</symbol>'
                     % (semantic, inner))
    parts.append(SPRITE_CLOSE)
    extra = sorted(set(os.path.basename(x)[:-4] for x in
                       glob.glob(os.path.join(UPSTREAM, "*.svg"))) - used)
    return "\n".join(parts), extra


def main():
    if not os.path.isfile(DESIGN):
        print("LUCIDE_MISSING_DESIGN", DESIGN)
        return 1
    sprite, extra = build_sprite()
    src = open(DESIGN, encoding="utf-8").read()

    # 1. Align stroke width with the upstream 2px grid (was a guessed 1.9).
    if CSS_OLD in src:
        src = src.replace(CSS_OLD, CSS_NEW, 1)
    elif CSS_NEW not in src:
        print("LUCIDE_CSS_RULE_NOT_FOUND")
        return 1

    # 2. Replace the whole existing sprite (v0.12.1 hand-drawn or a previous
    #    Lucide run) instead of appending a second one.
    pattern = re.compile(
        r"(?:<!--\s*ICON SET:.*?-->\s*)?"
        r'<svg class="icon-sprite".*?</svg>', re.S)
    m = pattern.search(src)
    if m:
        src = src[:m.start()] + sprite + src[m.end():]
        action = "replaced"
    else:
        body = re.search(r"<body[^>]*>", src)
        if not body:
            print("LUCIDE_MISSING_BODY")
            return 1
        src = src[:body.end()] + "\n" + sprite + src[body.end():]
        action = "inserted"

    # 3. Invariants: every reference resolves, every symbol is upstream data.
    symbols = set(re.findall(r'<symbol id="i-([\w-]+)"', src))
    refs = set(re.findall(r"#i-([\w-]+)", src))
    missing = refs - symbols
    if missing:
        print("LUCIDE_DANGLING_REFS", sorted(missing))
        return 1
    for semantic, name in MAP.items():
        p = os.path.join(UPSTREAM, name + ".svg")
        sm = re.search(r'<symbol id="i-%s"[^>]*>(.*?)</symbol>' % re.escape(semantic),
                       src, re.S)
        if not sm or sm.group(1).strip("\n") != upstream_inner(p):
            print("LUCIDE_PATH_MISMATCH", semantic, name)
            return 1
    if src.count("icon-source: Lucide/") != len(MAP):
        print("LUCIDE_SOURCE_COMMENT_COUNT_MISMATCH")
        return 1

    open(DESIGN, "w", encoding="utf-8").write(src)
    print("LUCIDE_ICONS_OK %s symbols=%d upstream=%s%s"
          % (action, len(symbols),
             "https://github.com/lucide-icons/lucide/tree/main/icons",
             " unused=" + ",".join(extra) if extra else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
