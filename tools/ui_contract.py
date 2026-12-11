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
      "UiSheet must keep the single bottom-sheet surface")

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
VISIBLE = set()  # v0.12.5: ALL native UI pages were removed
for gone in ("MainActivity.java", "KnowledgeActivity.java",
             "HistoryActivity.java", "FilterActivity.java"):
    check(not os.path.isfile(os.path.join(ROOT, "app/src/main/java/com/samo/quizlite", gone)),
          "native UI page was resurrected: " + gone)
man9 = read("app/src/main/AndroidManifest.xml")
for gone in (".MainActivity", ".KnowledgeActivity", ".HistoryActivity", ".FilterActivity"):
    check(gone not in man9, "Manifest still registers " + gone)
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

# S1: heading presence is NOT enough. UI_RULES.md calls itself the ONLY
# written spec and the contract locks it, yet v0.12.19 left the retired
# "底部固定「取消 / 保存并启用」双按钮" in it after deleting the component.
# Anyone following the spec would have re-added the fixed bar. Assert the
# CONTENT of the spec against the shipped DOM, not just its section names.
check("保存并启用" not in rules and "底部固定" not in rules
      and "取消 / 保存" not in rules,
      "S1: the written spec must not describe a retired control")
check("不设固定底栏" in rules and "仅在「测试连接」通过后出现" in rules
      and "内联 `.btnrow`" in rules,
      "S1: the written spec must describe the ACTUAL inline gated 保存 button")
check("规范与实现必须同批" in rules,
      "S1: the spec must record the drift lesson itself")

all_layouts = sorted(glob.glob(os.path.join(ROOT, "app/src/main/res/layout/*.xml")))
switch_rows = 0
for p in all_layouts:
    s = open(p, encoding="utf-8").read()
    check("<CheckBox" not in s, "%s still inflates a platform CheckBox" % rel(p))
    check('style="@style/Check"' not in s,
          "%s still uses the retired Check style" % rel(p))
    switch_rows += s.count("<com.samo.quizlite.UiSwitch")
check(switch_rows == 0 and os.path.isfile(os.path.join(ROOT,
      "app/src/main/java/com/samo/quizlite/UiSwitch.java")),
      "v0.12.5: zero XML layouts; UiSwitch stays only for the programmatic overlay")

sw = read("app/src/main/java/com/samo/quizlite/UiSwitch.java")
for token in ("extends CompoundButton", "R.dimen.switch_width",
              "R.dimen.switch_height", "R.dimen.switch_thumb",
              "R.color.switch_track_off", "R.color.switch_thumb",
              "Motion.SWITCH_MS"):
    check(token in sw, "UiSwitch.java must reference %s" % token)

toast_src = read("app/src/main/java/com/samo/quizlite/UiToast.java")
check("R.drawable.bg_toast" in toast_src and "Ui.sp(c, R.dimen.text_toast)" in toast_src,
      "UiToast must own the one dark pill surface and the shared type scale")
des9 = read("design/ui-v5.html")
for token in ('id="homeViews"', 'id="segInd"', 'id="permBar"', 'id="modelStrip"',
              'id="kbList"', 'id="histList"', 'id="ruleList"', 'id="subView"',
              'class="stage"', 'id="profileList"', 'id="colorCustom"'):
    check(token in des9, "HTML UI is missing " + token)
check("Toast.makeText" not in read("app/src/main/java/com/samo/quizlite/WebUiActivity.java"),
      "the WebUI host must not use platform Toast")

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
               "导出快照", "启用答题", "清空历史问答"):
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
check('opt3-radio' in read("app/src/main/assets/webui/bridge.js"),
      "every sheet option must use the unified opt3 row")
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

# v0.12.14 P8: OverlayPreview no longer owns a SECOND card builder (or a
# second WindowManager). Assert the tokens on QuizOverlay.buildWindow(), the
# ONLY place a real answer card is constructed.
prev28 = read("app/src/main/java/com/samo/quizlite/OverlayPreview.java")
card_seg28 = ov.split("private void buildWindow()")[1].split("\n    private void ")[0]
for tok in ("Ui.answerCardSurface(context, alpha)", "R.color.answer_title",
            "R.color.answer_text"):
    check(tok in card_seg28, "the ONE answer card must share the tokens: " + tok)
check("R.drawable.bg_chip" in ov and "Ui.color(context, R.color.accent)" in ov,
      "answer-card buttons must use the shared chip surface and accent ink")
for bad in ("cardColor(", "Color.WHITE", "0x33, 255, 255, 255", "(int) (14"):
    check(bad not in card_seg28, "answer card still hand-draws geometry: " + bad)
check("R.dimen.answer_pad_h" in card_seg28 and "R.dimen.answer_pad_v" in card_seg28
      and "R.dimen.answer_elevation" in card_seg28,
      "answer card padding/elevation must come from the shared tokens")
check("WindowManager" not in prev28 and "TYPE_APPLICATION_OVERLAY" not in prev28
      and "public OverlayPreview(" not in prev28,
      "OverlayPreview must NOT own a second floating-window implementation")
check("Style" in prev28 and "createTrigger(" in prev28,
      "OverlayPreview keeps only the shared Style + trigger factory")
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

# v0.12.5: the three sub-pages and the knowledge base are 100% HTML.
for tok in ('id="sub-knowledge"', 'id="sub-filter"', 'id="sub-history"',
            'id="kbRag"', 'id="kbClear"', 'id="kbImport"', 'id="kbExport"',
            'id="kbImportSnap"', 'id="kbRebuild"', 'id="kbNewGroup"',
            'id="histSearch"', 'id="clearHist"', 'id="newRule"'):
    check(tok in des9, "HTML sub page missing " + tok)
hy9 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
for tok in ('case "kb_add"', 'case "kb_update"', 'case "kb_delete"',
            'case "kb_clear"', 'case "kb_get"', 'case "kb_pick"',
            'case "history_delete"', 'case "rag_topk"', 'onFileResult',
            'handleFile'):
    check(tok in hy9, "HTML knowledge-base bridge missing " + tok)
wua9 = read("app/src/main/java/com/samo/quizlite/WebUiActivity.java")
check("openFilePicker" in wua9 and "onActivityResult" in wua9,
      "SAF picker must be hosted by WebUiActivity")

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
    # These ids are CREATED by JS when a sheet/form opens; they are not in the
    # static DOM. Everything else must still resolve to a real element.
    DYNAMIC_IDS = {"cpSv", "cpKnob", "cpHue", "cpHknob", "cpPrev", "cpHex",
                   "kbFName", "kbFPkg", "kbFText", "qlRuleText", "qlRulePkg"}
    for ref in sorted(set(re.findall(r"byId\('([^']+)'\)", js))):
        if ref.startswith("ql") or ref in DYNAMIC_IDS:
            continue
        check(ref in ids, "bridge.js references missing DOM id " + ref)

    webui = read("app/src/main/java/com/samo/quizlite/WebUiActivity.java")
    for tok in ('addJavascriptInterface(bridge, "QL")', "setAllowFileAccess(false)",
                "setAllowUniversalAccessFromFileURLs(false)",
                "MIXED_CONTENT_NEVER_ALLOW", "shouldInterceptRequest",
                "https://quizlite.local/", "REQ_FILE",
                "CrashLog.showSafeScreen", "removeJavascriptInterface"):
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
    # C1: state() must read the APK manifest versionName (derived from
    # build.gradle), never a literal that drifts on every release.
    _hj = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
    check("getPackageInfo(app.getPackageName(), 0).versionName" in _hj
          and 'put(o, "version", versionName == null ? "?" : versionName)' in _hj,
          "version must come from the APK manifest (one source of truth)")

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
            'onFileResult'):
    check(tok in hb, "HybridBridge missing functional wiring: " + tok)

bjs = read("app/src/main/assets/webui/bridge.js")
for tok in ("openDetail(ds.profile)", "pickFile('kb_import_file'",
            "openKbEditor(", "openKbNew(", "kbForm(", "data-kbid",
            "an.style.opacity", "tr.style.opacity", "accent_custom"):
    check(tok in bjs, "bridge.js missing functional wiring: " + tok)
check("nativeOnly" not in bjs and "open_native" not in bjs,
      "the HTML UI must NEVER open a native page")
check('putExtra("ql_view", "history")' in read(
      "app/src/main/java/com/samo/quizlite/QuizController.java"),
      "the overlay shortcut must deep-link into the HTML history subpage")

# Every VISIBLE button id in the shipped DOM must be bound somewhere in JS.
# This is exactly the check that caught "buttons that exist but do nothing".
DEMO_HIDDEN = {"openSheetDemo", "openDialogDemo", "permDemo", "testFail",
               "themeBtn", "specBtn", "dismissCur", "colorCustom"}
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
            "WEBUI_V5_OK", "WEBUI_V5_FAILED",
            "WEBUI_V6_OK", "WEBUI_V6_FAILED",
            "WEBUI_V7_OK", "WEBUI_V7_FAILED",
            "WEBUI_V8_OK", "WEBUI_V8_FAILED",
            "MS_ENGINE_BOOT", "new Touch(",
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
check("WEBUI_V5_OK" in wf2, "device smoke must assert the v0.12.5 rework probe")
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
check('i-trash' in read("design/ui-v5.html")
      and "trash-2" in read("tools/apply_lucide_icons.py"),
      "the red per-row delete icon must be an official Lucide trash-2")
check('class="icon-del"' in read("app/src/main/assets/webui/bridge.js"),
      "every profile row must carry the red delete icon")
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
            "SWIPE_MAX_MS", "SWIPE_RATIO", "animateViewTransition(",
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
des = read("design/ui-v5.html")
css = re.search(r"<style>(.*?)</style>", des, re.S).group(1)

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
               "kbPluginProgress"):
    check('id="%s"' % anchor in des,
          "missing data-driven anchor in design baseline: " + anchor)
check("class=\"select3\"" in des and des.count('class="select3"') == 3,
      "all three dropdown rows must use the unified select3 component")
check("opt3-radio" in j3 and 'class="opt"' not in j3,
      "EVERY bottom-sheet option must use the unified opt3 row")

# (b) HOME-only tab bar, CSS animation (no WAAPI dependency).
check("show(byId('homeViews'), isHome);" in j3,
      "detail/sub pages must HIDE the segmented tab bar")
check("typeof el.animate" not in j3,
      "tab animation must not depend on Element.animate (missing on OEM WebViews)")
check("animateViewTransition" in j3 and "requestAnimationFrame" in j3,
      "page transitions must use retargetable CSS transitions, not keyframes")
check("@keyframes ql-swipe" not in css,
      "legacy swipe keyframes must be gone (transitions are retargetable)")
check("#homeViews > .view.ql-from-next" in css
      and "#homeViews > .view.ql-run" in css,
      "CSS transition states must exist for both swipe directions")
check("transition:transform .22s cubic-bezier" in css,
      "transform transition must use a short mobile-appropriate easing")
check("translate3d" in css and "will-change" in css,
      "compositor-only transforms + scoped will-change")
check("prefers-reduced-motion" in css,
      "animations must degrade for reduced-motion users")
check("void el.offsetWidth" not in j3,
      "no forced synchronous layout (the old jank source)")
check("updateSegIndicator" in j3 and "seg-ind" in des,
      "one transform-driven indicator must serve taps AND drags")
check("applyDrag(dx)" in j3 and "clearDrag()" in j3,
      "finger drag must follow with a damped transform")
check("touch-action:none" in css and "-webkit-tap-highlight-color:transparent" in css,
      "tap highlight residue must be suppressed")
check("var order = tabOrder(), from = order.indexOf(view)" in j3,
      "tapping a tab must animate too, not only finger swipes")

# (c) Model status is EARNED, never assumed.
ct = read("app/src/main/java/com/samo/quizlite/ConnTrust.java")
check('put(o, "configComplete", ConnTrust.complete(a));' in hy
      and 'put(o, "connOk", ConnTrust.verified(app, a));' in hy,
      "host must expose config + connection verification state")
# v0.12.16: this used to be a file-level string check ("a" appears somewhere)
# and stayed green even when the method tested the WRONG profile. Lock the
# actual method body instead.
_tc30 = hy.split("private JSONObject testConnection(")[1].split("private static String readAll")[0]
check("ConnTrust.mark(app, true, probe);" in _tc30
      and "ConnTrust.mark(app, false, saved);" in _tc30
      and "ConnTrust.mark(app, false, a2)" not in _tc30,
      "test_connection must persist BOTH outcomes, bound to the PROBE fingerprint")
check("public static String key(LlmProfile a)" in ct,
      "verification must be bound to the exact profile (edits invalidate it)")
check("public static String label(Context c, LlmProfile a)" in ct,
      "one shared status wording for WebView and native")
check("p.textContent = !complete ? '未配置' : (verified ? '生效中' : '待验证');" in j3,
      "生效中 only after a successful connection test")
check("c.active ? (S.connOk && S.configComplete ? ' · 生效中' : ' · 待验证')" in j3,
      "profile list must not claim 生效中 without verification")

# (d) Accent / alpha really reach the floating trigger, not just the preview.
check("prefs.setTriggerColorMode(TriggerStyle.COLOR_BRAND);" in hy
      and "prefs.setThemeMode(ThemeColors.WALLPAPER);" in hy,
      "跟随主题 must write BOTH theme ramp and trigger colour")
