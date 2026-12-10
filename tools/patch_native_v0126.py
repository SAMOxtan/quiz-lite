#!/usr/bin/env python3
"""v0.12.6 native patch (idempotent).

#3 xlsx garbage: SAF display names often lose their extension on OEM /
   HarmonyOS document providers, so extension-based dispatch could send a
   binary container through the TEXT decoder -> mojibake at the head of the
   imported content. Detect by magic bytes FIRST, refuse unknown binary
   containers with an actionable message, and strip control/BOM/replacement
   noise from every extracted text. Also unzip only once (less jank).
#3 friendlier, faster picker: narrow MIME set + local-only + Downloads hint.
#4 REAL byte-level progress streamed over the JS bridge.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite")


def rep(src, old, new, label):
    if old not in src:
        raise SystemExit("PATCH_MISSING " + label)
    return src.replace(old, new, 1)


def main():
    # ==================================================== EnhancedParser
    p = os.path.join(J, "EnhancedParser.java")
    s = open(p, encoding="utf-8").read()
    if "public interface Progress" not in s:
        s = rep(s,
'''    public static class InstallResult {
        public boolean ok;
        public String message = "";
        public long bytes;
    }

    /** Download the plugin APK + its published SHA256, verify, unpack JNI libs. */
    public static InstallResult install(Context c) throws Exception {
        InstallResult r = new InstallResult();''',
'''    public static class InstallResult {
        public boolean ok;
        public String message = "";
        public long bytes;
    }

    /** Streamed, real download progress. pct < 0 means "unknown total". */
    public interface Progress {
        void on(String stage, int pct, String detail);
    }

    private static void emit(Progress cb, String stage, int pct, String detail) {
        if (cb != null) {
            try { cb.on(stage, pct, detail); } catch (Throwable ignored) {}
        }
    }

    private static String human(long n) {
        if (n < 1024) return n + " B";
        if (n < 1024 * 1024) return String.format("%.1f KB", n / 1024f);
        return String.format("%.1f MB", n / (1024f * 1024f));
    }

    /** Download the plugin APK + its published SHA256, verify, unpack JNI libs. */
    public static InstallResult install(Context c) throws Exception {
        return install(c, null);
    }

    public static InstallResult install(Context c, Progress cb) throws Exception {
        InstallResult r = new InstallResult();''', "EnhancedParser Progress")

        s = rep(s,
'''        String expected = new String(fetch(new URL(base + HASH_NAME), 4096),
                StandardCharsets.UTF_8).trim().split("\\\\s+")[0];''',
'''        emit(cb, "正在获取校验文件", 3, "读取 Release 公布的 SHA256");
        String expected = new String(fetch(new URL(base + HASH_NAME), 4096),
                StandardCharsets.UTF_8).trim().split("\\\\s+")[0];''', "stage hash")

        s = rep(s,
'''        MessageDigest md = MessageDigest.getInstance("SHA-256");
        long size = downloadTo(new URL(base + APK_NAME), tmp, md, MAX_PLUGIN_BYTES);
        String actual = hex(md.digest());''',
'''        MessageDigest md = MessageDigest.getInstance("SHA-256");
        emit(cb, "正在下载增强解析插件", 10, "准备连接…");
        long size = downloadTo(new URL(base + APK_NAME), tmp, md, MAX_PLUGIN_BYTES, cb);
        emit(cb, "正在校验 SHA256", 88, "已接收 " + human(size) + " · 校验完整性");
        String actual = hex(md.digest());''', "stage download")

        s = rep(s,
'''        unpackNativeLibs(c, dst);

        sp(c).edit()''',
'''        emit(cb, "正在解包 native 库", 95, "校验通过 · 写入插件目录");
        unpackNativeLibs(c, dst);
        emit(cb, "安装完成", 100, human(size));

        sp(c).edit()''', "stage unpack")

        s = rep(s,
'''    private static long downloadTo(URL url, File dst, MessageDigest md, long max)
            throws Exception {''',
'''    private static long downloadTo(URL url, File dst, MessageDigest md, long max,
                                   Progress cb) throws Exception {''', "downloadTo signature")

        s = rep(s,
'''            try (InputStream in = conn.getInputStream();
                 FileOutputStream out = new FileOutputStream(dst)) {
                byte[] buf = new byte[32768];
                long total = 0;
                int n;
                while ((n = in.read(buf)) > 0) {
                    out.write(buf, 0, n);
                    md.update(buf, 0, n);
                    total += n;
                    if (total > max) throw new IllegalStateException("下载内容超出上限");
                }
                out.flush();
                return total;
            }''',
'''            long len = conn.getContentLengthLong();   // API 24+, minSdk 26
            try (InputStream in = conn.getInputStream();
                 FileOutputStream out = new FileOutputStream(dst)) {
                byte[] buf = new byte[32768];
                long total = 0;
                int lastPct = -1;
                long lastChunk = -1;
                int n;
                while ((n = in.read(buf)) > 0) {
                    out.write(buf, 0, n);
                    md.update(buf, 0, n);
                    total += n;
                    if (total > max) throw new IllegalStateException("下载内容超出上限");
                    if (cb != null && len > 0) {
                        // 10%..85% is the download phase; never decreases.
                        int pct = 10 + (int) Math.min(75L, total * 75L / len);
                        if (pct != lastPct) {
                            lastPct = pct;
                            emit(cb, "正在下载增强解析插件", pct,
                                    human(total) + " / " + human(len));
                        }
                    } else if (cb != null) {
                        long chunk = total / (256 * 1024);
                        if (chunk != lastChunk) {
                            lastChunk = chunk;
                            emit(cb, "正在下载增强解析插件", -1,
                                    "已接收 " + human(total) + " · 服务器未提供总大小");
                        }
                    }
                }
                out.flush();
                return total;
            }''', "downloadTo body")

        open(p, "w", encoding="utf-8").write(s)
        print("EnhancedParser: real progress stream added")
    else:
        print("EnhancedParser progress already present")

    # ==================================================== HybridBridge
    p = os.path.join(J, "HybridBridge.java")
    s = open(p, encoding="utf-8").read()
    if '"__progress"' not in s:
        s = rep(s,
'''                    EnhancedParser.InstallResult r = EnhancedParser.install(app);''',
'''                    // Real byte-level progress on the SAME bridge channel.
                    // WebUiActivity.deliver() hops back to the main thread.
                    EnhancedParser.InstallResult r = EnhancedParser.install(app,
                            (stage, pct, detail) -> {
                                try {
                                    JSONObject o = new JSONObject();
                                    put(o, "stage", stage);
                                    put(o, "pct", pct);
                                    put(o, "detail", detail);
                                    callback.deliver("__progress", o.toString());
                                } catch (Throwable ignored) {}
                            });''', "HybridBridge progress")
        open(p, "w", encoding="utf-8").write(s)
        print("HybridBridge: __progress wiring added")
    else:
        print("HybridBridge progress already present")

    # ==================================================== WebUiActivity
    p = os.path.join(J, "WebUiActivity.java")
    s = open(p, encoding="utf-8").read()
    if 'EXTRA_LOCAL_ONLY' not in s:
        # imports
        s = rep(s, 'import android.app.Activity;',
                'import android.app.Activity;\nimport android.os.Build;', "import Build")
        s = rep(s, 'import android.net.Uri;',
                'import android.net.Uri;\nimport android.provider.DocumentsContract;\n'
                'import android.provider.MediaStore;', "import providers")

        s = rep(s,
'''            i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
            i.addCategory(Intent.CATEGORY_OPENABLE);
            i.setType("*/*");
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            if ("kb_import_file".equals(pendingKind)) {
                i.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{
                        "text/*", "application/pdf",
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        "application/msword", "application/octet-stream"});
            }''',
'''            i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
            i.addCategory(Intent.CATEGORY_OPENABLE);
            // A "*/*" type makes DocumentsUI enumerate EVERY provider
            // (cloud drives, SMB, galleries...) which is the picker lag the
            // user reported. Narrow to the formats we actually parse, and
            // stay local so no network provider is even queried.
            if ("kb_import_file".equals(pendingKind)) {
                i.setType("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
                i.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        "application/vnd.ms-excel",
                        "text/plain", "text/csv", "text/markdown",
                        "application/pdf"});
            } else {
                i.setType("application/octet-stream");
                i.putExtra(Intent.EXTRA_MIME_TYPES,
                        new String[]{"application/octet-stream", "*/*"});
            }
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            i.putExtra(Intent.EXTRA_LOCAL_ONLY, true);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                // Land directly in Downloads instead of the provider list.
                try {
                    i.putExtra(DocumentsContract.EXTRA_INITIAL_URI,
                            MediaStore.Downloads.getContentUri(
                                    MediaStore.VOLUME_EXTERNAL_PRIMARY));
                } catch (Throwable ignored) {}
            }''', "openFilePicker")
        open(p, "w", encoding="utf-8").write(s)
        print("WebUiActivity: narrow MIME + local-only + Downloads hint")
    else:
        print("WebUiActivity picker already optimised")

    # ==================================================== DocumentParser
    p = os.path.join(J, "DocumentParser.java")
    s = open(p, encoding="utf-8").read()
    if 'looksLikeBinary' not in s:
        old = '''        String ext = extension(fileName);
        r.detected = ext.isEmpty() ? "未知" : ext.toUpperCase();
        try {
            switch (ext) {
                case "txt": case "md": case "markdown": case "text":
                case "csv": case "tsv": case "csx":
                    parseDelimited(ext, bytes, r);
                    break;
                case "docx": case "xlsx":
                    parseOoxml(ext, bytes, r, factory);
                    break;
                case "xls": case "doc":
                    parseLegacyOle(ext, bytes, r);
                    break;
                case "pdf":
                    parsePdf(bytes, r);
                    break;
                default:
                    // Unknown extension: sniff the magic bytes before giving up.
                    if (isZip(bytes)) { parseOoxml(guessOoxml(bytes), bytes, r, factory); }
                    else if (isPdf(bytes)) { parsePdf(bytes, r); }
                    else if (isOle(bytes)) { parseLegacyOle("doc", bytes, r); }
                    else { parseDelimited("txt", bytes, r); }
                    break;
            }
        } catch (Throwable t) {'''
        new = '''        String ext = extension(fileName);
        r.detected = ext.isEmpty() ? "按内容识别" : ext.toUpperCase();
        try {
            // MAGIC BYTES FIRST. SAF/OEM document providers frequently strip
            // or rewrite DISPLAY_NAME (HarmonyOS returns e.g. "表格" with no
            // extension, or a numeric document id). Trusting that name used
            // to feed a ZIP/OLE2 binary into the TEXT decoder, which produced
            // a wall of mojibake at the head of the imported knowledge -- the
            // exact "开头很多乱七八糟的符号" report.
            if (isZip(bytes)) {
                Map<String, byte[]> parts = unzip(bytes);
                if (parts.isEmpty()) {
                    r.quality = Quality.FAILED;
                    r.note = "这个文件不是有效的 docx/xlsx（zip 结构读取失败、条目超限或包内无所需部件）";
                    return r;
                }
                String kind = parts.containsKey("xl/workbook.xml") ? "xlsx" : "docx";
                r.detected = kind.toUpperCase();
                parseOoxmlParts(kind, parts, r, factory);
            } else if (isPdf(bytes)) {
                r.detected = "PDF";
                parsePdf(bytes, r);
            } else if (isOle(bytes)) {
                r.detected = "OLE2 (xls/doc)";
                parseLegacyOle("doc", bytes, r);
            } else if (looksLikeBinary(bytes)) {
                r.quality = Quality.FAILED;
                r.text = "";
                r.note = "文件开头是二进制 / 加密内容，不是可识别的文本、表格或文档。"
                        + "常见于「旧版 xls 改名成 xlsx」「加密表格」「网盘占位文件」。"
                        + "请在 WPS / Office 里另存为 xlsx、csv 或 txt 后再导入，"
                        + "也可以直接用「粘贴文字」录入。";
                return r;
            } else {
                String k = ("csv".equals(ext) || "tsv".equals(ext) || "csx".equals(ext))
                        ? ext : "txt";
                parseDelimited(k, bytes, r);
            }
        } catch (Throwable t) {'''
        s = rep(s, old, new, "DocumentParser dispatch")

        # parseOoxml overload taking pre-read parts (one unzip instead of two)
        s = rep(s,
'''    private static void parseOoxml(String kind, byte[] bytes, Result r,
                                   XmlEvents.Factory factory) throws Exception {
        if (factory == null) {
            r.quality = Quality.FAILED;
            r.note = "XML 解析引擎未初始化，无法读取 docx/xlsx。请重启应用后重试。";
            return;
        }
        Map<String, byte[]> parts = unzip(bytes);''',
'''    private static void parseOoxml(String kind, byte[] bytes, Result r,
                                   XmlEvents.Factory factory) throws Exception {
        parseOoxmlParts(kind, unzip(bytes), r, factory);
    }

    /** Same extraction, but the caller already unzipped once. */
    private static void parseOoxmlParts(String kind, Map<String, byte[]> parts,
                                        Result r, XmlEvents.Factory factory)
            throws Exception {
        if (factory == null) {
            r.quality = Quality.FAILED;
            r.note = "XML 解析引擎未初始化，无法读取 docx/xlsx。请重启应用后重试。";
            return;
        }''', "parseOoxmlParts")

        # sanitize at the very end (AFTER the quality gate, so garbled PDFs
        # are still refused on their raw noise rather than being laundered)
        s = rep(s,
'''        if (r.text.trim().isEmpty()) {
            r.quality = Quality.FAILED;
            String generic = "没能从这个文件里提取出文字。建议用 Office / WPS 另存为 docx / xlsx / txt 后再导入。";
            // Keep the concrete diagnostic (e.g. "zip 条目超限" / "乱码过多") instead of
            // overwriting it -- the user needs to know WHY the file was refused.
            if (r.note == null || r.note.trim().isEmpty()) r.note = generic;
            else if (!r.note.contains(generic)) r.note = r.note + "\\n\\n" + generic;
            r.note = r.note + "\\n" + r.metrics.shortLine();
        }
        return r;''',
'''        if (r.text.trim().isEmpty()) {
            r.quality = Quality.FAILED;
            String generic = "没能从这个文件里提取出文字。建议用 Office / WPS 另存为 docx / xlsx / txt 后再导入。";
            // Keep the concrete diagnostic (e.g. "zip 条目超限" / "乱码过多") instead of
            // overwriting it -- the user needs to know WHY the file was refused.
            if (r.note == null || r.note.trim().isEmpty()) r.note = generic;
            else if (!r.note.contains(generic)) r.note = r.note + "\\n\\n" + generic;
            r.note = r.note + "\\n" + r.metrics.shortLine();
        }
        // Strip BOM / control / replacement characters that OEM XML producers
        // sometimes leave at the head of sharedStrings or a decoded text file.
        r.text = sanitize(r.text);
        return r;''', "sanitize at end")

        # helpers right before isZip
        s = rep(s,
'''    private static boolean isZip(byte[] b) {''',
'''    /** True when the head of the file is clearly not human-readable text.
        Guard threshold is deliberately conservative: real UTF-8/GB18030 text
        never contains this many NUL / C0 bytes in its first 512 bytes. */
    private static boolean looksLikeBinary(byte[] b) {
        int n = Math.min(b.length, 512);
        if (n == 0) return false;
        int bad = 0;
        for (int i = 0; i < n; i++) {
            int c = b[i] & 0xFF;
            if (c == 0 || (c < 0x09) || (c > 0x0D && c < 0x20)) bad++;
        }
        return bad * 10 >= n;   // >= 10% control bytes in the head
    }

    /** Remove BOM, C0/C1 controls, U+FFFD and lone surrogates. Keeps newlines,
        tabs and all printable CJK / punctuation (markdown headers included). */
    static String sanitize(String s) {
        if (s == null || s.isEmpty()) return "";
        StringBuilder b = new StringBuilder(s.length());
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '\\n' || c == '\\r' || c == '\\t') { b.append(c); continue; }
            if (c == '\\uFEFF' || c == '\\uFFFD' || c == '\\uFFFE' || c == '\\uFFFF') continue;
            if (c < 0x20 || (c >= 0x7F && c <= 0x9F)) continue;
            if (Character.isSurrogate(c)) {
                if (i + 1 < s.length() && Character.isLowSurrogate(s.charAt(i + 1))
                        && Character.isHighSurrogate(c)) {
                    b.append(c).append(s.charAt(++i));
                }
                continue;
            }
            b.append(c);
        }
        return b.toString();
    }

    private static boolean isZip(byte[] b) {''', "binary/sanitize helpers")

        open(p, "w", encoding="utf-8").write(s)
        print("DocumentParser: magic-first detection + binary guard + sanitize")
    else:
        print("DocumentParser already hardened")

    print("PATCH_NATIVE_V0126_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
