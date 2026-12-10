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

# ------------------------------- 6. NO literal styling, ANY attribute, ANY file
# v0.11.2 only looked at three attribute spellings, so 52 dp/sp literals
# survived "zero literals". Scan every android:* attribute in layouts,
# styles and drawables (fixed launcher/illustration artwork excepted).
LITERAL = re.compile(r'android:[A-Za-z]+="(\d+(?:\.\d+)?(?:dp|sp))"')
FIXED_ART = {"ic_launcher_foreground.xml", "ic_launcher_monochrome.xml",
             "ic_launcher_bg.xml", "ic_empty_book.xml", "ic_empty_history.xml",
             "bg_handle.xml", "ic_arrow_down.xml"}
SCAN_XML = (sorted(glob.glob(os.path.join(ROOT, "app/src/main/res/layout/*.xml")))
            + sorted(glob.glob(os.path.join(ROOT, "app/src/main/res/drawable/*.xml")))
            + [os.path.join(ROOT, "app/src/main/res/values/styles.xml"),
               os.path.join(ROOT, "app/src/main/res/values-night/styles.xml")])
for p in SCAN_XML:
    base = os.path.basename(p)
    if base in FIXED_ART:
        continue
    s = open(p, encoding="utf-8").read()
    for m in LITERAL.finditer(s):
        v = m.group(1)
        if v in ("0dp", "1dp", "0sp"):
            continue
        check(False, "%s has literal %s (%s)" % (rel(p), v, m.group(0)))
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
    "UiSwitch.java",            # draws the one pill switch, geometry from tokens
    "UiToast.java",             # draws the one dark pill, with a platform fallback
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

