package com.samo.quizlite;

import org.junit.Test;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

import static org.junit.Assert.*;

/** Locks the v5 redesign so a later edit cannot silently restore the old UI. */
public class UiV5Test {

    private static String read(String rel) throws Exception {
        File dir = new File(System.getProperty("user.dir"));
        for (int up = 0; up < 5; up++) {
            File candidate = new File(dir, rel);
            if (candidate.isFile()) {
                return new String(Files.readAllBytes(candidate.toPath()), StandardCharsets.UTF_8);
            }
            dir = dir.getParentFile();
            if (dir == null) break;
        }
        fail("missing source: " + rel);
        return "";
    }

    private static final String SRC = "app/src/main/java/com/samo/quizlite/";
    private static final String LAYOUT = "app/src/main/res/layout/";

    @Test
    public void headerAndBrandingAreGone() throws Exception {
        String x = read(LAYOUT + "activity_main.xml");
        assertTrue("legacy header id retained for the Java binding",
                x.contains("android:id=\"@+id/header\""));
        assertTrue("header is hidden",
                x.matches("(?s).*?android:id=\"@\\+id/header\".*?android:visibility=\"gone\".*"));
        assertFalse("no app title", x.contains("android:text=\"轻答\""));
        assertFalse("no brand caption", x.contains("配置只保存在本机"));
        assertTrue("status bar padding moved into code",
                read(SRC + "MainActivity.java")
                        .contains("contentRoot.setPadding(0, top, 0, dp(48) + nav)"));
    }

    @Test
    public void exactlyThreeDestinations() throws Exception {
        String x = read(LAYOUT + "activity_main.xml");
        String strings = read("app/src/main/res/values/strings.xml");
        assertTrue("service", x.contains("android:id=\"@+id/nav_answer\"")
                && strings.contains(">服务</string>"));
        assertTrue("data", strings.contains(">资料</string>"));
        assertTrue("appearance", strings.contains(">外观</string>"));
        assertTrue("legacy connect tab hidden",
                x.matches("(?s).*?android:id=\"@\\+id/nav_connect\".*?android:visibility=\"gone\".*"));
        String m = read(SRC + "MainActivity.java");
        assertTrue("nav array has three entries",
                m.contains("navButtons = new TextView[]{\n"
                        + "                findViewById(R.id.nav_answer), findViewById(R.id.nav_data),\n"
                        + "                findViewById(R.id.nav_appearance)}"));
        assertFalse("connect is not a top-level group", m.contains("R.id.group_connect),"));
    }

    @Test
    public void servicePageHasPermissionsAndActiveModel() throws Exception {
        String x = read(LAYOUT + "activity_main.xml");
        String strings = read("app/src/main/res/values/strings.xml");
        assertTrue("permission summary", x.contains("@+id/perm_summary"));
        assertTrue("accessibility row", x.contains("@+id/perm_a11y_row"));
        assertTrue("overlay row", x.contains("@+id/perm_overlay_row"));
        assertTrue("active model strip", x.contains("@+id/model_strip")
                && x.contains("@style/StatusStrip"));
        assertTrue("status dot", x.contains("@+id/model_dot"));
        assertTrue("two-permission progress bar", x.contains("@+id/perm_bar")
                && x.contains("@style/PermBar"));
        assertTrue("whole strip opens the detail page",
                x.contains("@+id/open_connection")
                && read(SRC + "MainActivity.java").contains("R.id.model_strip).setOnClickListener"));
        assertTrue("prototype manage button restored",
                x.contains("@+id/open_connection") && strings.contains(">管理模型配置</string>"));
        assertTrue("prototype status pill restored",
                x.contains("@+id/model_pill") && strings.contains(">生效中</string>"));
        assertTrue("three rich rows plus a collapsed more card",
                x.contains("@+id/filter_enabled") && x.contains("@+id/more_box"));
        assertFalse("no service status block on the service page",
                x.contains("android:text=\"服务状态\""));
        String m = read(SRC + "MainActivity.java");
        assertTrue("permission state is computed", m.contains("private void updatePermissions()"));
        assertTrue("overlay permission is checked", m.contains("Settings.canDrawOverlays(this)"));
        assertTrue("progress bar is wired", m.contains("permBar.setProgress(ready)"));
        assertTrue("model strip is refreshed", m.contains("private void updateModelStrip()"));
    }