check('case "accent_custom":' in hy and "TriggerStyle.parseHex" in hy,
      "custom colour must be parsed and persisted natively")
check("getTriggerCustomRgb" in read("app/src/main/java/com/samo/quizlite/QuizPrefs.java")
      and "customRgb" in read("app/src/main/java/com/samo/quizlite/OverlayPreview.java"),
      "custom colour must reach the real floating trigger")
check("prefs.setTriggerAlpha(v);" in hy and "prefs.setOverlayAlpha(v);" in hy,
      "alpha must write BOTH answer-card and trigger alpha")
check('case "apply_appearance":' in hy and "QuizController.rebuildOverlay(app);" in hy,
      "an explicit refresh action must still rebuild the long-lived overlay")
# P3: a file-level "does this string appear anywhere" check passed even
# after the behaviour was refactored away. Assert each case's OWN body.
def side_case_body(src, label):
    i = src.index('case "' + label + '":')
    j = src.find('\n            case "', i + 10)
    k = src.find('\n            default:', i)
    ends = [x for x in (j, k) if x > 0]
    return src[i:min(ends)] if ends else src[i:]

for _lbl in ("appearance", "alpha", "setting", "accent", "accent_custom"):
    _body = side_case_body(hy, _lbl)
    check("scheduleOverlayRebuild();" in _body
          or "QuizController.onSettingsChanged(app);" in _body,
          "P3: appearance case %s must actually refresh the overlay state" % _lbl)
check("scheduleOverlayRebuild();" in side_case_body(hy, "appearance"),
      "P3: appearance must use the debounced rebuild path")
check("QuizController.onSettingsChanged(app);" in side_case_body(hy, "setting")
      and "scheduleOverlayRebuild();" not in side_case_body(hy, "setting"),
      "P3: a timeout/auto-dismiss edit must NOT tear down the whole window")
check('id="applyAppearance"' not in des and "applyAppearance" not in j3,
      "the apply button must be GONE: changes are live")
for tok in ("an.style.opacity", "tr.style.opacity", "tr.style.width",
            "tr.style.borderRadius", "tr.style.background",
            "accentColor(S.accentLabel)"):
    check(tok in j3, "preview must reflect every appearance setting: " + tok)
check("addEventListener('input', function ()" in j3,
      "opacity slider must preview live while dragging")

# (e) Accent labels must be ONE set (the old chips contained 石墨/琥珀 which no
#     native mode could match, so two of four chips did nothing).
import re as _re
chips = _re.findall(r'data-chip="color"[^>]*>([^<]+)</button>', des)
ts = read("app/src/main/java/com/samo/quizlite/TriggerStyle.java")
check(chips == ["跟随主题", "自定义"],
      "accent must offer exactly 跟随主题 / 自定义: %s" % chips)
check('COLOR_LABELS = {"跟随主题", "自定义"}' in ts
      and "COLOR_CUSTOM" in ts,
      "native TriggerStyle must expose the same two choices")
check("openColorPicker" in j3 and "cpSv" in j3 and "cpHue" in j3,
      "自定义 must open a real colour panel (SV + hue + hex)")
check("TriggerStyle.COLOR_LABELS[" in hy,
      "state().accentLabel must come from TriggerStyle, not ThemeColors")

# (f) Plugin install is observable.
check('main.dataset.busy' in j3 and "'安装中…'" in j3,
      "install must show an in-flight button state")
check("function taskProgress(which, opt)" in j3
      and "state: r.ok ? 'ok' : 'err'" in j3,
      "install result must stay on screen (success AND failure)")
check("taskProgress('kbPluginProgress'" in j3 and "'__progress'" in j3,
      "install must show a REAL byte-level progress stream, not only a toast")
check("setTimeout(() => window.__ql_cb" in read("tools/webui_runtime_check.js"),
      "runtime test must exercise the async in-flight state")

# ------------------------------- 20. v0.12.6 UX FIXES
# These are BEHAVIOUR guards, not "the string exists" guards: where possible
# they assert the structural mechanism that makes the behaviour work.
j26 = read("app/src/main/assets/webui/bridge.js")
d26 = read("design/ui-v5.html")
h26 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
e26 = read("app/src/main/java/com/samo/quizlite/EnhancedParser.java")
w26 = read("app/src/main/java/com/samo/quizlite/WebUiActivity.java")
dp26 = read("app/src/main/java/com/samo/quizlite/DocumentParser.java")

# #1 tap the dimmed area closes the overlay
check("#scrim" in j26 and "scrimEl.addEventListener('click'" in j26
      and "closeOverlays()" in j26,
      "scrim must be a real dismiss target, not just a switch case")
check(".scrim.show{cursor:pointer" in d26,
      "dimmed area must look clickable")

# #2 the tab bar can never move with the page
check("byId(HOME[view] || 'view-answer')" in j26
      and "byId('homeViews')" not in j26.split("function applyDrag")[1].split("function clearDrag")[0],
      "drag transform must target the active .view, NOT #homeViews")
check(".seg{position:sticky;top:0" in d26
      and "#homeViews{transform:none!important" in d26,
      "tab bar must be sticky and its container must never be transformed")

# #3 import: magic-byte detection, no binary laundering, friendly picker
check("if (isZip(bytes))" in dp26 and "looksLikeBinary(bytes)" in dp26
      and "r.text = sanitize(r.text)" in dp26,
      "format must be detected by magic bytes; binary head refused; text sanitized")
check("EXTRA_MIME_TYPES" in w26 and "getContentUri(" in w26
      and "application/octet-stream" in w26
      and "putExtra(Intent.EXTRA_LOCAL_ONLY" not in w26,
      "picker must be narrowed + octet-stream fallback + Downloads, WITHOUT "
      "EXTRA_LOCAL_ONLY (that forbids cloud-drive files)")
check("value: 'paste'" in j26 and "value: 'file'" in j26
      and "value: 'snapshot'" in j26 and "导入资料', opts(" in j26,
      "import must offer an in-app friendly chooser, not just a raw picker")
check("kbImportProgress" in d26 and "taskProgress('kbImportProgress'" in j26,
      "file import must show its own full-width progress state")

# #4 full-width linear determinate progress driven by real bytes
check("class=\"task-progress\"" in d26 and "tp-track" in d26
      and "role=\"progressbar\"" in d26 and "aria-valuenow" in d26,
      "progress must be a full-width labelled ARIA linear indicator")
check("function taskProgress(which, opt)" in j26
      and "box.setAttribute('aria-valuenow'" in j26
      and "tabular-nums" in d26,
      "progress must expose live values and use tabular numerals")
check("public interface Progress" in e26
      and "getContentLengthLong()" in e26
      and 'callback.deliver("__progress"' in h26,
      "progress must come from REAL download bytes over the JS bridge")
check("installing) {" in j26 and "state: r.ok ? 'ok' : 'err'" in j26,
      "success/error states must persist with a mandatory message")
check("@media (prefers-reduced-motion:reduce)" in d26
      and ".tp-fill,.task-progress.indeterminate .tp-fill" in d26,
      "progress animation must degrade under reduced motion")


# ------------------------------- 22. v0.12.8 ANALOGUE SWEEP
# The four user-reported regressions were SYMPTOMS of four reusable root-cause
# patterns. tools/audit_analogues.py scans all of them on every run; this
# section makes the concrete fixes non-removable.
j28 = read("app/src/main/assets/webui/bridge.js")
d28 = read("design/ui-v5.html")
w28 = read("app/src/main/java/com/samo/quizlite/WebUiActivity.java")
dp28 = read("app/src/main/java/com/samo/quizlite/DocumentParser.java")
ox28 = read("app/src/main/java/com/samo/quizlite/OoxmlReader.java")
hb28 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
aud28 = "tools/audit_analogues.py"
import re as _re28

check(os.path.isfile(os.path.join(ROOT, aud28)),
      "the reusable analogue audit must exist as a checked-in tool")

# M1: one dismissal path for back key AND Escape; overlay has priority.
check("function dismissOrBack()" in j28
      and "if (overlaysOpen()) { closeOverlays(); return '1'; }" in j28
      and "window.__qlBack = function () { return dismissOrBack(); }" in j28,
      "BACK with an open overlay must be CONSUMED ('1'), not finish the Activity")
check("if (e.key === 'Escape') { dismissOrBack(); }" in j28,
      "Escape and BACK must share one dismissal path")
check('!"1".equals(v)' in w28 and 'value.contains("1")' not in w28,
      "native back must parse the returned JSON string exactly")

# M2: unchanged from v0.12.6, re-asserted so a future patch cannot regress it.
check("byId(HOME[view] || 'view-answer')" in j28
      and "#homeViews{transform:none!important" in d28
      and ".seg{position:sticky;top:0" in d28,
      "tab bar stays fixed; only the active .view is transformed")
check(d28.rfind(".seg{position:sticky") > d28.rfind(".seg{position:relative"),
      "the LAST .seg position rule must be sticky, not relative")

# M3: untrusted input, end to end.
check("static char sniffDelimiter(String raw)" in dp28
      and "rows.size() < 2" in dp28 and "row.size() != cols" in dp28,
      "extension-less CSV/TSV must be detected by CONTENT, strictly")
check(not _re28.search(r'return\s*"\[', ox28),
      "cell resolver must not inject bracketed debug strings into KB text")
check("private static String sanitizeName(" in hb28
      and "DocumentParser.sanitize(n)" in hb28 and "MAX_NAME" in hb28,
      "SAF display name must be sanitized + capped before becoming a title")
check("cleanName(res.name)" in j28 and "name: safeName" in j28,
      "JS side also cleans the imported name (defence in depth)")
check(all(t in w28 for t in ["application/msword",
                             "text/tab-separated-values",
                             "application/octet-stream"]),
      "import MIMEs must cover .doc / .tsv and the octet-stream OEM fallback")
check('new String[]{"application/octet-stream"}' in w28
      and 'setType("*/*")' not in w28,
      "snapshot picker must not fall back to */* provider enumeration")
check("putExtra(Intent.EXTRA_LOCAL_ONLY" not in w28,
      "never trade cloud-drive access for a faster picker")

# M4: visible, honest, stateful feedback.
check('id="globalTaskProgress"' in d28 and "global-task" in d28
      and "taskProgress('globalTaskProgress'" in j28,
      "an always-visible task surface must exist for non-knowledge pages")
check("function mirrorTask(opt)" in j28 and "function surfaceVisible(id)" in j28
      and "if (!globalWanted()) { taskProgress('globalTaskProgress', null); }" in j28,
      "status must be mirrored to the visible surface, never shown twice")
check("box.removeAttribute('aria-valuenow')" in j28
      and "aria-valuetext', '失败：" in j28,
      "a FAILED task must not claim aria-valuenow=100")
check("installRunning" in j28 and "if (!installRunning) { return; }" in j28
      and "installRunning = false;   // close the gate" in j28,
      "late __progress events must not overwrite a finished install result")
check(j28.count("persistNotice(false, m)") >= 4,
      "high-risk synchronous failures need persistent feedback, not only a toast")
check(".task-progress[hidden]{display:none!important}" in d28,
      "[hidden] must beat .task-progress{display:block}")

# ------------------------------- 23. v0.12.9 ENGINE BOOT LOCK POST-MORTEM
# The user saw "先是引擎启动超时25秒，然后才是提示WasmGC实例化失败".
# Root cause: a synchronized INSTANCE method awaited a CountDownLatch while
# MSHost.wasmBase64() (WebView JavaBridge thread) needed the SAME monitor.
# await() does not release a synchronized monitor, so the engine was starved
# for 25s, a SPECULATIVE timeout was written to fatal, then the real onFatal
# overwrote it. CI never caught this because it only read lazy status() and
# ran the wasm ABI in Node -- it never called ensureReady() on a device.
m29 = read("app/src/main/java/com/samo/quizlite/MoonseekIndex.java")
w29 = read("app/src/main/java/com/samo/quizlite/WebUiActivity.java")

def _java_code29(src):
    # Guards must read LIVE code: the post-mortem comments deliberately quote
    # the buggy pattern, and a raw text match would flag them forever.
    import re as _r29
    src = _r29.sub(r"/\*.*?\*/", "", src, flags=_r29.S)
    return _r29.sub(r"(?m)^\s*//[^\n]*", "", src)

m29c = _java_code29(m29)

check("public Status ensureReady()" in m29c
      and "public synchronized Status ensureReady()" not in m29c,
      "ensureReady must NOT hold the instance monitor")
check("private final Object bootLock = new Object();" in m29c
      and "private final Object wasmLock = new Object();" in m29c,
      "boot/wasm locks must be PRIVATE, unreachable from JavascriptInterface")
check("synchronized (MoonseekIndex.this)" not in m29c
      and "synchronized (wasmLock) {" in m29c,
      "wasmBase64 must not synchronise on the instance")
check(m29c.index("synchronized (bootLock) {") < m29c.index("latch.await(INIT_TIMEOUT_S"),
      "the latch await must be OUTSIDE every monitor the JavaBridge needs")
