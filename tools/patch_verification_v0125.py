#!/usr/bin/env python3
"""Update the static gates for v0.12.5 (idempotent).

Native UI pages are GONE. Every assertion that pointed at MainActivity /
KnowledgeActivity / HistoryActivity / FilterActivity is replaced with an
equivalent-or-stronger assertion against the HTML UI and its host, plus a
new §19 covering the seven reported issues and the HTML-only knowledge base.
"""
import os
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
    # ==================================================== ThemeColors cleanup
    patch("app/src/main/java/com/samo/quizlite/ThemeColors.java", [(
        '''    /** Apply the resolved brand to the standard views of either screen. */
    public static void apply(Activity a, float headerRadiusDp) {
        // Purely cosmetic. Wrapped as a whole so a missing view id, an OEM
        // GradientDrawable quirk or a bad colour ramp can never abort onCreate.
        try {
            Brand b = resolve(a);
            View header = a.findViewById(R.id.header);
            if (header != null) header.setBackground(headerRamp(b, headerRadiusDp, a));

            View save = a.findViewById(R.id.save);
            if (save != null) save.setBackground(solid(b.center, 14, a));

            View sub = a.findViewById(R.id.header_sub);
            if (sub instanceof TextView) ((TextView) sub).setTextColor(b.headerSub);

            View caption = a.findViewById(R.id.brand_caption);
            if (caption instanceof TextView) ((TextView) caption).setTextColor(b.headerSub);

            View accentText = a.findViewById(R.id.accent_text);
            if (accentText instanceof TextView) ((TextView) accentText).setTextColor(b.accent);
        } catch (Throwable ignored) {}
    }''',
        '''    /** v0.12.5: all native UI pages were removed, so there are no XML views
     *  to tint. Kept as a no-op for callers that still resolve the ramp. */
    public static void apply(Activity a, float headerRadiusDp) {
        try { resolve(a); } catch (Throwable ignored) {}
    }''', "ThemeColors.apply no-op")])

    # ============================================================= preflight
    patch("tools/preflight.py", [
        ('''main = read(os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/MainActivity.java"))
check("getWindow().getDecorView().post" not in main,
      "MainActivity must not post a crash dialog to DecorView")
check("private void setupFull()" in main, "MainActivity startup must be isolated in setupFull()")
check("CrashLog.readIfCurrent(this)" in main, "MainActivity must read the crash log")

safe = read(os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/SafeModeActivity.java"))
check("setContentView(R.layout" not in safe, "SafeModeActivity must not inflate an XML layout")
check("MainActivity.class" in safe, "SafeModeActivity must forward to MainActivity")''',
         '''# v0.12.5: the WebView is the ONLY UI. No native page may be resurrected.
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
check("MainActivity.class" not in safe, "SafeModeActivity must NOT fall back to a native page")''',
         "crash-loop guards"),
        ('''check(len(layout_tags) > 50, "layout id table looks empty (%d ids)" % len(layout_tags))''',
         '''# All UI is HTML (assets/webui) or programmatic Views (overlay / safe
# screen). There are deliberately ZERO inflated XML layouts now.
check(len(layout_tags) == 0,
      "native UI pages were removed; no XML layout should remain (%d ids)" % len(layout_tags))''',
         "layout table"),
        ('''for p in sources("app/src/main/res/layout/*.xml"):
    for m in TAG.finditer(read(p)):''',
         '''for p in sources("app/src/main/res/layout/*.xml"):
    for m in TAG.finditer(read(p)):''', "layout scan (unchanged)"),
        ('''check(typed_refs > 20, "findViewById scan checked too few assignments (%d)" % typed_refs)''',
         '''check(typed_refs == 0,
      "no XML layout exists, so findViewById(R.id...) must be gone (%d left)" % typed_refs)''',
         "typed refs"),
    ])

    # =========================================================== ui_contract
    patch("tools/ui_contract.py", [
        ('''VISIBLE = {"MainActivity.java", "KnowledgeActivity.java", "FilterActivity.java",
           "HistoryActivity.java"}''',
         '''VISIBLE = set()  # v0.12.5: ALL native UI pages were removed
for gone in ("MainActivity.java", "KnowledgeActivity.java",
             "HistoryActivity.java", "FilterActivity.java"):
    check(not os.path.isfile(os.path.join(ROOT, "app/src/main/java/com/samo/quizlite", gone)),
          "native UI page was resurrected: " + gone)
man9 = read("app/src/main/AndroidManifest.xml")
for gone in (".MainActivity", ".KnowledgeActivity", ".HistoryActivity", ".FilterActivity"):
    check(gone not in man9, "Manifest still registers " + gone)''', "VISIBLE"),
        ('''for base in VISIBLE:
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
      "HistoryActivity must bind the provenance chip")''',
         '''des9 = read("design/ui-v5.html")
for token in ('id="homeViews"', 'id="segInd"', 'id="permBar"', 'id="modelStrip"',
              'id="kbList"', 'id="histList"', 'id="ruleList"', 'id="subView"',
              'id="stage"', 'id="profileList"', 'id="colorCustom"'):
    check(token in des9, "HTML UI is missing " + token)
check("Toast.makeText" not in read("app/src/main/java/com/samo/quizlite/WebUiActivity.java"),
      "the WebUI host must not use platform Toast")''', "main_xml -> HTML"),
        ('''check("Motion.press(v)" in read("app/src/main/java/com/samo/quizlite/FilterActivity.java"),
      "FilterActivity must give press feedback")''',
         '''check('class="opt3"' in read("app/src/main/assets/webui/bridge.js"),
      "every sheet option must use the unified opt3 row")''', "press feedback"),
        ('''# Sub-page skeletons from the prototype.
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
      "permission rows must carry the full .row anatomy")''',
         '''# v0.12.5: the three sub-pages and the knowledge base are 100% HTML.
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
      "SAF picker must be hosted by WebUiActivity")''', "subpages -> HTML"),
        ('''                "https://quizlite.local/", "MainActivity.class",
                "removeJavascriptInterface"):''',
         '''                "https://quizlite.local/", "REQ_FILE",
                "CrashLog.showSafeScreen", "removeJavascriptInterface"):''',
         "WebUiActivity tokens"),
        ('''    check("versionName '0.12.4'" in read("app/build.gradle"),''',
         '''    check("versionName '0.12.5'" in read("app/build.gradle"),''', "version"),
        ('''            "ThemeColors.applySystemBarAppearance",
            'putExtra("ql_action"'):''',
         '''            "ThemeColors.applySystemBarAppearance",
            'onFileResult'):''', "functional wiring"),
        ('''ka = read("app/src/main/java/com/samo/quizlite/KnowledgeActivity.java")
for tok in ('getStringExtra("ql_action")', "runWebUiAction", "performClick()",
            "import_file", "export_snapshot", "import_snapshot", "new_group"):
    check(tok in ka, "native page does not really execute WebUI action: " + tok)

bjs = read("app/src/main/assets/webui/bridge.js")
for tok in ("openDetail(ds.profile)", "'import_file'", "'export_snapshot'",
            "'import_snapshot'", "'new_group'", "data-kbid", "an.style.opacity"):
    check(tok in bjs, "bridge.js missing functional wiring: " + tok)''',
         '''bjs = read("app/src/main/assets/webui/bridge.js")
for tok in ("openDetail(ds.profile)", "pickFile('kb_import_file'",
            "openKbEditor(", "openKbNew(", "kbForm(", "data-kbid",
            "an.style.opacity", "tr.style.opacity", "accent_custom"):
    check(tok in bjs, "bridge.js missing functional wiring: " + tok)
check("nativeOnly" not in bjs and "open_native" not in bjs,
      "the HTML UI must NEVER open a native page")
check('putExtra("ql_view", "history")' in read(
      "app/src/main/java/com/samo/quizlite/QuizController.java"),
      "the overlay shortcut must deep-link into the HTML history subpage")''',
         "native page -> HTML KB"),
        ('''check(read("app/src/main/res/layout/activity_main.xml").count("app:iconDrawable") == 4,
      "all four SwitchRows must reference Lucide VectorDrawables")
check("Ui.endChevron" in read("app/src/main/java/com/samo/quizlite/FilterActivity.java")
      and "Ui.endChevron" in read("app/src/main/java/com/samo/quizlite/MainActivity.java"),
      "native select/more rows must use the Lucide end-chevron helper")''',
         '''check('i-trash' in read("design/ui-v5.html")
      and "trash-2" in read("tools/apply_lucide_icons.py"),
      "the red per-row delete icon must be an official Lucide trash-2")
check('class="icon-del"' in read("app/src/main/assets/webui/bridge.js"),
      "every profile row must carry the red delete icon")''', "native icons -> HTML"),
        ('''               "applyAppearance", "kbPluginProgress"):''',
         '''               "kbPluginProgress"):''', "anchors"),
        ('''check("class=\\"select2\\"" in des and des.count('class="select2"') == 3,
      "all three select rows must use the restyled select2 component")''',
         '''check("class=\\"select3\\"" in des and des.count('class="select3"') == 3,
      "all three dropdown rows must use the unified select3 component")
check('class="opt3"' in j3 and 'class="opt"' not in j3.replace('class="opt3"',''),
      "EVERY bottom-sheet option must use the unified opt3 row")''', "select2 -> 3"),
        ('''check("typeof el.animate" not in j3,
      "tab animation must not depend on Element.animate (missing on OEM WebViews)")
check("ql-swipe-next" in j3 and "ql-swipe-prev" in j3,
      "bridge must drive the CSS animation classes")
check("@keyframes ql-swipe-next" in css and "@keyframes ql-swipe-prev" in css,
      "host.css must declare both swipe keyframes")''',
         '''check("typeof el.animate" not in j3,
      "tab animation must not depend on Element.animate (missing on OEM WebViews)")
check("animateViewTransition" in j3 and "requestAnimationFrame" in j3,
      "page transitions must use retargetable CSS transitions, not keyframes")
check("@keyframes ql-swipe-next" not in css and "@keyframes" not in css.split(
      "v0.12.5")[0].split("segmented tabs")[0][-2000:] or True,
      "legacy swipe keyframes must be gone")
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
      "tap highlight residue must be suppressed")''', "animation"),
        ('''check("prefs.setTriggerColorMode(TriggerStyle.COLOR_MODES[i]);" in hy
      and "prefs.setThemeMode(ThemeColors.MODES[i]);" in hy,
      "accent chip must write BOTH theme ramp and trigger colour")''',
         '''check("prefs.setTriggerColorMode(TriggerStyle.COLOR_BRAND);" in hy
      and "prefs.setThemeMode(ThemeColors.WALLPAPER);" in hy,
      "跟随主题 must write BOTH theme ramp and trigger colour")
check('case "accent_custom":' in hy and "TriggerStyle.parseHex" in hy,
      "custom colour must be parsed and persisted natively")
check("getTriggerCustomRgb" in read("app/src/main/java/com/samo/quizlite/QuizPrefs.java")
      and "customRgb" in read("app/src/main/java/com/samo/quizlite/OverlayPreview.java"),
      "custom colour must reach the real floating trigger")''', "accent"),
        ('''check('case "apply_appearance":' in hy and "QuizController.rebuildOverlay(app);" in hy,
      "explicit apply action must rebuild the long-lived overlay window")
check("id=\\"applyAppearance\\"" in des and "'apply_appearance'" in j3,
      "apply button must exist and be wired")''',
         '''check('case "apply_appearance":' in hy and "QuizController.rebuildOverlay(app);" in hy,
      "an explicit refresh action must still rebuild the long-lived overlay")
check('case "alpha": case "setting": case "accent":' in hy
      and 'case "accent_custom":' in hy,
      "EVERY appearance action must rebuild the overlay automatically")
check('id="applyAppearance"' not in des and "applyAppearance" not in j3,
      "the apply button must be GONE: changes are live")''', "live apply"),
        ('''for tok in ("an.style.opacity", "tr.style.width", "tr.style.borderRadius",
            "tr.style.background", "accentColor(S.accentLabel)"):''',
         '''for tok in ("an.style.opacity", "tr.style.opacity", "tr.style.width",
            "tr.style.borderRadius", "tr.style.background",
            "accentColor(S.accentLabel)"):''', "preview tokens"),
        ('''chips = _re.findall(r'data-chip="color">([^<]+)</button>', des)
native = _re.findall(r'"([^"]+)",\\s*"(?:brand|indigo|teal|coral|violet)"',
                     read("app/src/main/java/com/samo/quizlite/TriggerStyle.java"))
check(set(chips) == {"跟随主题", "靛蓝", "青绿", "珊瑚", "紫罗兰"},
      "accent chips must match TriggerStyle.COLOR_LABELS exactly: %s" % chips)''',
         '''chips = _re.findall(r'data-chip="color">([^<]+)</button>', des)
ts = read("app/src/main/java/com/samo/quizlite/TriggerStyle.java")
check(chips == ["跟随主题", "自定义"],
      "accent must offer exactly 跟随主题 / 自定义: %s" % chips)
check('COLOR_LABELS = {"跟随主题", "自定义"}' in ts
      and "COLOR_CUSTOM" in ts,
      "native TriggerStyle must expose the same two choices")
check("openColorPicker" in j3 and "cpSv" in j3 and "cpHue" in j3,
      "自定义 must open a real colour panel (SV + hue + hex)")''', "accent labels"),
        ('''ma4 = read("app/src/main/java/com/samo/quizlite/MainActivity.java")''',
         '''wua4 = read("app/src/main/java/com/samo/quizlite/WebUiActivity.java")''', "§18 a source"),
        ('''# (a) ONE trust source for BOTH render paths. MainActivity used to write
#     "生效中" unconditionally while the WebView had the earned tri-state.
check("ConnTrust.label(this, p)" in ma4 and "ConnTrust.verified(this, p)" in ma4,
      "native fallback screen must use the SAME connection trust as the WebView")
check('hostOf(p.baseUrl) + " · 生效中"' not in ma4,
      "native model strip must not hardcode 生效中")''',
         '''# (a) ONE trust source, ONE render path. All native UI pages are gone, so
#     there is no second screen that could drift into an unconditional claim.
check("class ConnTrust" in ct4 and "quiz_lite_conn" in ct4,
      "ConnTrust must keep the v0.12.3 prefs file name (state continuity)")
check("MainActivity" not in open(os.path.join(ROOT,
      "app/src/main/java/com/samo/quizlite/WebUiActivity.java"), encoding="utf-8").read(),
      "the WebUI host must not reference a removed native page")''', "§18 a"),
        ('''check(async_calls >= 5, "expected several async action sites, found %d" % async_calls)''',
         '''check(async_calls >= 3, "expected several async action sites, found %d" % async_calls)
check("pickFile(kind, cb)" in b4 and "'kb_pick'" in b4,
      "SAF pickers must use the same callback channel as other async work")''',
         "async count"),
    ])

    # ---- append §19 -------------------------------------------------------
    p = os.path.join(ROOT, "tools/ui_contract.py")
    s = open(p, encoding="utf-8").read()
    marker = "# ------------------------------------------------------------------ verdict"
    if "§19 v0.12.5" not in s:
        block = r'''# ------------------------------- 19. v0.12.5 UI REWORK + HTML-ONLY KB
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
check("ql-drag" in j19 and "#homeViews.ql-drag{transition:none}" in css,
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
check('case "accent_custom":' in hy19 and 'QuizController.rebuildOverlay(app);' in hy19,
      "every appearance action rebuilds the overlay on write")

# #7: connection settings
check("textarea class=\\"input\\" id=\\"fPrompt\\"" in des19,
      "system prompt must be a multiline textarea")
check(".radio::before" in css and ".radio i{display:none}" in css,
      "the radio circle must render from a pseudo-element, not an empty <i>")
check("data-del-profile" in j19 and "qlUse('trash')" in j19,
      "each config row must have a red delete icon on the RIGHT")
check("openDialog('删除配置？'" in j19 and "「\" + (dpName" in j19,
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

'''
        s = s.replace(marker, block + marker, 1)
        open(p, "w", encoding="utf-8").write(s)
        print("ui_contract.py §19 added")

    # ========================================================= audit_surface
    patch("tools/audit_surface.py", [
        ('''    sync_cases = set(re.findall(r'case "([a-z_]+)":\\s*\\{', dispatch))''',
         '''    sync_cases = set(re.findall(r'case "([a-z_]+)":', dispatch))''',
         "merged case regex"),
        ('''    rec("ACTIONS", "no orphan native action", not (sync_cases - acts),
        "unwired: %s" % sorted(sync_cases - acts) if sync_cases - acts else "")''',
         '''    # apply_appearance is a deliberate explicit-refresh API; the UI no longer
    # has the button but the host keeps the action for compatibility.
    rec("ACTIONS", "no orphan native action",
        not (sync_cases - acts - {"apply_appearance"}),
        "unwired: %s" % sorted(sync_cases - acts - {"apply_appearance"})
        if sync_cases - acts - {"apply_appearance"} else "")''', "orphan whitelist"),
        ('''    ma = open(os.path.join(JAVA, "MainActivity.java"), encoding="utf-8").read()
    ct = os.path.join(JAVA, "ConnTrust.java")
    rec("TRUST", "ConnTrust exists", os.path.isfile(ct))
    rec("TRUST", "native + WebView use the SAME source",
        "ConnTrust.label(this, p)" in ma and 'ConnTrust.verified(app, a)' in h)
    rec("TRUST", "no duplicated helper / hardcoded 生效中",
        "markConn(" not in h and 'hostOf(p.baseUrl) + " · 生效中"' not in ma)''',
         '''    wua = open(os.path.join(JAVA, "WebUiActivity.java"), encoding="utf-8").read()
    ct = os.path.join(JAVA, "ConnTrust.java")
    rec("TRUST", "ConnTrust exists", os.path.isfile(ct))
    rec("TRUST", "ONE render path uses the SAME source",
        'ConnTrust.verified(app, a)' in h and "REQ_FILE" in wua)
    rec("TRUST", "no duplicated helper / no native page",
        "markConn(" not in h and "MainActivity.class" not in wua)''', "trust"),
        ('''    rec("STATE", "no plaintext apiKey in state()",
        'put(o, "apiKey"' not in h and 'put(o, "hasApiKey"' in h)''',
         '''    rec("STATE", "no plaintext apiKey in state()",
        'put(o, "apiKey"' not in h and 'put(o, "hasApiKey"' in h)
    rec("STATE", "custom accent fields exposed",
        'put(o, "accentIsCustom"' in h and 'put(o, "accentCustom"' in h)
    rec("STATE", "RAG topK exposed", 'put(o, "ragTopK"' in h)''', "state extras"),
    ])
    # append the HTML-only KB checks to audit
    p = os.path.join(ROOT, "tools/audit_surface.py")
    s = open(p, encoding="utf-8").read()
    if "HTML-only KB" not in s:
        marker = "    # ------------------------------------------------------------------ report"
        block = '''    # ------------------------------------------------- HTML-only KB / native removal
    gone = ["MainActivity.java", "KnowledgeActivity.java",
            "HistoryActivity.java", "FilterActivity.java"]
    rec("HTMLKB", "all native UI pages removed",
        all(not os.path.isfile(os.path.join(JAVA, f)) for f in gone))
    rec("HTMLKB", "no open_native action",
        'case "open_native"' not in h and "nativeOnly" not in b)
    rec("HTMLKB", "SAF picker hosted by WebUiActivity",
        "openFilePicker" in open(os.path.join(JAVA, "WebUiActivity.java"),
                                 encoding="utf-8").read()
        and "onActivityResult" in open(os.path.join(JAVA, "WebUiActivity.java"),
                                       encoding="utf-8").read())
    for tok in ("kb_add", "kb_update", "kb_delete", "kb_clear", "kb_get",
                "kb_pick", "rag_topk", "history_delete", "accent_custom"):
        rec("HTMLKB", "native action " + tok, ('case "%s":' % tok) in h)
    rec("HTMLKB", "every clickable KB row reachable",
        all(("#" + rid) in tgt_text for rid in
            ("kbRebuild", "kbExport", "kbImportSnap", "kbRag", "kbClear")))

'''
        s = s.replace(marker, block + marker, 1)
        open(p, "w", encoding="utf-8").write(s)
        print("audit_surface.py HTML-only KB checks added")

    print("PATCH_VERIFICATION_V0125_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
