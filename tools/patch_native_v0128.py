#!/usr/bin/env python3
"""v0.12.8 举一反三修复（Java 侧）。

M3: resolve() 不再把 [诊断占位符] 写进知识库正文；文件名不可信时 CSV/TSV
    按内容嗅探；SAF 显示名净化 + 限长；导入 MIME 加 octet-stream 兜底、
    快照分支去掉 */*、移除 EXTRA_LOCAL_ONLY（禁止云盘是功能倒退）。
M1: onBackPressed 明确解析 "1"，不再用脆弱的 contains。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite")


def rep(s, a, b, label):
    if a not in s:
        raise SystemExit("PATCH_MISSING " + label)
    return s.replace(a, b, 1)


def main():
    # ---------------------------------------------------- OoxmlReader.resolve
    p = os.path.join(J, "OoxmlReader.java")
    s = open(p, encoding="utf-8").read()
    if "v0.12.8" not in s:
        s = rep(s,
'''    /** ECMA-376 ST_CellType: never guess a number is a date, never recompute a formula. */
    static String resolve(String type, String raw, String formula, List<String> shared) {
        String v = raw == null ? "" : raw.trim();
        if ("s".equals(type)) {
            try { return shared.get(Integer.parseInt(v)); }
            catch (Exception e) { return "[共享字符串越界: " + v + "]"; }
        }
        if ("inlineStr".equals(type)) return raw == null ? "" : raw;
        if ("b".equals(type)) {
            if ("1".equals(v) || "true".equalsIgnoreCase(v)) return "TRUE";
            if ("0".equals(v) || "false".equalsIgnoreCase(v)) return "FALSE";
            return "[布尔: " + v + "]";
        }
        if ("e".equals(type)) return "[错误: " + v + "]";
        if ("d".equals(type)) return "[日期(ISO8601): " + v + "]";
        // "str" with an empty cached value still needs the "formula not cached" branch below.
        if ("str".equals(type) && !v.isEmpty()) return v;
        // "n" or absent: plain number. A cached formula result is NOT a recomputation.
        if (v.isEmpty() && formula != null && !formula.trim().isEmpty()) {
            return "[公式未缓存: =" + formula.trim() + "]";
        }
        if (v.isEmpty() && formula != null) return "";
        return v;
    }''',
'''    /** ECMA-376 ST_CellType: never guess a number is a date, never recompute a formula.
        v0.12.8: NEVER emit bracketed debug placeholders. Those strings used to
        land in the knowledge base and were read back by the model -- the same
        "junk characters at the head of an import" class as the xlsx mojibake.
        Unresolvable cells become empty cells, real error/date values pass through. */
    static String resolve(String type, String raw, String formula, List<String> shared) {
        String v = raw == null ? "" : raw.trim();
        if ("s".equals(type)) {
            try {
                String cell = shared.get(Integer.parseInt(v));
                return cell == null ? "" : cell;
            } catch (Exception e) { return ""; }   // out-of-range index -> empty cell
        }
        if ("inlineStr".equals(type)) return raw == null ? "" : raw;
        if ("b".equals(type)) {
            if ("1".equals(v) || "true".equalsIgnoreCase(v)) return "TRUE";
            if ("0".equals(v) || "false".equalsIgnoreCase(v)) return "FALSE";
            return v;                              // keep the raw token, no brackets
        }
        if ("e".equals(type)) return v;             // e.g. #DIV/0! is real sheet content
        if ("d".equals(type)) return v;             // ISO-8601 date as plain text
        // "str" with an empty cached value still needs the "formula not cached" branch below.
        if ("str".equals(type) && !v.isEmpty()) return v;
        // "n" or absent: plain number. A cached formula result is NOT a recomputation.
        // A formula with no cached value has NO displayable content -> empty cell.
        if (v.isEmpty() && formula != null) return "";
        return v;
    }''', "resolve")
        open(p, "w", encoding="utf-8").write(s)
        print("OoxmlReader: bracketed diagnostics removed")

    # ------------------------------------- DocumentParser delimiter sniffing
    p = os.path.join(J, "DocumentParser.java")
    s = open(p, encoding="utf-8").read()
    if "sniffDelimiter(" not in s:
        s = rep(s,
'''    private static void parseDelimited(String ext, byte[] bytes, Result r) {
        String raw = decode(bytes);
        if (ext.equals("csv") || ext.equals("tsv") || ext.equals("csx")) {''',
'''    private static void parseDelimited(String ext, byte[] bytes, Result r) {
        parseDelimitedText(ext, decode(bytes), r);
    }

    /** Same parsing, but the caller already decoded once (no double decode). */
    private static void parseDelimitedText(String ext, String raw, Result r) {
        if (ext.equals("csv") || ext.equals("tsv") || ext.equals("csx")) {''', "parseDelimited split")

        s = rep(s,
'''            } else {
                String k = ("csv".equals(ext) || "tsv".equals(ext) || "csx".equals(ext))
                        ? ext : "txt";
                parseDelimited(k, bytes, r);
            }''',
'''            } else {
                // The SAF display name is untrusted and often has NO extension
                // at all. A .csv that arrived as "表格" used to be imported as
                // raw text -- not mojibake, but the "表头: 值" structure was
                // silently lost. Sniff the CONTENT instead of the name.
                String raw = decode(bytes);
                String k = ("csv".equals(ext) || "tsv".equals(ext) || "csx".equals(ext))
                        ? ext : "txt";
                char sep = "txt".equals(k) ? sniffDelimiter(raw) : 0;
                if (sep != 0) {
                    k = (sep == '\\t') ? "tsv" : "csv";
                    parseDelimitedText(k, raw, r);
                    r.note += "\\n（文件名未带扩展名，按内容识别为表格）";
                } else {
                    parseDelimitedText(k, raw, r);
                }
            }''', "dispatch sniff")

        s = rep(s,
'''    /** Encoding sniff: BOM -> strict UTF-8 -> GB18030 (Chinese Windows exports). */''',
'''    /** Content-based table detection for files whose extension was lost by an
        OEM document provider. Strict: >=2 non-empty rows, >=2 columns, and
        EVERY row has the same column count, so ordinary prose is never
        mistaken for a spreadsheet. Returns 0 when it is not a table. */
    static char sniffDelimiter(String raw) {
        if (raw == null || raw.isEmpty() || raw.length() > 200_000) return 0;
        for (char sep : new char[]{',', '\\t'}) {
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

    /** Encoding sniff: BOM -> strict UTF-8 -> GB18030 (Chinese Windows exports). */''', "sniff helper")
        open(p, "w", encoding="utf-8").write(s)
        print("DocumentParser: delimiter sniffing + single decode")

    # ------------------------------------------- HybridBridge displayName
    p = os.path.join(J, "HybridBridge.java")
    s = open(p, encoding="utf-8").read()
    if "sanitizeName(" not in s:
        s = rep(s,
'''    private static String displayName(android.content.ContentResolver cr,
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
    }''',
'''    private static final int MAX_NAME = 120;

    /** SAF DISPLAY_NAME comes from an untrusted OEM provider: it may contain
        BOM / control / replacement characters or be absurdly long. Same
        "untrusted filename" root cause as the xlsx mojibake -- clean it
        before it becomes a knowledge-base title. */
    private static String sanitizeName(String n) {
        String t = DocumentParser.sanitize(n);
        if (t == null) t = "";
        t = t.trim();
        if (t.length() > MAX_NAME) t = t.substring(0, MAX_NAME);
        return t.isEmpty() ? "导入的资料" : t;
    }

    private static String displayName(android.content.ContentResolver cr,
                                      android.net.Uri uri) {
        try (Cursor c = cr.query(uri, null, null, null, null)) {
            if (c != null && c.moveToFirst()) {
                int i = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (i >= 0) {
                    String n = c.getString(i);
                    if (n != null && !n.isEmpty()) return sanitizeName(n);
                }
            }
        } catch (Throwable ignored) {}
        return sanitizeName("导入的资料");
    }''', "displayName")
        open(p, "w", encoding="utf-8").write(s)
        print("HybridBridge: display name sanitized + capped")

    # ---------------------------------------------- WebUiActivity picker + back
    p = os.path.join(J, "WebUiActivity.java")
    s = open(p, encoding="utf-8").read()
    if "v0.12.8" not in s:
        s = rep(s,
'''            // A "*/*" type makes DocumentsUI enumerate EVERY provider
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
            i.putExtra(Intent.EXTRA_LOCAL_ONLY, true);''',
'''            // v0.12.8 analogue sweep. A "*/*" type makes DocumentsUI
            // enumerate EVERY provider (cloud drives, SMB, galleries...),
            // which was the picker lag. Narrow MIMEs + a Downloads initial
            // URI cut that down. We deliberately do NOT set EXTRA_LOCAL_ONLY:
            // that silently forbids files the user keeps in a cloud drive.
            // The octet-stream entry is essential -- many OEM providers
            // report OOXML as octet-stream and without it the file is GREYED
            // OUT, i.e. the very "unfriendly picker" regression in disguise.
            if ("kb_import_file".equals(pendingKind)) {
                i.setType("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
                i.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        "application/vnd.ms-excel",
                        "application/msword",
                        "text/plain", "text/csv", "text/markdown",
                        "text/tab-separated-values",
                        "application/pdf",
                        "application/octet-stream"});
            } else {
                // Snapshots are our own .msk3: octet-stream is the only
                // honest type. No "*/*" -> no full provider enumeration.
                i.setType("application/octet-stream");
                i.putExtra(Intent.EXTRA_MIME_TYPES,
                        new String[]{"application/octet-stream"});
            }
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);''', "picker")

        s = rep(s,
'''            web.evaluateJavascript("window.__qlBack ? window.__qlBack() : '0'",
                    (ValueCallback<String>) value -> {
                        if (value == null || !value.contains("1")) finish();
                    });''',
'''            web.evaluateJavascript("window.__qlBack ? window.__qlBack() : '0'",
                    (ValueCallback<String>) value -> {
                        // evaluateJavascript returns a JSON string, e.g. "1".
                        // Parse it exactly; contains("1") could match unrelated
                        // payloads and is not a real protocol decision.
                        String v = value == null ? "" : value.replace("\\"", "").trim();
                        if (!"1".equals(v)) finish();
                    });''', "onBackPressed")
        open(p, "w", encoding="utf-8").write(s)
        print("WebUiActivity: MIME fallback / no LOCAL_ONLY / exact back parsing")

    print("PATCH_NATIVE_V0128_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