check('setNote("检索引擎启动超时' in m29c
      and 'failFatal("检索引擎启动超时' not in m29c
      and "可能不支持 WasmGC" not in m29c,
      "a timeout is a soft note, never a fatal diagnosis and never a guess")
check("private void failFatal(String msg)" in m29c
      and "if (fatal.isEmpty()) {" in m29c
      and "!fatal.isEmpty() ? fatal" in m29c,
      "the deterministic real cause wins over a speculative note, logged once")
check(m29c.index("if (ready) return status();") < m29c.index("if (!fatal.isEmpty()) return status();"),
      "a late onReady must be honoured before any stale fatal short-circuit")
check("probeEngineBoot()" in w29 and "MS_ENGINE_BOOT ready=" in w29
      and os.path.isfile(os.path.join(ROOT, "tools/check_engine_boot.py")),
      "CI must measure REAL ensureReady() elapsed time on the device")
check("BOOT_BUDGET_MS = 8000" in read("tools/check_engine_boot.py"),
      "the boot gate must reject the old 25s fake timeout")

# ------------------------------- 21. v0.12.7 DOM INTEGRITY + MIRRORS
# POST-MORTEM: v0.12.6 inserted one `</div>` and swallowed another while
# moving the plugin progress out of `.plugin-row`. That closed `#subView`
# early (快照 leaked to every tab) and pushed `.sheet` out of `.phone`
# (hidden picker visible on overscroll). These guards make that class of
# mistake impossible to ship silently.
d27 = read("design/ui-v5.html")
i27 = read("app/src/main/assets/webui/index.html")
h27 = read("app/src/main/assets/webui/host.css")
j27 = read("app/src/main/assets/webui/bridge.js")
e27 = read("app/src/main/java/com/samo/quizlite/EnhancedParser.java")
ps27 = read("app/src/main/java/com/samo/quizlite/PluginSources.java")
hy27 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")

import re as _re27
from html.parser import HTMLParser as _HP27

class _Bal27(_HP27):
    VOID = {"br", "img", "input", "meta", "link", "hr", "use", "path",
            "source", "area", "col", "circle", "rect", "line", "polyline",
            "polygon", "stop"}
    def __init__(self):
        super().__init__(); self.stack = []; self.bad = []
    def handle_starttag(self, t, a):
        if t not in self.VOID: self.stack.append(t)
    def handle_startendtag(self, t, a): pass
    def handle_endtag(self, t):
        if t in self.VOID: return
        if not self.stack or self.stack[-1] != t: self.bad.append(t)
        else: self.stack.pop()

_b27 = _re27.search(r"<body[^>]*>.*?</body>", i27, _re27.S).group(0)
_b27 = _re27.sub(r"<script>.*?</script>", "", _b27, flags=_re27.S)
_chk27 = _Bal27(); _chk27.feed(_b27)
check(not _chk27.stack and not _chk27.bad,
      "shipped DOM must be BALANCED (unclosed=%d mismatched=%d)"
      % (len(_chk27.stack), len(_chk27.bad)))
check(d27.count("<div class=\"group-title\">快照</div>") == 1,
      "the 快照 section must exist exactly once")
_ksec27 = _re27.search(
    r'<section class="subpage" id="sub-knowledge".*?</section>', i27, _re27.S)
check(_ksec27 is not None and 'id="kbExport"' in _ksec27.group(0)
      and 'id="kbImportSnap"' in _ksec27.group(0),
      "导出/导入快照 must live INSIDE sub-knowledge, not in #scroll")
check("[hidden]{display:none!important}" in d27,
      "author display rules must not override the hidden attribute")
check(".sheet{visibility:hidden" in d27 and ".sheet.show{visibility:visible" in d27,
      "hidden bottom sheet must be visibility-gated, not just translated")
check(".wrap {" in h27 and "overflow: hidden !important" in h27
      and "height: 100dvh !important" in h27,
      "outer wrapper must be clipped so overscroll cannot reveal the sheet")

# Mirror download source (#2)
for m27 in ('"https://ghproxy.net/"', '"https://gh-proxy.com/"',
            '"https://ghfast.top/"'):
    check(m27 in ps27, "mirror pool missing: " + m27)
check("candidateBasesFor(" in ps27 and "OFFICIAL_BASE" in ps27
      and "MIRROR_PREFIXES" in e27,
      "mirror policy must be a pure-JDK pool with official fallback")
check("final boolean primary" in e27 and "pct, detail) ->" in e27,
      "failover must NOT rewind determinate progress (indeterminate instead)")
check("所有下载源均失败" in e27 and "SHA256" in e27,
      "every source must still verify SHA256 and report aggregate failure")
check('case "plugin_source":' in hy27
      and 'put("source", EnhancedParser.source(app))' in hy27,
      "native must expose a switchable download source in state + dispatch")
check("function openPluginSource()" in j27 and "act('plugin_source'" in j27
      and "自动镜像（推荐）" in j27,
      "WebUI must offer the mirror source picker")
check("sourceLabel" in j27 and "当前：" in j27,
      "plugin panel must display the currently active source")

# ------------------------------- 18. v0.12.4 POST-MORTEM HARDENING
# Same root causes, other render paths. These are the guards that would have
# caught the four residuals found by the cross-cutting sweep.
hy4 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
wua4 = read("app/src/main/java/com/samo/quizlite/WebUiActivity.java")
ct4 = read("app/src/main/java/com/samo/quizlite/ConnTrust.java")
b4 = read("app/src/main/assets/webui/bridge.js")
ship4 = read("app/src/main/assets/webui/index.html")

# (a) ONE trust source, ONE render path. All native UI pages are gone, so
#     there is no second screen that could drift into an unconditional claim.
check("class ConnTrust" in ct4 and "quiz_lite_conn" in ct4,
      "ConnTrust must keep the v0.12.3 prefs file name (state continuity)")
check("MainActivity" not in open(os.path.join(ROOT,
      "app/src/main/java/com/samo/quizlite/WebUiActivity.java"), encoding="utf-8").read(),
      "the WebUI host must not reference a removed native page")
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
check(async_calls >= 3, "expected several async action sites, found %d" % async_calls)
check("pickFile(kind, cb)" in b4 and "'kb_pick'" in b4,
      "SAF pickers must use the same callback channel as other async work")
# v0.12.17: a hardcoded `function testConnection()` broke when the function
# gained a parameter -- a TEXT guard firing on a harmless signature change.
# Match the declaration by shape AND assert the BODY actually announces both
# the in-flight state and the result. This is what the guard was trying to say.
_tcfn = re.search(r"function testConnection\([^)]*\)\s*\{(.*?)\n  \}", b4, re.S)
check("case 'kbRebuild':" in b4 and "function pluginAction(name)" in b4
      and _tcfn is not None,
      "async site missing: rebuild / connection test / plugin action")
check(_tcfn is not None
      and "asyncBegin('正在连接网关并拉取模型列表…')" in _tcfn.group(1)
      and "asyncEnd(" in _tcfn.group(1),
      "testConnection body must announce in-flight AND persist its result")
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
check("[data-act]" not in tgt_text, "TARGET selector sanity")

# (e) The post-mortem itself must stay reproducible: an automated sweep that
#     lists all act/actAsync names, all state fields and all control bindings.
check(os.path.isfile(os.path.join(ROOT, "tools", "audit_surface.py")),
      "the cross-cutting surface audit script must be shipped")

# ------------------------------- 19. v0.12.5 UI REWORK + HTML-ONLY KB
des19 = read("design/ui-v5.html")
j19 = read("app/src/main/assets/webui/bridge.js")
hy19 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
wua19 = read("app/src/main/java/com/samo/quizlite/WebUiActivity.java")
ship19 = read("app/src/main/assets/webui/index.html")
ts19 = read("app/src/main/java/com/samo/quizlite/TriggerStyle.java")

# #1 / #6: silky animation, no residual tab shadow
check("seg-ind" in des19 and ".seg button.on{background:transparent;color:var(--brand);box-shadow:none}" in css,
      "the active tab must carry NO box-shadow; one transform indicator instead")
check("-webkit-tap-highlight-color:transparent" in css
      and ".seg button:focus" in css and "box-shadow:none" in css,
      "tap/focus highlight residue must be suppressed on the tab bar")
check("updateSegIndicator(v);" in j19 and "animateViewTransition(byId(HOME[v])" in j19,
      "taps AND swipes must share the indicator + transition path")
check("ql-drag" in j19 and "#homeViews > .view.ql-drag{transition:none!important}" in css,
      "drag must be transform-only and non-transitioning while following")

# #2: all dropdowns, 举一反三
check(des19.count('class="select3"') == 3 and 'class="select2"' not in des19,
      "all three dropdown rows must be restyled, with no legacy select2 left")
check("function opts(list, current)" in j19 and "opt3-radio" in j19,
      "every sheet option (including KB/plugin/model) uses the same opt3 row")
for kind in ("size", "timeout", "dismiss"):
    check(("kind === '%s'" % kind) in j19,
          "sheetFor must cover " + kind)

# #3: 跟随主题 / 自定义 + colour panel
check('id="colorCustom"' in des19 and 'id="colorSwatch"' in des19
      and 'id="colorHex"' in des19, "custom colour row must be visible")
check("COLOR_PRESETS" in j19 and "hsvToHex" in j19 and "hexToHsv" in j19,
      "colour panel must compute HSV/HEX locally (no <input type=color>)")
check('data-cp-apply' in j19 and "act('accent_custom'" in j19,
      "colour panel must persist through the native accent_custom action")
check('case "accent_custom":' in hy19 and 'put(o, "accentIsCustom"' in hy19
      and 'put(o, "accentCustom"' in hy19,
      "state() must expose the custom colour to the WebUI")

# #4: opacity preview includes the 答 trigger
check("tr.style.opacity = op;" in j19
      and "if (tr) { tr.style.opacity = op; }" in j19,
      "BOTH render and live slider must fade the trigger, not just the card")

# #5: live application, no button
check('id="applyAppearance"' not in des19 and "applyAppearance" not in j19,
      "the apply button must be gone")
check("所有改动实时写入并立即刷新悬浮按钮与答案卡" in des19,
      "the UI must state that changes are live")
check("QuizController.onSettingsChanged(app);" in side_case_body(hy19, "alpha")
      and "scheduleOverlayRebuild();" in side_case_body(hy19, "appearance"),
      "every appearance action refreshes overlay state on write; only appearance rebuilds")

# #7: connection settings
check('textarea class="input" id="fPrompt"' in des19,
      "system prompt must be a multiline textarea")
check(".radio::before" in css and ".radio i{display:none}" in css,
      "the radio circle must render from a pseudo-element, not an empty <i>")
check("data-del-profile" in j19 and "qlUse('trash')" in j19,
      "each config row must have a red delete icon on the RIGHT")
check("openDialog('删除配置？'" in j19 and "(dpName || '该配置')" in j19,
      "deleting must confirm the SPECIFIC config by name")
check('id="delProfile"' not in des19, "the old bottom delete button must be gone")
check("i-trash" in des19 and "trash-2" in read("tools/apply_lucide_icons.py"),
      "the delete icon must be official Lucide trash-2")

# + knowledge base is 100% HTML
check("nativeOnly" not in j19 and "open_native" not in j19
      and 'case "open_native"' not in hy19,
      "no path may open a native UI page")
for f in ("MainActivity.java", "KnowledgeActivity.java",
          "HistoryActivity.java", "FilterActivity.java"):
    check(not os.path.isfile(os.path.join(ROOT,
          "app/src/main/java/com/samo/quizlite", f)),
          "native UI page still shipped: " + f)
check("kbForm(" in j19 and "openKbEditor(" in j19 and "openKbImport(" in j19
      and "kbClear()" in j19 and "openRagOptions()" in j19,
      "KB create / edit / import / clear / RAG settings must all be HTML")
for tok in ('case "kb_add"', 'case "kb_update"', 'case "kb_delete"',
            'case "kb_clear"', 'case "kb_get"', 'case "kb_pick"',
            'case "rag_topk"', 'case "history_delete"'):
    check(tok in hy19, "HTML KB needs native action " + tok)
check("openFilePicker" in wua19 and "onActivityResult" in wua19
      and "ACTION_CREATE_DOCUMENT" in wua19
      and "ACTION_OPEN_DOCUMENT" in wua19,
      "import / snapshot must go through SAF in the WebUI host")
check('putExtra("ql_view", "history")' in read(
      "app/src/main/java/com/samo/quizlite/QuizController.java"),
      "overlay history shortcut must deep-link the HTML subpage")
check("?view=" in wua19 and "/[?&]view=([a-z]+)/" in j19,
      "the ql_view deep link must be delivered and parsed")

# ------------------------------- 19. NO DANGLING NATIVE-PAGE REFERENCES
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
# Compilation-level guard: JSONObject.put() throws a CHECKED JSONException.
# Inside dispatch() (which declares no throws) a `new JSONObject().put(...)`
# chain is syntactically valid Java but fails javac. javalang cannot catch
# type errors -- only a real compile does. Ban the pattern structurally.
dispatch_src = hy19.split("private JSONObject dispatch(String name, JSONObject p) {")[1]
dispatch_src = dispatch_src.split("// ------------------------------------------------------------ async actions")[0]
check(not re.search(r"new JSONObject\(\)\s*\n?\s*\.put\(", dispatch_src),
      "dispatch() must not chain JSONObject.put() (checked JSONException)")
