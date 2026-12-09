#!/usr/bin/env python3
"""Detect visually overlapping text from an `uiautomator dump` XML.

Usage: python3 tools/layout_overlap.py <window.xml> <label>

Only leaf-ish text nodes (TextView/Button/EditText/CheckedTextView with a
non-empty `text`) are compared. Parent containers are excluded because their
bounds legitimately contain their children. Two text nodes are reported when
their intersection covers more than 35% of the smaller rectangle.

Exit code is ALWAYS 0: this is a diagnostic instrument, not a gate. The caller
decides what to do with the report.
"""
import os
import re
import sys
import xml.etree.ElementTree as ET

THRESHOLD = 0.35
MIN_AREA = 40  # px^2, ignore 1dp rules / zero-height artefacts


def bounds_of(node):
    b = node.get("bounds", "")
    m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", b)
    if not m:
        return None
    x1, y1, x2, y2 = map(int, m.groups())
    return (x1, y1, x2, y2) if x2 > x1 and y2 > y1 else None


def area(b):
    return (b[2] - b[0]) * (b[3] - b[1])


def inter(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    if x2 <= x1 or y2 <= y1:
        return 0
    return (x2 - x1) * (y2 - y1)


def main():
    # centre mode: print "x y" for the first node whose text matches, so adb
    # can tap it without an inline heredoc in the workflow.
    if len(sys.argv) == 4 and sys.argv[2] == "center" and os.path.isfile(sys.argv[1]):
        want = sys.argv[3]
        try:
            root = ET.parse(sys.argv[1]).getroot()
            for node in root.iter("node"):
                if (node.get("text") or "").strip() != want:
                    continue
                if "TextView" not in node.get("class", ""):
                    continue
                b = bounds_of(node)
                if b and area(b) >= MIN_AREA:
                    print("%d %d" % ((b[0] + b[2]) // 2, (b[1] + b[3]) // 2))
                    return
        except Exception:
            pass
        return
    if len(sys.argv) < 3:
        print("LAYOUT_OVERLAP_USAGE: <window.xml> <label> | <window.xml> center <text>")
        return
    path, label = sys.argv[1], sys.argv[2]
    print("=== LAYOUT_OVERLAP [%s] ===" % label)
    if not os.path.isfile(path) or os.path.getsize(path) < 50:
        print("LAYOUT_OVERLAP_NO_DUMP file=%s size=%s" % (path, os.path.getsize(path) if os.path.isfile(path) else "missing"))
        return
    try:
        root = ET.parse(path).getroot()
    except Exception as e:
        print("LAYOUT_OVERLAP_PARSE_FAILED %s" % e)
        return

    texts = []
    for node in root.iter("node"):
        cls = node.get("class", "")
        text = (node.get("text") or "").strip()
        if not text:
            continue
        if not any(k in cls for k in ("TextView", "Button", "EditText", "CheckedTextView")):
            continue
        b = bounds_of(node)
        if b is None or area(b) < MIN_AREA:
            continue
        rid = node.get("resource-id", "").split("/")[-1] or "-"
        texts.append((rid, text[:40], b))

    print("LAYOUT_OVERLAP_TEXT_NODES %d" % len(texts))
    for rid, t, b in texts:
        print("  NODE %-28s %-40s %s" % (rid, t, b))

    hits = []
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            a, b = texts[i][2], texts[j][2]
            ov = inter(a, b)
            if ov <= 0:
                continue
            ratio = ov / min(area(a), area(b))
            if ratio > THRESHOLD:
                hits.append((ratio, texts[i], texts[j], ov))

    if not hits:
        print("LAYOUT_OVERLAP_NONE (no text pair exceeds %.0f%% intersection)" % (THRESHOLD * 100))
    else:
        print("LAYOUT_OVERLAP_FOUND %d pairs" % len(hits))
        for ratio, x, y, ov in sorted(hits, reverse=True)[:25]:
            print("  OVERLAP %.0f%% area=%d | %s '%s' %s  <->  %s '%s' %s"
                  % (ratio * 100, ov, x[0], x[1], x[2], y[0], y[1], y[2]))
    print("=== END LAYOUT_OVERLAP [%s] ===" % label)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("LAYOUT_OVERLAP_ERROR %s" % e)
