#!/usr/bin/env python3
"""
QuizLite preflight: static launch/quality contracts that MUST hold before any
expensive build step runs. Zero dependencies, runs in well under a second.

Why this exists: aapt2 compiles against the SDK's android.jar, so a theme
attribute that a vendor ROM trimmed away ALWAYS compiles and ALWAYS passes
Android lint (NewApi only compares against minSdk). Several regressions in
this repo (windowLightStatusBar, XML comment '--', BadTokenException dialog,
FrameLayout-vs-LinearLayout field, wrong LAUNCHER) were only found after a
full Gradle build or a phone crash. This script turns them into a 1-second
hard gate at the top of CI.
"""
import glob
import hashlib
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
errors = []
checks = 0


def fail(msg):
    errors.append(msg)


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        fail(msg)


def rel(p):
    return os.path.relpath(p, ROOT).replace(os.sep, "/")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def sources(pattern):
    return sorted(glob.glob(os.path.join(ROOT, pattern), recursive=True))


# ---------------------------------------------------------------- 1. themes
# These are resolved in Activity.performCreate, i.e. BEFORE onCreate(). No
# try/catch inside onCreate can protect them. Keep them out of ALL styles.
BANNED_THEME_ITEMS = (
    "android:windowLightStatusBar",
    "android:windowLightNavigationBar",
    "android:statusBarColor",
    "android:navigationBarColor",
    "android:windowLightStatusBar",
    "android:forceDarkAllowed",
)
for p in sources("app/src/main/res/values*/styles.xml"):
    s = read(p)
    for item in BANNED_THEME_ITEMS:
        check(('name="%s"' % item) not in s,
              "%s declares <%s> (resolved before onCreate on trimmed ROMs)"
              % (rel(p), item))
    check('name="LaunchTheme"' in s, "%s missing LaunchTheme" % rel(p))
# AppTheme must stay minimal (no custom window attributes at all).
for p in sources("app/src/main/res/values*/styles.xml"):
    s = read(p)
    m = re.search(r'<style name="AppTheme".*?</style>', s, re.S)
    check(m is not None, "%s missing AppTheme" % rel(p))
    if m:
        items = re.findall(r'<item name="([\w:.-]+)"', m.group(0))
        allowed = {"android:windowBackground", "android:textColorPrimary",
                   "android:textColorSecondary", "android:textColorHint",
                   "android:colorAccent",
                   # Not a window/system-bar attribute: it only styles dialogs
                   # and is the single lever that unifies every platform
                   # AlertDialog still used by the Activities.
                   "android:alertDialogTheme"}
        extra = [i for i in items if i not in allowed]
        check(not extra, "%s AppTheme has non-minimal items: %s" % (rel(p), extra))

# ---------------------------------------------------------------- 2. XML comments
# XML forbids '--' inside a comment; aapt2's resource merger rejects it only
# after a full Gradle invocation. Catch it here instead.
for p in sources("app/src/main/**/*.xml") + [os.path.join(ROOT, "app/src/main/AndroidManifest.xml")]:
    s = read(p)
    for m in re.finditer(r"<!--(.*?)-->", s, re.S):
        check("--" not in m.group(1),
              "%s has '--' inside an XML comment (aapt2 rejects this)" % rel(p))

# ---------------------------------------------------------------- 3. manifest launcher
mf = read(os.path.join(ROOT, "app/src/main/AndroidManifest.xml"))
check('android:name=".SafeModeActivity"' in mf, "SafeModeActivity not declared")
check('android:theme="@android:style/Theme.Material.Light.NoActionBar"' in mf,
      "SafeModeActivity must use a PURE platform theme (no custom style)")
i_safe = mf.find('android:name=".SafeModeActivity"')
i_launch = mf.find('android.intent.category.LAUNCHER')
i_main = mf.find('android:name=".MainActivity"')
check(i_safe >= 0 and i_launch > i_safe, "LAUNCHER is not on SafeModeActivity")
check(i_main < 0 or i_launch < i_main, "MainActivity must not own the LAUNCHER")
check('.MainActivity' not in mf,
      "no native MainActivity may be registered (WebView is the only UI)")