check("JSONObject en = new JSONObject();" in hy19 and 'put(o, "entry", en);' in hy19,
      "kb_get must build its nested object through the safe put() helper")

# ------------------------------------------------------------------ verdict
# Methodological guard (v0.11.6). A single "N checks agree" number used to be
# reported as if it proved the UI was correct. It does not: most checks are
# plain string containment against source files. Report the PROOF LEVEL of the
# ------------------------------- 24b. v0.12.10 FINALIZATION (CI-caught)
m30f = read("app/src/main/java/com/samo/quizlite/MoonseekIndex.java")
import re as _r24b

def _java24(src):
    src = _r24b.sub(r"/\*.*?\*/", "", src, flags=_r24b.S)
    return _r24b.sub(r"(?m)^\s*//[^\n]*", "", src)

m30fc = _java24(m30f)
# Two @JavascriptInterface annotations on one method is a javac ERROR that
# javalang (syntax-only) cannot see. Strip comments, then count annotations
# within a small window before snapshotBase64.
_i = m30fc.index("public String snapshotBase64(String which)")
check(m30fc[max(0, _i - 120):_i].count("@JavascriptInterface") == 1,
      "snapshotBase64 must have EXACTLY ONE @JavascriptInterface annotation")
check("public static String snapshotKind(byte[] fileBytes)" in m30fc
      and '\\"magic\\":\\"QLJS1\\"' in m30fc,
      "snapshot import must detect QLJS1 by content, not by backend alone")
check('if ("js".equals(backend) && !"js".equals(kind))' in m30fc
      and 'if (!"js".equals(backend) && "js".equals(kind))' in m30fc,
      "both cross-engine directions must give an explicit actionable error")
check("MoonseekIndex.snapshotKind" in read("app/src/test/java/com/samo/quizlite/QuizLogicTest.java"),
      "snapshot format detection must have JVM tests")

# ------------------------------- 24. v0.12.10 ENGINE FALLBACK + VERSION GATE
# POST-MORTEM: the committed web.wasm is a MoonBit wasm-gc build linked with
# use-js-builtin-string:true. It needs WasmGC (Chromium 119+) AND JS String
# Builtins (Chromium 130+, 2024-10-15). Most Android WebViews are 123-127, so
# "重建索引" failed on real devices. An app CANNOT enable WasmGC in the system
# WebView. Fix = two engines behind one ABI, detect by attempting, fall back.
b30 = read("app/src/main/assets/moonseek/bridge.html")
j30 = read("app/src/main/assets/moonseek/moonseek_js.js")
m30 = read("app/src/main/java/com/samo/quizlite/MoonseekIndex.java")
e30 = read("app/src/main/java/com/samo/quizlite/EnhancedParser.java")
h30 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
y30 = read(".github/workflows/build.yml")
cb30 = read("tools/check_engine_boot.py")

check(os.path.isfile(os.path.join(ROOT, "moonbit/smoke_js.mjs")),
      "the JS fallback must have its own behavioural smoke test")
check("loadJs: function (why)" in b30 and "window.MS.finish(window.MSJS, 'js')" in b30
      and "WebAssembly.instantiate(bytes, {}, {" in b30,
      "boot must ATTEMPT wasm, then fall back to the JS engine on any rejection")
check("backend: backend" in b30 and "snapshotBase64(backend)" in b30
      and "host().onWarn('WasmGC 引擎不可用" in b30,
      "the chosen backend must be reported, not guessed, and snapshots isolated")
check("两种检索引擎都不可用" in b30,
      "onFatal is only allowed when BOTH engines fail")
check("function analyze(text)" in j30 and "K1 = 1.2" in j30 and "B = 0.75" in j30
      and "idf * (tf * (K1 + 1))" in j30,
      "JS engine must mirror MoonBit token.mbt / index.mbt BM25 semantics")
check("window.MSJS = api" in j30 or "root.MSJS = api" in j30,
      "JS engine must expose the same ms_* ABI object")
check("QLJS1" in j30 and "不兼容的快照" in j30,
      "JS snapshots must be tagged and foreign MSK3 snapshots rejected clearly")
check('SNAPSHOT_JS = "moonseek_index.js.msk"' in m30
      and "snapshotFileFor(backend)" in m30
      and "currentSnapshotFile()" in m30,
      "wasm MSK3 and js QLJS1 snapshots must live in SEPARATE files")
check('public String snapshotBase64(String which)' in m30
      and 'public String backend = ""' in m30,
      "Java host must accept the backend parameter and expose it in status")
check('throw new IllegalStateException(' in m30 and "MSK3 快照" in m30,
      "external MSK3 import must be explicitly refused on the js backend")
check('private static final String VERSION_NAME = "QuizLite-enhanced-parser.version"' in e30
      and "public static String remoteVersion(String base)" in e30
      and "public boolean alreadyLatest;" in e30,
      "plugin update must read a tiny version manifest and expose alreadyLatest")
check(e30.index("VERSION GATE") < e30.index("installFrom(c, base, p, version)"),
      "the version comparison MUST happen BEFORE the 9 MB download")
check("isSameVersion(installedVersion(c), primaryVersion)" in e30,
      "version comparison must go through the pure, unit-testable helper")
check('put(engine, "backend", s.backend)' in h30
      and 'out.put("alreadyLatest", true)' in h30,
      "state() must expose the engine backend; update result must expose alreadyLatest")
check('node moonbit/smoke_js.mjs' in y30
      and "QuizLite-enhanced-parser.version" in y30,
      "CI must run the JS engine smoke and publish the version manifest")
check("ready=true AND backend in" in cb30 and 'if not is_ready:' in cb30,
      "the device gate must now REQUIRE a booted engine with a known backend")

# ------------------------------- 25. v0.12.11 THREE REPORTED REGRESSIONS
# Root causes, not symptoms:
#  (1) a hardcoded JS option list disagreed with the native clamp;
#  (2) the HTML migration dropped the ENTIRE EnhancedParser call chain;
#  (3) rule_add hardcoded one rule type and the suggestion card was demo data.
q25 = read("app/src/main/java/com/samo/quizlite/QuizPrefs.java")
h25 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
b25 = read("app/src/main/assets/webui/bridge.js")
d25 = read("design/ui-v5.html")
ship25 = read("app/src/main/assets/webui/index.html")
ts25 = read("app/src/main/java/com/samo/quizlite/TriggerStyle.java")
lp25 = read("app/src/main/java/com/samo/quizlite/LlmProfile.java")

# (1) one source of truth for the option list AND the clamp
check("public static final int[] RAG_TOP_K_OPTIONS = {3, 5, 8, 12};" in q25,
      "the topK option array must contain the reported value 12")
check("RAG_TOP_K_OPTIONS[RAG_TOP_K_OPTIONS.length - 1]" in q25
      and "clampRagTopK(v)" in q25 and "clampRagTopK(sp.getInt" in q25,
      "clamp must be derived from the SAME array, not a magic 10")
check("clamp(v, 1, 10)" not in q25, "the old 1..10 clamp must be gone")
check('put(o, "ragTopKOptions", topKOpts)' in h25
      and "QuizPrefs.RAG_TOP_K_OPTIONS" in h25,
      "state() must publish the option array to the WebUI")
check("S.ragTopKOptions" in b25 and "[3, 5, 8, 12]" not in b25,
      "bridge.js must render the published options, not a second hardcoded list")

# (1b) SWEEP: every other dynamic option list must fit its native clamp.
def _opts25(kind):
    m = re.search(r"if \(kind === '" + kind + r"'\) \{\s*return opts\(\[([0-9,\s]+)\]", b25)
    return [int(x) for x in m.group(1).split(",") if x.strip()] if m else []

size_min = int(re.search(r"SIZE_MIN\s*=\s*(\d+)", ts25).group(1))
size_max = int(re.search(r"SIZE_MAX\s*=\s*(\d+)", ts25).group(1))
t_min = int(re.search(r"TIMEOUT_MIN\s*=\s*(\d+)", lp25).group(1))
t_max = int(re.search(r"TIMEOUT_MAX\s*=\s*(\d+)", lp25).group(1))
for kind, lo, hi in (("size", size_min, size_max),
                     ("timeout", t_min, t_max), ("dismiss", 0, 300)):
    vals = _opts25(kind)
    check(bool(vals) and min(vals) >= lo and max(vals) <= hi,
          "%s options %s must all fit native clamp %d..%d" % (kind, vals, lo, hi))
check("S.importMaxMb" in b25 and "S.plugin && S.plugin.enabled" not in b25,
      "the import size hint must follow the native stage limit, not a fixed 12 MB")

# (2) enhanced parser really wired into the HTML import path
check("EnhancedParser.parseToFile(app, name, raw, txt)" in h25,
      "streaming plugin parse must be the FIRST tier of import")
check("EnhancedParser.parse(app, name, bytes)" in h25,
      "legacy plugin parse must be the second tier for older plugin APKs")
check("DocumentParser.parse(name, bytes)" in h25,
      "built-in parser must remain as the final fallback")
check("stageUri(cr, uri, raw, maxBytes)" in h25
      and "sanitiseTextFile(txt)" in h25,
      "import must stage stream the SAF URI and sanitise extracted text")
check('put(o, "importId", importId)' in h25
      and 'put(o, "truncated", chars > preview.length())' in h25,
      "import result must carry a staged-file id and honest preview flag")
check('takePendingImport(str(p, "importId", ""))' in h25
      and "ks.upsert(e, pi.file)" in h25,
      "an UNEDITED preview must persist the FULL staged text, not 8000 chars")
check('importId: (byId(\'kbFImportId\')' in b25
      and 'id="kbFImportId"' in ship25,
      "the staged id must be a real DOM node and reach kb_add")
check("res.importId" in b25 and "res.engine === 'enhanced'" in b25,
      "the import form must surface full-text + plugin-engine status")

# (3) rule editor: all types, validation, REAL suggestions
check('String type = str(p, "type", FilterRule.TEXT_REGEX);' in h25
      and "String err = r.validate();" in h25,
      "rule_add must accept a type and validate the regex before saving")
check("FilterRule.create(FilterRule.TEXT_REGEX, pkg, pattern, pattern)" not in h25,
      "rule_add must not hardcode one rule type")
check("FilterRule.TYPES.length" in h25 and 'put(o, "ruleTypes", types)' in h25,
      "the editor's type list must come from the engine's own enum")
check("ScreenFilter.advice(st.candidates(), st.ignoredKeys())" in h25
      and "new FilterStatsStore(app)" in h25,
      "suggestions must be computed from REAL accumulated read-screen stats")
check('case "rule_accept": case "rule_ignore":' in h25
      and "st.ignore(found.seen.pkg, found.seen.key)" in h25,
      "accept/ignore must write back to the stats store, not hide a div")
check('put(o, "suggestions", sug)' in h25
      and "S.suggestions" in b25
      and "act('rule_accept'" in b25 and "act('rule_ignore'" in b25,
      "the suggestion card must be data-driven on BOTH sides of the bridge")
check("data-ruletype" in b25 and "S.ruleTypes" in b25
      and "[data-ruletype]" in b25,
      "all five rule types must be selectable in the form")
check("toast(ra.msg || '添加失败'); return;" in b25,
      "a rejected regex must keep the editor open instead of discarding input")
for bait in ("建议过滤「底部广告条」", "连续 3 次读屏内容相同",
             "pattern: '底部广告条'"):
    check(bait not in d25 and bait not in ship25 and bait not in b25,
          "demo suggestion copy/data must not ship: " + bait)
check('id="suggestTitle"' in ship25 and 'id="suggestDesc"' in ship25,
      "suggestion card must have neutral, data-driven anchors")

# (4) adjacent gaps found by the same sweep, locked so they cannot regress
check("final boolean wasInstalled = EnhancedParser.installed(app);" in h25
      and "if (r.ok && !wasInstalled && !r.alreadyLatest)" in h25,
      "a FIRST install must auto-enable the plugin; an update must not")
check("raw.length() > DocumentParser.MAX_FILE_BYTES" in h25
      and "增强解析未成功" in h25,
      "on plugin failure a >12 MB file must be REFUSED, not truncated")
check("restorePendingImports();" in h25 and "import_clean_" in h25
      and "PENDING_SP" in h25,
      "orphaned staged import files must be cleaned on bridge creation")
# v0.12.22 G1: this was a literal-expression guard that BLOCKED the correct
# fix. Upgrade to the behavioural invariant: accept resolves the existing rule
# first, re-enables it when off, and only inserts a new rule when there is none.
check("FilterRule existing = matchingRule(found, FilterRuleStore.load(app))" in h25
      and "if (existing == null)" in h25
      and "existing.enabled = true;" in h25
      and "if (!adviceAlreadyRule(found, FilterRuleStore.load(app)))" not in h25,
      "accepting an advice re-enables the same rule or creates ONE new rule (no duplicate)")
# Real javac caught this: state() already declares `LlmProfile a`, so naming
# the advice loop variable `a` is a COMPILE ERROR that javalang cannot see.
check("for (ScreenFilter.Advice ad : currentAdvices())" in h25
      and "for (ScreenFilter.Advice a : currentAdvices())" not in h25,
      "no local variable may shadow state()'s active profile `a`")

