#!/usr/bin/env python3
"""
QuizLite UI contract: the v5 HTML prototype is the SINGLE SOURCE OF TRUTH.

The old code drifted because three places defined the same visual system by
hand: res/values*/colors.xml, DesignTokens.java (a "mirror" nobody updated),
and literal setTextSize/setCornerRadius calls inside Activities. The result was
an APK that did not look like the approved prototype.

This gate runs on every push (no SDK, no JVM, ~0.2s) and asserts:

  1. CSS custom properties in design/ui-v5.html == colors.xml (light + dark)
  2. CSS radii / spacing == dimens.xml
  3. DesignTokens.java constants == colors.xml  (no stale mirror)
  4. styles.xml exposes ONE component layer and AppTheme wires the shared
     alertDialogTheme so even the remaining platform AlertDialogs match
  5. bg_sheet = top-rounded only, bg_dialog = all-rounded
  6. Layouts contain NO literal textSize / padding / radius
  7. No visible Activity hand-writes a type size, corner radius or colour
     (a short explicit whitelist covers the emergency safe-mode page and the
     dynamically drawn floating overlay)

One deliberate, documented exception: the prototype's --text-3 fails WCAG AA
on white, so text_hint stays readable and text_tertiary carries the decorative
value. The gate requires that exception to be spelled out in colors.xml.
"""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, "design", "ui-v5.html")
FAILURES = []
CHECKS = 0


def check(cond, msg):
    global CHECKS
    CHECKS += 1
    if not cond:
        FAILURES.append(msg)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def rel(p):
    return os.path.relpath(p, ROOT)


# ---------------------------------------------------------------- 0. inputs
check(os.path.isfile(HTML), "design/ui-v5.html is missing (the approved prototype)")


def css_block(pattern, text):
    m = re.search(pattern, text, re.S)
    if not m:
        return {}
    return {k.strip(): v.strip()
            for k, v in re.findall(r"--([\w-]+)\s*:\s*([^;]+);", m.group(1))}


html = read("design/ui-v5.html") if os.path.isfile(HTML) else ""
LIGHT = css_block(r":root\s*\{(.*?)\}", html)
DARK = css_block(r'html\[data-theme="dark"\]\s*\{(.*?)\}', html)
check(len(LIGHT) >= 12, "could not parse :root CSS variables from the prototype")
check(len(DARK) >= 12, "could not parse dark CSS variables from the prototype")


def colors(rel_path):
    return {n: c.upper() for n, c in re.findall(
        r'<color name="([\w]+)">\s*(#[0-9A-Fa-f]{6,8})\s*</color>',
        read(rel_path))}


LC = colors("app/src/main/res/values/colors.xml")
DC = colors("app/src/main/res/values-night/colors.xml")


def hex_of(v):
    v = v.strip()
    m = re.match(r"#([0-9A-Fa-f]{6})", v)
    return ("#" + m.group(1).upper()) if m else None


# ------------------------------------------------- 1. CSS colours -> XML colours
COLOR_MAP = {
    "brand": "accent",
    "brand-soft": "accent_soft",
    "brand-ink": "brand_ink",
    "surface": "surface",
    "surface-2": "surface_variant",
    "surface-3": "surface_container",
    "text": "text_primary",
    "text-2": "text_secondary",
    "text-3": "text_tertiary",
    "line": "outline",
    "ok": "success_text",
    "ok-bg": "success_bg",
    "err": "fail_text",
    "err-bg": "fail_bg",
}
for css_var, xml_name in COLOR_MAP.items():
    for scheme, table, vals in (("light", LC, LIGHT), ("dark", DC, DARK)):
        want = hex_of(vals.get(css_var, ""))
        if want is None:
            continue
        check(table.get(xml_name) == want,
              "%s.%s is %s but prototype --%s is %s"
              % (scheme, xml_name, table.get(xml_name), css_var, want))

# The one WCAG exception must stay documented, not silently introduced.
light_src = read("app/src/main/res/values/colors.xml")
check("WCAG" in light_src and 'name="text_tertiary"' in light_src,
      "the text-3 / text_hint WCAG exception must be documented in colors.xml")
check(LC.get("text_hint") != LC.get("text_tertiary"),
      "text_hint must remain the readable caption colour, not the decorative one")

# Derived roles that must follow the same token (no second palette).
for role, expected in (("card_stroke", "outline"), ("field_stroke", "outline"),
                       ("chip_stroke", "outline"), ("segment_stroke", "outline"),
                       ("divider", "outline"), ("segment_selected", "accent_soft"),
                       ("segment_unselected", "surface_variant")):
    check(LC.get(role) == LC.get(expected),
          "light %s diverged from %s" % (role, expected))
    check(DC.get(role) == DC.get(expected),
          "dark %s diverged from %s" % (role, expected))