# ---------------------------------------------------------------- 4. crash-loop guards
crash = read(os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/CrashLog.java"))
check("new AlertDialog" not in crash, "CrashLog must not use AlertDialog (BadTokenException loop)")
check("showSafeScreen" in crash, "CrashLog must provide the programmatic safe screen")
check("catch (Throwable" in crash, "CrashLog must catch Throwable, not Exception")
check("readIfCurrent" in crash, "CrashLog must discard stale-version crash logs")
check("UNCAUGHT" in crash and "startup failure (CAUGHT" in crash,
      "CrashLog must distinguish caught startup failures from real crashes")

app = read(os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/QuizApp.java"))
sup = app.find("super.onCreate();")
inst = app.find("CrashLog.install(this)")
check(sup >= 0 and inst > sup,
      "QuizApp MUST call super.onCreate() before installing the crash handler")

# v0.12.5: the WebView is the ONLY UI. No native page may be resurrected.
for gone in ("MainActivity.java", "KnowledgeActivity.java",
             "HistoryActivity.java", "FilterActivity.java"):
    check(not os.path.isfile(os.path.join(ROOT, "app/src/main/java/com/samo/quizlite", gone)),
          "native UI page was resurrected: " + gone)
mf = read(os.path.join(ROOT, "app/src/main/AndroidManifest.xml"))
for gone in (".MainActivity", ".KnowledgeActivity", ".HistoryActivity", ".FilterActivity"):
    check(gone not in mf, "Manifest registered a native UI page: " + gone)

host = read(os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/WebUiActivity.java"))
check("CrashLog.showSafeScreen" in host and "REQ_FILE" in host,
      "WebUiActivity must own the diagnostics fallback and the SAF picker")
check("openFilePicker" in host and "onActivityResult" in host,
      "WebUiActivity must host the system file picker for the HTML KB")

safe = read(os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/SafeModeActivity.java"))
check("setContentView(R.layout" not in safe, "SafeModeActivity must not inflate an XML layout")
check("WebUiActivity.class" in safe, "SafeModeActivity must forward to the WebUI")
check("MainActivity.class" not in safe, "SafeModeActivity must NOT fall back to a native page")

# ---------------------------------------------------------------- 5. platform API guards
theme = read(os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/ThemeColors.java"))
check(theme.count("catch (Throwable") >= 3,
      "ThemeColors.applySystemBarAppearance needs Throwable guards (NoSuchMethodError is an Error)")
check("ramp = dark" in theme, "ThemeColors.resolve needs a static colour fallback")
wall = read(os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/WallpaperSeed.java"))
check("catch (Throwable" in wall, "WallpaperSeed must swallow OEM WallpaperColors failures")

prefs = read(os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/QuizPrefs.java"))
for h in ("private int safeInt", "private String safeString", "private boolean safeBoolean"):
    check(h in prefs, "QuizPrefs must define %s (getAll-based typed reads)" % h)
check('sp.getAll().get(key)' in prefs, "QuizPrefs must avoid typed getters on legacy values")

store = read(os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/KnowledgeStore.java"))
check("PRAGMA table_info" in store, "KnowledgeStore.onUpgrade must be idempotent")

notifier = read(os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/QuizNotifier.java"))
check("catch (Throwable ignored)" in notifier, "QuizNotifier channel creation must be guarded")

# ---------------------------------------------------------------- 6. findViewById type safety
# The v0.10.6 crash: a LinearLayout field bound to a <FrameLayout> id.
TAG = re.compile(r"<([A-Za-z][\w.]*)\b([^>]*?)/?>", re.S)
ID = re.compile(r'android:id="@\+id/(\w+)"')
FIELD = re.compile(r"\b(?:private|protected|public)\s+(?:final\s+)?([\w.]+)\s+([^;=()]+?)\s*;", re.S)
REF = re.compile(r"\b(\w+)\s*=\s*findViewById\(R\.id\.(\w+)\)")
GENERIC = {"View", "ViewGroup", "Object"}

layout_tags = {}
for p in sources("app/src/main/res/layout/*.xml"):
    for m in TAG.finditer(read(p)):
        im = ID.search(m.group(2))
        if im:
            layout_tags[im.group(1)] = m.group(1).split(".")[-1]
# All UI is HTML (assets/webui) or programmatic Views (overlay / safe
# screen). There are deliberately ZERO inflated XML layouts now.
check(len(layout_tags) == 0,
      "native UI pages were removed; no XML layout should remain (%d ids)" % len(layout_tags))

typed_refs = 0
for p in sources("app/src/main/java/com/samo/quizlite/*.java"):
    s = read(p)
    types = {}
    for m in FIELD.finditer(s):
        typ = m.group(1).split(".")[-1]
        for raw in m.group(2).split(","):
            name = raw.strip().split("=")[0].strip()
            if re.fullmatch(r"\w+", name):
                types[name] = typ
    for m in REF.finditer(s):
        field, rid = m.group(1), m.group(2)
        typ, tag = types.get(field), layout_tags.get(rid)
        if not typ or not tag or typ in GENERIC:
            continue
        typed_refs += 1
        check(typ == tag,
              "%s: field %s declared %s but R.id.%s is <%s> (ClassCastException at startup)"
              % (rel(p), field, typ, rid, tag))
check(typed_refs == 0,
      "no XML layout exists, so findViewById(R.id...) must be gone (%d left)" % typed_refs)

# ---------------------------------------------------------------- 7. R.id / R.* references
declared = {"id": set(layout_tags), "layout": set(), "string": set(),
            "color": set(), "dimen": set(), "style": set(), "drawable": set(),
            "mipmap": set(), "xml": set(), "raw": set()}
for p in sources("app/src/main/res/**/*"):
    if not os.path.isfile(p) or not p.endswith((".xml", ".txt")):
        continue
    s = read(p)
    for t in ("string", "color", "dimen", "style", "bool", "integer"):
        declared.setdefault(t, set()).update(re.findall(r"<%s\s+name=\"([\w]+)\"" % t, s))
    d = os.path.basename(os.path.dirname(p)).split("-")[0]
    base = os.path.splitext(os.path.basename(p))[0]
    for kind, folder in (("layout", "layout"), ("drawable", "drawable"),
                         ("mipmap", "mipmap"), ("xml", "xml")):
        if d == folder and p.endswith(".xml"):
            declared[kind].add(base)
    if "/mipmap-" in p and p.endswith(".png"):
        declared["mipmap"].add(base)
    declared["id"].update(re.findall(r"@\+id/([\w]+)", s))

for p in sources("app/src/main/java/com/samo/quizlite/*.java"):
    s = read(p)
    # (?<![.\w]) excludes android.R.xxx / foo.R.xxx
    for m in re.finditer(r"(?<![.\w])R\.(\w+)\.(\w+)", s):
        typ, name = m.group(1), m.group(2)
        if typ in declared and name not in declared[typ]:
            fail("%s references R.%s.%s which is not declared" % (rel(p), typ, name))

# ---------------------------------------------------------------- 8. engine lock + CI contract
wasm = os.path.join(ROOT, "app/src/main/assets/moonseek/web.wasm")
lock = os.path.join(ROOT, "moonbit/WASM_SHA256")
if os.path.isfile(wasm) and os.path.isfile(lock):
    expect = read(lock).split()[0].strip().lower()
    actual = hashlib.sha256(open(wasm, "rb").read()).hexdigest()
    check(expect == actual, "web.wasm does not match moonbit/WASM_SHA256")

wf = read(os.path.join(ROOT, ".github/workflows/build.yml"))
check("quizlite-${{ github.sha }}" in wf,
      "concurrency.group must key on github.sha (one build per commit)")
check("tags: [ 'v*' ]" not in wf,
      "build.yml must not build on tag pushes (tag-release.yml relays instead)")
check("actions/cache/restore@v4" in wf, "enhanced-parser plugin must be cached")
check("testReleaseUnitTest" in wf, "CI must build only one variant (release)")
check(os.path.isfile(os.path.join(ROOT, ".github/workflows/security.yml")),
      "deep third-party scans must live in a separate non-blocking workflow")
check(os.path.isfile(os.path.join(ROOT, ".github/workflows/tag-release.yml")),
      "tag pushes must be relayed with zero recompilation")

# ---------------------------------------------------------------- report
if errors:
    print("PREFLIGHT_FAILED (%d checks, %d violations)" % (checks, len(errors)))
    for e in errors:
        print("  - " + e)
    sys.exit(1)
print("PREFLIGHT_OK %d contracts satisfied" % checks)