    @Test
    public void connectionSettingsIsADetailPage() throws Exception {
        String x = read(LAYOUT + "activity_main.xml");
        assertTrue("detail back row", x.contains("@+id/detail_backbar"));
        assertTrue("save bar hidden by default",
                x.matches("(?s).*?android:id=\"@\\+id/save_bar\".*?android:visibility=\"gone\".*"));
        assertTrue("save button renamed", read("app/src/main/res/values/strings.xml")
                .contains(">保存并启用</string>"));
        assertTrue("test connection lives in the merged card", x.contains("@+id/test_in_card"));
        assertTrue("radio list replaces the spinner", x.contains("@+id/profile_list"));
        assertTrue("hidden spinner kept for bindings", x.contains("@+id/profile_spinner"));
        assertFalse("no separate switch-config button", x.contains("切换生效配置"));
        String m = read(SRC + "MainActivity.java");
        assertTrue("detail mode", m.contains("private void setDetailMode(boolean on)"));
        assertTrue("radio switching", m.contains("private void switchToProfile(String target)"));
        assertTrue("edit without activating", m.contains("private void editProfile(LlmProfile p)"));
        assertTrue("save activates the edited profile",
                m.contains("prefs.setActiveProfileId(editingProfileId)"));
        assertTrue("back closes the detail page", m.contains("public void onBackPressed()"));
    }

    @Test
    public void unifiedSheetReplacesMixedDialogs() throws Exception {
        String u = read(SRC + "UiSheet.java");
        assertTrue("single select", u.contains("public static void select("));
        assertTrue("confirm", u.contains("public static void confirm("));
        assertTrue("prompt", u.contains("public static void prompt("));
        assertTrue("form", u.contains("public static void form("));
        assertTrue("one surface", u.contains("w.setBackgroundDrawableResource(R.drawable.bg_sheet)"));
        String f = read(SRC + "FilterActivity.java");
        assertFalse("no system Spinner", f.contains("new Spinner("));
        assertFalse("no platform AlertDialog", f.contains("new AlertDialog"));
        assertTrue("uses the shared sheet", f.contains("UiSheet.form("));
    }

    @Test
    public void knowledgePluginIsExactlyTwoInlineRows() throws Exception {
        String x = read(LAYOUT + "activity_knowledge.xml");
        assertTrue("plugin row", x.contains("@+id/plugin_title_row"));
        assertTrue("description without status tag", x.contains("@+id/kb_plugin_line"));
        assertTrue("enable toggle", x.contains("@+id/kb_plugin_enable"));
        assertTrue("install/update", x.contains("@+id/kb_plugin_main"));
        assertTrue("rebuild inside the same card", x.contains("@+id/rebuild_index"));
        assertTrue("legacy status id hidden",
                x.matches("(?s).*?android:id=\"@\\+id/enhanced_status\".*?android:visibility=\"gone\".*"));
        assertFalse("no oversized standalone rebuild button",
                x.contains("重建本地索引（资料改动后自动执行）"));
        String k = read(SRC + "KnowledgeActivity.java");
        assertTrue("state renderer", k.contains("private void renderPlugin(boolean has"));
        assertTrue("inline toggle", k.contains("private void toggleEnhanced()"));
        assertFalse("no long explanation paragraph", k.contains("资料被切成片段后"));
    }

    @Test
    public void knowledgeBaseUsesTheSameGroupingModel() throws Exception {
        String x = read(LAYOUT + "activity_knowledge.xml");
        assertTrue("all chip", x.contains("@+id/kb_chip_all"));
        assertTrue("general chip", x.contains("@+id/kb_chip_general"));
        assertTrue("app chip", x.contains("@+id/kb_chip_app"));
        String k = read(SRC + "KnowledgeActivity.java");
        assertTrue("filter state", k.contains("private int kbFilter"));
        assertTrue("filter applies on reload", k.contains("if (kbFilter == 1 && app) continue"));
        assertTrue("wildcard is general", k.contains("!p.contains(\"*\")"));
    }

    @Test
    public void filterRulesShowPackageInFirstColumn() throws Exception {
        String f = read(SRC + "FilterActivity.java");
        assertTrue("two chips only", f.contains("chipView(\"全部\")")
                && f.contains("chipView(\"按 App\")"));
        assertFalse("no redundant all-apps chip", f.contains("chipView(\"全部 App\")"));
        assertTrue("app filter constant", f.contains("FILTER_APP"));
        assertTrue("first column badge", f.contains("UiSheet.scopeBadge(this, app ? r.scopePkg : \"全部 App\", app)"));
        assertTrue("group picker in editor", f.contains("new CharSequence[]{\"全部 App\", \"按 App\"}"));
        assertTrue("package required for app rules",
                f.contains("if (appScoped[0] && pkg.isEmpty())"));
        // The data model already carries the scope; no migration is needed.
        String r = read(SRC + "FilterRule.java");
        assertTrue("scope field exists", r.contains("public String scopePkg"));
        assertTrue("scope is encoded", r.contains("case \"s\": r.scopePkg = v;"));
    }

