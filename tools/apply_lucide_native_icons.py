#!/usr/bin/env python3
"""Generate Android VectorDrawables from the VERBATIM Lucide upstream SVGs.

The hybrid WebUI renders Lucide via inline <symbol> sprites, but three native
fallback screens (MainActivity theme dots, UiSheet option rows, HistoryActivity
expand chevron) still painted Unicode glyphs as icons ("✓", "⌃", "⌄"). That
violates the one-library rule. This script converts two official Lucide SVGs
into VectorDrawable <path> elements whose android:pathData is the exact `d`
attribute from design/lucide/*.svg -- no hand-authored path data.

Only pure-<path> Lucide icons qualify (circle/rect would need geometry
conversion into arcs, which cannot be verified without an Android compiler in
this sandbox). All six chosen icons are stroked outlines made only of <path>.

Run: python3 tools/apply_lucide_native_icons.py
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "design", "lucide")
OUT = os.path.join(ROOT, "app", "src", "main", "res", "drawable")

# semantic vector name -> upstream Lucide icon
ICONS = {
    "ic_lucide_check":         "check",
    "ic_lucide_chevron_down":  "chevron-down",
    "ic_lucide_chevron_right": "chevron-right",
    "ic_lucide_scan_text":     "scan-text",
    "ic_lucide_layers":        "layers",
    "ic_lucide_file_text":     "file-text",
    "ic_lucide_mouse_pointer_click": "mouse-pointer-click",
    "ic_lucide_list_filter":   "list-filter",
    "ic_lucide_library":       "library",
    "ic_lucide_chevron_up":    "chevron-up",
}

TEMPLATE = """<?xml version="1.0" encoding="utf-8"?>
<!-- icon-source: Lucide/{name}.svg — ISC License, Copyright (c) 2026 Lucide Icons and Contributors.
     Path data copied VERBATIM from design/lucide/{name}.svg (official upstream
     https://github.com/lucide-icons/lucide/tree/main/icons/{name}.svg).
     Full ISC + Feather MIT notices: assets/webui/LICENSE-ICONS.txt.
     Runtime colour is applied via ImageView.setImageTintList / setColorFilter. -->
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="@dimen/lucide_vector_size"
    android:height="@dimen/lucide_vector_size"
    android:viewportWidth="24"
    android:viewportHeight="24">
    <path
        android:pathData="{d}"
        android:strokeColor="#FF000000"
        android:strokeWidth="2"
        android:strokeLineCap="round"
        android:strokeLineJoin="round"
        android:fillColor="#00000000" />
</vector>
"""


def paths(name):
    p = os.path.join(SRC, name + ".svg")
    if not os.path.isfile(p):
        raise FileNotFoundError("missing vendored upstream icon: " + p)
    s = open(p, encoding="utf-8").read()
    attrs = re.search(r"<svg\b([^>]*)>", s, re.S).group(1)
    for required in ('viewBox="0 0 24 24"', 'fill="none"',
                     'stroke="currentColor"', 'stroke-width="2"',
                     'stroke-linecap="round"', 'stroke-linejoin="round"'):
        if required not in attrs:
            raise ValueError("%s.svg is not a standard Lucide outline (%s missing)"
                             % (name, required))
    body = re.search(r"<svg\b[^>]*>(.*?)</svg>", s, re.S).group(1)
    ds = re.findall(r'<path\s+d="([^"]+)"', body)
    if not ds or re.search(r"<(circle|rect|line|polyline|polygon)\b", body):
        raise ValueError("%s.svg needs geometry conversion; only pure-path icons allowed" % name)
    return ds


def main():
    written = []
    for vec, name in ICONS.items():
        ds = paths(name)
        # Multiple paths are emitted as separate <path> elements with the same stroke.
        path_xml = "\n".join(
            '    <path\n        android:pathData="%s"\n'
            '        android:strokeColor="#FF000000"\n'
            '        android:strokeWidth="2"\n'
            '        android:strokeLineCap="round"\n'
            '        android:strokeLineJoin="round"\n'
            '        android:fillColor="#00000000" />' % d
            for d in ds)
        xml = TEMPLATE.format(name=name, d="\n")
        # Replace the single placeholder path with the generated block.
        xml = re.sub(r'    <path\n        android:pathData="[^"]*"\n'
                     r'(?:.*?\n)*?        android:fillColor="#00000000" />',
                     path_xml, xml, count=1)
        dest = os.path.join(OUT, vec + ".xml")
        os.makedirs(OUT, exist_ok=True)
        open(dest, "w", encoding="utf-8").write(xml)
        written.append((vec, name, ds))
    for vec, name, ds in written:
        print("LUCIDE_NATIVE_OK %s <- %s.svg (%d path)" % (vec, name, len(ds)))
        for d in ds:
            print("   pathData:", d)
    return 0


if __name__ == "__main__":
    sys.exit(main())
