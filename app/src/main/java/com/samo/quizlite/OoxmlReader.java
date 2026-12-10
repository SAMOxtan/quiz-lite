package com.samo.quizlite;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * OOXML (docx / xlsx) text extraction using a real streaming XML parser.
 *
 * Replaces the regex approach from v0.4.0. A real parser handles CDATA sections,
 * numeric character references (&#xA0; / &#160;), namespaces, comments containing
 * fake tags, attributes containing '>', self-closing tags and malformed input --
 * none of which a regex can do reliably. It also rejects DOCTYPE / external entities
 * at the XmlEvents boundary, which is the XXE defence for untrusted uploads.
 *
 * Pure JDK: the parser is injected through XmlEvents.Factory, so this class compiles
 * and runs unchanged on Android (XmlPullParser) and in JVM unit tests (StAX).
 */
public final class OoxmlReader {
    private OoxmlReader() {}

    // ------------------------------------------------------------------ docx

    /** word/document.xml -> plain text with paragraph / tab / cell boundaries. */
    public static String docxToText(byte[] xml, XmlEvents.Factory factory) throws Exception {
        StringBuilder out = new StringBuilder();
        try (XmlEvents x = factory.open(xml)) {
            boolean inTextBody = false;
            int ev;
            while ((ev = x.next()) != XmlEvents.END_DOCUMENT) {
                if (ev == XmlEvents.START_TAG) {
                    String t = x.tagName();
                    if ("body".equals(t)) inTextBody = true;
                    else if (inTextBody && "tab".equals(t)) out.append('\t');
                    else if (inTextBody && "br".equals(t)) out.append('\n');
                    else if (inTextBody && "tc".equals(t)) out.append('\t');
                } else if (ev == XmlEvents.TEXT) {
                    if (inTextBody) out.append(x.text());
                } else if (ev == XmlEvents.END_TAG) {
                    String t = x.tagName();
                    if ("p".equals(t)) out.append('\n');
                    else if ("body".equals(t)) inTextBody = false;
                }
            }
        }
        // Tidy trailing spaces and collapse 3+ blank lines without destroying indentation.
        String s = out.toString();
        s = s.replaceAll("[ \\t]+\\n", "\n").replaceAll("\\n{3,}", "\n\n");
        return s.trim();
    }

    // ------------------------------------------------------------------ xlsx

    /** All worksheets -> "第 N 行：表头: 值" text, with real sheet names. */
    public static String xlsxToText(Map<String, byte[]> parts, XmlEvents.Factory factory)
            throws Exception {
        List<String> shared = new ArrayList<>();
        byte[] ss = parts.get("xl/sharedStrings.xml");
        if (ss != null) shared = readSharedStrings(ss, factory);

        Map<String, String> names = sheetNames(parts, factory);
        List<String> sheetPaths = new ArrayList<>();
        for (String k : parts.keySet()) {
            if (k.startsWith("xl/worksheets/") && k.endsWith(".xml")) sheetPaths.add(k);
        }
        Collections.sort(sheetPaths);

        StringBuilder out = new StringBuilder();
        boolean multi = sheetPaths.size() > 1;
        for (String path : sheetPaths) {
            List<List<String>> rows = readSheet(parts.get(path), shared, factory);
            if (rows.isEmpty()) continue;
            String label = names.get(path);
            if (label == null || label.trim().isEmpty()) {
                label = path.substring(path.lastIndexOf('/') + 1);
            }
            if (multi) out.append("【工作表 ").append(label).append("】\n");
            out.append(DocumentParser.cellsToText(rows)).append('\n');
        }
        return out.toString().trim();
    }

    /** sharedStrings.xml -> list of strings, concatenating rich-text <t> runs, skipping rPh. */
    static List<String> readSharedStrings(byte[] xml, XmlEvents.Factory factory)
            throws Exception {
        List<String> out = new ArrayList<>();
        try (XmlEvents x = factory.open(xml)) {
            StringBuilder cell = new StringBuilder();
            boolean inSi = false, inT = false, inRPh = false;
            int ev;
            while ((ev = x.next()) != XmlEvents.END_DOCUMENT) {
                if (ev == XmlEvents.START_TAG) {
                    String t = x.tagName();
                    if ("si".equals(t)) { inSi = true; cell.setLength(0); }
                    else if ("rPh".equals(t)) inRPh = true;   // phonetic runs are not content
                    else if ("t".equals(t)) inT = true;
                } else if (ev == XmlEvents.TEXT) {
                    if (inSi && inT && !inRPh) cell.append(x.text());
                } else if (ev == XmlEvents.END_TAG) {
                    String t = x.tagName();
                    if ("t".equals(t)) inT = false;
                    else if ("rPh".equals(t)) inRPh = false;
                    else if ("si".equals(t)) {
                        if (inSi) out.add(cell.toString());
                        inSi = false;
                    }
                }
            }
        }
        return out;
    }

    /** One sheet -> rows of sparse cells, resolved by the ECMA-376 cell type. */
    static List<List<String>> readSheet(byte[] xml, List<String> shared,
                                       XmlEvents.Factory factory) throws Exception {
        List<List<String>> rows = new ArrayList<>();
        try (XmlEvents x = factory.open(xml)) {
            List<String> cells = null;
            int col = 0;
            String type = "", value = "", formula = "";
            boolean inC = false, inV = false, inT = false, inIs = false, inF = false;
            int ev;
            while ((ev = x.next()) != XmlEvents.END_DOCUMENT) {
                if (ev == XmlEvents.START_TAG) {
                    String t = x.tagName();
                    if ("row".equals(t)) {
                        cells = new ArrayList<>();
                    } else if ("c".equals(t) && cells != null) {
                        inC = true;
                        type = x.attr("t");
                        col = DocumentParser.colIndex(x.attr("r"));
                        value = "";
                        formula = "";
                    } else if ("v".equals(t)) {
                        inV = true;
                    } else if ("is".equals(t)) {
                        inIs = true;
                    } else if ("t".equals(t) && inC && inIs) {
                        inT = true;
                    } else if ("f".equals(t) && inC) {
                        inF = true;
                    }
                } else if (ev == XmlEvents.TEXT) {
                    if (inV) value += x.text();
                    else if (inT && inIs) value += x.text();
                    else if (inF) formula += x.text();
                } else if (ev == XmlEvents.END_TAG) {
                    String t = x.tagName();
                    if ("v".equals(t)) inV = false;
                    else if ("t".equals(t)) inT = false;
                    else if ("is".equals(t)) inIs = false;
                    else if ("f".equals(t)) inF = false;
                    else if ("c".equals(t) && inC && cells != null) {
                        String resolved = resolve(type, value, formula, shared);
                        while (cells.size() <= col) cells.add("");
                        cells.set(col, resolved);
                        inC = false;
                    } else if ("row".equals(t) && cells != null) {
                        if (!cells.isEmpty()) rows.add(cells);
                        cells = null;
                    }
                }
            }
        }
        return rows;
    }

    /** ECMA-376 ST_CellType: never guess a number is a date, never recompute a formula.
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
    }

    /** workbook.xml + rels -> "xl/worksheets/sheet1.xml" -> "中文工作表名". */
    static Map<String, String> sheetNames(Map<String, byte[]> parts,
                                          XmlEvents.Factory factory) {
        Map<String, String> rels = new LinkedHashMap<>();
        byte[] relBytes = parts.get("xl/_rels/workbook.xml.rels");
        if (relBytes != null) {
            try (XmlEvents x = factory.open(relBytes)) {
                int ev;
                while ((ev = x.next()) != XmlEvents.END_DOCUMENT) {
                    if (ev == XmlEvents.START_TAG && "Relationship".equals(x.tagName())) {
                        String id = x.attr("Id");
                        String target = x.attr("Target");
                        if (id != null && !id.isEmpty() && target != null && !target.isEmpty()) {
                            rels.put(id, normalisePart(target));
                        }
                    }
                }
            } catch (Throwable ignored) {}
        }

        Map<String, String> out = new LinkedHashMap<>();
        byte[] wb = parts.get("xl/workbook.xml");
        if (wb == null) return out;
        try (XmlEvents x = factory.open(wb)) {
            int fallback = 0;
            int ev;
            while ((ev = x.next()) != XmlEvents.END_DOCUMENT) {
                if (ev == XmlEvents.START_TAG && "sheet".equals(x.tagName())) {
                    String name = x.attr("name");
                    String rid = x.attr("id");   // r:id, resolved by local-name fallback
                    String path = rels.get(rid);
                    if (path == null) {
                        path = "xl/worksheets/sheet" + (++fallback) + ".xml";
                    }
                    if (name == null) name = "";
                    out.put(path, name);
                }
            }
        } catch (Throwable ignored) {}
        return out;
    }

    private static String normalisePart(String target) {
        String s = target.replace('\\', '/');
        while (s.startsWith("/")) s = s.substring(1);
        if (!s.startsWith("xl/")) s = "xl/" + s;
        // "xl/worksheets/../worksheets/sheet1.xml" -> reject traversal-ish names.
        if (s.contains("..")) return "";
        return s;
    }
}