# ---------------------------------------------------- 2. CSS radii -> dimens.xml
DIM = {}
for n, v in re.findall(r'<dimen name="([\w]+)">\s*([^<]+)</dimen>',
                       read("app/src/main/res/values/dimens.xml")):
    DIM[n] = v.strip()

RADIUS_MAP = {"r-card": ("radius_card", 20), "r-sheet": ("radius_sheet", 28)}
for css_var, (name, want) in RADIUS_MAP.items():
    m = re.search(r"(\d+)px", LIGHT.get(css_var, ""))
    expect_dp = int(m.group(1)) if m else want
    check(DIM.get(name) == "%ddp" % expect_dp,
          "dimen %s is %s, prototype --%s is %spx" % (name, DIM.get(name), css_var, expect_dp))
check(DIM.get("radius_pill") == "999dp",
      "radius_pill must be a true pill (999dp), got %s" % DIM.get("radius_pill"))
for css_var, name, want in (("sp", "space_1", 8), ("sp2", "space_2", 16),
                            ("sp3", "space_3", 24), ("sp4", "space_4", 32)):
    m = re.search(r"(\d+)px", LIGHT.get(css_var, ""))
    if m:
        check(DIM.get(name) == "%sdp" % m.group(1),
              "dimen %s is %s, prototype --%s is %spx" % (name, DIM.get(name), css_var, m.group(1)))
# Every legacy radius alias must point at the one pill.
for alias in ("radius_button", "radius_chip", "radius_segment"):
    check(DIM.get(alias) == "@dimen/radius_pill",
          "%s must alias radius_pill, got %s" % (alias, DIM.get(alias)))
check(DIM.get("radius_card") == "20dp" and DIM.get("radius_field") == "14dp",
      "card/field radii drifted from the prototype")

# ------------------------------------------- 3. DesignTokens.java == colors.xml
tok = read("app/src/main/java/com/samo/quizlite/DesignTokens.java")
TOK_MAP = {
    "SURFACE": "surface", "SURFACE_VARIANT": "surface_variant",
    "SURFACE_CONTAINER": "surface_container", "LINE": "outline",
    "CHIP_BG": "chip_bg", "TEXT_PRIMARY": "text_primary",
    "TEXT_SECONDARY": "text_secondary", "TEXT_HINT": "text_hint",
    "TEXT_TERTIARY": "text_tertiary", "TEXT_ON_VARIANT": "text_on_variant",
    "ACCENT": "accent", "ACCENT_SOFT": "accent_soft", "ON_BRAND": "on_brand",
    "BRAND_START": "brand_start", "BRAND_END": "brand_end", "BRAND_INK": "brand_ink",
    "HEADER_SUB": "header_sub", "SUCCESS_BG": "success_bg",
    "SUCCESS_TEXT": "success_text", "FAIL_BG": "fail_bg", "FAIL_TEXT": "fail_text",
}
for cls, table in (("Light", LC), ("Dark", DC)):
    m = re.search(r"class %s\s*\{(.*?)\n    \}" % cls, tok, re.S)
    check(m is not None, "DesignTokens.%s block missing" % cls)
    if not m:
        continue
    vals = {n: int(v, 16) for n, v in
            re.findall(r"public static final int (\w+)\s*=\s*0x([0-9A-Fa-f]{8});", m.group(1))}
    for const, xml_name in TOK_MAP.items():
        if const not in vals or xml_name not in table:
            continue
        java_hex = "#%06X" % (vals[const] & 0xFFFFFF)
        check(java_hex == table[xml_name],
              "DesignTokens.%s.%s=%s but %s.xml %s=%s"
              % (cls, const, java_hex, "values" if cls == "Light" else "values-night",
                 xml_name, table[xml_name]))

# ------------------------------------------------- 4/5. single component layer
styles = read("app/src/main/res/values/styles.xml")
styles_night = read("app/src/main/res/values-night/styles.xml")
check('name="QuizDialogTheme"' in styles and 'name="QuizDialogTheme"' in styles_night,
      "QuizDialogTheme must exist in BOTH light and dark styles")
for s in (styles, styles_night):
    m = re.search(r'<style name="AppTheme".*?</style>', s, re.S)
    check(m is not None and 'android:alertDialogTheme">@style/QuizDialogTheme' in m.group(0),
          "AppTheme must wire the shared alertDialogTheme")
    check('android:windowBackground">@drawable/bg_dialog' in s,
          "QuizDialogTheme must use the rounded bg_dialog surface")