    /** Locks the "one component layer" fix: the APK must not drift from the
     *  approved v5 prototype again. tools/ui_contract.py is the exhaustive
     *  gate; these JVM assertions make the same invariants visible in the test
     *  report and guard the two most visual regressions. */
    @Test
    public void unifiedComponentLayerReplacesHandWrittenStyling() throws Exception {
        String styles = read("app/src/main/res/values/styles.xml");
        assertTrue("one shared dialog theme", styles.contains("name=\"QuizDialogTheme\""));
        assertTrue("AppTheme wires it so legacy AlertDialogs also match",
                styles.contains("android:alertDialogTheme\">@style/QuizDialogTheme"));
        assertTrue("one pill radius alias", read("app/src/main/res/values/dimens.xml")
                .contains("<dimen name=\"radius_button\">@dimen/radius_pill</dimen>"));

        String sheet = read("app/src/main/res/drawable/bg_sheet.xml");
        assertTrue("bottom sheet is top-rounded only",
                sheet.contains("topLeftRadius") && sheet.contains("bottomLeftRadius=\"0dp\""));
        assertTrue("centred dialog is rounded on all corners",
                read("app/src/main/res/drawable/bg_dialog.xml")
                        .contains("android:radius=\"@dimen/radius_sheet\""));
        assertTrue("UiSheet owns both surfaces",
                read(SRC + "UiSheet.java").contains("R.drawable.bg_dialog"));

        for (String f : new String[]{"activity_main.xml", "activity_knowledge.xml",
                "activity_history.xml", "dialog_knowledge.xml", "item_knowledge.xml"}) {
            String x = read(LAYOUT + f);
            assertFalse(f + " still has a literal textSize",
                    x.matches("(?s).*android:textSize=\"\\d+(?:\\.\\d+)?sp\".*"));
            assertFalse(f + " still uses the old gradient app bar",
                    x.contains("bg_header_flat"));
        }
        assertFalse("no hand-written tab radius left in MainActivity",
                read(SRC + "MainActivity.java").contains("setCornerRadius(dp(12))"));
    }

    @Test
    public void noLegacyWaffleLeftInPrimaryScreens() throws Exception {
        String m = read(SRC + "MainActivity.java");
        assertFalse("no remember-to-save note", m.contains("记得点「保存设置」"));
        assertFalse("no gateway disclaimer", m.contains("该网关可能不提供 GET /models"));
        assertFalse("no auto-move explanation", m.contains("按钮会自动上移到卡片上方"));
        assertFalse("no raw alpha value", m.contains("/255）"));
        String k = read(SRC + "KnowledgeActivity.java");
        assertFalse("no duplicated shared-settings prose", k.contains("每套独立保存地址"));
    }

    /** The shape half of the v5 contract: a green UI contract must now mean
     *  the components really are the ones in the prototype, not merely that
     *  their colours happen to match. */
    @Test
    public void componentShapesMatchThePrototype() throws Exception {
        for (String f : new String[]{"activity_main.xml", "activity_knowledge.xml",
                "activity_history.xml", "dialog_knowledge.xml", "item_history.xml",
                "item_knowledge.xml"}) {
            String x = read(LAYOUT + f);
            assertFalse(f + " still inflates a platform CheckBox", x.contains("<CheckBox"));
            assertFalse(f + " still uses the retired Check style",
                    x.contains("style=\"@style/Check\""));
        }
        String main = read(LAYOUT + "activity_main.xml");
        int switches = main.split("<com\\.samo\\.quizlite\\.UiSwitch", -1).length - 1;
        assertTrue("service and detail pages use the one pill switch (found " + switches + ")",
                switches >= 8);
        assertTrue("preview stage with skeleton and trigger",
                main.contains("@style/Stage") && main.contains("@+id/stage_skeleton")
                        && main.contains("@+id/stage_trigger"));
        assertTrue("answer card surface", main.contains("@drawable/bg_answer"));

        String sw = read(SRC + "UiSwitch.java");
        assertTrue("switch keeps the Checkable contract", sw.contains("extends CompoundButton"));
        assertTrue("switch geometry is token based", sw.contains("R.dimen.switch_width"));
        assertTrue("switch honours reduced motion", sw.contains("Motion.reduced"));

        for (String f : new String[]{"MainActivity.java", "KnowledgeActivity.java",
                "FilterActivity.java", "HistoryActivity.java"}) {
            String a = read(SRC + f);
            assertFalse(f + " still calls platform Toast", a.contains("Toast.makeText"));
            assertTrue(f + " delegates to UiToast", a.contains("UiToast.show(this, s)"));
        }
        assertTrue("one dark pill", read(SRC + "UiToast.java")
                .contains("R.drawable.bg_toast"));
        assertTrue("history rows show provenance",
                read(LAYOUT + "item_history.xml").contains("@+id/src"));
        String rules = read("UI_RULES.md");
        for (String s : new String[]{"主壳页", "详情页", "列表页", "表单页", "弹层",
                "标准组件清单", "样式黑名单"}) {
            assertTrue("UI_RULES.md missing " + s, rules.contains(s));
        }
        String styles = read("app/src/main/res/values/styles.xml");
        for (String s : new String[]{"SwitchRow", "PermBar", "StatusStrip", "Stage",
                "SkeletonLine", "StageTrigger", "SourceChip"}) {
            assertTrue("styles.xml missing " + s, styles.contains("name=\"" + s + "\""));
        }
        assertFalse("no platform CheckBox tint", styles.contains("buttonTint"));
    }

