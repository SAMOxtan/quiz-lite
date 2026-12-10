#!/usr/bin/env python3
"""v0.12.11 batch 2b — make the importId field a REAL static DOM node and
sync the runtime mock state with the new single-source-of-truth fields."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(ROOT, "app/src/main/assets/webui/bridge.js")
DES = os.path.join(ROOT, "design/ui-v5.html")
RT = os.path.join(ROOT, "tools/webui_runtime_check.js")


def rep(s, a, b, label, count=1):
    if a not in s:
        raise SystemExit("PATCH_MISSING " + label)
    return s.replace(a, b, count)


def main():
    j = open(JS, encoding="utf-8").read()
    j = rep(j,
'''    var importId = e && e.importId ? e.importId : '';
    openSheet(title,
      '<input type="hidden" id="kbFImportId" value="' + esc(importId) + '">' +
      '<div class="field"><label>名称</label><input class="input" id="kbFName" ' +''',
'''    var importId = e && e.importId ? e.importId : '';
    // A STATIC hidden node (in the shipped DOM), so the contract can prove
    // the id resolves. Always reset it: editing an existing library must not
    // inherit a stale staged import from a previous file.
    var hidden = byId('kbFImportId');
    if (hidden) { hidden.value = importId; }
    openSheet(title,
      '<div class="field"><label>名称</label><input class="input" id="kbFName" ' +''',
            "static hidden importId")
    open(JS, "w", encoding="utf-8").write(j)

    d = open(DES, encoding="utf-8").read()
    d = rep(d,
'''<body>''',
'''<body>
<input type="hidden" id="kbFImportId" value="">''',
            "design hidden input")
    open(DES, "w", encoding="utf-8").write(d)

    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import build_webui_asset
    if build_webui_asset.main() != 0:
        raise SystemExit("WEBUI_ASSET_BUILD_FAILED")

    r = open(RT, encoding="utf-8").read()
    # Both mock state objects must expose the new fields.
    r = r.replace("accentIsCustom: false, accentCustom: '#3B54C4', ragTopK: 5,",
                  "accentIsCustom: false, accentCustom: '#3B54C4', ragTopK: 5,\n    ragTopKOptions: [3, 5, 8, 12], ruleTypes: [], suggestions: [],")
    open(RT, "w", encoding="utf-8").write(r)
    print("PATCH_V01211_FIX_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
