#!/usr/bin/env python3
"""v0.12.5 native patch (idempotent).

* TriggerStyle/QuizPrefs/OverlayPreview: CUSTOM accent colour end-to-end
* HybridBridge: knowledge-base CRUD, RAG topK, history delete, SAF picker,
  state fields, remove open_native, live appearance rebuild
* WebUiActivity: SAF picker + result delivery, no native-page fallback
* Delete ALL four native UI Activities, their layouts and Manifest entries
* SafeModeActivity / QuizController: route shortcuts to the WebUI
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite")
RES = os.path.join(ROOT, "app/src/main/res")


def rw(path, pairs):
    s = open(path, encoding="utf-8").read()
    for a, b, label in pairs:
        if a not in s:
            raise SystemExit("PATCH_MISSING %s in %s" % (label, os.path.basename(path)))
        s = s.replace(a, b, 1)
    open(path, "w", encoding="utf-8").write(s)
    print("patched", os.path.basename(path), len(pairs), "sites")


def main():
    # ====================================================== 1. TriggerStyle
    p = os.path.join(J, "TriggerStyle.java")
    s = open(p, encoding="utf-8").read()
    if "COLOR_CUSTOM" not in s:
        a = '''    /** "brand" follows the wallpaper/theme accent; the rest are fixed presets. */
    public static final String COLOR_BRAND = "brand";
    public static final String[] COLOR_MODES = {"brand", "indigo", "teal", "coral", "violet"};
    public static final String[] COLOR_LABELS = {"跟随主题", "靛蓝", "青绿", "珊瑚", "紫罗兰"};
    /** RGB (no alpha) for the four fixed presets; brand is resolved at runtime. */
    public static final int[] COLOR_RGB = {
            0x000000, // brand placeholder -- caller supplies ThemeColors.Brand.center
            0x5C6BC0, // indigo
            0x00897B, // teal
            0xEF6C5A, // coral
            0x7E57C2  // violet
    };'''
        b = '''    /** v0.12.5: the accent UI offers exactly two choices -- follow the theme,
     *  or a user-picked custom colour. Presets are still available as quick
     *  swatches inside the colour panel, but are not separate modes. */
    public static final String COLOR_BRAND = "brand";
    public static final String COLOR_CUSTOM = "custom";
    public static final String[] COLOR_MODES = {COLOR_BRAND, COLOR_CUSTOM};
    public static final String[] COLOR_LABELS = {"跟随主题", "自定义"};
    public static final int CUSTOM_DEFAULT = 0x3B54C4;

    public static int normaliseCustom(int rgb) {
        int c = rgb & 0xFFFFFF;
        return c == 0 ? CUSTOM_DEFAULT : c;
    }

    public static String customHex(int rgb) {
        return String.format("#%06X", normaliseCustom(rgb));
    }

    /** Parse "#RRGGBB" (with or without '#'); falls back on malformed input. */
    public static int parseHex(String hex, int fallback) {
        if (hex == null) return fallback;
        try {
            String h = hex.trim().replace("#", "");
            if (h.length() != 6) return fallback;
            return normaliseCustom(Integer.parseInt(h, 16));
        } catch (Throwable t) {
            return fallback;
        }
    }'''
        rw(p, [(a, b, "color modes")])

        a2 = '''    public static String normaliseColor(String s) {
        if (s == null) return COLOR_BRAND;
        for (String m : COLOR_MODES) if (m.equals(s)) return m;
        return COLOR_BRAND;
    }'''
        b2 = '''    public static String normaliseColor(String s) {
        if (COLOR_CUSTOM.equals(s)) return COLOR_CUSTOM;
        return COLOR_BRAND;
    }'''
        rw(p, [(a2, b2, "normaliseColor")])

        a3 = '''    public static int rgb(String mode, int brandRgb) {
        int i = indexOfColor(mode);
        return i == 0 ? (brandRgb & 0xFFFFFF) : (COLOR_RGB[i] & 0xFFFFFF);
    }

    /** Full ARGB used by GradientDrawable.setColor(). */
    public static int argb(String mode, int brandRgb, int alpha) {
        int c = rgb(mode, brandRgb);
        return androidArgb(clampAlpha(alpha), (c >> 16) & 0xFF, (c >> 8) & 0xFF, c & 0xFF);
    }'''
        b3 = '''    public static int rgb(String mode, int brandRgb) {
        return rgb(mode, brandRgb, CUSTOM_DEFAULT);
    }

    public static int rgb(String mode, int brandRgb, int customRgb) {
        return COLOR_CUSTOM.equals(normaliseColor(mode))
                ? normaliseCustom(customRgb) : (brandRgb & 0xFFFFFF);
    }

    /** Full ARGB used by GradientDrawable.setColor(). */
    public static int argb(String mode, int brandRgb, int alpha) {
        return argb(mode, brandRgb, CUSTOM_DEFAULT, alpha);
    }

    public static int argb(String mode, int brandRgb, int customRgb, int alpha) {
        int c = rgb(mode, brandRgb, customRgb);
        return androidArgb(clampAlpha(alpha), (c >> 16) & 0xFF, (c >> 8) & 0xFF, c & 0xFF);
    }'''
        rw(p, [(a3, b3, "rgb/argb custom")])

        a4 = '''    public static String key(int size, String shape, String color, int alpha) {
        return clampSize(size) + "|" + normaliseShape(shape) + "|"
                + normaliseColor(color) + "|" + clampAlpha(alpha);
    }'''
        b4 = '''    public static String key(int size, String shape, String color, int alpha) {
        return key(size, shape, color, CUSTOM_DEFAULT, alpha);
    }

    public static String key(int size, String shape, String color, int customRgb, int alpha) {
        return clampSize(size) + "|" + normaliseShape(shape) + "|"
                + normaliseColor(color) + "|" + normaliseCustom(customRgb)
                + "|" + clampAlpha(alpha);
    }'''
        rw(p, [(a4, b4, "key custom")])

    # ========================================================= 2. QuizPrefs
    p = os.path.join(J, "QuizPrefs.java")
    s = open(p, encoding="utf-8").read()
    if "getTriggerCustomRgb" not in s:
        a = '''    public void setTriggerColorMode(String v) {
        sp.edit().putString("trigger_color", TriggerStyle.normaliseColor(v)).commit();
    }'''
        b = '''    public void setTriggerColorMode(String v) {
        sp.edit().putString("trigger_color", TriggerStyle.normaliseColor(v)).commit();
    }

    public int getTriggerCustomRgb() {
        return TriggerStyle.normaliseCustom(sp.getInt("trigger_custom_rgb",
                TriggerStyle.CUSTOM_DEFAULT));
    }
    public void setTriggerCustomRgb(int rgb) {
        sp.edit().putInt("trigger_custom_rgb", TriggerStyle.normaliseCustom(rgb)).commit();
    }'''
        rw(p, [(a, b, "custom rgb accessors")])
        rw(p, [("        public String triggerColorMode;\n",
                "        public String triggerColorMode;\n"
                "        public int triggerCustomRgb;\n", "Snapshot field"),
               ("        s.triggerColorMode = getTriggerColorMode();\n",
                "        s.triggerColorMode = getTriggerColorMode();\n"
                "        s.triggerCustomRgb = getTriggerCustomRgb();\n", "Snapshot value")])

    # ==================================================== 3. OverlayPreview
    p = os.path.join(J, "OverlayPreview.java")
    s = open(p, encoding="utf-8").read()
    if "customRgb" not in s:
        rw(p, [
            ("        public String colorMode = TriggerStyle.COLOR_BRAND;\n",
             "        public String colorMode = TriggerStyle.COLOR_BRAND;\n"
             "        public int customRgb = TriggerStyle.CUSTOM_DEFAULT;\n",
             "Style field"),
            ("            t.colorMode = s.triggerColorMode;\n",
             "            t.colorMode = s.triggerColorMode;\n"
             "            t.customRgb = s.triggerCustomRgb;\n", "Style.from"),
            ('''            return TriggerStyle.key(sizeDp, shape, colorMode, alpha) + "|" + cardTextSp;''',
             '''            return TriggerStyle.key(sizeDp, shape, colorMode, customRgb, alpha)
                    + "|" + cardTextSp;''', "Style.key"),
            ("        int fill = TriggerStyle.argb(style.colorMode, brandRgb, alpha);",
             "        int fill = TriggerStyle.argb(style.colorMode, brandRgb,\n"
             "                style.customRgb, alpha);", "createTrigger fill"),
            ("        bg.setColor(TriggerStyle.argb(style.colorMode, brandRgb, style.alpha));",
             "        bg.setColor(TriggerStyle.argb(style.colorMode, brandRgb,\n"
             "                style.customRgb, style.alpha));", "applyTriggerStyle fill"),
        ])

    # ======================================================= 4. QuizOverlay
    p = os.path.join(J, "QuizOverlay.java")
    s = open(p, encoding="utf-8").read()
    if "customRgb" not in s:
        # createTrigger already receives the Style which now carries customRgb
        print("QuizOverlay: uses OverlayPreview.Style (customRgb flows automatically)")

    # ======================================================= 5. HybridBridge
    p = os.path.join(J, "HybridBridge.java")
    s = open(p, encoding="utf-8").read()
    if '"accentIsCustom"' not in s:
        # ---- state fields
        rw(p, [
            ('            put(o, "version", "0.12.3");',
             '            put(o, "version", "0.12.5");', "version"),
            ('''            put(o, "accentLabel", TriggerStyle.COLOR_LABELS[
                    TriggerStyle.indexOfColor(p.getTriggerColorMode())]);''',
             '''            put(o, "accentLabel", TriggerStyle.COLOR_LABELS[
                    TriggerStyle.indexOfColor(p.getTriggerColorMode())]);
            put(o, "accentIsCustom",
                    TriggerStyle.COLOR_CUSTOM.equals(p.getTriggerColorMode()));
            put(o, "accentCustom", TriggerStyle.customHex(p.getTriggerCustomRgb()));
            put(o, "ragTopK", p.getRagTopK());''', "state accent/custom/ragTopK"),
        ])

        # ---- imports
        rw(p, [("import android.content.Intent;\n",
                "import android.content.Intent;\n"
                "import android.database.Cursor;\n"
                "import android.provider.OpenableColumns;\n", "imports")])

        # ---- remove open_native case
        a = '''            case "open_native": {
                String target = str(p, "activity", "knowledge");
                try {
                    Class<?> cls = "filter".equals(target) ? FilterActivity.class
                            : "history".equals(target) ? HistoryActivity.class
                            : "main".equals(target) ? MainActivity.class
                            : KnowledgeActivity.class;
                    Intent i = new Intent(app, cls);
                    String action = str(p, "action", "");
                    if (!action.isEmpty()) i.putExtra("ql_action", action);
                    activity.startActivity(i);
                    return result(true, action.isEmpty()
                            ? "已打开原生页面" : "已执行：" + action);
                } catch (Throwable t) {
                    return result(false, "无法打开：" + t.getMessage());
                }
            }
'''
        rw(p, [(a, "", "open_native removal")])

        # ---- side effects: custom accent + kb writes rebuild the overlay / index
        rw(p, [('                case "alpha": case "setting": case "accent":',
                '                case "alpha": case "setting": case "accent":\n'
                '                case "accent_custom":', "side effect accent_custom"),
               ('                case "config_new": case "kb_toggle": case "rule_add":\n'
                '                case "rule_delete": case "rule_toggle":',
                '                case "config_new": case "kb_toggle": case "rule_add":\n'
                '                case "rule_delete": case "rule_toggle":\n'
                '                case "kb_add": case "kb_update": case "kb_delete":',
                "side effect kb writes")])

        # ---- accent case now only handles 跟随主题
        a = '''            case "accent": {
                String label = str(p, "value", "");
                // One chip drives BOTH the app accent ramp and the floating
                // trigger colour. Writing only theme_mode was the reason the
                // real bubble never changed colour.
                for (int i = 0; i < TriggerStyle.COLOR_LABELS.length; i++) {
                    if (TriggerStyle.COLOR_LABELS[i].equals(label)) {
                        prefs.setTriggerColorMode(TriggerStyle.COLOR_MODES[i]);
                        if (i < ThemeColors.MODES.length) {
                            prefs.setThemeMode(ThemeColors.MODES[i]);
                        }
                        return result(true, "");
                    }
                }
                return result(false, "该配色暂未在本机启用");
            }'''
        b = '''            case "accent": {
                // "跟随主题" is the only non-custom choice; the custom colour
                // is written by accent_custom. Both write the SAME pref pair.
                prefs.setTriggerColorMode(TriggerStyle.COLOR_BRAND);
                prefs.setThemeMode(ThemeColors.WALLPAPER);
                return result(true, "");
            }
            case "accent_custom": {
                int rgb = TriggerStyle.parseHex(str(p, "hex", ""),
                        TriggerStyle.CUSTOM_DEFAULT);
                prefs.setTriggerCustomRgb(rgb);
                prefs.setTriggerColorMode(TriggerStyle.COLOR_CUSTOM);
                return result(true, TriggerStyle.customHex(rgb));
            }
            case "rag_topk": {
                prefs.setRagTopK(integer(p, "value", prefs.getRagTopK()));
                return result(true, "");
            }'''
        rw(p, [(a, b, "accent/custom/rag_topk")])

        # ---- knowledge base + history actions, inserted before history_clear
        anchor = '            case "history_clear": {'
        kb = r'''            // ---- Knowledge base: 100% HTML, no native Activity ----------
            case "kb_get": {
                long id = idOf(p);
                KnowledgeStore ks = new KnowledgeStore(app);
                try {
                    KnowledgeStore.Entry e = ks.get(id);
                    if (e == null) return result(false, "资料不存在");
                    String text = readEntry(ks, e);
                    JSONObject o = result(true, "");
                    put(o, "entry", new JSONObject()
                            .put("id", e.id).put("name", e.name)
                            .put("packages", e.packages)
                            .put("content", text).put("enabled", e.enabled));
                    return o;
                } finally { ks.close(); }
            }
            case "kb_add": case "kb_update": {
                long id = idOf(p);
                KnowledgeStore ks = new KnowledgeStore(app);
                try {
                    KnowledgeStore.Entry e = id > 0 ? ks.get(id)
                            : new KnowledgeStore.Entry();
                    if (e == null) e = new KnowledgeStore.Entry();
                    e.name = str(p, "name", "未命名资料");
                    e.packages = str(p, "packages", "");
                    e.enabled = p.optBoolean("enabled", true);
                    String text = str(p, "content", "");
                    if (text.trim().isEmpty()) return result(false, "资料内容不能为空");
                    if (ks.count() >= KnowledgeStore.MAX_LIBS && id <= 0) {
                        return result(false, "资料已达 " + KnowledgeStore.MAX_LIBS + " 条上限");
                    }
                    long newId = ks.upsert(e, text);
                    JSONObject o = result(true, id > 0 ? "已更新资料" : "已添加资料");
                    put(o, "id", newId);
                    return o;
                } finally { ks.close(); }
            }
            case "kb_delete": {
                long id = idOf(p);
                KnowledgeStore ks = new KnowledgeStore(app);
                try { ks.delete(id); } finally { ks.close(); }
                return result(true, "已删除资料");
            }
            case "kb_clear": {
                KnowledgeStore ks = new KnowledgeStore(app);
                try { ks.clear(); } finally { ks.close(); }
                try { MoonseekIndex.get(app).clear(); } catch (Throwable ignored) {}
                return result(true, "知识库与索引已清空");
            }
            case "history_delete": {
                long id = idOf(p);
                HistoryStore hs = new HistoryStore(app);
                try { hs.delete(id); } finally { hs.close(); }
                return result(true, "已删除记录");
            }
            /** SAF file pickers are launched by the WebUI host, not by a page. */
            case "kb_pick": {
                String kind = str(p, "kind", "");
                String cbId = str(p, "cbId", "");
                if (!(activity instanceof WebUiActivity)) {
                    return result(false, "文件选择器不可用");
                }
                try {
                    ((WebUiActivity) activity).openFilePicker(kind, cbId);
                    return result(true, "");
                } catch (Throwable t) {
                    return result(false, "打不开文件选择器：" + t.getMessage());
                }
            }
'''
        rw(p, [(anchor, kb + anchor, "kb actions")])

        # ---- helpers + SAF result delivery, inserted before testConnection
        anchor2 = "    private JSONObject testConnection() {"
        helpers = r'''    private static long idOf(JSONObject p) {
        try { return Long.parseLong(str(p, "id", "0")); }
        catch (Throwable t) { return 0L; }
    }

    private static String readEntry(KnowledgeStore ks, KnowledgeStore.Entry e) {
        if (!e.hasFullTextFile()) return e.content == null ? "" : e.content;
        StringBuilder sb = new StringBuilder();
        try (BufferedReader r = ks.openReader(e)) {
            char[] buf = new char[4096];
            int n;
            while ((n = r.read(buf)) > 0) {
                sb.append(buf, 0, n);
                if (sb.length() > KnowledgeStore.MAX_CONTENT_CHARS * 4) break;
            }
        } catch (Throwable t) {
            return e.content == null ? "" : e.content;
        }
        return sb.toString();
    }

    /** Called by WebUiActivity.onActivityResult after the SAF picker closes. */
    public void onFileResult(String kind, String cbId, android.net.Uri uri) {
        io.execute(() -> {
            JSONObject r;
            try { r = handleFile(kind, uri); }
            catch (Throwable t) { r = result(false, "文件处理失败：" + t.getMessage()); }
            final String json = r.toString();
            try { callback.deliver(cbId == null ? "" : cbId, json); }
            catch (Throwable t) { Log.e(TAG, "file result deliver failed", t); }
        });
    }

    private JSONObject handleFile(String kind, android.net.Uri uri) {
        if (uri == null) return result(false, "已取消选择");
        android.content.ContentResolver cr = app.getContentResolver();
        String name = displayName(cr, uri);
        if ("kb_export_snapshot".equals(kind)) {
            java.io.File src = MoonseekIndex.get(app).snapshotFile();
            if (!src.isFile()) return result(false, "还没有可导出的索引，先重建一次");
            try (java.io.InputStream in = new java.io.FileInputStream(src);
                 java.io.OutputStream out = cr.openOutputStream(uri)) {
                if (out == null) throw new java.io.IOException("no output stream");
                byte[] buf = new byte[8192];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                out.flush();
                return result(true, "快照已导出");
            } catch (Throwable t) {
                return result(false, "导出失败：" + t.getMessage());
            }
        }
        byte[] bytes = readUri(cr, uri, "kb_import_snapshot".equals(kind)
                ? 64 * 1024 * 1024 : DocumentParser.MAX_FILE_BYTES);
        if (bytes.length == 0) return result(false, "文件为空或无法读取");
        if ("kb_import_snapshot".equals(kind)) {
            try {
                MoonseekIndex.Status st = MoonseekIndex.get(app).loadSnapshot(bytes);
                return st.ready
                        ? result(true, "快照已载入：" + st.docs + " 个片段")
                        : result(false, "快照载入失败：" + st.message);
            } catch (Throwable t) {
                return result(false, "快照载入失败：" + t.getMessage());
            }
        }
        // kb_import_file: parse, then let the HTML form review before saving.
        DocumentParser.Result parsed = DocumentParser.parse(name, bytes);
        if (!parsed.usable()) {
            return result(false, "无法提取文字：" + (parsed.note == null
                    ? "不支持的格式或扫描件" : parsed.note));
        }
        String text = parsed.fullText == null || parsed.fullText.isEmpty()
                ? parsed.text : parsed.fullText;
        JSONObject o = result(true, "已解析：" + name);
        put(o, "name", name);
        put(o, "text", text == null ? "" : text);
        put(o, "detected", parsed.detected == null ? "" : parsed.detected);
        put(o, "quality", parsed.quality.name());
        return o;
    }

    private static byte[] readUri(android.content.ContentResolver cr,
                                  android.net.Uri uri, int max) {
        try (java.io.InputStream in = cr.openInputStream(uri)) {
            if (in == null) return new byte[0];
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[32768];
            int n;
            while ((n = in.read(buf)) > 0) {
                bos.write(buf, 0, n);
                if (bos.size() > max) break;
            }
            return bos.toByteArray();
        } catch (Throwable t) {
            return new byte[0];
        }
    }

    private static String displayName(android.content.ContentResolver cr,
                                      android.net.Uri uri) {
        try (Cursor c = cr.query(uri, null, null, null, null)) {
            if (c != null && c.moveToFirst()) {
                int i = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (i >= 0) {
                    String n = c.getString(i);
                    if (n != null && !n.isEmpty()) return n;
                }
            }
        } catch (Throwable ignored) {}
        return "导入的资料";
    }

'''
        rw(p, [(anchor2, helpers + anchor2, "SAF helpers")])

    # ====================================================== 6. WebUiActivity
    p = os.path.join(J, "WebUiActivity.java")
    s = open(p, encoding="utf-8").read()
    if "openFilePicker" not in s:
        rw(p, [
            ("import android.content.Intent;\n",
             "import android.content.Intent;\nimport android.net.Uri;\n", "Uri import"),
            ("    private WebView web;\n    private HybridBridge bridge;\n",
             "    private static final int REQ_FILE = 71;\n"
             "    private WebView web;\n    private HybridBridge bridge;\n"
             "    private String pendingKind = \"\", pendingCb = \"\";\n", "fields"),
            ("WebView creation failure -> crash log + native MainActivity fallback.",
             "WebView creation failure -> crash log + diagnostics screen." , "doc"),
        ])
        a = '''    @Override
    protected void onResume() {'''
        b = '''    /** SAF picker: the WebUI is the ONLY UI; the system file picker is a
     *  system Activity, not one of our own native pages. */
    void openFilePicker(String kind, String cbId) {
        pendingKind = kind == null ? "" : kind;
        pendingCb = cbId == null ? "" : cbId;
        Intent i;
        if ("kb_export_snapshot".equals(pendingKind)) {
            i = new Intent(Intent.ACTION_CREATE_DOCUMENT);
            i.addCategory(Intent.CATEGORY_OPENABLE);
            i.setType("application/octet-stream");
            i.putExtra(Intent.EXTRA_TITLE, "quizlite-index.msk3");
        } else {
            i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
            i.addCategory(Intent.CATEGORY_OPENABLE);
            i.setType("*/*");
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            if ("kb_import_file".equals(pendingKind)) {
                i.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{
                        "text/*", "application/pdf",
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        "application/msword", "application/octet-stream"});
            }
        }
        startActivityForResult(i, REQ_FILE);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != REQ_FILE || bridge == null) return;
        Uri uri = (resultCode == RESULT_OK && data != null) ? data.getData() : null;
        bridge.onFileResult(pendingKind, pendingCb, uri);
        pendingKind = ""; pendingCb = "";
    }

    @Override
    protected void onResume() {'''
        rw(p, [(a, b, "SAF picker")])
        # fallbackToNative -> diagnostics
        a2 = '''    private void fallbackToNative(Throwable t) {'''
        if a2 in s:
            start = s.find(a2)
            end = s.find("    @Override\n    protected void onResume()", start)
            body = '''    private void fallbackToNative(Throwable t) {
        // There is NO native UI page any more. A WebView kernel failure is a
        // fatal host condition: record it and show the pure-platform safe
        // screen instead of silently opening a second, divergent settings UI.
        try { CrashLog.record(this, t); } catch (Throwable ignored) {}
        try { CrashLog.showSafeScreen(this, "无法加载界面",
                "WebView 内核不可用，已记录诊断信息。\\n" + t); }
        catch (Throwable ignored) {}
        finish();
    }

'''
            s = s[:start] + body + s[end:]
            open(p, "w", encoding="utf-8").write(s)
            print("WebUiActivity: fallback -> diagnostics")

    # ==================================================== 7. SafeModeActivity
    p = os.path.join(J, "SafeModeActivity.java")
    if "Second-level fallback" in open(p, encoding="utf-8").read():
        rw(p, [('''            // Second-level fallback: if the WebUI host cannot be started at all,
            // try the original native settings UI before giving up.
            try {
                startActivity(new Intent(this, MainActivity.class));
                finish();
                return;
            } catch (Throwable t2) {
                try { CrashLog.record(this, t2); } catch (Throwable ignored) {}
            }
''', '''            // No native UI page exists any more: record and show diagnostics.
''', "SafeMode fallback")])

    # ====================================================== 8. QuizController
    p = os.path.join(J, "QuizController.java")
    if "new Intent(app, MainActivity.class)" in open(p, encoding="utf-8").read():
        rw(p, [('''            @Override public void onSettings() {
                Intent i = new Intent(app, MainActivity.class);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                try { app.startActivity(i); } catch (Throwable ignored) {}
            }
            @Override public void onHistory() {
                Intent i = new Intent(app, HistoryActivity.class);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                try { app.startActivity(i); } catch (Throwable ignored) {}
            }''', '''            @Override public void onSettings() {
                Intent i = new Intent(app, WebUiActivity.class);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                try { app.startActivity(i); } catch (Throwable ignored) {}
            }
            @Override public void onHistory() {
                Intent i = new Intent(app, WebUiActivity.class);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                i.putExtra("ql_view", "history");
                try { app.startActivity(i); } catch (Throwable ignored) {}
            }''', "QuizController shortcuts")])

    # =========================================================== 9. Manifest
    p = os.path.join(ROOT, "app/src/main/AndroidManifest.xml")
    s = open(p, encoding="utf-8").read()
    for block in [
        '''        <activity
            android:name=".MainActivity"
            android:exported="false"
            android:launchMode="singleTop"
            android:theme="@style/LaunchTheme"
            android:windowSoftInputMode="adjustResize" />

''',
        '''        <activity
            android:name=".HistoryActivity"
            android:exported="false"
            android:label="@string/history_title"
            android:windowSoftInputMode="adjustResize" />

''',
        '''        <activity
            android:name=".KnowledgeActivity"
            android:exported="false"
            android:label="@string/knowledge_title"
            android:windowSoftInputMode="adjustResize" />

''',
        '''        <activity
            android:name=".FilterActivity"
            android:exported="false"
            android:label="@string/filter_title"
            android:windowSoftInputMode="adjustResize" />

''',
    ]:
        if block in s:
            s = s.replace(block, "", 1)
    open(p, "w", encoding="utf-8").write(s)
    print("Manifest: removed 4 native UI Activity entries")

    # ====================================================== 10. delete files
    deleted = []
    for name in ["MainActivity.java", "KnowledgeActivity.java",
                 "HistoryActivity.java", "FilterActivity.java"]:
        f = os.path.join(J, name)
        if os.path.isfile(f):
            os.remove(f); deleted.append(name)
    for name in ["activity_main.xml", "activity_knowledge.xml",
                 "activity_history.xml", "dialog_knowledge.xml",
                 "dialog_scan.xml", "item_history.xml", "item_knowledge.xml",
                 "spinner_item.xml"]:
        f = os.path.join(RES, "layout", name)
        if os.path.isfile(f):
            os.remove(f); deleted.append("layout/" + name)
    print("deleted", len(deleted), "native UI files:", ", ".join(deleted))

    print("PATCH_NATIVE_V0125_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