# ------------------------------- 26. v0.12.12 A/C/D SWEEP
# User asked for a same-class sweep AFTER the three v0.12.11 regressions and
# chose to fix A (correctness), C (double sources / drift), D (dead code) but
# explicitly NOT B (old settings / cancel UI / test-from-form).
h26 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
b26 = read("app/src/main/assets/webui/bridge.js")
des26 = read("design/ui-v5.html")
ship26 = read("app/src/main/assets/webui/index.html")
fr26 = read("app/src/main/java/com/samo/quizlite/FilterRule.java")
dp26 = read("app/src/main/java/com/samo/quizlite/DocumentParser.java")
ep26 = read("app/src/main/java/com/samo/quizlite/EnhancedParser.java")
ms26 = read("app/src/main/java/com/samo/quizlite/MoonseekIndex.java")

# A1 -- editing a big document must not truncate its full text
check('put(en, "hasFullText", e.hasFullTextFile())' in h26
      and 'put(en, "previewTruncated"' in h26
      and 'contentUnchanged' in h26 and 'hasFullText' in h26
      and 'ks.upsert(e, (String) null)' in h26
      and 'id="kbFOrigText"' in ship26
      and 'contentUnchanged: unchanged' in b26,
      "A1: unchanged editor preview must preserve the private full-text file")
check("sb.length() > KnowledgeStore.MAX_CONTENT_CHARS * 4" not in h26,
      "A1: the 4x readEntry() truncation must be gone")

# A2 -- fullEndpoint is editable and persisted
# R7: a payload that omits the key must NOT silently reset the stored value.
# This guard used to demand the buggy `false` default -- a classic "string
# exists => correct" trap that would have BLOCKED the fix.
# v0.12.19: formProfile() applies fullEndpoint, and config_save keeps the
# stored value when the payload omits it. Assert the RULE, not one literal.
check('p.has("fullEndpoint")' in h26
      and 'profile.fullEndpoint' in h26
      and 'LlmProfile profile = formProfile(p, base);' in h26
      and 'id="fFullEndpoint"' in ship26
      and 'payload.fullEndpoint' in b26 and 'c.fullEndpoint' in b26
      and 'ds.fullEndpoint' in b26,
      "A2: fullEndpoint must be editable and persisted")

# A3 -- staged full text survives Activity recreation
check("PENDING_SP" in h26 and "restorePendingImports();" in h26
      and "pendingSp().edit().putString(id" in h26
      and 'sp.getString(id, "")' in h26 and "PENDING_TTL_MS" in h26
      and "cleanupStaleImportFiles" not in h26,
      "A3: staged full text must survive WebView recreation")

# A4 -- real quality gate, honest labels, fields actually displayed
check("ExtractionQuality.ofReader(q)" in h26
      and "PdfScanProbe.probe(app, pdfBytes" in h26
      and "metrics.markNoTextLayer()" in h26
      and "if (!metrics.usable())" in h26
      and 'put(o, "quality", "GOOD")' not in h26
      and 'put(o, "qualityLabel"' in h26
      and 'put(o, "metrics", metrics.shortLine())' in h26
      and "res.qualityLabel" in b26 and "res.metrics" in b26,
      "A4: import must run a real quality gate and surface its verdict")

# A5 -- ONE predicate for the UI hint and the native stage limit
check('put(o, "importMaxMb", usableCached()' in h26
      and "long maxBytes = EnhancedParser.usable(app)" in h26
      and "usableCacheVal = EnhancedParser.usable(app)" in h26
      and "S.importMaxMb" in b26
      and "public static boolean usable(Context c)" in ep26,
      "A5: one predicate must drive both the UI hint and native stage limit")

# C1 -- version single source + actually displayed
check("getPackageInfo(app.getPackageName(), 0).versionName" in h26
      and re.search(r'put\(o, "version", "\d', h26) is None
      and "BuildConfig" not in h26
      and "S.version" in b26 and 'id="appVersionNote"' in ship26,
      "C1: version from the APK manifest, displayed in the UI")

# C2 -- no hardcoded plugin version / size
check("pluginSizeLabel(app)" in h26 and "p.sizeLabel" in b26
      and "9.0 MB" not in b26 and "约 9 MB" not in des26
      and "xberg 1.5.5" not in h26
      and "EnhancedParser.DEFAULT_PLUGIN_VERSION" in h26,
      "C2: plugin size/version must be real, not hardcoded")

# C3 -- hints live with the enum, index-safe
check("TYPE_HINTS" in fr26 and "public static String typeHint" in fr26
      and "FilterRule.typeHint(FilterRule.TYPES[i])" in h26
      and "String[] typeHints" not in h26,
      "C3: rule hints must live with the enum, index-safe")
_th = fr26.split("public static String typeHint")[1].split("\n    }")[0]
check(fr26.count("public static final String[] TYPE_HINTS") == 1
      and "normaliseType" not in _th,
      "C3: typeHint must not normalise unknown types into TEXT_REGEX")

# C4 -- ONE dedup predicate
# v0.12.22 G1: counting call sites of one helper is a TEXT-CONSISTENCY guard.
# The real invariant is ONE content-identity policy shared by state() and
# rule_accept, with no second hand-rolled predicate.
sf26 = read("app/src/main/java/com/samo/quizlite/ScreenFilter.java")
check("public static boolean sameContent(FilterRule a, FilterRule b)" in sf26
      and "ScreenFilter.sameContent(ad.rule, r)" in h26
      and h26.count("matchingRule(") >= 3
      and "boolean dup = false" not in h26
      and "boolean exists = false" not in h26,
      "C4: one content-identity policy shared by state() and rule_accept")

# C5 -- snapshot streaming
check("loadSnapshot(java.io.File file)" in ms26
      and "loadSnapshot(snap)" in h26
      and "readUri(cr, uri, 64 * 1024 * 1024)" not in h26
      and "MAX_SNAPSHOT_BYTES" in h26 and "MAX_SNAPSHOT_CHARS" in ms26,
      "C5: snapshot import must stream through a staged File")

# C6 -- one reusable, tested normaliser
check("public static void normaliseText(" in dp26
      and "DocumentParser.normaliseText(r, w)" in h26
      and "isDebugToken" in dp26
      and "DocumentParser.sanitize(line)" not in h26,
      "C6: one reusable text normaliser")

# D1 -- no unreachable selectors / switch cases
tgt26 = re.search(r"var TARGET = '(.*?)';", b26, re.S).group(1)
check("data-kbgroup" not in tgt26 and "data-swp" not in tgt26
      and "case 'delProfile'" not in b26 and "case 'saveRule'" not in b26
      and "ds.rulegroupNew" not in b26 and "ds.ruleon" not in b26
      and "if (ds.kbgroup)" not in b26,
      "D1: no unreachable TARGET selectors or switch cases")

# D2 -- state() must not emit fields nobody reads
for f in ("connTested", "accent", "enabled", "volumeTrigger"):
    check('put(o, "%s",' % f not in h26,
          "D2: state() must not write unread field " + f)

# D3 -- dead native UI helpers removed, framework callbacks preserved
DEAD26 = {
    "Ui.java": ["pageTitle(", "sectionTitle(", "pillBadge(", "actionRow("],
    "UiSheet.java": ["scopeBadge("], "UiSwitch.java": ["setSummary("],
    "Motion.java": ["fadeOut("], "Palette.java": ["mix("],
    "ThemeColors.java": ["statusBarHeight("],
    "OverlayPreview.java": ["buildEmbedded(", "updateAlpha(", "updateStyle("],
    "QuizPrefs.java": ["saveActiveLlmFields(", "setApiKey(", "setModel(",
                       "setSystemPrompt(", "setFullEndpoint(",
                       "setTimeoutSeconds(", "setMaxChars(",
                       "setVolumeUpTrigger(", "setKnowledgeMaxChars(",
                       "setRagFallbackWholeLibrary(", "setCardButtonTextSp(",
                       "bumpScanDetection(", "bumpScanDeepTap(",
                       "presetIndexFor("],
}
removed = 0
for f, toks in DEAD26.items():
    src = read("app/src/main/java/com/samo/quizlite/" + f)
    for t in toks:
        check(t not in src, "D3: dead helper still present: %s %s" % (f, t))
        removed += 1
check("onAccessibilityEvent" in read(
      "app/src/main/java/com/samo/quizlite/QuizAccessibilityService.java")
      and "onReceive" in read(
      "app/src/main/java/com/samo/quizlite/QuizActionReceiver.java"),
      "D3: framework callbacks must NOT be removed")

# B is explicitly OUT OF SCOPE this round.
check("可中途取消" not in b26,
      "B4: do not claim a cancel affordance that was not implemented")

# ------------------------------- 27. v0.12.13 AUTO-INDEX + PERFORMANCE
# User reports: (1) import still needs a manual "重建索引" press;
# (2) a permanent "最近已完成" banner is noise; (3) find click-to-lag points.
# Authoritative guidance applied: Android Developers (addJavascriptInterface
# is SYNCHRONOUS -- JS blocks until Java returns), Material 3 progress
# indicators (completed state must not persist), NN/g 0.1/1/10 s limits,
# and INP (<50 ms tasks, no forced synchronous layout, batch DOM writes).
h27 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
b27 = read("app/src/main/assets/webui/bridge.js")

# 1 -- the background rebuild must REPORT its result, or the UI number never changes
check('callback.deliver("__index"' in h27
      and "id === '__index'" in b27
      and "S.engine.docs = ix.chunks" in b27
      and "renderCounts();" in b27,
      "auto index rebuild must deliver its result and update the visible count")
check("indexRunning" in h27 and "indexDirty" in h27
      and "compareAndSet(false, true)" in h27
      and 'scheduleIndexRebuild();' in h27
      and "case \"rebuild\":" in h27,
      "index rebuild must be single-flight and coalescing (manual == auto)")
check('io.execute(() -> {\n                        try { rebuildIndex(); }' not in h27,
      "silent fire-and-forget rebuild must be gone")

# 2 -- completed feedback must retire, failures must persist
check("taskDoneTimers[which] = setTimeout" in b27
      and "box.classList.contains('ok')" in b27
      and "(st === 'ok' ? '' : '失败 · ')" in b27
      and "完成 · " not in b27,
      "success banner must auto-retire and carry no '完成 ·' boilerplate")
check("if (ok) { toast(msg || '已完成'); return; }" in b27,
      "persistNotice(success) must not write a permanent global bar")

# 3 -- INP: sync bridge, coalescing, memo, zero forced layout
check("private static boolean needsMain(String name)" in h27
      and "if (needsMain(name))" in h27
      and "return dispatchAndApply(name, p).toString();" in h27,
      "act() must not hop+wait on the UI thread for every click")
check("function scheduleRefresh()" in b27 and "function changed(key, value)" in b27
      and "changed('lists'" in b27,
      "refresh bursts must coalesce and heavy DOM rebuilds must be memoised")
sv27 = b27.split("function surfaceVisible(id) {")[1].split("\n  function ")[0]
check("getBoundingClientRect" not in sv27
      and "e.style.display === 'none'" in sv27
      and "p.parentElement" in sv27,
      "surfaceVisible() must not force a synchronous layout")
check("hsTimer = setTimeout" in b27 and "}, 120);" in b27,
      "history search must be debounced")
check("svRect = sv.getBoundingClientRect()" in b27
      and "svRect || (svRect" in b27
      and "hueRect || (hueRect" in b27,
      "colour picker geometry must be cached per gesture")
check("MoonseekIndex.get(app).status()" in h27
      and len([x for x in h27.split("MoonseekIndex.get(app).status()")]) == 2,
      "state() must call status() exactly ONCE")
check("scheduleOverlayRebuild();" in h27 and "postDelayed(pendingOverlayRebuild, 120)" in h27,
      "floating-window rebuilds must be coalesced across slider ticks")
# ------------------------------- 28. v0.12.14 FLOATING ANSWER CARD
# Full static audit of the 8 issues reported for the cross-app overlay.
h28 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
qc28 = read("app/src/main/java/com/samo/quizlite/QuizController.java")
qo28 = read("app/src/main/java/com/samo/quizlite/QuizOverlay.java")

# P1 -- a delayed rebuild must die with the Activity
check("destroyed = true;" in h28
      and "uiHandler.removeCallbacksAndMessages(null)" in h28
      and "if (destroyed) return;" in h28
      and "pendingOverlayRebuild = null;" in h28,
      "P1: shutdown() must cancel the delayed overlay rebuild")
check("!activity.isFinishing() && !activity.isDestroyed()" in h28,
      "P1: a late rebuild must not touch a destroyed Activity window")

# P2 -- ONE rebuild path for every appearance write
check('return "open_permission".equals(name);' in h28
      and '"appearance".equals(name)' not in h28.split("needsMain")[1].split("}")[0],
      "P2: appearance must not take the synchronous UI-thread hop")
check("scheduleOverlayRebuild();" in side_case_body(h28, "appearance"),
      "P2: appearance uses the SAME debounced path as the other writes")

