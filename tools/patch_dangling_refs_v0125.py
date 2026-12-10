#!/usr/bin/env python3
"""v0.12.5 final sweep: every reference to a REMOVED native Activity.

Deleting four Activities left one live dangling reference that none of the
existing gates covered: quiz_accessibility.xml:settingsActivity pointed at
MainActivity, so tapping the system accessibility shortcut would have tried
to launch a class that no longer exists. Add a structural guard so this
class of regression fails at build time instead of on a real device.
"""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite")
RES = os.path.join(ROOT, "app/src/main/res")
MANIFEST = os.path.join(ROOT, "app/src/main/AndroidManifest.xml")
CONTRACT = os.path.join(ROOT, "tools/ui_contract.py")

REMOVED = ("MainActivity", "KnowledgeActivity", "HistoryActivity", "FilterActivity")


def main():
    # ---------------------------------------------------- 1. LIVE dangling ref
    acc = os.path.join(RES, "xml/quiz_accessibility.xml")
    s = open(acc, encoding="utf-8").read()
    old = 'android:settingsActivity="com.samo.quizlite.MainActivity"'
    new = 'android:settingsActivity="com.samo.quizlite.WebUiActivity"'
    if old in s:
        s = s.replace(old, new, 1)
        open(acc, "w", encoding="utf-8").write(s)
        print("quiz_accessibility.xml settingsActivity -> WebUiActivity")
    elif new in s:
        print("quiz_accessibility.xml already fixed")
    else:
        raise SystemExit("PATCH_MISSING settingsActivity")

    # --------------------------------------------- 2. stale comments (clarity)
    comment_fixes = {
        MANIFEST: [
            ("shows diagnostics or forwards to MainActivity.",
             "shows diagnostics or forwards to the WebUI."),
            ("<!-- HTML settings UI. Same LaunchTheme as MainActivity, but no XML",
             "<!-- HTML settings UI: the ONLY app screen, no XML"),
        ],
        os.path.join(RES, "values/styles.xml"): [
            ("MainActivity uses LaunchTheme: without this its platform",
             "WebUiActivity uses LaunchTheme: without this its platform"),
        ],
        os.path.join(JAVA, "ConnTrust.java"): [
            ("(MainActivity.updateModelStrip) still wrote \"生效中\" unconditionally --",
             "(the old native settings screen) still wrote \"生效中\" unconditionally --"),
        ],
        os.path.join(JAVA, "DocumentParser.java"): [
            ("KnowledgeActivity stores this in a private file so the indexer sees",
             "The knowledge store keeps this in a private file so the indexer sees"),
        ],
        os.path.join(JAVA, "QuizController.java"): [
            ("Called by MainActivity / notification toggle after saving or changing settings.",
             "Called by the WebUI / notification toggle after saving or changing settings."),
        ],
        os.path.join(JAVA, "QuizPrefs.java"): [
            ("used by the preset spinner in MainActivity.",
             "used by the configuration list in the WebUI."),
        ],
    }
    for path, pairs in comment_fixes.items():
        t = open(path, encoding="utf-8").read()
        for a, b in pairs:
            if a in t:
                t = t.replace(a, b, 1)
        open(path, "w", encoding="utf-8").write(t)
    print("stale class-name comments cleaned in %d files" % len(comment_fixes))

    # ------------------------------------------------ 3. structural contract
    c = open(CONTRACT, encoding="utf-8").read()
    if "settingsActivity must resolve" not in c:
        marker = "# ------------------------------------------------------------------ verdict"
        if marker not in c:
            raise SystemExit("PATCH_MISSING verdict marker")
        block = r'''# ------------------------------- 19. NO DANGLING NATIVE-PAGE REFERENCES
# v0.12.5 removed MainActivity / KnowledgeActivity / HistoryActivity /
# FilterActivity. Any LIVE reference to them (manifest, accessibility service
# config, Intent target) must fail the build, not just a comment. This is the
# cross-cutting sweep for "delete a class, forget a string reference".
removed_pages = ("MainActivity", "KnowledgeActivity", "HistoryActivity",
                 "FilterActivity")
java_all = "\n".join(read(p) for p in
                     glob.glob(os.path.join(ROOT, "app/src/main/java/**/*.java"),
                               recursive=True))
res_all = "\n".join(read(p) for p in
                    glob.glob(os.path.join(ROOT, "app/src/main/res/**/*.xml"),
                              recursive=True))
manifest_all = read("app/src/main/AndroidManifest.xml")
live = re.sub(r"/\*.*?\*/", "", java_all, flags=re.S)      # strip block comments
live = "\n".join(l.split("//")[0] for l in live.splitlines())
res_live = re.sub(r"<!--.*?-->", "", res_all, flags=re.S)
manifest_live = re.sub(r"<!--.*?-->", "", manifest_all, flags=re.S)
for cls in removed_pages:
    check((cls + ".class") not in live,
          "live Java reference to removed " + cls)
    check(("." + cls + '"') not in manifest_live,
          "manifest still registers removed " + cls)
    check(("com.samo.quizlite." + cls) not in res_live,
          "resource still points at removed " + cls)
acc = read("app/src/main/res/xml/quiz_accessibility.xml")
check('android:settingsActivity="com.samo.quizlite.WebUiActivity"' in acc,
      "settingsActivity must resolve to the WebUI host")
check("new Intent(app, WebUiActivity.class)" in java_all,
      "notification / history actions must target the WebUI host")
# The ql_view deep link must actually be consumed by the JS, otherwise the
# "历史" action opens the service tab instead of history.
check("/[?&]view=([a-z]+)/.exec(location.search)" in j3,
      "ql_view deep link from onHistory must be consumed by the WebUI")

'''
        c = c.replace(marker, block + marker, 1)
        open(CONTRACT, "w", encoding="utf-8").write(c)
        print("ui_contract.py §19 dangling-reference guard added")
    else:
        print("ui_contract.py §19 already present")

    print("PATCH_DANGLING_V0125_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
