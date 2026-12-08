package com.samo.quizlite;

import org.junit.Test;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

import static org.junit.Assert.*;

/** Guards the v0.10.4 launcher icon against silent regressions. */
public class IconAssetsTest {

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
        fail("missing resource: " + rel);
        return "";
    }

    private static final String RES = "app/src/main/res/";

    @Test
    public void adaptiveIconWiresAllThreeLayers() throws Exception {
        for (String name : new String[]{"ic_launcher.xml", "ic_launcher_round.xml"}) {
            // API 26-32 (and vendor compatibility layers): background + foreground only.
            String v26 = read(RES + "mipmap-anydpi-v26/" + name);
            assertTrue(name + " v26 background", v26.contains("@drawable/ic_launcher_bg"));
            assertTrue(name + " v26 foreground", v26.contains("@drawable/ic_launcher_foreground"));
            assertFalse(name + " v26 must NOT carry <monochrome>",
                    v26.contains("<monochrome android:drawable"));
            // API 33+ gets the themed icon layer.
            String v33 = read(RES + "mipmap-anydpi-v33/" + name);
            assertTrue(name + " v33 background", v33.contains("@drawable/ic_launcher_bg"));
            assertTrue(name + " v33 foreground", v33.contains("@drawable/ic_launcher_foreground"));
            assertTrue(name + " v33 monochrome",
                    v33.contains("@drawable/ic_launcher_monochrome"));
        }
    }

    @Test
    public void legacyPngFallbacksExistForEveryDensity() throws Exception {
        for (String folder : new String[]{"mipmap-mdpi", "mipmap-hdpi", "mipmap-xhdpi",
                "mipmap-xxhdpi", "mipmap-xxxhdpi"}) {
            for (String name : new String[]{"ic_launcher.png", "ic_launcher_round.png"}) {
                File f = find(RES + folder + "/" + name);
                assertTrue(folder + "/" + name + " missing", f != null && f.isFile());
                assertTrue(folder + "/" + name + " empty", f.length() > 200);
            }
        }
    }

    private static File find(String rel) {
        File dir = new File(System.getProperty("user.dir"));
        for (int up = 0; up < 5; up++) {
            File c = new File(dir, rel);
            if (c.isFile()) return c;
            dir = dir.getParentFile();
            if (dir == null) break;
        }
        return null;
    }

    @Test
    public void backgroundUsesTheCurrentDesignTokens() throws Exception {
        String bg = read(RES + "drawable/ic_launcher_bg.xml");
        assertTrue("brand_start", bg.contains("#4659A8"));
        assertTrue("brand_center", bg.contains("#3B54C4"));
        assertTrue("brand_end", bg.contains("#2F3F92"));
        assertFalse("old high-chroma gradient is gone", bg.contains("#7280FF"));
        assertTrue("night variant exists",
                read(RES + "drawable-night/ic_launcher_bg.xml").contains("#1B2559"));
    }

    @Test
    public void foregroundIsTheNewCardAndKeepsTheSafeZone() throws Exception {
        String fg = read(RES + "drawable/ic_launcher_foreground.xml");
        assertTrue("108dp canvas", fg.contains("android:viewportWidth=\"108\""));
        assertTrue("card", fg.contains("#FFFFFFFF"));
        assertTrue("three answer lines", fg.split("strokeLineCap", -1).length - 1 == 3);
        assertTrue("trigger button", fg.contains("#FF3B54C4"));
        assertFalse("old lightning bolt is gone", fg.contains("M61,20"));
    }

    @Test
    public void monochromeUsesEvenOddKnockout() throws Exception {
        String m = read(RES + "drawable/ic_launcher_monochrome.xml");
        assertTrue(m.contains("android:fillType=\"evenOdd\""));
        assertTrue("card + 3 lines + button as subpaths", m.contains(" A10,10 "));
    }
}