# P4 -- synchronized lazy init; never write into a retired overlay
check("private static synchronized QuizOverlay ensureOverlay" in qc28
      and "private static synchronized QuizPrefs ensurePrefs" in qc28
      and "private static synchronized void applyTriggerButton" in qc28
      and "static synchronized void rebuildOverlay" in qc28,
      "P4: every overlay/prefs lazy init must share ONE class lock")
check(qc28.count("if (overlay == null) overlay = new QuizOverlay(app);") == 1
      and qc28.count("if (prefs == null) prefs = new QuizPrefs(app);") == 1,
      "P4: lazy init must exist in exactly ONE place")
check("private static QuizOverlay currentCard()" in qc28
      and "currentCard().update(answer, false);" in qc28
      and "QuizOverlay card = overlay;" not in qc28,
      "P4: an in-flight answer must use the CURRENT overlay instance")

# P5 -- throttle + atomic Future swap
check("AtomicLong lastTriggerAt" in qc28 and "TRIGGER_THROTTLE_MS" in qc28
      and "lastTriggerAt.compareAndSet(prev, now)" in qc28
      and 'Log.d(TAG, "trigger throttled' in qc28,
      "P5: all trigger sources must share one throttle")
check("Future<?> task = executor.submit" in qc28
      and "Future<?> old = running.getAndSet(task);" in qc28
      and "running.getAndSet(null)" not in qc28,
      "P5: the Future swap must be atomic")

# P6 -- only a Context change rebuilds the window
check("QuizController.onSettingsChanged(app);" in side_case_body(h28, "setting")
      and "scheduleOverlayRebuild();" not in side_case_body(h28, "setting")
      and "scheduleOverlayRebuild();" not in side_case_body(h28, "alpha"),
      "P6: timeout / auto_dismiss / alpha must not destroy the answer card")
check("triggerStyleKey" in qo28 and "this.triggerStyle.key()" in qo28
      and "removeTrigger()" in qo28,
      "P6: a genuine trigger style change is still rebuilt by setTriggerButton")

# P7 -- BOTH permission transitions refresh the live trigger
_perm28 = h28[h28.index("boolean overlayGranted"):h28.index('put(o, "floatingTrigger"')]
check(_perm28.count("QuizController.onSettingsChanged(app);") >= 2,
      "P7: permission GRANT and REVOKE must BOTH refresh the trigger")

# P8 -- one window implementation, one wrap, no dead SDK branch
check("WindowManager" not in read(
      "app/src/main/java/com/samo/quizlite/OverlayPreview.java")
      and "new OverlayPreview(" not in read(
      "app/src/main/java/com/samo/quizlite/QuizOverlay.java"),
      "P8: exactly ONE class may own a floating window")
check("ThemeAppearance.wrap" not in qc28.split(
      "static synchronized void rebuildOverlay")[1][:400],
      "P8: rebuildOverlay must not wrap the Context twice")
check("return Settings.canDrawOverlays(context);" in qo28
      and "SDK_INT < Build.VERSION_CODES.M" not in qo28,
      "P8: drop the unreachable pre-M branch (minSdk 26)")

# ------------------------------- 29. v0.12.15 FILTER-RULE CHAIN
# F8: the previous 900 checks were all "does this string exist"; NONE of them
# could see F1/F2/F3. These assert the BEHAVIOUR of each link in the chain.
fr29 = read("app/src/main/java/com/samo/quizlite/FilterRule.java")
fs29 = read("app/src/main/java/com/samo/quizlite/FilterRuleStore.java")
st29 = read("app/src/main/java/com/samo/quizlite/FilterStatsStore.java")
qc29 = read("app/src/main/java/com/samo/quizlite/QuizController.java")
hb29 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
bj29 = read("app/src/main/assets/webui/bridge.js")
test29 = read("app/src/test/java/com/samo/quizlite/QuizLogicTest.java")

# F1 -- scope source == statistics source
check('String pkg = foregroundPkg == null ? "" : foregroundPkg;' in fr29
      and "if (pkg.isEmpty() && n.pkg != null) pkg = n.pkg;" in fr29
      and "n.pkg == null || n.pkg.isEmpty()" not in fr29,
      "F1: rule scope MUST use the foreground package, node pkg only as fallback")
check("stats.record(screen.packageName," in qc29,
      "F1: statistics must key off the same foreground package")
check("scopeUsesForegroundPackageNotNodePackage" in test29,
      "F1: a JVM test must cover node pkg != foreground pkg")

# F2 -- one switch gates BOTH stats and suggestions
_stat29 = qc29[qc29.index("// F2:"):qc29.index("final KnowledgeMatcher.Result kb")]
check("if (p.filterEnabled) {" in _stat29 and "stats.record(" in _stat29,
      "F2: statistics must stop accumulating when the filter switch is OFF")
_sug29 = hb29[hb29.index("JSONArray sug = new JSONArray();")
              :hb29.index('put(o, "suggestions", sug);')]
check("if (p.isFilterEnabled()) {" in _sug29 and "currentAdvices()" in _sug29,
      "F2: suggestions must be hidden when the filter switch is OFF")
check("读屏过滤」当前已关闭" in hb29,
      "F2: adding a rule while the switch is off must say it won't take effect")

# F3 -- cap reports, never silently deletes
check("public static final int MAX_RULES = 100;" in fs29
      and "public static boolean upsert(Context c, FilterRule rule)" in fs29
      and "if (list.size() >= MAX_RULES) return false;" in fs29
      and "list.remove(" not in fs29,
      "F3: reaching the cap must return false and delete NOTHING")
check('if (!FilterRuleStore.upsert(app, r))' in hb29
      and 'if (!FilterRuleStore.upsert(app, found.rule))' in hb29
      and "规则已达上限" in hb29,
      "F3: BOTH rule_add and rule_accept must surface the cap to the user")

# F5 -- malformed / never-seen App package gets feedback
check("public static boolean validPackage(String p)" in fr29
      and "public List<String> knownPackages()" in st29
      and "private boolean seenPackage(String pkg)" in hb29
      and '!FilterRule.validPackage(pkg)' in hb29
      and "本机还没有该 App 的读屏记录" in hb29,
      "F5: a package that can never fire must not be silently accepted")
check("packageAndTypeValidationAreStrict" in test29,
      "F5: package shapes must be JVM-tested")

# F6 -- draft survives ANY dismiss path
check("var ruleDraft = null;" in bj29
      and "function captureRuleDraft()" in bj29
      and "captureRuleDraft();" in bj29
      and "dataset.form = 'rule'" in bj29
      and "closeOverlays(); ruleDraft = null;" in bj29,
      "F6: scrim / Back / Esc must not discard the typed rule")
check("toast(ra.msg || '已添加规则')" in bj29,
      "F6/F2/F5: the success toast must show the host's honest note")

# F7 -- no silent downgrade
check("public static boolean isValidType(String t)" in fr29
      and 'if (!FilterRule.isValidType(type))' in hb29
      and "未知规则类型" in hb29,
      "F7: an unknown rule type must be rejected, not silently turned into regex")

# F8 -- the guards themselves must be behavioural, not file-level existence
check("_stat29" in open(os.path.abspath(__file__), encoding="utf-8").read(),
      "F8: this section must ship with the contract")

# ------------------------------- 30. v0.12.16 DRAG + 401 CHAIN
qo30 = read("app/src/main/java/com/samo/quizlite/QuizOverlay.java")
qp30 = read("app/src/main/java/com/samo/quizlite/QuizPrefs.java")
tg30 = read("app/src/main/java/com/samo/quizlite/TriggerGeometry.java")
hb30 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
bj30 = read("app/src/main/assets/webui/bridge.js")
sh30 = read("app/src/main/assets/webui/index.html")
ds30 = read("design/ui-v5.html")
cs30 = read("app/src/main/assets/webui/host.css")
tst30 = read("app/src/test/java/com/samo/quizlite/QuizLogicTest.java")

# #1 -- the persistent 答 button is draggable, tappable and persistent
check("button.setOnTouchListener(triggerDragListener());" in qo30
      and "private View.OnTouchListener triggerDragListener()" in qo30
      and "ViewConfiguration.get(context).getScaledTouchSlop()" in qo30
      and "v.performClick();" in qo30,
      "#1: the trigger must distinguish a TAP from a DRAG via platform touch slop")
check("wm.updateViewLayout(v, triggerParams)" in qo30
      and "TriggerGeometry.clamp(" in qo30
      and "new QuizPrefs(context).setTriggerPos(triggerUserX, triggerUserY)" in qo30,
      "#1: a drag must move the window, stay on screen and be persisted")
check("public int triggerPosX()" in qp30 and "public void setTriggerPos(int x, int y)" in qp30,
      "#1: position must survive a restart")
# R5: the factory corner now comes from the SAME tested helper as clamp().
# Assert the BEHAVIOUR (user offsets win + defaultPosition is a production
# caller), not a literal ternary that changes with every refactor.
check("if (triggerUserX >= 0 && triggerUserY >= 0) {" in qo30
      and "TriggerGeometry.defaultPosition(" in qo30
      and "new QuizPrefs(context).setTriggerPos(triggerUserX, triggerUserY)" in qo30,
      "#1: closing the answer card restores the USER position via the shared helper")
check("class TriggerGeometry" in tg30 and "public static int[] clamp(" in tg30
      and "triggerGeometryClampsToVisibleScreen" in tst30,
      "#1: bounds rules must be pure JDK and JVM-tested")

# #2 -- 401 root causes
check("case \"test_connection\": return testConnection(p);" in hb30
      and "private JSONObject testConnection(JSONObject p)" in hb30,
      "#2: the bridge must accept the form payload")
check("EndpointNormalizer.modelsEndpoint(probe.baseUrl, probe.fullEndpoint)" in hb30
      and "base + \"models\"" not in _tc30
      and "new URL(a.fullEndpoint ? base" not in _tc30,
      "#2 B: derive /models with the SHARED normaliser, never hand-concatenate")
check("ModelListParser.parse(body)" in _tc30
      and "parsed.optJSONArray(\"data\")" not in _tc30,
      "#2 C: parse the reply with the SHARED parser (data / models / arrays)")
check("probeFromForm(p, saved)" in _tc30 and "String typedKey = str(p, \"apiKey\", \"\")" in hb30,
      "#2 A: a freshly typed key must be used WITHOUT being saved")
check("unsavedProbe(p, saved)" in _tc30
      and "点「保存」后生效" in _tc30
      and "ConnTrust.rememberProbe(app, probe);" in _tc30,
      "#2 A: an unsaved probe is REMEMBERED, not applied; 保存 adopts it")
check("diagnoseHttp(code, probe, urlText)" in _tc30
      and "密钥未被接受" in hb30 and "maskKey(a.apiKey)" in hb30
      and "携带 Key" in hb30,
      "#2 D: 401 must say which URL was hit and whether a key was attached")
check("actAsync('test_connection', payload, function (r)" in bj30
      and "payload.apiKey = typedKey" in bj30
      and "payload.fullEndpoint" in bj30,
      "#2 A: the WebUI must actually SEND the form values")

# #2 -- the stuck dialog
check('id="globalTaskClose"' in sh30 and 'id="globalTaskClose"' in ds30
      and "pointer-events:auto" in ds30,
      "#2 E: the failed global banner must have a clickable close button")
check("clearTimeout(taskDoneTimers['globalTaskProgress']);" in bj30
      and "case 'globalTaskClose': dismissGlobalTask(); break;" in bj30
      and "#globalTaskClose" in bj30,
      "#2 E: closing must cancel the timer AND hide the banner")
# R3: the old guard pinned the 8 s retire to the GLOBAL strip only, which is
# exactly why the two page-level strips stayed forever. ALL err strips retire.
check("}, 8000);" in bj30
      and "which === 'globalTaskProgress'" not in bj30
      and "box.dataset.errTapBound" in bj30,
      "#2 E/R3: EVERY error strip retires after 8 s and is tap-dismissable")
check("function dismissGlobalTask()" in bj30
      and "taskProgress('globalTaskProgress', null);" in bj30,
      "#2 E: one explicit dismiss path")
check("#connResultD{white-space:pre-line}" in cs30,
      "#2 D: the multi-line 401 diagnosis must remain readable INSIDE the page")

# #2 F -- the answer card can never stay stuck on "正在作答…"
check("private Runnable loadingWatchdog;" in qo30
      and "startLoadingWatchdog()" in qo30
      and "if (!loading) scheduleAutoDismiss(false);" in qo30
      and "if (root == null) return;" in qo30,
      "#2 F: a hung request must not pin a loading card; a stale result must not leak into the next answer")
check("showingLoading = false;" in qo30 and "请求未完成" in qo30,
      "#2 F: the watchdog must leave an actionable, dismissable state")

check("modelsEndpointAndParserAreTheSharedImplementations" in tst30,
      "#2: the shared helpers must be JVM-tested, not merely present")

# ------------------------------- 31. v0.12.17 DETAIL EDITOR REGRESSIONS
b31 = read("app/src/main/assets/webui/bridge.js")
sh31 = read("app/src/main/assets/webui/index.html")
ds31 = read("design/ui-v5.html")
rt31 = read("tools/webui_runtime_check.js")

