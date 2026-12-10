package com.samo.quizlite;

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
                            StandardCharsets.UTF_8)).append('\n');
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
