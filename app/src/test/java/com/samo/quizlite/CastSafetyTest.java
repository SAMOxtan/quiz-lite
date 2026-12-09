package com.samo.quizlite;

import org.junit.Test;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import static org.junit.Assert.*;

/**
 * Regression guard for the v0.10.6 launch crash:
 *
 *   java.lang.ClassCastException: android.widget.FrameLayout cannot be cast
 *   to android.widget.LinearLayout  (MainActivity.setupFull, line 163)
 *
 * findViewById() is generic but its result is a plain cast at bytecode level,
 * so a field declared with the wrong View subclass blows up during
 * onCreate -- long before any try/catch around "business" logic can help.
 * This test statically cross-checks EVERY field assignment against the tag
 * in the layout XML, so the next such typo fails CI instead of the phone.
 */
public class CastSafetyTest {

    private static final Set<String> GENERIC = new HashSet<>();
    static {
        GENERIC.add("View");
        GENERIC.add("ViewGroup");
        GENERIC.add("Object");
    }

    private static final Pattern TAG = Pattern.compile(
            "<([A-Za-z][\\w.]*)\\b([^>]*?)/?>", Pattern.DOTALL);
    private static final Pattern ID = Pattern.compile("android:id=\"@\\+id/(\\w+)\"");
    private static final Pattern FIELD = Pattern.compile(
            "\\b(?:private|protected|public)\\s+(?:final\\s+)?([\\w.]+)\\s+([^;=()]+?)\\s*;",
            Pattern.DOTALL);
    private static final Pattern REF = Pattern.compile(
            "\\b(\\w+)\\s*=\\s*findViewById\\(R\\.id\\.(\\w+)\\)");

    private static File find(String rel) {
        File dir = new File(System.getProperty("user.dir"));
        for (int up = 0; up < 5; up++) {
            File c = new File(dir, rel);
            if (c.exists()) return c;
            dir = dir.getParentFile();
            if (dir == null) break;
        }
        fail("missing path: " + rel);
        return null;
    }

    private static String text(File f) throws Exception {
        return new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8);
    }

    private static String simple(String s) {
        int i = s.lastIndexOf('.');
        return i >= 0 ? s.substring(i + 1) : s;
    }

    @Test
    public void everyFindViewByIdFieldMatchesItsLayoutTag() throws Exception {
        File layoutDir = find("app/src/main/res/layout");
        Map<String, String> tags = new HashMap<>();
        File[] layouts = layoutDir.listFiles((d, n) -> n.endsWith(".xml"));
        assertNotNull("layout dir", layouts);
        for (File f : layouts) {
            Matcher m = TAG.matcher(text(f));
            while (m.find()) {
                String tag = simple(m.group(1));
                Matcher im = ID.matcher(m.group(2));
                if (im.find()) tags.put(im.group(1), tag);
            }
        }
        assertTrue("layouts parsed", tags.size() > 50);

        File javaDir = find("app/src/main/java/com/samo/quizlite");
        File[] sources = javaDir.listFiles((d, n) -> n.endsWith(".java"));
        assertNotNull("java dir", sources);
        int checked = 0;
        StringBuilder errors = new StringBuilder();
        for (File f : sources) {
            String s = text(f);
            Map<String, String> types = new HashMap<>();
            Matcher fm = FIELD.matcher(s);
            while (fm.find()) {
                String typ = simple(fm.group(1));
                for (String raw : fm.group(2).split(",")) {
                    String name = raw.trim().split("=")[0].trim();
                    if (name.matches("\\w+")) types.put(name, typ);
                }
            }
            Matcher rm = REF.matcher(s);
            while (rm.find()) {
                String field = rm.group(1), rid = rm.group(2);
                String typ = types.get(field), tag = tags.get(rid);
                if (typ == null || tag == null || GENERIC.contains(typ)) continue;
                checked++;
                if (!typ.equals(tag)) {
                    errors.append(f.getName()).append(": ")
                          .append(field).append(" declared ").append(typ)
                          .append(" but R.id.").append(rid)
                          .append(" is <").append(tag).append(">\n");
                }
            }
        }
        assertTrue("should have checked some assignments", checked > 20);
        if (errors.length() > 0) fail("findViewById type mismatches:\n" + errors);
    }

    @Test
    public void triggerPreviewHostIsDeclaredAsFrameLayout() throws Exception {
        String m = text(find("app/src/main/java/com/samo/quizlite/MainActivity.java"));
        assertTrue("must import FrameLayout", m.contains("import android.widget.FrameLayout;"));
        assertTrue("field type",
                m.matches("(?s).*private\\s+FrameLayout\\s+triggerPreviewHost\\s*;.*"));
        assertFalse("must NOT be LinearLayout",
                m.matches("(?s).*private\\s+LinearLayout\\s+triggerColors\\s*,\\s*triggerPreviewHost\\s*;.*"));
        String layout = text(find("app/src/main/res/layout/activity_main.xml"));
        assertTrue("layout really is FrameLayout",
                layout.matches("(?s).*<FrameLayout\\s+android:id=\"@\\+id/trigger_preview_host\".*"));
    }
}
