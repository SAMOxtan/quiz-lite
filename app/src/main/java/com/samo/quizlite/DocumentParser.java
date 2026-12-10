package com.samo.quizlite;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.Charset;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.zip.Inflater;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * Zero-dependency document text extraction. Pure JDK (java.util.zip + platform XML parser
 * injected through XmlEvents), so it runs unchanged on Android and is unit-testable on the
 * JVM. No Apache POI, no PdfBox, no Commons CSV -- nothing enters the APK.
 *
 * v0.4.1 changes:
 *  - OOXML is parsed with a real streaming XML parser instead of regex (CDATA, numeric
 *    character references, namespaces, DOCTYPE rejection / XXE defence).
 *  - Three hard ZIP limits (entry count / per-entry bytes / compression ratio) against
 *    zip bombs; parts are read into memory only, never extracted to disk.
 *  - Every extracted text goes through ExtractionQuality: garbled PDF / OLE2 output is
 *    REFUSED rather than silently stored in a knowledge base.
 *
 * Quality tiers:
 *   GOOD        -- txt / md / csv / docx / xlsx: structure parsed properly.
 *   BEST_EFFORT -- xls / doc / pdf: quality gate must still pass to be usable.
 *   FAILED      -- empty, no text layer, garbled, or malformed.
 */
public final class DocumentParser {
    private DocumentParser() {}

    /** Keep in sync with KnowledgeStore.MAX_CONTENT_CHARS. Duplicated on purpose so this
     *  class stays pure JDK and can be compiled/tested without android.jar. */
    public static final int MAX_OUTPUT_CHARS = 8000;
    public static final int MAX_FILE_BYTES = 12 * 1024 * 1024;

    /** ZIP hardening. These are real byte counters, not the forgeable ZipEntry.size field. */
    public static final int MAX_ZIP_ENTRIES = 256;
    public static final int MAX_PART_BYTES = 4 * 1024 * 1024;
    public static final int MAX_UNCOMPRESSED_TOTAL = 12 * 1024 * 1024;
    public static final long MAX_COMPRESSION_RATIO = 200L;

    private static volatile XmlEvents.Factory sFactory;

    /** Called once at app start (QuizApp). JVM tests pass a factory explicitly instead. */
    public static void installFactory(XmlEvents.Factory f) { sFactory = f; }

    public enum Quality { GOOD, BEST_EFFORT, FAILED }

    public static class Result {
        public Quality quality = Quality.FAILED;
        /** Preview shown in the editor (<= MAX_CONTENT_CHARS). */
        public String text = "";
        /**
         * Untruncated text from the enhanced parser. Empty when the built-in
         * parser produced the result (it already caps at MAX_OUTPUT_CHARS).
         * The knowledge store keeps this in a private file so the indexer sees
         * the WHOLE document instead of only the first 8000 characters.
         */
        public String fullText = "";
        /** Preferred: Rust wrote the untruncated text straight to this private file. */
        public String fullTextPath = "";
        /** Character count of the FULL text (may exceed MAX_CONTENT_CHARS). */
        public long fullChars;
        public int tables;
        public String note = "";
        public String detected = "";
        /** Populated for every parse: the UI shows this so quality is never implicit. */
        public ExtractionQuality.Metrics metrics = ExtractionQuality.of("");

        public boolean usable() {
            return quality != Quality.FAILED && !text.trim().isEmpty();
        }
    }

    public static final String SUPPORTED =
            "txt / md / csv / docx / xlsx / xls / doc / pdf";

    // ------------------------------------------------------------------ dispatch

    /** Android entry point: uses the factory installed by QuizApp. */
    public static Result parse(String fileName, byte[] bytes) {
        return parse(fileName, bytes, sFactory);
    }

