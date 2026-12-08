package com.samo.quizlite;

import org.junit.Test;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

import static org.junit.Assert.*;

/** Guards the v0.10.6 launch fallback against silent regressions. */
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

    @Test
    public void crashLogUsesFullScreenSafeModeNotDialog() throws Exception {
        String c = read(SRC + "CrashLog.java");
        assertTrue("programmatic safe screen", c.contains("showSafeScreen"));
        assertTrue("setContentView fallback", c.contains("a.setContentView(scroll)"));
        assertTrue("copy button", c.contains("复制日志"));
        assertTrue("retry button", c.contains("清除日志并重试正常启动"));
        assertFalse("no AlertDialog.show loop", c.contains("new AlertDialog"));
        assertFalse("no lambda in crash handler", c.contains("(thread, error) ->"));
    }

    @Test
    public void mainActivityIsWrappedInSafeShell() throws Exception {
        String m = read(SRC + "MainActivity.java");
        assertTrue("reads previous crash", m.contains("CrashLog.read(this)"));
        assertTrue("isolates setup", m.contains("private void setupFull()"));
        assertTrue("catches setup Throwable", m.contains("catch (Throwable t)"));
        assertTrue("setContentView guarded", m.contains("setContentView(R.layout.activity_main)"));
        assertFalse("no decorView.post dialog", m.contains("getWindow().getDecorView().post"));
    }

    @Test
    public void applicationInstallsHandlerDefensively() throws Exception {
        String a = read(SRC + "QuizApp.java");
        assertTrue(a.contains("CrashLog.install(this)"));
        assertTrue(a.contains("catch (Throwable ignored)"));
        assertTrue(a.contains("DocumentParser.installFactory"));
    }
}