sheet = read("app/src/main/res/drawable/bg_sheet.xml")
check("topLeftRadius" in sheet and "bottomLeftRadius=\"0dp\"" in sheet,
      "bg_sheet must be a BOTTOM SHEET (top corners only, flat bottom)")
dlg = read("app/src/main/res/drawable/bg_dialog.xml")
check("android:radius=\"@dimen/radius_sheet\"" in dlg and "topLeftRadius" not in dlg,
      "bg_dialog must be rounded on all four corners")

sheet_java = read("app/src/main/java/com/samo/quizlite/UiSheet.java")
check("R.drawable.bg_sheet" in sheet_java and "R.drawable.bg_dialog" in sheet_java,
      "UiSheet must own both the sheet and the centred dialog surfaces")
check('w.setBackgroundDrawableResource(R.drawable.bg_sheet)' in sheet_java,
      "UiSheet must keep the single bottom-sheet surface (UiV5Test asserts it)")

# -------------------------------------- 6. no literal styling in XML layouts/drawables
for p in sorted(glob.glob(os.path.join(ROOT, "app/src/main/res/layout/*.xml"))):
    s = open(p, encoding="utf-8").read()
    for pat, label in ((r'android:textSize="\d+(?:\.\d+)?(?:sp|dp)"', "textSize"),
                       (r'android:padding="\d+dp"', "padding"),
                       (r'android:radius="\d+dp"', "radius")):
        for m in re.finditer(pat, s):
            # Editor-only decorative 1px dividers / zero-size spacers are fine.
            if m.group(0) in ('android:padding="0dp"', 'android:radius="0dp"'):
                continue
            check(False, "%s has literal %s: %s" % (rel(p), label, m.group(0)))

for p in sorted(glob.glob(os.path.join(ROOT, "app/src/main/res/drawable/*.xml"))):
    s = open(p, encoding="utf-8").read()
    if "ic_launcher" in os.path.basename(p) or os.path.basename(p) == "bg_handle.xml":
        continue  # launcher artwork and the 4dp sheet handle are fixed assets
    for m in re.finditer(r'android:radius="(\d+)dp"', s):
        check(False, "%s has literal radius %sdp" % (rel(p), m.group(1)))
    for m in re.finditer(r'android:color="#([0-9A-Fa-f]{6,8})"', s):
        check(False, "%s hard-codes colour #%s" % (rel(p), m.group(1)))

# ------------------------------------- 7. no hand-written styling in Activities
WHITELIST = {
    "CrashLog.java",            # emergency safe-mode page, must not depend on resources
    "SafeModeActivity.java",
    "OverlayPreview.java",      # floating window: geometry is data-driven
    "QuizOverlay.java",
    "ThemeColors.java",
    "MoonseekIndex.java",
    "Ui.java",                  # the shared factory is the ONLY place shapes are built
    "UiSheet.java",
}
VISIBLE = {"MainActivity.java", "KnowledgeActivity.java", "FilterActivity.java",
           "HistoryActivity.java"}
for p in sorted(glob.glob(os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/*.java"))):
    base = os.path.basename(p)
    if base in WHITELIST:
        continue
    s = open(p, encoding="utf-8").read()
    for pat, label in ((r"setTextSize\(\s*\d+(?:\.\d+)?f\s*\)", "setTextSize"),
                       (r"setCornerRadius\(\s*\d+", "setCornerRadius"),
                       (r"Color\.rgb\(", "Color.rgb")):
        for m in re.finditer(pat, s):
            check(False, "%s hand-writes %s: %s" % (base, label, m.group(0)))
    if base in VISIBLE:
        check("new Spinner(" not in s, "%s still creates a system Spinner" % base)
        check("simple_spinner_item" not in s,
              "%s still uses the unstyled platform spinner row" % base)

# Every plain AlertDialog is now styled by the shared theme, not per call site.
check('android:alertDialogTheme' in styles,
      "legacy AlertDialog call sites have no shared theme")

# ------------------------------------------------------------------ verdict
if FAILURES:
    print("UI_CONTRACT_FAILED %d violation(s) / %d checks" % (len(FAILURES), CHECKS))
    for f in FAILURES[:40]:
        print("  - " + f)
    if len(FAILURES) > 40:
        print("  ... and %d more" % (len(FAILURES) - 40))
    sys.exit(1)
print("UI_CONTRACT_OK %d checks: prototype, XML tokens, Java mirror and component layer agree" % CHECKS)
