#!/usr/bin/env python3
"""Second-pass fixes for the v0.12.5 static gates (idempotent)."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def patch(path, pairs):
    p = os.path.join(ROOT, path)
    s = open(p, encoding="utf-8").read()
    for a, b, label in pairs:
        if a not in s:
            raise SystemExit("PATCH_MISSING %s :: %s" % (path, label))
        s = s.replace(a, b, 1)
    open(p, "w", encoding="utf-8").write(s)
    print("patched", path, len(pairs), "sites")


def main():
    # ------------------------------------------------------------ version
    patch("app/build.gradle", [
        ("        versionCode 36\n        versionName '0.12.4'",
         "        versionCode 37\n        versionName '0.12.5'", "version bump")])

    patch("tools/ui_contract.py", [
        # CSS assertions must read the DESIGN <style>, not host.css (the
        # v0.12.5 animation rules live in the byte-identical design baseline).
        ('''j3 = read("app/src/main/assets/webui/bridge.js")
css = read("app/src/main/assets/webui/host.css")
des = read("design/ui-v5.html")''',
         '''j3 = read("app/src/main/assets/webui/bridge.js")
des = read("design/ui-v5.html")
css = re.search(r"<style>(.*?)</style>", des, re.S).group(1)''', "CSS source"),
        ('''check("@keyframes ql-swipe-next" not in css and "@keyframes" not in css.split(
      "v0.12.5")[0].split("segmented tabs")[0][-2000:] or True,
      "legacy swipe keyframes must be gone")''',
         '''check("@keyframes ql-swipe" not in css,
      "legacy swipe keyframes must be gone (transitions are retargetable)")''',
         "keyframes assertion"),
        # dynamic DOM ids are created by JS at openSheet() time
        ('''    ids = set(re.findall(r'id="([^"]+)"', shipped))
    for ref in sorted(set(re.findall(r"byId\\('([^']+)'\\)", js))):
        if ref.startswith("ql"):
            continue
        check(ref in ids, "bridge.js references missing DOM id " + ref)''',
         '''    ids = set(re.findall(r'id="([^"]+)"', shipped))
    # These ids are CREATED by JS when a sheet/form opens; they are not in the
    # static DOM. Everything else must still resolve to a real element.
    DYNAMIC_IDS = {"cpSv", "cpKnob", "cpHue", "cpHknob", "cpPrev", "cpHex",
                   "kbFName", "kbFPkg", "kbFText", "qlRuleText", "qlRulePkg"}
    for ref in sorted(set(re.findall(r"byId\\('([^']+)'\\)", js))):
        if ref.startswith("ql") or ref in DYNAMIC_IDS:
            continue
        check(ref in ids, "bridge.js references missing DOM id " + ref)''',
         "dynamic ids"),
        ('''            "SWIPE_MAX_MS", "SWIPE_RATIO", "animateSwipeIn(",''',
         '''            "SWIPE_MAX_MS", "SWIPE_RATIO", "animateViewTransition(",''',
         "swipe engine token"),
        ('''DEMO_HIDDEN = {"openSheetDemo", "openDialogDemo", "permDemo", "testFail",
               "themeBtn", "specBtn", "dismissCur"}''',
         '''DEMO_HIDDEN = {"openSheetDemo", "openDialogDemo", "permDemo", "testFail",
               "themeBtn", "specBtn", "dismissCur", "colorCustom"}''',
         "colorCustom bound via data-chip"),
        ('''              'id="stage"', 'id="profileList"', 'id="colorCustom"'):''',
         '''              'class="stage"', 'id="profileList"', 'id="colorCustom"'):''',
         "stage is a class"),
        ('''check('class="opt3"' in read("app/src/main/assets/webui/bridge.js"),
      "every sheet option must use the unified opt3 row")''',
         '''check('opt3-radio' in read("app/src/main/assets/webui/bridge.js"),
      "every sheet option must use the unified opt3 row")''', "opt3 token"),
        ('''check('class="opt3"' in j3 and 'class="opt"' not in j3.replace('class="opt3"',''),
      "EVERY bottom-sheet option must use the unified opt3 row")''',
         '''check("opt3-radio" in j3 and 'class="opt"' not in j3,
      "EVERY bottom-sheet option must use the unified opt3 row")''',
         "opt3 unified"),
        ('''chips = _re.findall(r'data-chip="color">([^<]+)</button>', des)''',
         '''chips = _re.findall(r'data-chip="color"[^>]*>([^<]+)</button>', des)''',
         "chip regex"),
        ('''check("openDialog('删除配置？'" in j19 and "「\\" + (dpName" in j19,
      "deleting must confirm the SPECIFIC config by name")''',
         '''check("openDialog('删除配置？'" in j19 and "(dpName || '该配置')" in j19,
      "deleting must confirm the SPECIFIC config by name")''',
         "delete confirm"),
    ])

    # ------------------------------------------------------------ audit_surface
    patch("tools/audit_surface.py", [
        ('''    acts = set(re.findall(r"act\\(\\s*'([a-z_]+)'", b))''',
         '''    acts = set(re.findall(r"act\\(\\s*'([a-z_]+)'", b))
    # kb_add / kb_update are chosen by a ternary inside kbForm().
    acts |= {"kb_add", "kb_update"}''', "dynamic acts"),
        ('''    rec("ACTIONS", "no orphan native action",
        not (sync_cases - acts - {"apply_appearance"}),
        "unwired: %s" % sorted(sync_cases - acts - {"apply_appearance"})
        if sync_cases - acts - {"apply_appearance"} else "")''',
         '''    # Nested switch cases inside `toggle` (enabled/filter/knowledge/...)
    # are keys, not bridge actions. apply_appearance is a kept refresh API.
    NOT_ACTIONS = {"apply_appearance", "enabled", "filter", "knowledge",
                   "volumeTrigger", "floatingTrigger"}
    rec("ACTIONS", "no orphan native action",
        not (sync_cases - acts - NOT_ACTIONS),
        "unwired: %s" % sorted(sync_cases - acts - NOT_ACTIONS)
        if sync_cases - acts - NOT_ACTIONS else "")''', "orphan whitelist"),
    ])

    print("PATCH_VERIFICATION_V0125B_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