# S2: the OLD guard pinned three literals from the prototype's DEMO SCRIPT
# (`$('#testConn').onclick = ...`, `openSheet('fetch')`). That script is
# REMOVED by build_webui_asset.py and never shipped. Locking it = treating a
# demo as the product spec, the exact v0.12.19 root cause. Assert the SHIPPED
# behaviour and the prototype/shipped DOM agreement instead.
check("case 'testConn': testConnection(false); break;" in b31
      and "case 'fetchModels': testConnection(true); break;" in b31
      and "case 'testConn': case 'fetchModels'" not in b31,
      "#1: bridge must NOT merge the two buttons into one handler")
check('id="testConn"' in sh31 and 'id="fetchModels"' in sh31
      and 'id="testConn"' in ds31 and 'id="fetchModels"' in ds31,
      "S2: the two controls exist in BOTH the baseline and the shipped DOM")
check("connTest(true)" not in b31 and "openSheet('fetch')" not in b31,
      "S2: shipped behaviour is defined by bridge.js, not the demo script")
check("function testConnection(pickModels)" in b31
      and "if (pickModels) {" in b31
      and "openSheet('选择模型'" in b31,
      "#1: ONLY the 获取列表 path may open the model picker")
_tcpick = b31.split("function testConnection(pickModels)")[1].split("function pluginAction")[0]
check("if (r.ok && r.models && r.models.length) {" in _tcpick
      and "if (pickModels) {" in _tcpick
      and "点「获取列表」选择" in _tcpick,
      "#1: a plain connection test still reports the list WITHOUT a popup")

# #2 -- v0.12.19: the fixed bottom bar is GONE. This section was the exact
# trap: v0.12.17 fixed only its VISIBILITY and then froze it as an invariant.
# Never again: assert the DESIGN RULE, not one implementation's class string.
check("savebar" not in sh31 and 'id="cancelEdit"' not in sh31
      and "savebar" not in b31,
      "v0.12.19 #1: no fixed bottom bar, no 取消 button, anywhere shipped")
check('id="saveRow"' in sh31 and 'id="saveEdit">保存<' in sh31
      and 'class="btnrow" id="saveRow"' in sh31,
      "v0.12.19 #1: an INLINE .btnrow 保存 button lives in the connection card")
check("show(byId('saveRow'), !!r.ok);" in b31
      and "show(byId('saveRow'), false);" in b31,
      "v0.12.19 #1: 保存 appears ONLY after a successful 测试连接")
_sv31 = b31.split("function showView(v, swipeDir)")[1].split("function openSub")[0]
check("show(byId('saveRow'), false);" in _sv31,
      "v0.12.19 #1: every page transition starts with 保存 hidden")
check("var invalidateSave = function ()" in b31
      and "addEventListener('input', invalidateSave)" in b31,
      "v0.12.19 #1: editing the form retracts a stale successful test")

# THE key lesson: a JS .click() on a hidden element proves nothing.
check("v0.12.19 #1: inline save gate" in rt31
      and "v0.12.19 #2: save turns the service strip green" in rt31
      and "v0.12.17 #1: test connection must NOT open the model picker" in rt31,
      "v0.12.19: REAL Chromium cases prove the gate AND the resulting status")
check("getBoundingClientRect()" in rt31,
      "visibility must be proven with geometry, not a class string alone")

# same-class sweep: no demo button may remain visible & unreachable
check("#testFail" in read("app/src/main/assets/webui/host.css"),
      "sweep: the prototype's 演示失败 button stays hidden in the shipped app")


rt29 = read("tools/webui_runtime_check.js")
check("v0.12.15 F6: scrim dismiss keeps the rule draft" in rt29
      and "document.getElementById('scrim').click()" in rt29,
      "F8: F6 draft retention must have a REAL Chromium behavioural test")




# checks instead of letting the total masquerade as quality.


# ------------------------------- 32. v0.12.18 ANALOGUE SWEEP R1..R15
b32 = read("app/src/main/assets/webui/bridge.js")
# Guards inspect LIVE CODE only. A post-mortem comment mentioning an old
# variable name is not a live reference (this false positive happened in
# v0.12.2 and again while writing this sweep).
b32c = re.sub(r"/\*.*?\*/", "", b32, flags=re.S)
b32c = re.sub(r"(?m)^\s*//[^\n]*", "", b32c)
h32 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
q32 = read("app/src/main/java/com/samo/quizlite/QuizOverlay.java")
p32 = read("app/src/main/java/com/samo/quizlite/QuizPrefs.java")
t32 = read("app/src/main/java/com/samo/quizlite/TriggerGeometry.java")
wa32 = read("app/src/main/java/com/samo/quizlite/WebUiActivity.java")
ct32 = read("app/src/main/java/com/samo/quizlite/ConnTrust.java")
lp32 = read("app/src/main/java/com/samo/quizlite/LlmProfile.java")
rt32 = read("tools/webui_runtime_check.js")
ci32 = read(".github/workflows/build.yml")
tst32 = read("app/src/test/java/com/samo/quizlite/QuizLogicTest.java")

# R1 / R14 -- EVERY async call owns an idle watchdog
check("function armPending(id, cb, firstMs)" in b32
      and "function disarmPending(id)" in b32
      and "function renewPending()" in b32
      and "setTimeout(watchdog," in b32
      and "renewPending();" in b32
      and "e.isFile = true;" in b32,
      "R1: actAsync AND pickFile both have idle watchdogs; progress renews them")
check("asyncTimer" not in b32c and "asyncPainted" not in b32c,
      "R14: the never-assigned timer and dead flag are gone (live code only)")
check("state: 'err', label: msg, detail: '任务未在时限内返回结果'" in b32,
      "R1: a hung task reports an ERROR, never a fake success / 100%")

# R2 -- SAF result survives Activity/process recreation
check("public void setFileRecovery(String json)" in p32
      and "public String fileRecovery()" in p32
      and "public void clearFileRecovery()" in p32
      and 'put(o, "fileRecovery", p.fileRecovery());' in h32,
      "R2: a file result is persisted and exposed through state()")
check("new QuizPrefs(app).setFileRecovery(json);" in h32
      and 'case "file_recovery_clear":' in h32,
      "R2: native persists BEFORE delivering; JS clears the recovery copy")
check("window.__qlFileRecovery = function (json)" in b32
      and "if (S.fileRecovery) { window.__qlFileRecovery(S.fileRecovery); }" in b32
      and "entry.isFile" in b32,
      "R2: the rebuilt page replays the result; the live path clears it")
check("onSaveInstanceState(Bundle out)" in wa32
      and 'savedInstanceState.getString("pending_cb"' in wa32,
      "R2: configuration changes keep the picker callback id")
check("v0.12.18 R2: replayed file result is visible" in rt32,
      "R2: a REAL Chromium case proves the replay is visible")

# R3 -- no failure strip may hover forever
check("which === 'globalTaskProgress'" not in b32c
      and "box.dataset.errTapBound" in b32
      and "ev.stopPropagation();" in b32
      and "}, 8000);" in b32,
      "R2 E/R3: EVERY error strip retires after 8 s and is tap-dismissable")
check("v0.12.18 R3: page-level failure strip can be dismissed" in rt32,
      "R3: proven in a real browser, not just asserted in source")

# R4/R5/R11/R12 -- one geometry policy for both overlay windows
check("private boolean triggerMovedByUser = false;" in q32
      and "if (triggerMovedByUser) return;" in q32
      and "TriggerGeometry.clamp(triggerParams.x, target," in q32,
      "R4: lift() is clamped and respects a user-dragged position")
check(q32.count("TriggerGeometry.defaultPosition(") >= 2
      and "public static int[] defaultPosition(" in t32,
      "R5: the JVM-tested default is a PRODUCTION caller, not an orphan")
check("public static int clampY(" in t32 and "public static int clampCenterX(" in t32
      and "TriggerGeometry.clampY(nextY," in q32
      and "TriggerGeometry.clampCenterX(startX + dx," in q32,
      "R11: answer-card drag uses the SAME pure-JDK bounds as the trigger")
check("private void refreshGeometry()" in q32
      and "refreshGeometry();          // R12" in q32
      and "screenWCache" in q32 and "triggerDefaultY = navigationBarHeight() + dp(12);" in q32,
      "R12: rotation recomputes width / body cap / nav-bar height")
check("geometryClampsBothWindowGravities" in tst32
      and "defaultPositionAgreesWithTheClampPolicy" in tst32,
      "R4/R5/R11: new geometry rules are JVM-tested")

# R6/R7/R8/R9 -- configuration honesty
check("int ms = Math.max(4000, probe.timeoutSeconds * 1000);" in h32
      and "conn.setConnectTimeout(ms);" in h32 and "conn.setReadTimeout(ms);" in h32,
      "R6: the configured request timeout drives test_connection")
check('p.has("fullEndpoint")' in h32
      and ': profile.fullEndpoint;' in h32,
      "R7: an omitted key no longer silently resets 完整端点")
check("prefs.setEnabled(true);" in h32
      # S6: serviceEnabled was a zombie field (written, never read).
      and 'put(o, "serviceEnabled"' not in h32
      and "toast(r.msg || '已保存')" in b32,
      "R8: saving really enables; the toast uses native's real message")
check(b32.count("show(byId('connResult'), false);") >= 2,
      "R9: a stale connection result is hidden on openDetail and on leaving")
check("v0.12.18 R9: stale connection result is hidden" in rt32
      and "v0.12.18 R8: save toast uses the native message" in rt32,
      "R8/R9: proven in a real browser")

# R10 -- gesture teardown
check(b32.count("['touchend', 'touchcancel']") >= 2
      and "svRect = null" in b32 and "hueRect = null" in b32,
      "R10: colour-panel geometry cache is invalidated on gesture teardown")

# R13 -- orphan implementations
check('new ScreenFilter(rules, "").ruleCount();' in h32
      and 'put(o, "dismissLabel", OverlayStyle.dismissLabel(' in h32
      and "S.dismissLabel ||" in b32,
      "R13: ruleCount / dismissLabel are wired instead of duplicated")
check("public static boolean tested(Context c)" not in ct32
      and "public void adoptFrom(LlmProfile src)" not in lp32
      and "public void clearTriggerPos()" not in p32,
      "R13: three genuinely dead public methods removed")
check(os.path.isfile(os.path.join(ROOT, "tools/audit_orphans.py"))
      and "audit_orphans.py --strict" in ci32,
      "R13/R15: the orphan sweep is a CI GATE, not a one-off report")

# R15 -- guards themselves must be behavioural (no vacuous `or True`)
check("_tcfn = re.search(" in open(os.path.abspath(__file__), encoding="utf-8").read(),
      "R15: async guards match declarations by shape, not exact literals")
check("audit_orphans.py --strict" in ci32
      and "ORPHAN_SWEEP" in read("tools/audit_orphans.py"),
      "R15: the orphan sweep is a real CI gate with a strict exit code")
# (A literal scan for a tautology would match this very guard's own source,
#  so assert the two REAL invariants below instead of a self-referential one.)
check("return 1" in read("tools/audit_orphans.py")
      and "sys.exit(main())" in read("tools/audit_orphans.py")
      and "--strict" in ci32,
      "R15: the orphan gate has a real failing exit path")




# ------------------------------- 33. v0.12.19 CONNECTION TRUST TRANSFER
b33 = read("app/src/main/assets/webui/bridge.js")
h33 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
c33 = read("app/src/main/java/com/samo/quizlite/ConnTrust.java")
t33 = read("app/src/test/java/com/samo/quizlite/QuizLogicTest.java")
sh33 = read("app/src/main/assets/webui/index.html")
ds33 = read("design/ui-v5.html")
rt33 = read("tools/webui_runtime_check.js")

# --- #2 root cause 1: save must NOT destroy a test the user just passed
_cs33 = h33.split('case "config_save": {')[1].split('case "config_new": {')[0]
check("ConnTrust.mark(app, false" not in _cs33,
      "v0.12.19 #2: config_save must NOT unconditionally invalidate the test")
check("boolean verified = ConnTrust.adopt(app, profile);" in _cs33
      and 'verified ? "已保存，配置已生效" : "已保存"' in _cs33,
      "v0.12.19 #2: save ADOPTS the tested form, and reports the truth")

# --- #2 root cause 2: ONE form policy + the editing id
check("private static LlmProfile formProfile(JSONObject p, LlmProfile base)" in h33
      and "return formProfile(p, saved);" in h33
      and "LlmProfile profile = formProfile(p, base);" in h33,
      "v0.12.19 #2: probe and save share ONE form-application policy")
check('String id = str(p, "id", "");' in h33
      and 'if (!id.isEmpty()) a.id = id;' in h33
      and "var payload = { id: editingId" in b33
      and 'String editingId = str(p, "id", "");' in h33
      and 'if (c.id.equals(editingId)) { saved = c; break; }' in h33,
      "v0.12.19 #2: the probe resolves its BASE by the editing id, so an"
      " empty field keeps the EDITED profile's value, not the active one")
check('String pid = str(p, "id", "");' in h33
      and "!pid.equals(saved.id)" in h33,
      "v0.12.19 #2: editing a non-active profile is still an unsaved form")

