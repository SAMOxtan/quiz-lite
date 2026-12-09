#!/usr/bin/env python3
"""Generate app/src/main/assets/webui/index.html from design/ui-v5.html.

The design prototype is the SINGLE SOURCE OF TRUTH for visual styling:
  * its <style> block is copied byte-for-byte;
  * its <body> DOM is copied byte-for-byte (minus the demo-only inline script);
  * the demo shell (.pagehead / .notes / #specView) is hidden by host.css,
    NOT deleted, so every selector in the prototype still resolves.

Only the BEHAVIOUR layer is replaced: the prototype's self-contained demo JS
is swapped for bridge.js, which talks to the native host through QL.*.

Run from repo root:  python3 tools/build_webui_asset.py
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "design", "ui-v5.html")
OUT_DIR = os.path.join(ROOT, "app", "src", "main", "assets", "webui")
OUT = os.path.join(OUT_DIR, "index.html")


def main():
    if not os.path.isfile(SRC):
        print("WEBUI_BUILD_MISSING_SOURCE", SRC)
        return 1
    src = open(SRC, encoding="utf-8").read()

    style_m = re.search(r"<style>.*?</style>", src, re.S)
    body_m = re.search(r"<body[^>]*>.*?</body>", src, re.S)
    head_m = re.search(r"<head[^>]*>(.*?)</head>", src, re.S)
    if not (style_m and body_m and head_m):
        print("WEBUI_BUILD_MISSING_STRUCTURE")
        return 1

    style = style_m.group(0)
    head = head_m.group(1)
    head = re.sub(r"<script>.*?</script>", "", head, flags=re.S)
    head = re.sub(r"<link[^>]*webui[^>]*>", "", head)
    body = body_m.group(0)
    # Body must contain exactly one demo script; remove it entirely.
    body, n = re.subn(r"<script>.*?</script>", "", body, flags=re.S)
    if n != 1:
        print("WEBUI_BUILD_UNEXPECTED_SCRIPT_COUNT", n)
        return 1

    html_open = re.search(r"<html[^>]*>", src)
    html_tag = html_open.group(0) if html_open else "<html lang=\"zh-CN\">"
    doctype = "<!doctype html>\n"

    out = (
        doctype
        + html_tag + "\n"
        + "<head>\n"
        + head.strip() + "\n"
        + style + "\n"
        + '<link rel="stylesheet" href="host.css">\n'
        + "</head>\n"
        + body + "\n"
        + '<script src="bridge.js"></script>\n'
        + "</body>\n</html>\n"
    )
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(out)

    # Self-check: the two invariant blocks are byte-identical to the prototype.
    assert style in out, "style block changed"
    assert re.search(r"<body[^>]*>.*?</body>", out, re.S).group(0) == \
        re.sub(r"<script>.*?</script>", "", body_m.group(0), flags=re.S), \
        "body DOM changed"
    print("WEBUI_BUILD_OK bytes=%d style=%d body=%d" %
          (len(out.encode()), len(style.encode()), len(body.encode())))
    print("  ->", os.path.relpath(OUT, ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