    /** Explicit factory: used by JVM unit tests (StAX) and by any caller that wants to
     *  control which real XML parser is used. */
    public static Result parse(String fileName, byte[] bytes, XmlEvents.Factory factory) {
        Result r = new Result();
        if (bytes == null || bytes.length == 0) {
            r.note = "文件为空或读取失败";
            return r;
        }
        if (bytes.length > MAX_FILE_BYTES) {
            r.note = "文件超过 12MB，请先拆分或精简";
            return r;
        }
        String ext = extension(fileName);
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
                // The SAF display name is untrusted and often has NO extension
                // at all. A .csv that arrived as "表格" used to be imported as
                // raw text -- not mojibake, but the "表头: 值" structure was
                // silently lost. Sniff the CONTENT instead of the name.
                String raw = decode(bytes);
                String k = ("csv".equals(ext) || "tsv".equals(ext) || "csx".equals(ext))
                        ? ext : "txt";
                char sep = "txt".equals(k) ? sniffDelimiter(raw) : 0;
                if (sep != 0) {
                    k = (sep == '\t') ? "tsv" : "csv";
                    parseDelimitedText(k, raw, r);
                    r.note += "\n（文件名未带扩展名，按内容识别为表格）";
                } else {
                    parseDelimitedText(k, raw, r);
                }
            }
        } catch (Throwable t) {
            r.quality = Quality.FAILED;
            r.text = "";
            r.note = "解析出错：" + (t.getMessage() == null
                    ? t.getClass().getSimpleName() : t.getMessage());
            return r;
        }
        r.text = cap(r.text);
        r.metrics = ExtractionQuality.of(r.text);

        // Hard gate on best-effort formats: never let garbled binary/PDF noise reach the model.
        if (r.quality == Quality.BEST_EFFORT && !r.metrics.usable()) {
            r.quality = Quality.FAILED;
            r.text = "";
            r.note = r.metrics.verdictLabel() + "\n" + r.metrics.advice()
                    + "\n\n原始检测：" + r.metrics.shortLine() + "\n" + r.note;
            return r;
        }
        if (r.quality == Quality.GOOD && r.metrics.verdict == ExtractionQuality.Verdict.GARBLED) {
            r.note += "\n⚠ 检测到疑似乱码（" + r.metrics.shortLine()
                    + "），请核对内容后再保存。";
        }
        if (r.text.trim().isEmpty()) {
            r.quality = Quality.FAILED;
            String generic = "没能从这个文件里提取出文字。建议用 Office / WPS 另存为 docx / xlsx / txt 后再导入。";
            // Keep the concrete diagnostic (e.g. "zip 条目超限" / "乱码过多") instead of
            // overwriting it -- the user needs to know WHY the file was refused.
            if (r.note == null || r.note.trim().isEmpty()) r.note = generic;
            else if (!r.note.contains(generic)) r.note = r.note + "\n\n" + generic;
            r.note = r.note + "\n" + r.metrics.shortLine();
        }
        // Strip BOM / control / replacement characters that OEM XML producers
        // sometimes leave at the head of sharedStrings or a decoded text file.
        r.text = sanitize(r.text);
        return r;
    }

    private static String extension(String name) {
        if (name == null) return "";
        int slash = Math.max(name.lastIndexOf('/'), name.lastIndexOf('\\'));
        String s = slash >= 0 ? name.substring(slash + 1) : name;
        int dot = s.lastIndexOf('.');
        if (dot < 0 || dot == s.length() - 1) return "";
        return s.substring(dot + 1).toLowerCase().trim();
    }

    // ------------------------------------------------------------------ plain text / csv

    private static void parseDelimited(String ext, byte[] bytes, Result r) {
        parseDelimitedText(ext, decode(bytes), r);
    }

    /** Same parsing, but the caller already decoded once (no double decode). */
    private static void parseDelimitedText(String ext, String raw, Result r) {
        if (ext.equals("csv") || ext.equals("tsv") || ext.equals("csx")) {
            char sep = ext.equals("tsv") ? '\t' : ',';
            r.text = csvToText(raw, sep);
            r.quality = Quality.GOOD;
            r.note = "表格已转成「表头: 值」逐行文本，便于模型核对。";
            int ragged = csvRaggedCount(raw, sep);
            if (ragged > 0) {
                r.note += "\n⚠ 有 " + ragged
                        + " 行的字段数与表头不一致（RFC 4180 要求每行字段数一致）："
                        + "缺列留空、多列按「列N」保留，未静默丢弃，请核对原表。";
            }
        } else {
            r.text = raw.replace("\r\n", "\n").replace('\r', '\n');
            r.quality = Quality.GOOD;
            r.note = ext.equals("md") || ext.equals("markdown")
                    ? "Markdown 原文已导入（保留标记）。" : "纯文本原文已导入。";
        }
    }

    /** Content-based table detection for files whose extension was lost by an
        OEM document provider. Strict: >=2 non-empty rows, >=2 columns, and
        EVERY row has the same column count, so ordinary prose is never
        mistaken for a spreadsheet. Returns 0 when it is not a table. */
    static char sniffDelimiter(String raw) {
        if (raw == null || raw.isEmpty() || raw.length() > 200_000) return 0;
        for (char sep : new char[]{',', '\t'}) {
            List<List<String>> rows = parseCsvRows(raw, sep);
            if (rows.size() < 2) continue;
            int cols = rows.get(0).size();
            if (cols < 2) continue;
            boolean uniform = true;
            for (List<String> row : rows) {
                if (row.size() != cols) { uniform = false; break; }
            }
            if (uniform) return sep;
        }
        return 0;
    }

    /** Encoding sniff: BOM -> strict UTF-8 -> GB18030 (Chinese Windows exports). */
    static String decode(byte[] bytes) {
        if (bytes.length >= 3 && (bytes[0] & 0xFF) == 0xEF
                && (bytes[1] & 0xFF) == 0xBB && (bytes[2] & 0xFF) == 0xBF) {
            return new String(bytes, 3, bytes.length - 3, Charset.forName("UTF-8"));
        }
        if (bytes.length >= 2 && (bytes[0] & 0xFF) == 0xFF && (bytes[1] & 0xFF) == 0xFE) {
            return new String(bytes, 2, bytes.length - 2, Charset.forName("UTF-16LE"));
        }
        if (bytes.length >= 2 && (bytes[0] & 0xFF) == 0xFE && (bytes[1] & 0xFF) == 0xFF) {
            return new String(bytes, 2, bytes.length - 2, Charset.forName("UTF-16BE"));
        }
        try {
            // Strict decoder: throws on invalid UTF-8, which is exactly what we want for sniffing.
            java.nio.charset.CharsetDecoder d = Charset.forName("UTF-8").newDecoder()
                    .onMalformedInput(java.nio.charset.CodingErrorAction.REPORT)
                    .onUnmappableCharacter(java.nio.charset.CodingErrorAction.REPORT);
            return d.decode(java.nio.ByteBuffer.wrap(bytes)).toString();
        } catch (Throwable ignored) {
            try { return new String(bytes, Charset.forName("GB18030")); }
            catch (Throwable t) { return new String(bytes, Charset.forName("UTF-8")); }
        }
    }

    /** CSV -> "列: 值" lines. Handles quoted fields, embedded commas and escaped quotes. */
    static String csvToText(String raw, char sep) {
        List<List<String>> rows = parseCsvRows(raw, sep);
        if (rows.isEmpty()) return "";
        List<String> header = rows.get(0);
        StringBuilder out = new StringBuilder();
        for (int i = 1; i < rows.size(); i++) {
            List<String> row = rows.get(i);
            boolean blank = true;
            StringBuilder line = new StringBuilder();
            line.append("第 ").append(i).append(" 行：");
            for (int c = 0; c < row.size(); c++) {
                // RFC 4180: spaces are part of the field. Only trim to test emptiness,
                // never to change the value that is handed to the model.
                String v = row.get(c);
                if (v.trim().isEmpty()) continue;
                blank = false;
                String col = c < header.size() && !header.get(c).trim().isEmpty()
                        ? header.get(c).trim() : ("列" + (c + 1));
                if (line.length() > 0 && line.charAt(line.length() - 1) != '：') line.append("；");
                line.append(col).append(": ").append(v);
            }
            if (!blank) out.append(line).append('\n');
        }
        if (out.length() == 0 && !header.isEmpty()) {
            return "表头：" + String.join("、", header);
        }
        return out.toString().trim();
    }

    /** Number of records whose field count differs from the header (RFC 4180 §2.4). */
    static int csvRaggedCount(String raw, char sep) {
        List<List<String>> rows = parseCsvRows(raw, sep);
        if (rows.size() < 2) return 0;
        int expected = rows.get(0).size();
        int bad = 0;
        for (int i = 1; i < rows.size(); i++) {
            List<String> row = rows.get(i);
            // A single trailing empty field from a final newline is not a real record.
            boolean onlyEmpty = true;
            for (String s : row) if (s != null && !s.trim().isEmpty()) { onlyEmpty = false; break; }
            if (onlyEmpty) continue;
            if (row.size() != expected) bad++;
        }
        return bad;
    }

    private static List<List<String>> parseCsvRows(String raw, char sep) {
        List<List<String>> rows = new ArrayList<>();
        List<String> row = new ArrayList<>();
        StringBuilder field = new StringBuilder();
        boolean quoted = false;
        String s = raw.replace("\r\n", "\n").replace('\r', '\n');
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (quoted) {
                if (c == '"') {
                    if (i + 1 < s.length() && s.charAt(i + 1) == '"') { field.append('"'); i++; }
                    else quoted = false;
                } else field.append(c);
            } else if (c == '"' && field.length() == 0) {
                quoted = true;
            } else if (c == sep) {
                row.add(field.toString()); field.setLength(0);
            } else if (c == '\n') {
                row.add(field.toString()); field.setLength(0);
                rows.add(row); row = new ArrayList<>();
            } else {
                field.append(c);
            }
        }
        if (field.length() > 0 || !row.isEmpty()) {
            row.add(field.toString());
            rows.add(row);
        }
        return rows;
    }

    // ------------------------------------------------------------------ OOXML (docx / xlsx)

    private static void parseOoxml(String kind, byte[] bytes, Result r,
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
        }
        if (parts.isEmpty()) {
            r.quality = Quality.FAILED;
            r.note = "这个文件不是有效的 docx/xlsx（zip 结构读取失败、条目超限或包内无所需部件）";
            return;
        }
        if ("xlsx".equals(kind)) {
            r.text = OoxmlReader.xlsxToText(parts, factory);
            r.quality = Quality.GOOD;
            r.note = "工作表已转成「表头: 值」逐行文本；使用工作簿里的真实表名，"
                    + "并按 ECMA-376 单元格类型区分共享字符串 / 内联文本 / 布尔 / 错误 / 日期 / 公式缓存。";
        } else {
            byte[] doc = find(parts, "word/document.xml");
            r.text = doc == null ? "" : OoxmlReader.docxToText(doc, factory);
            r.quality = Quality.GOOD;
            r.note = "Word 正文按段落提取（真 XML 解析器处理 CDATA 与字符引用；图片与复杂表格结构不保留）。";
        }
    }

    private static String guessOoxml(byte[] bytes) {
        Map<String, byte[]> parts = unzip(bytes);
        return find(parts, "xl/workbook.xml") != null ? "xlsx" : "docx";
    }

    /** Whitelist-only, in-memory ZIP read. Three independent caps against zip bombs:
     *  entry count, per-entry inflated bytes, and total inflated bytes, plus an early
     *  compression-ratio warning. No part is ever written to disk, so Zip Slip cannot apply. */
    private static Map<String, byte[]> unzip(byte[] bytes) {
        Map<String, byte[]> out = new LinkedHashMap<>();
        try (ZipInputStream zis = new ZipInputStream(new ByteArrayInputStream(bytes))) {
            ZipEntry e;
            int entries = 0;
            long total = 0;
            while ((e = zis.getNextEntry()) != null) {
                if (++entries > MAX_ZIP_ENTRIES) break;
                String name = e.getName();
                if (name == null || name.startsWith("/") || name.contains("..")
                        || name.indexOf('\0') >= 0) {
                    zis.closeEntry();
                    continue;
                }
                boolean wanted = name.equals("word/document.xml")
                        || name.equals("xl/sharedStrings.xml")
                        || name.equals("xl/workbook.xml")
                        || name.equals("xl/_rels/workbook.xml.rels")
                        || (name.startsWith("xl/worksheets/") && name.endsWith(".xml"));
                if (!wanted || e.isDirectory()) { zis.closeEntry(); continue; }

                // ZipEntry metadata is forgeable, so it is only an early warning;
                // the real limits below count actual inflated bytes.
                long declared = e.getSize();
                long compressed = e.getCompressedSize();
                if (declared > 1024 * 1024 && compressed > 0
                        && declared / Math.max(1L, compressed) > MAX_COMPRESSION_RATIO) {
                    zis.closeEntry();
                    continue;
                }

                ByteArrayOutputStream bos = new ByteArrayOutputStream();
                byte[] buf = new byte[8192];
                int n;
                long part = 0;
                boolean overflow = false;
                while ((n = zis.read(buf)) > 0) {
                    part += n;
                    total += n;
                    if (part > MAX_PART_BYTES || total > MAX_UNCOMPRESSED_TOTAL) {
                        overflow = true;
                        break;
                    }
                    bos.write(buf, 0, n);
                }
                zis.closeEntry();
                if (overflow) break;
                out.put(name, bos.toByteArray());
            }
        } catch (Throwable ignored) {}
        return out;
    }

    private static byte[] find(Map<String, byte[]> parts, String exact) {
        return parts.get(exact);
    }

    // docx / xlsx extraction now lives in OoxmlReader: a real streaming XML parser
    // (Android XmlPullParser in the app, StAX in JVM tests) instead of regex.

    static String cellsToText(List<List<String>> rows) {
        if (rows.isEmpty()) return "";
        List<String> header = rows.get(0);
        StringBuilder out = new StringBuilder();
        for (int i = 1; i < rows.size(); i++) {
            List<String> row = rows.get(i);
            boolean blank = true;
            StringBuilder line = new StringBuilder("第 " + i + " 行：");
            for (int c = 0; c < row.size(); c++) {
                String v = row.get(c) == null ? "" : row.get(c).trim();
                if (v.isEmpty()) continue;
                blank = false;
                String col = c < header.size() && header.get(c) != null
                        && !header.get(c).trim().isEmpty()
                        ? header.get(c).trim() : ("列" + (c + 1));
                if (line.charAt(line.length() - 1) != '：') line.append("；");
                line.append(col).append(": ").append(v);
            }
            if (!blank) out.append(line).append('\n');
        }
        if (out.length() == 0) return "表头：" + String.join("、", header);
        return out.toString().trim();
    }

    /** "C12" -> 2 (zero-based). Returns 0 when absent. */
    static int colIndex(String ref) {
        if (ref == null) return 0;
        int n = 0;
        for (int i = 0; i < ref.length(); i++) {
            char c = ref.charAt(i);
            if (c >= 'A' && c <= 'Z') n = n * 26 + (c - 'A' + 1);
            else if (c >= 'a' && c <= 'z') n = n * 26 + (c - 'a' + 1);
            else break;
        }
        return Math.max(0, n - 1);
    }

    // ------------------------------------------------------------------ legacy OLE2 (xls / doc)

    private static void parseLegacyOle(String ext, byte[] bytes, Result r) {
        String s = extractReadableBinary(bytes);
        r.text = s;
        r.quality = Quality.BEST_EFFORT;
        r.note = "旧版 " + ext.toUpperCase()
                + " 是 OLE2 二进制格式，只能尽力抽取其中的文字：中文可能乱码、表格结构会丢。"
                + "建议在 WPS / Office 里「另存为 docx / xlsx / csv」后重新导入，效果最好。";
    }

    /** Scan for UTF-16LE and ASCII runs. Best-effort only, never throws. */
    static String extractReadableBinary(byte[] b) {
        StringBuilder out = new StringBuilder();
        StringBuilder run = new StringBuilder();
        // UTF-16LE: ASCII or CJK char followed by a zero high byte.
        for (int i = 0; i + 1 < b.length; i += 2) {
            int lo = b[i] & 0xFF, hi = b[i + 1] & 0xFF;
            int cp = lo | (hi << 8);
            if (isReadable(cp)) {
                run.append((char) cp);
            } else {
                flushRun(out, run, 4);
            }
            if (out.length() > MAX_OUTPUT_CHARS * 2) break;
        }
        flushRun(out, run, 4);
        // Also catch plain ASCII strings (numbers, labels, headers).
        StringBuilder ascii = new StringBuilder();
        for (int i = 0; i < b.length; i++) {
            int c = b[i] & 0xFF;
            if (c >= 32 && c < 127) ascii.append((char) c);
            else { flushRun(out, ascii, 6); }
            if (out.length() > MAX_OUTPUT_CHARS * 2) break;
        }
        flushRun(out, ascii, 6);
        return out.toString().trim();
    }

    private static void flushRun(StringBuilder out, StringBuilder run, int min) {
        if (run.length() >= min) {
            String s = run.toString().trim();
            if (!out.toString().endsWith(s)) out.append(s).append('\n');
        }
        run.setLength(0);
    }

    private static boolean isReadable(int cp) {
        if (cp == '\n' || cp == '\r' || cp == '\t') return true;
        if (cp >= 0x20 && cp <= 0x7E) return true;
        if (cp >= 0x4E00 && cp <= 0x9FFF) return true;   // CJK
        if (cp >= 0x3000 && cp <= 0x303F) return true;   // CJK punctuation
        if (cp >= 0xFF00 && cp <= 0xFFEF) return true;   // fullwidth
        return false;
    }

    // ------------------------------------------------------------------ PDF

    private static void parsePdf(byte[] bytes, Result r) {
        StringBuilder out = new StringBuilder();
        byte[] all = bytes;
        byte[] lower = new byte[all.length];
        for (int i = 0; i < all.length; i++) {
            int c = all[i] & 0xFF;
            lower[i] = (byte) (c >= 'A' && c <= 'Z' ? c + 32 : c);
        }
        String latin = new String(lower, Charset.forName("ISO-8859-1"));
        Matcher sm = Pattern.compile("stream\\r?\\n").matcher(latin);
        int count = 0;
        while (sm.find() && count < 200) {
            int start = sm.end();
            int end = latin.indexOf("endstream", start);
            if (end < 0) break;
            byte[] chunk = java.util.Arrays.copyOfRange(all, start, end);
            byte[] inflated = inflate(chunk);
            byte[] content = inflated == null ? chunk : inflated;
            String s = new String(content, Charset.forName("ISO-8859-1"));
            out.append(extractPdfTextOps(s));
            count++;
        }
        if (out.length() == 0) {
            // Uncompressed PDFs keep text operators directly in the file body.
            out.append(extractPdfTextOps(new String(all, Charset.forName("ISO-8859-1"))));
        }
        r.text = out.toString().trim();
        r.quality = Quality.BEST_EFFORT;
        r.note = "PDF 只做了流解压 + 文本操作符抽取：使用 CID / 嵌入字体的中文 PDF 常常抽不出可读文字，"
                + "扫描件（图片）更是完全无文字。建议另存为 txt / docx，或用 WPS 的「PDF 转文字」后再导入。";
    }

    /** Pull literal strings out of (...)Tj and [...]TJ operators. */
    static String extractPdfTextOps(String s) {
        StringBuilder out = new StringBuilder();
        Matcher m = Pattern.compile("\\(((?:\\\\.|[^\\)\\\\])*)\\)\\s*Tj"
                + "|\\[((?:\\\\.|[^\\[\\]\\\\])*)\\]\\s*TJ", Pattern.DOTALL).matcher(s);
        while (m.find()) {
            if (m.group(1) != null) {
                out.append(unescapePdf(m.group(1)));
            } else {
                Matcher lit = Pattern.compile("\\(((?:\\\\.|[^\\)\\\\])*)\\)")
                        .matcher(m.group(2));
                while (lit.find()) out.append(unescapePdf(lit.group(1)));
            }
            out.append('\n');
            if (out.length() > MAX_OUTPUT_CHARS * 2) break;
        }
        return out.toString();
    }

    private static String unescapePdf(String s) {
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '\\' && i + 1 < s.length()) {
                char n = s.charAt(++i);
                switch (n) {
                    case 'n': b.append('\n'); break;
                    case 'r': b.append('\r'); break;
                    case 't': b.append('\t'); break;
                    case '(': b.append('('); break;
                    case ')': b.append(')'); break;
                    case '\\': b.append('\\'); break;
                    default: b.append(n);
                }
            } else b.append(c);
        }
        return b.toString();
    }

    private static byte[] inflate(byte[] data) {
        try {
            Inflater inf = new Inflater();
            inf.setInput(data);
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int guard = 0;
            while (!inf.finished() && guard++ < 512) {
                int n = inf.inflate(buf);
                if (n == 0) {
                    if (inf.needsDictionary() || inf.needsInput()) break;
                    continue;
                }
                bos.write(buf, 0, n);
                if (bos.size() > MAX_FILE_BYTES) break;
            }
            inf.end();
            return bos.size() > 0 ? bos.toByteArray() : null;
        } catch (Throwable t) {
            return null;   // not Flate-compressed, treat as raw
        }
    }

    // ------------------------------------------------------------------ helpers

    /** True when the head of the file is clearly not human-readable text.
        Guard threshold is deliberately conservative: real UTF-8/GB18030 text
        never contains this many NUL / C0 bytes in its first 512 bytes. */
    private static boolean looksLikeBinary(byte[] b) {
        int n = Math.min(b.length, 512);
        if (n == 0) return false;
        // UTF-16 text legitimately contains NUL bytes; decode() handles it.
        if (n >= 2 && ((b[0] & 0xFF) == 0xFF && (b[1] & 0xFF) == 0xFE
                || (b[0] & 0xFF) == 0xFE && (b[1] & 0xFF) == 0xFF)) return false;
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
            if (c == '\n' || c == '\r' || c == '\t') { b.append(c); continue; }
            if (c == '\uFEFF' || c == '\uFFFD' || c == '\uFFFE' || c == '\uFFFF') continue;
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

    private static boolean isZip(byte[] b) {
        return b.length >= 4 && (b[0] & 0xFF) == 0x50 && (b[1] & 0xFF) == 0x4B;
    }
    private static boolean isPdf(byte[] b) {
        return b.length >= 5 && b[0] == '%' && b[1] == 'P' && b[2] == 'D' && b[3] == 'F';
    }
    private static boolean isOle(byte[] b) {
        return b.length >= 8 && (b[0] & 0xFF) == 0xD0 && (b[1] & 0xFF) == 0xCF
                && (b[2] & 0xFF) == 0x11 && (b[3] & 0xFF) == 0xE0;
    }

    static String unescape(String s) {
        return s.replace("&lt;", "<").replace("&gt;", ">")
                .replace("&quot;", "\"").replace("&apos;", "'")
                .replace("&#39;", "'").replace("&amp;", "&");
    }

    private static String cap(String s) {
        if (s == null) return "";
        if (s.length() <= MAX_OUTPUT_CHARS) return s;
        return s.substring(0, MAX_OUTPUT_CHARS) + "\n[文件内容过长，导入时已截断]";
    }

    /** v0.12.12 C6: ONE text normaliser, pure JDK so JVM tests can cover it.
        Beyond character-level sanitize() this removes the structural noise
        spreadsheet / PDF extractors leave behind: trailing spaces, blank
        lines, repeated blank lines and debug tokens that used to be written
        into the knowledge base as if they were content. */
    public static void normaliseText(java.io.Reader in, java.io.Writer out)
            throws java.io.IOException {
        if (in == null || out == null) return;
        java.io.BufferedReader r = in instanceof java.io.BufferedReader
                ? (java.io.BufferedReader) in : new java.io.BufferedReader(in);
        String line;
        int blankRun = 0;
        boolean first = true;
        while ((line = r.readLine()) != null) {
            String t = stripTrailing(sanitize(line));
            if (t.isEmpty()) {
                blankRun++;
                continue;                     // leading / trailing blanks vanish
            }
            if (isDebugToken(t)) continue;    // "[共享字符串越界]" etc.
            // A blank run becomes ONE blank line; consecutive text lines keep
            // just the normal separator. Never more than one empty line.
            if (!first) { out.write('\n'); if (blankRun > 0) out.write('\n'); }
            out.write(t);
            blankRun = 0;
            first = false;
        }
    }

    private static String stripTrailing(String s) {
        int e = s.length();
        while (e > 0 && (s.charAt(e - 1) == ' ' || s.charAt(e - 1) == '\u00A0'
                || s.charAt(e - 1) == '\t')) e--;
        return s.substring(0, e);
    }

    /** Debug relics from the legacy OOXML reader, never real document content. */
    private static boolean isDebugToken(String t) {
        return t.startsWith("[共享字符串") || t.startsWith("[公式未缓存")
                || t.equals("[文件内容过长，导入时已截断]")
                || t.startsWith("[ERR:") || t.startsWith("[WARN:");
    }

    /** Friendly label for the import result dialog. */
    public static String qualityLabel(Quality q) {
        switch (q) {
            case GOOD: return "完整解析";
            case BEST_EFFORT: return "! 尽力解析（质量不保证）";
            default: return "✗ 解析失败";
        }
    }
}