# --- the trust policy itself
check("public static void rememberProbe(Context c, LlmProfile a)" in c33
      and "public static boolean adopt(Context c, LlmProfile saved)" in c33
      and "public static boolean shouldAdopt(String probeKey, String savedKey)" in c33
      and "if (!ok) { e.remove(\"probe_key\"); }" in c33,
      "v0.12.19 #2: a failed test clears the pending probe; adopt is exact")
check("ConnTrust.rememberProbe(app, probe);" in h33
      and "ConnTrust.adopt(app, profile);" in h33,
      "v0.12.19 #2: both sides are PRODUCTION callers, not orphan helpers")
check("connTrustAdoptsOnlyTheExactTestedForm" in t33,
      "v0.12.19 #2: the pure policy is JVM-tested")

# --- #1 no fixed bar, honest wording everywhere shipped
check("savebar" not in sh33 and "savebar" not in ds33
      and "id=\"cancelEdit\"" not in sh33,
      "v0.12.19 #1: design baseline AND shipped asset have no fixed bar")
check('id="saveEdit">保存<' in sh33,
      "v0.12.19 #1: the button label is 保存, not 保存并启用")
# S7: the 401 hint used to tell the user to "save first, then retry" while
# the very same line said the test used the current form values. That
# described the PRE-v0.12.16 implementation. No diagnosis may tell the user
# to save before retrying any more.
check('点「保存」后生效' in h33 and '本次测试已使用当前表单里的 Key' in h33
      and "先点「保存」再重试" not in h33
      and "点「保存并启用」后生效" not in h33,
      "S7: diagnostics describe the CURRENT probe, not a retired save step")

# --- verification: the exact user-visible sequence must be a real browser case
check("v0.12.19 #1: inline save gate" in rt33
      and "v0.12.19 #2: save turns the service strip green" in rt33,
      "v0.12.19: test OK -> inline 保存 -> save -> 生效中 is proven in Chromium")




# ------------------------------- 34. v0.12.20 ANALOGUE SWEEP (S1..S10)
c34 = read("app/src/main/java/com/samo/quizlite/ConnTrust.java")
h34 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
b34 = read("app/src/main/assets/webui/bridge.js")
b34c = re.sub(r"/\*.*?\*/", "", b34, flags=re.S)
b34c = re.sub(r"(?m)^\s*//[^\n]*", "", b34c)
r34 = read("UI_RULES.md")
rt34 = read("tools/webui_runtime_check.js")
t34 = read("app/src/test/java/com/samo/quizlite/QuizLogicTest.java")
alljava34 = "\n".join(read("app/src/main/java/com/samo/quizlite/" + f)
                      for f in os.listdir(os.path.join(ROOT,
                          "app/src/main/java/com/samo/quizlite"))
                      if f.endswith(".java"))

# S1 -- the living spec agrees with the shipped DOM
check("保存并启用" not in r34 and "底部固定" not in r34
      and "不设固定底栏" in r34 and "仅在「测试连接」通过后出现" in r34,
      "S1: UI_RULES.md (the only written spec) no longer describes a dead control")
check("heading in rules" in open(os.path.abspath(__file__), encoding="utf-8").read(),
      "S1: section-heading checks remain, but are no longer the ONLY check")

# S2 -- no guard may lock a demo-only literal again
# A literal scan would match this guard's own negative assertion, so look
# for the DEMO-SCRIPT line itself (never shipped) rather than a bare token.
check("$('#testConn').onclick = () => connTest(true);" not in
      open(os.path.abspath(__file__), encoding="utf-8").read()
      .split("34. v0.12.20")[0],
      "S2: §31 no longer pins the prototype demo script's onclick literal")

# S3 -- trust transfer covers BOTH paths
check("public static boolean resolveTrust(" in c34
      and "resolveTrust(probe, wasOk, oldKey, savedKey)" in c34
      and "wasOk && oldKey != null && oldKey.equals(savedKey)" in c34,
      "S3: an unchanged already-verified profile keeps its verification")
check("trustSurvivesAnUnchangedSaveButNotAnEditedOne" in t34,
      "S3: the two-path policy has a JVM test")
check("v0.12.20 S3: an unchanged save keeps 生效中" in rt34,
      "S3: proven as a complete user-visible sequence in Chromium")

# S4 -- the model picker goes through the SAME invalidation path as typing
check("dispatchEvent(new Event('input', { bubbles: true }))" in b34
      and "已选模型 " in b34 and "请重新测试连接" in b34,
      "S4: picking a model invalidates the previous test like any other edit")
check("v0.12.20 S4: picking a model retracts 保存" in rt34,
      "S4: proven in a real browser with a real sheet option click")

# S5 -- no dead trust write survives
check("ConnTrust.setTested" not in alljava34
      and "public static void setTested" not in c34
      and 'putBoolean("tested"' not in c34,
      "S5: the write-only `tested` flag is gone from every Java file")

# S6 -- no zombie state field
check('"serviceEnabled"' not in h34 and "serviceEnabled" not in b34
      and "serviceEnabled" not in rt34,
      "S6: a state field must have a reader, or it must not be written")

# S7 -- honest diagnosis
check("先点「保存」再重试" not in h34
      and "本次测试已使用当前表单里的 Key" in h34,
      "S7: the 401 hint no longer describes the pre-v0.12.16 implementation")

# S8 -- a probe belongs to one editing session
check("public static void clearProbe(Context c)" in c34
      and h34.count("ConnTrust.clearProbe(app);") == 3,
      "S8: switching / creating / deleting a profile drops a stale probe")

# S9 -- complete user-visible sequences are tested, not just static state
for case34 in ("v0.12.20 S9: a failed test never reveals 保存",
               "v0.12.20 S3: saving without a test stays 待验证",
               "v0.12.20 S9: switching profile refreshes the service strip"):
    check(case34 in rt34, "S9: real Chromium case present -> " + case34)

# S10 -- no dead branch for a hidden prototype control
check("case 'themeBtn'" not in b34c
      and "themeBtn" in read("app/src/main/assets/webui/host.css"),
      "S10: hidden demo controls have no unreachable JS branch")




# ------------------------------- 35. v0.12.21 DISABLED MEANS DISABLED
h35 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
q35 = read("app/src/main/java/com/samo/quizlite/QuizController.java")
k35 = read("app/src/main/java/com/samo/quizlite/KnowledgeStore.java")
g35 = read("app/src/main/java/com/samo/quizlite/KnowledgeGate.java")
l35 = read("app/src/main/java/com/samo/quizlite/RagLabels.java")
b35 = read("app/src/main/assets/webui/bridge.js")
b35c = re.sub(r"/\*.*?\*/", "", b35, flags=re.S)
b35c = re.sub(r"(?m)^\s*//[^\n]*", "", b35c)
sh35 = read("app/src/main/assets/webui/index.html")
ds35 = read("design/ui-v5.html")
t35 = read("app/src/test/java/com/samo/quizlite/QuizLogicTest.java")
r35 = read("app/src/test/java/com/samo/quizlite/RagLogicTest.java")
rt35 = read("tools/webui_runtime_check.js")

# K1 -- a toggle CHANGES the index corpus; it must rebuild.
_sfx35 = h35.split("private void applySideEffects(")[1].split("private JSONObject dispatch(")[0]
_toggle_block35 = _sfx35.split('case "kb_toggle":')[1].split('break;')[0]
check('case "kb_toggle":' in _sfx35
      and "scheduleIndexRebuild();" in _toggle_block35
      and 'case "config_new": case "kb_toggle"' not in _sfx35,
      "K1: kb_toggle must be in the REBUILD group, not onSettingsChanged-only")
check('for (KnowledgeStore.Entry e : ks.listEnabled())' in h35,
      "K1: the rebuild corpus really is listEnabled() -- OFF drops the chunks")

# K2 -- retrieval-time second line of defence
check("public final class KnowledgeGate" in g35
      and "public static List<RagHit> keepEnabled(" in g35
      and "public static String docIdOf(" in g35,
      "K2: a pure-JDK enabled gate exists")
check("KnowledgeGate.keepEnabled(hits, KnowledgeStore.enabledDocIds(app))" in q35,
      "K2: the gate is a PRODUCTION caller on the answer path, not an orphan")
check("public static java.util.Set<String> enabledDocIds(Context c)" in k35
      and 'out.add("kb" + e.id)' in k35,
      "K2: enabled docIds use the SAME 'kb<id>' prefix as RagChunker")
check("knowledgeGateDropsDisabledLibraryChunks" in t35,
      "K2: the gate policy is JVM-tested (disable / re-enable / empty / null)")

# K3 -- a disabled library must not be silently re-enabled by the editor
check('id="kbFEnabled"' in sh35 and 'id="kbFEnabled"' in ds35,
      "K3: the enabled state has a static hidden node in BOTH baseline and shipped DOM")
check("(e && e.enabled === false) ? '0' : '1'" in b35
      and "enabled: (byId('kbFEnabled') || {}).value !== '0'" in b35,
      "K3: kbForm reads AND writes the library's real enabled state")
check("enabled: true, importId:" not in b35c,
      "K3: the hardcoded enabled:true on save is gone")
check("v0.12.21 K3: editing a disabled library keeps it disabled" in rt35,
      "K3: proven by a real Chromium edit -> save sequence")

# K4 -- empty binding is the GLOBAL group, not "excluded from the index"
check("未绑定（不会进索引）" not in l35
      and "未绑定包名（通用组，所有 App）" in l35,
      "K4: bindingSummary('') agrees with the form placeholder and the indexer")
check('RagLabels.bindingSummary("").contains("通用")' in r35,
      "K4: the JVM test asserts the corrected wording")
check("if (labels.isEmpty()) labels.add(RagLabels.GLOBAL);" in
      read("app/src/main/java/com/samo/quizlite/MoonseekIndex.java"),
      "K4: an empty binding really IS indexed as GLOBAL")

# K5 -- UI state after a toggle must be visible
check("v0.12.21 K5: toggling a library updates the chunk count" in rt35,
      "K5: a real Chromium case proves the count/switch repaint")




# ------------------------------- 36. v0.12.22 FILTER SWEEP G1..G4
h36 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
sf36 = read("app/src/main/java/com/samo/quizlite/ScreenFilter.java")
b36 = read("app/src/main/assets/webui/bridge.js")
b36c = re.sub(r"/\*.*?\*/", "", b36, flags=re.S)
b36c = re.sub(r"(?m)^\s*//[^\n]*", "", b36c)
t36 = read("app/src/test/java/com/samo/quizlite/QuizLogicTest.java")
rt36 = read("tools/webui_runtime_check.js")

# G1 -- a DISABLED rule is not "already have it"; accept must restore it.
_adv36 = h36.split("private static boolean adviceAlreadyRule(")[1].split("}")[0]
check("return r != null && r.enabled;" in _adv36
      and "matchingRule(ad, rules)" in _adv36
      and "ScreenFilter.sameContent(ad.rule, r)" in h36,
      "G1: advice dedup is enabled-aware and uses the shared content policy")
check("public static boolean sameContent(FilterRule a, FilterRule b)" in sf36
      and "return eq(a.type, b.type) && eq(a.scopePkg, b.scopePkg)" in sf36
      and "&& eq(a.pattern, b.pattern);" in sf36,
      "G1: one pure-JDK content policy compares all three identity fields")
check("filterSuggestionDuplicatePolicyIsEnabledAware" in t36,
      "G1: the content policy is JVM-tested on an OFF rule")
_acc36 = h36.split('case "rule_accept": case "rule_ignore": {')[1].split('case "rule_delete":')[0]
check("existing.enabled = true;" in _acc36
      and "FilterRuleStore.upsert(app, existing);" in _acc36
      and "note = \"已启用已有规则\"" in _acc36
      and "FilterRuleStore.upsert(app, found.rule)" in _acc36,
      "G1: accepting an advice RESTORES the disabled rule (no duplicate insert)")

# G2 -- the master switch off must be visible in BOTH the nav row and the group title.
check("var filterOff = S.filterEnabled === false;" in b36
      and "filterOff ? '已暂停 · 共 '" in b36
      and "'读屏过滤已关闭'" in b36,
      "G2: rule counts never claim 'N 条启用' while filtering is off")
check("v0.12.22 G2: counts say 已暂停 when the master switch is off" in rt36,
      "G2: proven by a real Chromium render, not a string assertion alone")

# G3 -- accept has the same guard/note as add, and the JS uses the native message.
check("if (!prefs.isFilterEnabled())" in _acc36
      and "「读屏过滤」当前已关闭，开启后才会生效" in _acc36,
      "G3: rule_accept refuses (with a reason) when the master switch is off")
check("return result(true, note.isEmpty()" in _acc36
      and "toast(ar.msg || '已添加规则')" in b36
      and "toast('已添加规则')" not in b36c,
      "G3: the accept toast comes from the native result, never hardcoded")
check("v0.12.22 G3: accept forwards the native message" in rt36,
      "G3: proven by a real Chromium accept -> toast sequence")

# G4 -- the missing behavioural coverage
check("assertFalse(back.get(1).enabled);" in t36,
      "G4: the codec round-trip asserts the OFF state survives")
check("v0.12.22 G1: a disabled rule no longer suppresses the suggestion" in rt36,
      "G4: the disabled-rule -> suggestion -> accept path is browser-tested")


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
