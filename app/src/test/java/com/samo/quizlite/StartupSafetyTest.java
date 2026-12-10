package com.samo.quizlite;

import org.junit.Test;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

import static org.junit.Assert.*;

/** Guards the launch-hardening audit against silent regressions. */
public class StartupSafetyTest {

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
    private static final String RES = "app/src/main/res/";

    @Test
    public void crashLogUsesFullScreenSafeModeNotDialog() throws Exception {
        String c = read(SRC + "CrashLog.java");
        assertTrue("programmatic safe screen", c.contains("showSafeScreen"));
        assertTrue("setContentView fallback", c.contains("a.setContentView(scroll)"));
        assertTrue("copy button", c.contains("复制日志"));
        assertTrue("retry button", c.contains("清除日志并重试正常启动"));
        assertFalse("no AlertDialog.show loop", c.contains("new AlertDialog"));
        assertFalse("no lambda in crash handler", c.contains("(thread, error) ->"));
        assertTrue("read catches Throwable", c.contains("catch (Throwable"));
        assertTrue("stale-version guard", c.contains("readIfCurrent"));
        assertTrue("distinguishes caught from uncaught",
                c.contains("startup failure (CAUGHT") && c.contains("UNCAUGHT"));
    }

    @Test
    public void webUiIsTheOnlySettingsScreen() throws Exception {
        // v0.12.5: MainActivity and the three native sub-pages are deleted.
        // There is NO second settings UI to fall back to: a WebView kernel
        // failure goes straight to the dependency-free crash screen.
        String w = read(SRC + "WebUiActivity.java");
        assertTrue("programmatic WebView", w.contains("new WebView(this)"));
        assertTrue("no XML layout", !w.contains("setContentView(R.layout"));
        assertTrue("fatal host condition -> safe screen",
                w.contains("CrashLog.showSafeScreen"));
        assertFalse("no divergent native fallback",
                w.contains("MainActivity.class"));
        String mf = read("app/src/main/AndroidManifest.xml");
        assertFalse("MainActivity unregistered", mf.contains(".MainActivity\""));
        assertFalse("KnowledgeActivity unregistered", mf.contains(".KnowledgeActivity\""));
        assertFalse("HistoryActivity unregistered", mf.contains(".HistoryActivity\""));
        assertFalse("FilterActivity unregistered", mf.contains(".FilterActivity\""));
        assertTrue("accessibility settings points at the WebUI",
                read(RES + "xml/quiz_accessibility.xml")
                        .contains("com.samo.quizlite.WebUiActivity"));
    }

    @Test
    public void applicationCallsSuperBeforeInstallingHandler() throws Exception {
        String a = read(SRC + "QuizApp.java");
        int sup = a.indexOf("super.onCreate();");
        int install = a.indexOf("CrashLog.install(this)");
        assertTrue("super.onCreate present", sup >= 0);
        assertTrue("install present", install >= 0);
        assertTrue("super.onCreate MUST precede CrashLog.install", sup < install);
        assertTrue(a.contains("catch (Throwable ignored)"));
    }

    @Test
    public void launcherIsTheDependencyFreeSafeModeActivity() throws Exception {
        String mf = read("app/src/main/AndroidManifest.xml");
        assertTrue("SafeModeActivity declared", mf.contains(".SafeModeActivity"));
        assertTrue("pure platform theme",
                mf.contains("android:theme=\"@android:style/Theme.Material.Light.NoActionBar\""));
        // LAUNCHER must belong to SafeModeActivity. WebUiActivity is the
        // ONLY other Activity (the three native sub-pages are gone).
        int safe = mf.indexOf("android:name=\".SafeModeActivity\"");
        int launcher = mf.indexOf("android.intent.category.LAUNCHER");
        assertTrue("LAUNCHER found", launcher >= 0);
        assertTrue("LAUNCHER is after SafeModeActivity", safe >= 0 && safe < launcher);
        assertEquals("exactly two Activities registered", 2,
                mf.split("<activity", -1).length - 1);
        assertTrue("WebUiActivity is registered", mf.contains(".WebUiActivity"));

        String s = read(SRC + "SafeModeActivity.java");
        assertTrue("forwards to WebUiActivity", s.contains("WebUiActivity.class"));
        assertTrue("no XML layout", !s.contains("setContentView(R.layout"));
        assertTrue("reads crash log", s.contains("CrashLog.readIfCurrent(this)"));
    }

    @Test
    public void themesContainNoHighApiWindowAttributes() throws Exception {
        for (String f : new String[]{"values/styles.xml", "values-night/styles.xml"}) {
            String s = read(RES + f);
            // Match real <item> declarations, not the explanatory comment above.
            assertFalse(f + " must not use windowLightStatusBar",
                    s.contains("<item name=\"android:windowLightStatusBar\""));
            assertFalse(f + " must not use windowLightNavigationBar",
                    s.contains("<item name=\"android:windowLightNavigationBar\""));
            assertFalse(f + " must not use statusBarColor",
                    s.contains("<item name=\"android:statusBarColor\""));
            assertFalse(f + " must not use navigationBarColor",
                    s.contains("<item name=\"android:navigationBarColor\""));
            assertTrue(f + " LaunchTheme", s.contains("name=\"LaunchTheme\""));
            assertTrue(f + " LaunchTheme has text colors",
                    s.contains("android:textColorPrimary"));
        }
    }

    @Test
    public void themeColorsNeverLetsPlatformApisEscape() throws Exception {
        String t = read(SRC + "ThemeColors.java");
        assertTrue("system bar wrapped", t.contains("catch (Throwable ignored)"));
        assertTrue("static brand fallback", t.contains("ramp = dark"));
        assertTrue("NoSuchMethodError is an Error -> Throwable needed",
                t.contains("getInsetsController"));
        assertTrue("heights guarded", t.contains("getDimensionPixelSize(id)"));
    }

    @Test
    public void prefsMigrationIsImmuneToLegacyTypeConflicts() throws Exception {
        String p = read(SRC + "QuizPrefs.java");
        assertTrue("safeInt", p.contains("private int safeInt"));
        assertTrue("safeString", p.contains("private String safeString"));
        assertTrue("safeBoolean", p.contains("private boolean safeBoolean"));
        assertTrue("getAll not typed getter", p.contains("sp.getAll().get(key)"));
        assertTrue("timeout uses safeInt", p.contains("safeInt(\"timeout\", 30)"));
    }

    @Test
    public void notificationAndDatabaseMigrationsAreDefensive() throws Exception {
        String n = read(SRC + "QuizNotifier.java");
        assertTrue("channel creation guarded", n.contains("nm.createNotificationChannel(ch)"));
        int tryIdx = n.indexOf("try {");
        int chIdx = n.indexOf("nm.createNotificationChannel(ch)");
        assertTrue("channel create inside try", tryIdx >= 0 && tryIdx < chIdx);

        String k = read(SRC + "KnowledgeStore.java");
        assertTrue("idempotent ALTER", k.contains("PRAGMA table_info"));
        assertTrue("column existence check", k.contains("cols.contains(\"content_file\")"));
    }
}