    /** Locks the deep-audit fixes: a green contract must now also mean the
     *  runtime window, the real answer card and the sub-page skeletons match. */
    @Test
    public void deepAuditFixesAreLocked() throws Exception {
        String x = read(LAYOUT + "activity_main.xml");
        String strings = read("app/src/main/res/values/strings.xml");
        assertTrue("rich rows carry OFFICIAL Lucide drawables and summary",
                x.contains("app:iconDrawable") && x.contains("@drawable/ic_lucide_")
                        && x.contains("app:summary"));
        assertFalse("no unicode glyph icon attribute remains",
                x.contains("app:iconGlyph"));
        assertTrue("full .row anatomy",
                x.contains("@style/RowIcon") && x.contains("@style/Chevron"));
        assertTrue("manage button is a real full-width button",
                x.contains("@+id/open_connection") && x.contains("@style/TonalButton"));

        String sheet = read(SRC + "UiSheet.java");
        assertTrue("bottom sheet is full-width and dimmed",
                sheet.contains("WindowManager.LayoutParams.MATCH_PARENT")
                        && sheet.contains("setDimAmount(0.45f)"));
        assertTrue("sheet animation and 72% cap",
                sheet.contains("setWindowAnimations") && sheet.contains("MaxHeightLinearLayout"));
        assertFalse("no duplicated sheet background",
                sheet.contains("box.setBackgroundResource(R.drawable.bg_sheet)"));

        String ov = read(SRC + "QuizOverlay.java");
        String prev = read(SRC + "OverlayPreview.java");
        String ui = read(SRC + "Ui.java");
        assertTrue("one shared answer-card surface exists",
                ui.contains("public static Drawable answerCardSurface(Context c, int alpha)"));
        assertTrue("both the real card and the preview use it",
                ov.contains("Ui.answerCardSurface(context, alpha)")
                        && prev.contains("Ui.answerCardSurface(c, alpha)"));
        assertTrue("the user's opacity really reaches the real card",
                ov.contains("root.setBackground(Ui.answerCardSurface(context, alpha))"));
        assertTrue("the real card carries provenance", ov.contains("renderSources"));
        // Only the CARD segment: the trigger button legitimately uses Color.WHITE.
        String cardSeg = prev.substring(
                prev.indexOf("public static LinearLayout createCard"),
                prev.indexOf("public static void applyAlpha"));
        assertFalse("preview no longer hand-draws a dark card",
                cardSeg.contains("cardColor(") || cardSeg.contains("Color.WHITE")
                        || cardSeg.contains("setShadowLayer"));
        assertFalse("no explanatory waffle in the preview", prev.contains("按钮为示意"));
        String qc = read(SRC + "QuizController.java");
        assertTrue("every card.show clears or sets provenance",
                occurrences(qc, "card.setSources(") >= occurrences(qc, "card.show("));

        assertTrue("history hit filters and inline expansion",
                read(LAYOUT + "activity_history.xml").contains("@+id/hist_chip_hit")
                        && read(LAYOUT + "item_history.xml").contains("@+id/detail_host"));
        assertTrue("knowledge overview and snapshot export",
                read(LAYOUT + "activity_knowledge.xml").contains("@style/CardFlat")
                        && read(LAYOUT + "activity_knowledge.xml").contains("@+id/export_snapshot"));
        assertTrue("all layout copy is single-sourced", strings.contains("name=\"ui_main_"));
        assertTrue("night themes are not Light-based",
                read("app/src/main/res/values-night/styles.xml")
                        .contains("Theme.Material.NoActionBar"));
    }

    /** Java has no String.count(): keep the provenance invariant countable. */
    private static int occurrences(String s, String sub) {
        int n = 0, i = 0;
        while ((i = s.indexOf(sub, i)) >= 0) {
            n++;
            i += sub.length();
        }
        return n;
    }
}
