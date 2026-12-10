#!/usr/bin/env python3
"""Migrate JVM unit tests off the DELETED native XML UI (v0.12.5).

The second CI run compiled fine but 9 tests failed: they were guards for
MainActivity / activity_main.xml / the 5-preset colour model, all removed.
A guard for a deleted component is not a guard -- rewrite them to assert the
new architecture instead of deleting the coverage.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = os.path.join(ROOT, "app/src/test/java/com/samo/quizlite")
SRC = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite")
CT = os.path.join(ROOT, "tools/ui_contract.py")

CAST = '''package com.samo.quizlite;

import org.junit.Test;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

import static org.junit.Assert.*;

/**
 * v0.12.5: all XML layouts and all native UI Activities are gone.
 *
 * The original regression (FrameLayout cast to LinearLayout in
 * MainActivity.setupFull) can no longer recur because there is no inflated
 * layout at all: WebUiActivity creates its single WebView programmatically,
 * and the overlay/preview are also programmatic Views. These tests now lock
 * the NEW invariant instead of cross-checking deleted XML tags.
 */
public class CastSafetyTest {

    private static String read(String rel) throws Exception {
        File dir = new File(System.getProperty("user.dir"));
        for (int up = 0; up < 5; up++) {
            File c = new File(dir, rel);
            if (c.isFile()) {
                return new String(Files.readAllBytes(c.toPath()), StandardCharsets.UTF_8);
            }
            dir = dir.getParentFile();
            if (dir == null) break;
        }
        fail("missing source: " + rel);
        return "";
    }

    private static String allJava() throws Exception {
        File d = new File(System.getProperty("user.dir"));
        for (int up = 0; up < 5; up++) {
            File c = new File(d, "app/src/main/java/com/samo/quizlite");
            if (c.isDirectory()) {
                StringBuilder b = new StringBuilder();
                File[] fs = c.listFiles((x, n) -> n.endsWith(".java"));
                assertNotNull(fs);
                for (File f : fs) {
                    b.append(new String(Files.readAllBytes(f.toPath()),
                            StandardCharsets.UTF_8)).append('\\n');
                }
                return b.toString();
            }
            d = d.getParentFile();
            if (d == null) break;
        }
        fail("java dir missing");
        return "";
    }

    @Test
    public void noInflatedXmlLayoutRemains() throws Exception {
        String all = allJava();
        assertFalse("no setContentView(R.layout...) anywhere",
                all.contains("setContentView(R.layout."));
        assertFalse("no R.layout reference anywhere", all.contains("R.layout."));
        File layoutDir = new File(System.getProperty("user.dir"),
                "app/src/main/res/layout");
        if (layoutDir.isDirectory()) {
            File[] fs = layoutDir.listFiles((d, n) -> n.endsWith(".xml"));
            assertEquals("layout dir must be empty after native UI deletion",
                    0, fs == null ? 0 : fs.length);
        }
        String web = read("app/src/main/java/com/samo/quizlite/WebUiActivity.java");
        assertTrue("WebView is created programmatically", web.contains("new WebView(this)"));
        assertTrue("single content view", web.contains("setContentView(web)"));
    }

    @Test
    public void noFindViewByIdAgainstDeletedLayoutIds() throws Exception {
        String all = allJava();
        // Programmatic Views may still look up android.R.id.content or IDs of
        // views they built themselves, but nothing may reference the deleted
        // activity_main / activity_knowledge hierarchies.
        for (String dead : new String[]{"R.id.nav_answer", "R.id.header",
                "R.id.group_appearance", "R.id.list", "R.id.kb_plugin_line"}) {
            assertFalse("deleted layout id referenced: " + dead, all.contains(dead));
        }
        for (String dead : new String[]{"MainActivity", "KnowledgeActivity",
                "HistoryActivity", "FilterActivity"}) {
            assertFalse("removed Activity still referenced in Java: " + dead,
                    all.contains(dead + ".class"));
        }
    }
}
'''

STARTUP_OLD = '''    @Test
    public void mainActivityIsWrappedInSafeShell() throws Exception {
        String m = read(SRC + "MainActivity.java");
        assertTrue("reads previous crash", m.contains("CrashLog.readIfCurrent(this)"));
        assertTrue("isolates setup", m.contains("private void setupFull()"));
        assertTrue("catches setup Throwable", m.contains("catch (Throwable t)"));
        assertTrue("setContentView guarded", m.contains("setContentView(R.layout.activity_main)"));
        assertFalse("no decorView.post dialog", m.contains("getWindow().getDecorView().post"));
    }'''

STARTUP_NEW = '''    @Test
    public void webUiIsTheOnlySettingsScreen() throws Exception {
        // v0.12.5: MainActivity and the three native sub-pages are deleted.
        // There is NO second settings UI to fall back to: a WebView kernel
        // failure goes straight to the dependency-free crash screen.
        String w = read(SRC + "WebUiActivity.java");
        assertTrue("programmatic WebView", w.contains("new WebView(this)"));
        assertTrue("no XML layout", !w.contains("setContentView(R.layout"));
        assertTrue("fatal host condition -> safe screen",
                w.contains("CrashLog.showSafeScreen"));
        assertTrue("no divergent native fallback",
                !w.contains("MainActivity.class"));
        String mf = read("app/src/main/AndroidManifest.xml");
        assertFalse("MainActivity unregistered", mf.contains(".MainActivity\\""));
        assertFalse("KnowledgeActivity unregistered", mf.contains(".KnowledgeActivity\\""));
        assertFalse("HistoryActivity unregistered", mf.contains(".HistoryActivity\\""));
        assertFalse("FilterActivity unregistered", mf.contains(".FilterActivity\\""));
        assertTrue("accessibility settings points at the WebUI",
                read(RES + "xml/quiz_accessibility.xml")
                        .contains("com.samo.quizlite.WebUiActivity"));
    }'''

LAUNCHER_OLD = '''        // LAUNCHER must belong to SafeModeActivity, not MainActivity.
        int safe = mf.indexOf("android:name=\\".SafeModeActivity\\"");
        int launcher = mf.indexOf("android.intent.category.LAUNCHER");
        int main = mf.indexOf("android:name=\\".MainActivity\\"");
        assertTrue("LAUNCHER found", launcher >= 0);
        assertTrue("LAUNCHER is after SafeModeActivity", safe >= 0 && safe < launcher);
        assertTrue("LAUNCHER is before MainActivity", main < 0 || launcher < main);
        assertTrue("MainActivity no longer exported", mf.contains(
                "android:name=\\".MainActivity\\"\\n            android:exported=\\"false\\""));

        String s = read(SRC + "SafeModeActivity.java");
        assertTrue("forwards to MainActivity", s.contains("MainActivity.class"));
        assertTrue("no XML layout", !s.contains("setContentView(R.layout"));
        assertTrue("reads crash log", s.contains("CrashLog.readIfCurrent(this)"));'''

LAUNCHER_NEW = '''        // LAUNCHER must belong to SafeModeActivity. WebUiActivity is the
        // ONLY other Activity (the three native sub-pages are gone).
        int safe = mf.indexOf("android:name=\\".SafeModeActivity\\"");
        int launcher = mf.indexOf("android.intent.category.LAUNCHER");
        assertTrue("LAUNCHER found", launcher >= 0);
        assertTrue("LAUNCHER is after SafeModeActivity", safe >= 0 && safe < launcher);
        assertEquals("exactly two Activities registered", 2,
                mf.split("<activity", -1).length - 1);
        assertTrue("WebUiActivity is registered", mf.contains(".WebUiActivity"));

        String s = read(SRC + "SafeModeActivity.java");
        assertTrue("forwards to WebUiActivity", s.contains("WebUiActivity.class"));
        assertTrue("no XML layout", !s.contains("setContentView(R.layout"));
        assertTrue("reads crash log", s.contains("CrashLog.readIfCurrent(this)"));'''

QUIZ_OLD = '''        assertEquals(TriggerStyle.COLOR_BRAND, TriggerStyle.normaliseColor(null));
        assertEquals(3, TriggerStyle.indexOfColor("coral"));
        assertEquals(0x5C6BC0, TriggerStyle.rgb("indigo", 0x123456));
        assertEquals(0x123456, TriggerStyle.rgb("brand", 0x123456));
        assertEquals(0xCC5C6BC0, TriggerStyle.argb("indigo", 0x123456, 0xCC));
        assertEquals(TriggerStyle.key(56, "circle", "brand", 0xCC),
                TriggerStyle.key(56, "circle", "brand", 0xCC));
        assertFalse(TriggerStyle.key(56, "circle", "brand", 0xCC)
                .equals(TriggerStyle.key(64, "circle", "brand", 0xCC)));
        assertEquals(80, TriggerStyle.alphaPercent(0xCC));'''

QUIZ_NEW = '''        // v0.12.5: the accent UI offers exactly two modes -- follow theme
        // ("brand") or a user-picked custom colour. Presets live inside the
        // colour panel as quick swatches, not as separate modes.
        assertEquals(TriggerStyle.COLOR_BRAND, TriggerStyle.normaliseColor(null));
        assertEquals(TriggerStyle.COLOR_CUSTOM, TriggerStyle.normaliseColor("custom"));
        assertEquals(TriggerStyle.COLOR_BRAND, TriggerStyle.normaliseColor("indigo"));
        assertEquals(2, TriggerStyle.COLOR_MODES.length);
        assertEquals("跟随主题", TriggerStyle.COLOR_LABELS[0]);
        assertEquals("自定义", TriggerStyle.COLOR_LABELS[1]);
        assertEquals(0x123456, TriggerStyle.rgb("brand", 0x123456));
        assertEquals(0xA1B2C3, TriggerStyle.rgb("custom", 0x123456, 0xA1B2C3));
        assertEquals(0xCCA1B2C3, TriggerStyle.argb("custom", 0x123456, 0xA1B2C3, 0xCC));
        assertEquals("#A1B2C3", TriggerStyle.customHex(0xA1B2C3));
        assertEquals(0xA1B2C3, TriggerStyle.parseHex("#a1b2c3", 0));
        assertEquals(TriggerStyle.CUSTOM_DEFAULT, TriggerStyle.parseHex("oops", 0));
        assertEquals(TriggerStyle.key(56, "circle", "brand", 0xCC),
                TriggerStyle.key(56, "circle", "brand", 0xCC));
        assertFalse(TriggerStyle.key(56, "circle", "custom", 0xA1B2C3, 0xCC)
                .equals(TriggerStyle.key(56, "circle", "custom", 0xD4E5F6, 0xCC)));
        assertEquals(80, TriggerStyle.alphaPercent(0xCC));'''


def main():
    # 1. UiV5Test locked the deleted native XML layout -> remove the file.
    p = os.path.join(T, "UiV5Test.java")
    if os.path.isfile(p):
        os.remove(p)
        print("removed UiV5Test.java (guards a UI that no longer exists)")

    # 2. CastSafetyTest -> new architecture guards.
    open(os.path.join(T, "CastSafetyTest.java"), "w", encoding="utf-8").write(CAST)
    print("rewrote CastSafetyTest.java")

    # 3. StartupSafetyTest: two obsolete tests.
    p = os.path.join(T, "StartupSafetyTest.java")
    s = open(p, encoding="utf-8").read()
    if STARTUP_OLD in s:
        s = s.replace(STARTUP_OLD, STARTUP_NEW, 1)
    else:
        raise SystemExit("PATCH_MISSING mainActivityIsWrappedInSafeShell")
    if LAUNCHER_OLD in s:
        s = s.replace(LAUNCHER_OLD, LAUNCHER_NEW, 1)
    else:
        raise SystemExit("PATCH_MISSING launcher assertions")
    open(p, "w", encoding="utf-8").write(s)
    print("rewrote 2 StartupSafetyTest cases")

    # 4. QuizLogicTest: old 5-preset colour assertions.
    p = os.path.join(T, "QuizLogicTest.java")
    s = open(p, encoding="utf-8").read()
    if QUIZ_OLD not in s:
        raise SystemExit("PATCH_MISSING triggerStyleShapesColorsAndKey body")
    open(p, "w", encoding="utf-8").write(s.replace(QUIZ_OLD, QUIZ_NEW, 1))
    print("updated QuizLogicTest colour model")

    # 5. Stale message in the contract.
    c = open(CT, encoding="utf-8").read()
    c = c.replace("UiSheet must keep the single bottom-sheet surface (UiV5Test asserts it)",
                  "UiSheet must keep the single bottom-sheet surface", 1)
    open(CT, "w", encoding="utf-8").write(c)
    print("cleaned stale test-name reference in ui_contract.py")

    print("PATCH_TESTS_V0125_FINAL_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