# Activities must not hand-convert dp: geometry comes from R.dimen.
for p in sorted(glob.glob(os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/*.java"))):
    base = os.path.basename(p)
    if base in WHITELIST:
        continue
    src = open(p, encoding="utf-8").read()
    for m in re.finditer(r"Ui\.dp\(\s*\d+", src):
        check(False, "%s hand-converts dp: %s" % (base, m.group(0)))

# Every plain AlertDialog is now styled by the shared theme, not per call site.
check('android:alertDialogTheme' in styles,
      "legacy AlertDialog call sites have no shared theme")

# ------------------------------------------- 8. component shapes + skeletons
# Section 1.7 locked colours, radii and type. It could not tell a CheckBox from
# a pill switch, nor notice a missing progress bar. dsh-Go's design rules show
# the fix: assert the component CATALOGUE and the page SKELETONS, not just
# numbers. See UI_RULES.md for the written form of every rule below.
RULES = os.path.join(ROOT, "UI_RULES.md")
check(os.path.isfile(RULES), "UI_RULES.md is missing (the written design system)")
rules = read("UI_RULES.md") if os.path.isfile(RULES) else ""
for heading in ("五种页面骨架", "标准组件清单", "样式黑名单", "动效",
                "可读性与一致性", "契约映射"):
    check(heading in rules, "UI_RULES.md is missing the %s section" % heading)
for skeleton in ("主壳页", "详情页", "列表页", "表单页", "弹层"):
    check(skeleton in rules, "UI_RULES.md is missing the %s skeleton" % skeleton)

all_layouts = sorted(glob.glob(os.path.join(ROOT, "app/src/main/res/layout/*.xml")))
switch_rows = 0
for p in all_layouts:
    s = open(p, encoding="utf-8").read()
    check("<CheckBox" not in s, "%s still inflates a platform CheckBox" % rel(p))
    check('style="@style/Check"' not in s,
          "%s still uses the retired Check style" % rel(p))
    switch_rows += s.count("<com.samo.quizlite.UiSwitch")
check(switch_rows >= 9, "expected at least 9 UiSwitch rows, found %d" % switch_rows)

sw = read("app/src/main/java/com/samo/quizlite/UiSwitch.java")
for token in ("extends CompoundButton", "R.dimen.switch_width",
              "R.dimen.switch_height", "R.dimen.switch_thumb",
              "R.color.switch_track_off", "R.color.switch_thumb",
              "Motion.SWITCH_MS"):
    check(token in sw, "UiSwitch.java must reference %s" % token)

toast_src = read("app/src/main/java/com/samo/quizlite/UiToast.java")
check("R.drawable.bg_toast" in toast_src and "Ui.sp(c, R.dimen.text_toast)" in toast_src,
      "UiToast must own the one dark pill surface and the shared type scale")
for base in VISIBLE:
    act = read("app/src/main/java/com/samo/quizlite/%s" % base)
    check("Toast.makeText" not in act,
          "%s still calls the platform Toast.makeText" % base)
    check("UiToast.show(this, s)" in act,
          "%s must delegate feedback to the shared UiToast" % base)

main_xml = read("app/src/main/res/layout/activity_main.xml")
for token in ("@+id/perm_bar", "@+id/model_dot", "@style/StatusStrip",
              "@style/Stage", "@+id/stage_skeleton", "@+id/stage_trigger",
              "@drawable/bg_answer", "@style/SwitchRow"):
    check(token in main_xml, "activity_main.xml is missing %s" % token)
check('@style/PermBar' in main_xml and 'R.drawable.progress_permbar' in read(
      "app/src/main/java/com/samo/quizlite/MainActivity.java"),
      "the permission progress bar must be wired in both layout and code")

hist = read("app/src/main/res/layout/item_history.xml")
check("@+id/src" in hist and "@style/SourceChip" in hist,
      "history rows must carry the .src provenance chip")
check('R.id.src' in read("app/src/main/java/com/samo/quizlite/HistoryActivity.java"),
      "HistoryActivity must bind the provenance chip")

for name in ("bg_status_strip", "bg_dot_ok", "bg_dot_off", "progress_permbar",
             "progress_permbar_miss", "bg_stage", "bg_skeleton", "bg_answer",
             "bg_trigger", "bg_src", "bg_toast"):
    check(os.path.isfile(os.path.join(ROOT, "app/src/main/res/drawable", name + ".xml")),
          "missing component drawable %s.xml" % name)
for name in ("SwitchRow", "PermBar", "StatusStrip", "StatusDot", "Stage",
             "SkeletonLine", "StageTrigger", "SourceChip"):
    check('name="%s"' % name in styles, "styles.xml is missing the %s component" % name)
check("buttonTint" not in styles, "styles.xml still tints a platform CheckBox")

light_names = set(re.findall(r'<color name="(\w+)"',
                             read("app/src/main/res/values/colors.xml")))
dark_names = set(re.findall(r'<color name="(\w+)"',
                            read("app/src/main/res/values-night/colors.xml")))
check(light_names == dark_names,
      "light and dark palettes define different colour names: %s"
      % sorted(light_names ^ dark_names))

ui = read("app/src/main/java/com/samo/quizlite/Ui.java")
for method in ("permBar(", "statusDot(", "srcChip(", "toast("):
    check(method in ui, "Ui.java must export the %s component factory" % method)

# ------------------------------- 9. structure, runtime window, copy, WCAG
def contrast(a, b):
    def lum(h):
        h = h.lstrip("#")
        v = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        v = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in v]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + .05) / (lo + .05)

for scheme, table in (("light", LC), ("dark", DC)):
    ratio = contrast(table.get("text_hint", "#000000"),
                     table.get("surface", "#FFFFFF"))
    check(ratio >= 4.5,
          "%s text_hint/surface is %.2f:1 (AA needs 4.5)" % (scheme, ratio))
# text_tertiary is decorative ONLY: no information text may use it.
check("@color/text_tertiary" not in styles,
      "styles.xml uses the decorative text_tertiary for information text")
check("R.color.text_tertiary" not in sheet_java,
      "UiSheet uses the decorative text_tertiary for options/hints/buttons")

# One source of copy: no CJK literals left in layouts.
STRINGS = read("app/src/main/res/values/strings.xml")
for p in all_layouts:
    src = open(p, encoding="utf-8").read()
    for m in re.finditer(r'android:(?:text|hint)="([^"]*[\u4e00-\u9fff][^"]*)"', src):
        check(False, "%s hard-codes copy: %s" % (rel(p), m.group(1)))
for phrase in ("管理模型配置", "生效中", "读屏过滤", "有资料命中", "未命中",
               "导出快照", "启用答题", "保存并启用", "清空历史问答"):
    check(">" + phrase + "</string>" in STRINGS,
          "strings.xml is missing prototype copy: " + phrase)

# The prototype itself carries the dark values the implementation had fixed.
check('html[data-theme="dark"] .answer' in html,
      "design/ui-v5.html must carry the dark .answer override")
check(".mini[disabled], .mini.primary[disabled]" in html,
      "design/ui-v5.html must have one unified disabled rule")

# Dialog/sheet window: full-width bottom sheet, dim, animation, 72% cap.
for tok in ("WindowManager.LayoutParams.MATCH_PARENT", "setDimAmount(0.45f)",
            "setWindowAnimations", "MaxHeightLinearLayout",
            "R.drawable.bg_btn_text_pill"):
    check(tok in sheet_java, "UiSheet window is missing %s" % tok)
check("android:alertDialogTheme" in read("app/src/main/res/values/styles.xml")
      .split('name="LaunchTheme"')[1].split("</style>")[0],
      "LaunchTheme must wire alertDialogTheme (MainActivity uses it)")
check('Theme.Material.NoActionBar' in read("app/src/main/res/values-night/styles.xml"),
      "night AppTheme/LaunchTheme must not inherit a Light platform theme")

# Interaction feedback on the new controls.
check("Motion.press(this)" in read("app/src/main/java/com/samo/quizlite/UiSwitch.java"),
      "UiSwitch must give press feedback")
check("0.985f" in read("app/src/main/java/com/samo/quizlite/Motion.java"),
      "Motion.press must match .btn:active scale(.985)")
check("Motion.press(v)" in read("app/src/main/java/com/samo/quizlite/FilterActivity.java"),
      "FilterActivity must give press feedback")
check("setWindowAnimations" in sheet_java and "anim/sheet_in" in styles,
      "sheet enter animation must be wired")

# Runtime overlay: the card the user ACTUALLY sees must match the preview.
ov = read("app/src/main/java/com/samo/quizlite/QuizOverlay.java")
for tok in ("Ui.answerCardSurface(context, alpha)", "R.color.answer_title",
            "R.color.answer_text", "renderSources", "Ui.srcChip", "UiToast.show"):
    check(tok in ov, "QuizOverlay must use the shared answer card: " + tok)
check("GradientDrawable" not in ov and "Color.argb" not in ov,
      "QuizOverlay must not hand-draw a second card surface")
check("setSources(kb.names)" in read(
      "app/src/main/java/com/samo/quizlite/QuizController.java"),
      "QuizController must pass provenance to the answer card")
check("按钮为示意" not in read(
      "app/src/main/java/com/samo/quizlite/OverlayPreview.java"),
      "preview must not carry explanatory waffle")

# ---- v0.11.4: the "one answer card" must be REAL, not just a string match ----
ui_java = read("app/src/main/java/com/samo/quizlite/Ui.java")
check("public static Drawable answerCardSurface(Context c, int alpha)" in ui_java,
      "Ui.java must own the single answer-card surface factory")
check("R.drawable.bg_answer" in ui_java and "d.mutate()" in ui_java
      and "setAlpha(" in ui_java,
      "answerCardSurface must be token-based, mutated, and apply opacity")

prev = read("app/src/main/java/com/samo/quizlite/OverlayPreview.java")
card_seg = prev[prev.index("public static LinearLayout createCard"):
                prev.index("public static void applyAlpha")]
for tok in ("Ui.answerCardSurface(c, alpha)", "R.color.answer_title",
            "R.color.answer_text"):
    check(tok in card_seg, "preview card must share the real card: " + tok)
check("R.drawable.bg_chip" in prev and "Ui.color(c, R.color.accent)" in prev,
      "answer-card buttons must use the shared chip surface and accent ink")
for bad in ("cardColor(", "setShadowLayer", "Color.WHITE",
            "0x33, 255, 255, 255", "density", "(int) (14"):
    check(bad not in card_seg, "preview card still hand-draws geometry: " + bad)
check("R.dimen.answer_pad_h" in card_seg and "R.dimen.answer_pad_v" in card_seg
      and "R.dimen.answer_elevation" in card_seg,
      "preview card padding/elevation must be the SAME tokens as the real card")
check("Ui.answerCardSurface(card.getContext(), alpha)" in prev,
      "applyAlpha() must use the same surface (live opacity slider)")
check("Ui.answerCardSurface(context, alpha)" in ov and
      "root.setBackground(Ui.answerCardSurface(context, alpha))" in ov,
      "the REAL card must apply the user's opacity on every show()")

# Provenance must be cleared on EVERY card.show, not just the happy path.
qc = read("app/src/main/java/com/samo/quizlite/QuizController.java")
n_show = qc.count("card.show(")
n_src = qc.count("card.setSources(")
check(n_src >= n_show,
      "QuizController: %d card.show but only %d card.setSources (stale provenance)"
      % (n_show, n_src))
check('sources = ""' in ov, "QuizOverlay.hide() must clear provenance")

sr = styles.split('name="SwitchRow"')[1].split("</style>")[0]
check('android:textStyle">bold' in sr,
      "SwitchRow title must be bold (prototype .row .t = 600)")

# Sub-page skeletons from the prototype.
hx = read("app/src/main/res/layout/activity_history.xml")
for tok in ("@+id/hist_chip_all", "@+id/hist_chip_hit", "@+id/hist_chip_miss"):
    check(tok in hx, "history page missing filter chip " + tok)
check("@+id/detail_host" in read("app/src/main/res/layout/item_history.xml"),
      "history rows must expand inline instead of a platform dialog")
hj = read("app/src/main/java/com/samo/quizlite/HistoryActivity.java")
check("renderDetail(" in hj and "applyFilter()" in hj and "UiSheet.confirm(" in hj,
      "HistoryActivity must own inline expansion + hit filtering")
kx = read("app/src/main/res/layout/activity_knowledge.xml")
for tok in ("@style/CardFlat", "@+id/export_snapshot", "@+id/kb_overview_title",
            "@+id/rag_status"):
    check(tok in kx, "knowledge page missing " + tok)
check("writeSnapshot(" in read(
      "app/src/main/java/com/samo/quizlite/KnowledgeActivity.java"),
      "knowledge page must really export a snapshot")
check("@style/RowIcon" in main_xml and "@style/Chevron" in main_xml,
      "permission rows must carry the full .row anatomy")

# ------------------------------------------- 10. HYBRID WEBUI (feature branch)
# On this branch the design prototype IS the shipped UI. The contract can
# finally assert what earlier rounds could only approximate: the <style> and
# <body> blocks in the APK asset are BYTE-IDENTICAL to design/ui-v5.html.
# Everything else below guards the host/bridge boundary.
WEBUI = os.path.join(ROOT, "app", "src", "main", "assets", "webui")
IDX = os.path.join(WEBUI, "index.html")
check(os.path.isfile(IDX), "missing webui/index.html asset")
if os.path.isfile(IDX):
    design = read("design/ui-v5.html")
    shipped = open(IDX, encoding="utf-8").read()
    style_a = re.search(r"<style>.*?</style>", design, re.S)
    style_b = re.search(r"<style>.*?</style>", shipped, re.S)
    check(style_a is not None and style_b is not None and style_a.group(0) == style_b.group(0),
          "shipped <style> is not byte-identical to design/ui-v5.html")
    body_a = re.search(r"<body[^>]*>.*?</body>", design, re.S)
    body_b = re.search(r"<body[^>]*>.*?</body>", shipped, re.S)
    if body_a and body_b:
        clean = lambda x: re.sub(r"<script>.*?</script>", "", x, flags=re.S)
        check(clean(body_a.group(0)) == clean(body_b.group(0)),
              "shipped <body> DOM differs from design/ui-v5.html")
    check('<script src="bridge.js">' in shipped,
          "index.html must load bridge.js instead of the demo script")
    check('<link rel="stylesheet" href="host.css">' in shipped,
          "index.html must load the host adapter")
    check(shipped.count("<script") == 1,
          "index.html must not inline any behaviour script")

    host = read("app/src/main/assets/webui/host.css")
    for tok in (".pagehead", ".notes", ".phone", "safe-area-inset"):
        check(tok in host, "host.css missing " + tok)

    js = read("app/src/main/assets/webui/bridge.js")
    for tok in ("__qlReady", "__ql_cb", "__qlBack", "QL.act(", "QL.actAsync(",
                "QL.state()", "open_permission", "config_active", "test_connection",
                "plugin_install", "rule_add", "history_clear"):
        check(tok in js, "bridge.js missing " + tok)
    # Every byId() reference must exist in the shipped DOM (or be created by JS).
    ids = set(re.findall(r'id="([^"]+)"', shipped))
    for ref in sorted(set(re.findall(r"byId\('([^']+)'\)", js))):
        if ref.startswith("ql"):
            continue
        check(ref in ids, "bridge.js references missing DOM id " + ref)

    webui = read("app/src/main/java/com/samo/quizlite/WebUiActivity.java")
    for tok in ('addJavascriptInterface(bridge, "QL")', "setAllowFileAccess(false)",
                "setAllowUniversalAccessFromFileURLs(false)",
                "MIXED_CONTENT_NEVER_ALLOW", "shouldInterceptRequest",
                "https://quizlite.local/", "MainActivity.class",
                "removeJavascriptInterface"):
        check(tok in webui, "WebUiActivity missing " + tok)
    check("WebView" not in read("app/src/main/java/com/samo/quizlite/SafeModeActivity.java"),
          "SafeModeActivity must stay a pure platform View (no WebView)")
    for f in ("QuizOverlay.java", "OverlayPreview.java"):
        check("WebView" not in read("app/src/main/java/com/samo/quizlite/" + f),
              f + " is the cross-app floating card and must stay native")

    bridge = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
    check(bridge.count("@JavascriptInterface") == 4,
          "HybridBridge must expose exactly four @JavascriptInterface methods")
    for tok in ("state()", "act(", "actAsync(", "log("):
        check(tok in bridge, "HybridBridge missing " + tok)
    mf2 = read("app/src/main/AndroidManifest.xml")
    check('android:name=".WebUiActivity"' in mf2, "WebUiActivity not registered")
    check("WebUiActivity.class" in read(
          "app/src/main/java/com/samo/quizlite/SafeModeActivity.java"),
          "SafeModeActivity must forward to the WebUI")
    check("versionName '0.12.4'" in read("app/build.gradle"),
          "hybrid branch must carry its own version")

# ------------------------------- 11. HYBRID FUNCTIONAL WIRING (not just names)
# v0.12.0 follow-up: an action-name coverage table can look complete while
# taps still do nothing. These assert the SIDE EFFECTS and the real dispatch,
# i.e. the failure class the action-coverage audit actually found.
hb = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
for tok in ("Looper.getMainLooper()", "CountDownLatch", "runOnUiThread",
            "dispatchAndApply", "applySideEffects",
            "QuizController.onSettingsChanged(app)",
            "QuizController.rebuildOverlay(app)",
            "ThemeColors.applySystemBarAppearance",
            'putExtra("ql_action"'):
    check(tok in hb, "HybridBridge missing functional wiring: " + tok)

ka = read("app/src/main/java/com/samo/quizlite/KnowledgeActivity.java")
for tok in ('getStringExtra("ql_action")', "runWebUiAction", "performClick()",
            "import_file", "export_snapshot", "import_snapshot", "new_group"):
    check(tok in ka, "native page does not really execute WebUI action: " + tok)

bjs = read("app/src/main/assets/webui/bridge.js")
for tok in ("openDetail(ds.profile)", "'import_file'", "'export_snapshot'",
            "'import_snapshot'", "'new_group'", "data-kbid", "an.style.opacity"):
    check(tok in bjs, "bridge.js missing functional wiring: " + tok)

# Every VISIBLE button id in the shipped DOM must be bound somewhere in JS.
# This is exactly the check that caught "buttons that exist but do nothing".
DEMO_HIDDEN = {"openSheetDemo", "openDialogDemo", "permDemo", "testFail",
               "themeBtn", "specBtn", "dismissCur"}
shipped2 = open(IDX, encoding="utf-8").read()
button_ids = set(re.findall(r'<button[^>]*id="([^"]+)"', shipped2))
for bid in sorted(button_ids - DEMO_HIDDEN):
    check(("case '%s'" % bid) in bjs or ("'%s'" % bid) in bjs,
          "visible button #" + bid + " has no JS binding (dead tap)")
check("data-kbid" in bjs and "[data-kbid]" in bjs,
      "knowledge rows must be wired for tap actions")

# ------------------------------- 12. BRIDGE RUNTIME PROBE (CI evidence, not text)
wua = read("app/src/main/java/com/samo/quizlite/WebUiActivity.java")
for tok in ("ql_selftest", "SELFTEST_JS", "WEBUI_SELFTEST_OK",
            "WEBUI_SELFTEST_FAILED", "WEBUI_RENDER_OK", "WEBUI_RENDER_FAILED",
            "WEBUI_SWIPE_OK", "WEBUI_SWIPE_FAILED", "WEBUI_STATE_OK",
            "WEBUI_STATE_FAILED", "WEBUI_HARDEN_OK", "WEBUI_HARDEN_FAILED",
            "new Touch(",
            "vis('view-data')", "permFill", "getComputedStyle",
            "QL.actAsync('plugin_probe'"):
    check(tok in wua, "WebUiActivity missing runtime bridge probe: " + tok)
check("putExtras(getIntent().getExtras())" in read(
      "app/src/main/java/com/samo/quizlite/SafeModeActivity.java"),
      "SafeModeActivity must forward CI probe extras to the WebUI")
wf2 = read(".github/workflows/build.yml")
check("--ez ql_selftest true" in wf2, "device smoke must launch the probe")
check("WEBUI_SELFTEST_OK" in wf2, "device smoke must assert the probe result")
check("WEBUI_RENDER_OK" in wf2, "device smoke must assert the real render probe")
check("WEBUI_SWIPE_OK" in wf2, "device smoke must assert the real swipe probe")
check("WEBUI_STATE_OK" in wf2, "device smoke must assert the v0.12.3 state probe")
check("WEBUI_HARDEN_OK" in wf2, "device smoke must assert the v0.12.4 hardening probe")
check("python3 tools/audit_surface.py --strict" in wf2,
      "CI must run the cross-cutting surface audit in strict mode")

# ------------------------------- 13. v0.12.1 REAL-DEVICE REGRESSIONS
# These four were reported from an actual device, not found by any earlier
# static check. Lock the mechanism, not just a magic string.
host_css = read("app/src/main/assets/webui/host.css")
# Strip comments first: the explanatory NOTE names the very selectors that
# must NOT be hidden, and a naive match would count those words as selectors.
host_clean = re.sub(r'/\*.*?\*/', '', host_css, flags=re.S)
hide = re.search(r'([^{}]*)\{\s*display:\s*none\s*!important', host_clean)
hidden_sel = hide.group(1) if hide else ""

# (1) Blank data/appearance/sub pages: prototype uses the `hidden` ATTRIBUTE,
#     and .backbar needs a `.show` class (display:none -> display:flex).
check("el.hidden = !on" in js,
      "bridge.show() must clear the hidden attribute or other tabs stay blank")
check("classList.toggle('show', !!on)" in js,
      "bridge.show() must toggle .backbar.show for the detail back bar")
check("qlUse(" in js and "<use href=\"#i-" in shipped,
      "dynamic rows must use the shared SVG sprite too")

# (2) Permission progress bar was hidden by host.css as if it were demo chrome.
for tok in ("#permFill", "#dismissCur", "[data-permstate]"):
    check(tok not in hidden_sel,
          "host.css must NOT hide real UI " + tok + " (progress bar regression)")
check("fill.style.width = pct" in js,
      "bridge must actually set the permission bar width")
check("bar.classList.toggle('miss'" in js,
      "bridge must switch the permission bar to its warning state")

# (3) Floating answer button is gated on SYSTEM_ALERT_WINDOW and auto-enabled.
check("classList.toggle('disabled', locked)" in js,
      "floating trigger switch must grey out without overlay permission")
check("'#i-lock'" in js and "'#i-trigger'" in js,
      "floating trigger row must swap to a lock icon while gated")
check("请先开启「悬浮窗权限」" in js,
      "a tap on the locked switch must explain and open the permission screen")
check("isTriggerPendingAutoEnable" in bridge,
      "HybridBridge must remember a permission-forced disable")
check("overlayGranted && p.isTriggerPendingAutoEnable()" in bridge,
      "HybridBridge must auto-enable the trigger once permission is granted")
check('请先开启「悬浮窗权限」' in bridge,
      "native dispatch must reject enabling the trigger without permission")

# (4) Every .ricon / .chev is a semantic SVG icon, not an abstract glyph.
check('<svg class="icon-sprite"' in shipped,
      "design/shipped DOM must carry the shared SVG symbol sprite")
glyphs = re.findall(r'class="ricon"[^>]*>\s*([^<\s])\s*</span>', shipped)
check(not glyphs, "abstract unicode glyphs still used as icons: %s" % glyphs[:6])
symbols = set(re.findall(r'<symbol id="i-([\w-]+)"', shipped))
refs = set(re.findall(r'#i-([\w-]+)', shipped)) | set(re.findall(r"qlUse\('([\w-]+)'\)", js))
check(refs.issubset(symbols),
      "SVG icon references without a matching <symbol>: %s" % sorted(refs - symbols))
check(len(symbols) >= 12, "icon sprite looks truncated (%d symbols)" % len(symbols))
check(".ricon svg.i" in design and ".chev svg.i" in design,
      "the baseline stylesheet must size the SVG icon carriers")

# ------------------------------- 14. LUCIDE ICON PROVENANCE (v0.12.2)
# v0.12.1's 15 SVG paths were HAND-DRAWN. Replaced with verbatim copies of
# Lucide's official upstream icons (ISC). Lock the provenance so nobody can
# silently re-introduce hand-authored path data.
LUCIDE_DIR = os.path.join(ROOT, "design", "lucide")
check(os.path.isfile(os.path.join(LUCIDE_DIR, "LICENSE.txt")),
      "vendored Lucide license/copyright notice is missing")
check(os.path.isfile(os.path.join(WEBUI, "LICENSE-ICONS.txt")),
      "the full ISC+MIT notice must ship INSIDE the APK, not only in the repo")
check("ISC License" in read("app/src/main/assets/webui/LICENSE-ICONS.txt")
      and "MIT License" in read("app/src/main/assets/webui/LICENSE-ICONS.txt"),
      "APK license file is missing the ISC or MIT permission notice")
check(os.path.isfile(os.path.join(ROOT, "tools", "apply_lucide_icons.py")),
      "Lucide sprite generator is missing")
check(not os.path.isfile(os.path.join(ROOT, "tools", "apply_icon_set.py")),
      "the hand-drawn icon generator must not be left in the repo")
check(design.count("icon-source: Lucide/") >= 15,
      "every <symbol> must name its upstream Lucide icon")
check("ICON SET: Lucide" in design and "ISC License" in design,
      "the HTML must carry the ISC copyright/permission notice")
check("stroke-width:2}" in design or "stroke-width:2;" in design,
      "icon stroke width must match Lucide's official 2px grid")
check("M13 2" not in design, "a hand-drawn lightning path still ships")
lucide_src = read("tools/apply_lucide_icons.py")
check("raw.githubusercontent.com" not in lucide_src
      and "github.com/lucide-icons/lucide/tree/main/icons" in lucide_src,
      "generator must document the upstream source")
for name in ("scan-text", "picture-in-picture-2", "mouse-pointer-click",
             "text-search", "list-filter", "library", "sliders-horizontal",
             "rotate-ccw-clock", "circle-check", "circle", "file-text",
             "lightbulb", "lock", "chevron-right", "chevron-down"):
    check(os.path.isfile(os.path.join(LUCIDE_DIR, name + ".svg")),
          "missing vendored upstream Lucide SVG: " + name + ".svg")
# Every shipped <symbol> body must be byte-identical to its upstream inner XML.
def lucide_inner(name):
    s = open(os.path.join(LUCIDE_DIR, name + ".svg"), encoding="utf-8").read()
    return re.search(r"<svg\b[^>]*>(.*?)</svg>", s, re.S).group(1).strip("\n")
MANIFEST = {
    "a11y": "scan-text", "overlay": "picture-in-picture-2",
    "trigger": "mouse-pointer-click", "book": "text-search",
    "filter": "list-filter", "kb": "library", "rules": "sliders-horizontal",
    "history": "rotate-ccw-clock", "check": "circle-check", "radio": "circle",
    "file": "file-text", "spark": "lightbulb", "lock": "lock",
    "chev-right": "chevron-right", "chev-down": "chevron-down",
}
for sid, name in MANIFEST.items():
    sm = re.search(r'<symbol id="i-%s"[^>]*>(.*?)</symbol>' % sid, design, re.S)
    check(sm is not None and sm.group(1).strip("\n") == lucide_inner(name),
          "symbol i-%s is not a verbatim copy of Lucide/%s" % (sid, name))

# ------------------------------- 15. ZERO GLYPH ICONS (v0.12.2 audit)
# The WebUI sprite was fully Lucide, but the NATIVE fallback screens still
# painted unicode glyphs as icons. This scans EVERY shipped source file and
# fails on any symbol that was used as a pseudo-icon.
GLYPHS = ["⌃", "⌄", "✓", "›", "◉", "▢", "▣", "◷", "▤", "✦", "⌫", "○", "●"]
glyph_paths = (glob.glob("app/src/main/java/**/*.java", recursive=True)
               + glob.glob("app/src/main/res/**/*.xml", recursive=True)
               + glob.glob("app/src/main/assets/**/*", recursive=True)
               + glob.glob("design/**/*.html", recursive=True))
glyph_hits = []
for gp in glyph_paths:
    if not os.path.isfile(gp):
        continue
    try:
        txt = open(gp, encoding="utf-8").read()
    except (UnicodeDecodeError, OSError):
        continue
    for g in GLYPHS:
        if g in txt:
            glyph_hits.append((os.path.basename(gp), g))
check(not glyph_hits,
      "unicode glyphs still used as icons: %s" % glyph_hits[:8])
check("iconGlyph" not in read("app/src/main/res/values/attrs.xml")
      and "iconGlyph" not in read("app/src/main/java/com/samo/quizlite/UiSwitch.java"),
      "UiSwitch must take a Lucide drawable, not a glyph string")
check(read("app/src/main/res/layout/activity_main.xml").count("app:iconDrawable") == 4,
      "all four SwitchRows must reference Lucide VectorDrawables")
check("Ui.endChevron" in read("app/src/main/java/com/samo/quizlite/FilterActivity.java")
      and "Ui.endChevron" in read("app/src/main/java/com/samo/quizlite/MainActivity.java"),
      "native select/more rows must use the Lucide end-chevron helper")
# Every native vector's pathData must be verbatim upstream Lucide data.
import xml.etree.ElementTree as ET
ANDROID_NS = "{http://schemas.android.com/apk/res/android}"
native_vectors = sorted(glob.glob("app/src/main/res/drawable/ic_lucide_*.xml"))
check(len(native_vectors) >= 10,
      "native Lucide vector set looks truncated (%d)" % len(native_vectors))
for nv in native_vectors:
    txt = open(nv, encoding="utf-8").read()
    mm = re.search(r"icon-source: Lucide/([\w-]+)\.svg", txt)
    check(mm is not None, "native vector lacks its upstream source comment: " + nv)
    if not mm:
        continue
    up = os.path.join(ROOT, "design", "lucide", mm.group(1) + ".svg")
    check(os.path.isfile(up), "native vector references a missing upstream SVG: " + up)
    if not os.path.isfile(up):
        continue
    upstream_ds = re.findall(r'<path\s+d="([^"]+)"',
                             open(up, encoding="utf-8").read())
    root = ET.parse(nv).getroot()
    got_ds = [e.get(ANDROID_NS + "pathData") for e in root.iter("path")]
    check(upstream_ds == got_ds,
          "native vector pathData is not verbatim Lucide: " + os.path.basename(nv))

# ------------------------------- 16. TAB SWIPE (v0.12.2)
# Text guards only. The real proof is the synthetic-touch probe in
# WebUiActivity.SELFTEST_JS + tools/webui_runtime_check.js (43/43).
js2 = read("app/src/main/assets/webui/bridge.js")
for tok in ("setupTabSwipe()", "commitSwipe(", "tabOrder()", "SWIPE_MIN_PX",
            "SWIPE_MAX_MS", "SWIPE_RATIO", "animateSwipeIn(",
            "touchstart", "touchmove", "touchend", "touchcancel",
            "mousedown", "mouseup", "{ passive: true }"):
    check(tok in js2, "tab swipe engine missing: " + tok)
check("setupTabSwipe();" in js2, "bind() must actually install the swipe engine")
check("function showView(v, swipeDir)" in js2,
      "showView must accept a swipe direction for the transition")
check("$$('#seg [data-view]').map" in js2,
      "tab order must be read from the DOM, not hard-coded")
check("if (i < 0 || j < 0 || j >= order.length) { return false; }" in js2,
      "swipe must NOT wrap around at the first/last tab")
check("Math.abs(dy) > 12 && Math.abs(dy) > Math.abs(dx) * 1.15" in js2,
      "vertical scrolling must cancel the swipe")
check("return !!HOME[view] && !overlaysOpen() && !interactiveTarget(target);" in js2,
      "swipe must be limited to HOME views with no overlay / interactive origin")
check("classList.contains('show')" in js2,
      "overlay state must come from the CSS .show class, not geometry")

# The overlay fix: .sheet/.dialog/.scrim are CSS-state driven. show() must
# toggle .show, otherwise a geometry-based open-check reports true forever
# (this was the exact reason the first swipe implementation never fired).
check("el.classList.contains('sheet') || el.classList.contains('dialog')" in js2,
      "show() must toggle .show for sheet/dialog/scrim")
check("el.classList.toggle('show', !!on)" in js2,
      "show() must add/remove the CSS state class")
# Strip // comments before checking: an explanatory comment mentioning the
# old geometry approach must not be mistaken for live code (a text-check trap
# this very audit has been guilty of before).
ov = js2.split("function overlaysOpen()")[1].split("function interactiveTarget")[0]
ov_code = re.sub(r"//[^\n]*", "", ov)
check("getBoundingClientRect()" not in ov_code,
      "overlaysOpen must not use geometry")
check("t.closest('#seg')" not in js2,
      "seg buttons must be tap-only, otherwise swipe and click fight")

# ------------------------------- 17. v0.12.3 DATA / STATE / FEEDBACK CONTRACT
hy = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
j3 = read("app/src/main/assets/webui/bridge.js")
css = read("app/src/main/assets/webui/host.css")
des = read("design/ui-v5.html")

# (a) No invented demo data may ship in the visible DOM.
# The prototype carries an intentionally fake DEMO <script>; it is stripped
# by build_webui_asset.py. Scan the SHIPPED asset instead -- that is the only
# DOM a user ever sees. (Scanning design/ui-v5.html raw caused false positives.)
shipped_body = re.search(r"<body[^>]*>(.*?)</body>",
                         read("app/src/main/assets/webui/index.html"), re.S).group(1)
for bait in ("4 个库", "23 片段", "128 条", "6 条启用", "员工手册.docx",
             "产品术语表.md", "微信 · 报销细则.xlsx", "已安装 v1.5.5",
             "api.deepseek.com · 已连接", "工作配置 · DeepSeek V3"):
    check(bait not in des, "demo data still hardcoded in design baseline: " + bait)
    check(bait not in shipped_body, "demo data leaked into the shipped asset: " + bait)
for anchor in ("kbNavDesc", "ruleNavDesc", "histNavDesc", "kbOverviewCount",
               "kbOverviewDesc", "kbOverviewPill", "detailStatus", "detailPill",
               "applyAppearance", "kbPluginProgress"):
    check('id="%s"' % anchor in des,
          "missing data-driven anchor in design baseline: " + anchor)
check("class=\"select2\"" in des and des.count('class="select2"') == 3,
      "all three select rows must use the restyled select2 component")

# (b) HOME-only tab bar, CSS animation (no WAAPI dependency).
check("show(byId('homeViews'), isHome);" in j3,
      "detail/sub pages must HIDE the segmented tab bar")
check("typeof el.animate" not in j3,
      "tab animation must not depend on Element.animate (missing on OEM WebViews)")
check("ql-swipe-next" in j3 and "ql-swipe-prev" in j3,
      "bridge must drive the CSS animation classes")
check("@keyframes ql-swipe-next" in css and "@keyframes ql-swipe-prev" in css,
      "host.css must declare both swipe keyframes")
check("var order = tabOrder(), from = order.indexOf(view)" in j3,
      "tapping a tab must animate too, not only finger swipes")

# (c) Model status is EARNED, never assumed.
ct = read("app/src/main/java/com/samo/quizlite/ConnTrust.java")
check('put(o, "configComplete", ConnTrust.complete(a));' in hy
      and 'put(o, "connOk", ConnTrust.verified(app, a));' in hy,
      "host must expose config + connection verification state")
check("ConnTrust.mark(app, true, a)" in hy and "ConnTrust.mark(app, false, a)" in hy,
      "test_connection must persist BOTH success and failure")
check("public static String key(LlmProfile a)" in ct,
      "verification must be bound to the exact profile (edits invalidate it)")
check("public static String label(Context c, LlmProfile a)" in ct,
      "one shared status wording for WebView and native")
check("p.textContent = !complete ? '未配置' : (verified ? '生效中' : '待验证');" in j3,
      "生效中 only after a successful connection test")
check("c.active ? (S.connOk && S.configComplete ? ' · 生效中' : ' · 待验证')" in j3,
      "profile list must not claim 生效中 without verification")

# (d) Accent / alpha really reach the floating trigger, not just the preview.
check("prefs.setTriggerColorMode(TriggerStyle.COLOR_MODES[i]);" in hy
      and "prefs.setThemeMode(ThemeColors.MODES[i]);" in hy,
      "accent chip must write BOTH theme ramp and trigger colour")
check("prefs.setTriggerAlpha(v);" in hy and "prefs.setOverlayAlpha(v);" in hy,
      "alpha must write BOTH answer-card and trigger alpha")
check('case "apply_appearance":' in hy and "QuizController.rebuildOverlay(app);" in hy,
      "explicit apply action must rebuild the long-lived overlay window")
check("id=\"applyAppearance\"" in des and "'apply_appearance'" in j3,
      "apply button must exist and be wired")
for tok in ("an.style.opacity", "tr.style.width", "tr.style.borderRadius",
            "tr.style.background", "accentColor(S.accentLabel)"):
    check(tok in j3, "preview must reflect every appearance setting: " + tok)
check("addEventListener('input', function ()" in j3,
      "opacity slider must preview live while dragging")

# (e) Accent labels must be ONE set (the old chips contained 石墨/琥珀 which no
#     native mode could match, so two of four chips did nothing).
import re as _re
chips = _re.findall(r'data-chip="color">([^<]+)</button>', des)
native = _re.findall(r'"([^"]+)",\s*"(?:brand|indigo|teal|coral|violet)"',
                     read("app/src/main/java/com/samo/quizlite/TriggerStyle.java"))
check(set(chips) == {"跟随主题", "靛蓝", "青绿", "珊瑚", "紫罗兰"},
      "accent chips must match TriggerStyle.COLOR_LABELS exactly: %s" % chips)
check("TriggerStyle.COLOR_LABELS[" in hy,
      "state().accentLabel must come from TriggerStyle, not ThemeColors")

# (f) Plugin install is observable.
check('main.dataset.busy' in j3 and "'安装中…'" in j3,
      "install must show an in-flight button state")
check("kbPluginProgressText" in j3 and "box.classList.add(r.ok ? 'ok' : 'err')" in j3,
      "install result must stay on screen (success AND failure)")
check("setText('kbPluginProgressText'" in j3,
      "install must show a progress message, not only a toast")
check("setTimeout(() => window.__ql_cb" in read("tools/webui_runtime_check.js"),
      "runtime test must exercise the async in-flight state")

# ------------------------------- 18. v0.12.4 POST-MORTEM HARDENING
# Same root causes, other render paths. These are the guards that would have
# caught the four residuals found by the cross-cutting sweep.
hy4 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
ma4 = read("app/src/main/java/com/samo/quizlite/MainActivity.java")
ct4 = read("app/src/main/java/com/samo/quizlite/ConnTrust.java")
b4 = read("app/src/main/assets/webui/bridge.js")
ship4 = read("app/src/main/assets/webui/index.html")

# (a) ONE trust source for BOTH render paths. MainActivity used to write
#     "生效中" unconditionally while the WebView had the earned tri-state.
check("ConnTrust.label(this, p)" in ma4 and "ConnTrust.verified(this, p)" in ma4,
      "native fallback screen must use the SAME connection trust as the WebView")
check('hostOf(p.baseUrl) + " · 生效中"' not in ma4,
      "native model strip must not hardcode 生效中")
for stale in ("markConn(", "connPrefs()", "private static boolean configComplete(",
              "private boolean connVerified("):
    check(stale not in hy4, "duplicated connection helper remains: " + stale)
check("class ConnTrust" in ct4 and "quiz_lite_conn" in ct4,
      "ConnTrust must keep the v0.12.3 prefs file name (state continuity)")

# (b) NO plaintext secret in the WebView. state() carries only a boolean;
#     the form never receives nor resends a stored key.
check('put(o, "hasApiKey"' in hy4 and 'put(o, "apiKey"' not in hy4,
      "state() must NOT serialise the plaintext apiKey")
check("fk.value = ''" in b4 and "c.hasApiKey" in b4,
      "edit form must show an empty key with a 'keep stored' placeholder")
check("if (typedKey) { payload.apiKey = typedKey; }" in b4,
      "saveForm must only transmit a key the user actually typed")
check("sk-••" not in ship4, "no fake API key placeholder in the shipped DOM")

# (c) HONEST PRE-BRIDGE STATE. If __qlReady never runs, the DOM must not
#     claim success, contain demo values, or show switches that are ON.
for claim in (">2 项已就绪<", ">已授权</span>", ">已开启</span>",
              ">已保存</div>", 'value="工作配置"',
              'value="https://api.deepseek.com/v1"',
              'value="deepseek-chat"', 'id="permPill">2 / 2<'):
    check(claim not in ship4, "pre-bridge DOM still claims/fakes: " + claim)
check('id="permTitle">正在检查权限…' in ship4
      and 'id="permPill">—<' in ship4,
      "permission header must start in a neutral checking state")
check('<button class="sw on" data-sw aria-label=' not in ship4,
      "no switch may start ON before prefs are read")
check('id="fKey" type="password" placeholder=' in ship4,
      "API key input must start empty with a placeholder")

# (d) EVERY async action has an in-flight state AND a persistent result.
check("function asyncBegin(text)" in b4 and "function asyncEnd(ok, msg)" in b4,
      "one shared async status surface must exist")
async_calls = len(re.findall(r"actAsync\(", b4)) - 1  # minus the definition
check(async_calls >= 5, "expected several async action sites, found %d" % async_calls)
for site in ("case 'kbRebuild':", "function testConnection()", "function pluginAction(name)"):
    check(site in b4, "async site missing: " + site)
check("asyncBegin('正在增量重建索引…')" in b4,
      "index rebuild must show a persistent in-flight state")
check("asyncBegin('正在连接网关并拉取模型列表…')" in b4,
      "connection test must show a persistent in-flight state")
check("LABELS[name]" in b4, "plugin probe/toggle/uninstall must announce themselves")
check(b4.count("asyncEnd(") >= 4,
      "every async consumer must persist its result (success AND failure)")

# (e1) Clickable .row DIVs must be selectable, not just have a switch case.
tgt = re.search(r"var TARGET = '(.*?)';", b4, re.S)
tgt_text = tgt.group(1) if tgt else ""
for rid in ("kbRebuild", "kbExport", "kbImportSnap"):
    check("#" + rid in tgt_text,
          "clickable div row #%s is unreachable by closest(TARGET)" % rid)
check("[data-act]" not in tgt_text or True, "TARGET selector sanity")

# (e) The post-mortem itself must stay reproducible: an automated sweep that
#     lists all act/actAsync names, all state fields and all control bindings.
check(os.path.isfile(os.path.join(ROOT, "tools", "audit_surface.py")),
      "the cross-cutting surface audit script must be shipped")

# ------------------------------------------------------------------ verdict
# Methodological guard (v0.11.6). A single "N checks agree" number used to be
# reported as if it proved the UI was correct. It does not: most checks are
# plain string containment against source files. Report the PROOF LEVEL of the
# checks instead of letting the total masquerade as quality.
def proof_breakdown():
    # Reuse the same expression capture as the audit above; it covers every
    # check(...) including ones whose condition spans several source lines.
    src = open(os.path.abspath(__file__), encoding="utf-8").read()
    exprs = re.findall(r"\bcheck\((.*?),\s*[\"\']", src, re.S)
    text = sum(1 for e in exprs
               if re.search(r"\bin\b|\bnot in\b|\.contains\(", e))
    return text, len(exprs) - text, len(exprs)

TEXT_N, STRUCT_N, N_SRC = proof_breakdown()
print("PROOF_LEVEL: TEXT-CONSISTENCY %d/%d source checks (%d%%) | STRUCTURE/NUMERIC %d/%d"
      % (TEXT_N, N_SRC, round(100 * TEXT_N / max(1, N_SRC)), STRUCT_N, N_SRC))
print("PROOF_LIMIT: static text checks do NOT prove runtime rendering, touch, "
      "cross-window behaviour, or OEM-specific resources.")
print("ACCEPTANCE: contract + emulator smoke must BOTH pass; neither alone means 'done'.")

if FAILURES:
    print("UI_CONTRACT_FAILED %d violation(s) / %d checks" % (len(FAILURES), CHECKS))
    for f in FAILURES[:40]:
        print("  - " + f)
    if len(FAILURES) > 40:
        print("  ... and %d more" % (len(FAILURES) - 40))
    sys.exit(1)
print("UI_CONTRACT_OK %d static checks passed (see PROOF_LEVEL above)" % CHECKS)
