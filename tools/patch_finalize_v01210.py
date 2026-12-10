#!/usr/bin/env python3
"""v0.12.10 收口：修掉并行改动里两个真实缺陷 + 把新行为锁进验证层。

1) Host.snapshotBase64 上重复 @JavascriptInterface —— javac 会编译失败，
   javalang 只验语法所以没抓到。
2) JS 后端导出的 QLJS1 快照再导入时被一律拒绝（只按 backend 判断，不看内容）。
   改成按内容 magic 判定：同格式放行，跨格式给可操作提示。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MI = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/MoonseekIndex.java")
CT = os.path.join(ROOT, "tools/ui_contract.py")
AU = os.path.join(ROOT, "tools/audit_surface.py")
QT = os.path.join(ROOT, "app/src/test/java/com/samo/quizlite/QuizLogicTest.java")
CB = os.path.join(ROOT, "tools/check_engine_boot.py")


def rep(s, a, b, label):
    if a not in s:
        raise SystemExit("PATCH_MISSING " + label)
    return s.replace(a, b, 1)


def main():
    # ------------------------------------------------ 1. duplicate annotation
    m = open(MI, encoding="utf-8").read()
    if "public static String snapshotKind(" not in m:
        m = rep(m,
'''        @JavascriptInterface
        /** Called from bridge.html AFTER the backend is known. */
        @JavascriptInterface
        public String snapshotBase64(String which) { return readSnapshot(which); }''',
'''        /** Called from bridge.html AFTER the backend is known. */
        @JavascriptInterface
        public String snapshotBase64(String which) { return readSnapshot(which); }''',
                "duplicate annotation")

        # -------------------------------------------- 2. content-based import
        m = rep(m,
'''    public Status loadSnapshot(byte[] fileBytes) throws Exception {
        if (fileBytes == null || fileBytes.length == 0) {
            throw new IllegalArgumentException("快照文件为空");
        }
        if ("js".equals(backend)) {
            // Be explicit instead of silently failing inside ms_load_b64.
            throw new IllegalStateException(
                "当前设备使用 JS 兼容引擎（QLJS1），无法导入 PC 构建的 MSK3 快照；"
                + "请直接在本设备「重建索引」，或在支持 WasmGC 的设备导入");
        }
        String candidate = new String(fileBytes, StandardCharsets.UTF_8).trim();
        boolean looksB64 = candidate.length() > 32
                && candidate.matches("^[A-Za-z0-9+/=\\\\r\\\\n]+$");
        String b64 = looksB64 ? candidate.replaceAll("\\\\s", "")
                : Base64.encodeToString(fileBytes, Base64.NO_WRAP);

        JSONObject data = exec("load", new JSONObject().put("b64", b64), 180);''',
'''    /** Which engine produced a snapshot? QLJS1 is our JSON format; anything
        else is the PC-built MSK3 binary. Pure JDK so it is unit-testable. */
    public static String snapshotKind(byte[] fileBytes) {
        if (fileBytes == null || fileBytes.length == 0) return "empty";
        String candidate = new String(fileBytes, StandardCharsets.UTF_8).trim();
        boolean looksB64 = candidate.length() > 32
                && candidate.matches("^[A-Za-z0-9+/=\\\\r\\\\n]+$");
        String b64 = looksB64 ? candidate.replaceAll("\\\\s", "")
                : java.util.Base64.getEncoder().encodeToString(fileBytes);
        try {
            String json = new String(java.util.Base64.getMimeDecoder().decode(b64),
                    StandardCharsets.UTF_8);
            if (json.contains("\\"magic\\":\\"QLJS1\\"")
                    || json.contains("\\"magic\\": \\"QLJS1\\"")) return "js";
        } catch (Throwable ignored) {}
        return "wasm";
    }

    public Status loadSnapshot(byte[] fileBytes) throws Exception {
        if (fileBytes == null || fileBytes.length == 0) {
            throw new IllegalArgumentException("快照文件为空");
        }
        // v0.12.10: decide by CONTENT, not just by the active backend. A user
        // who exports a QLJS1 snapshot on this device must be able to import
        // it again. Only a genuine cross-engine import gets an explicit error.
        String kind = snapshotKind(fileBytes);
        if ("js".equals(backend) && !"js".equals(kind)) {
            throw new IllegalStateException(
                "当前设备使用 JS 兼容引擎（QLJS1），无法导入 PC 构建的 MSK3 快照；"
                + "请直接在本设备「重建索引」，或在支持 WasmGC 的设备导入");
        }
        if (!"js".equals(backend) && "js".equals(kind)) {
            throw new IllegalStateException(
                "该快照来自 JS 兼容引擎（QLJS1），当前设备使用 WasmGC 引擎；"
                + "请在本机「重建索引」，或导入 MSK3 格式快照");
        }
        String candidate = new String(fileBytes, StandardCharsets.UTF_8).trim();
        boolean looksB64 = candidate.length() > 32
                && candidate.matches("^[A-Za-z0-9+/=\\\\r\\\\n]+$");
        String b64 = looksB64 ? candidate.replaceAll("\\\\s", "")
                : Base64.encodeToString(fileBytes, Base64.NO_WRAP);

        JSONObject data = exec("load", new JSONObject().put("b64", b64), 180);''',
                "snapshotKind + loadSnapshot")
        open(MI, "w", encoding="utf-8").write(m)
        print("MoonseekIndex: duplicate annotation removed, content-based snapshot import")
    else:
        print("MoonseekIndex already finalized")

    # ---------------------------------------------------------- 3. contracts
    c = open(CT, encoding="utf-8").read()
    if "v0.12.10 finalization" not in c:
        anchor = "# ------------------------------- 24. v0.12.10 ENGINE FALLBACK + VERSION GATE"
        if anchor not in c:
            raise SystemExit("PATCH_MISSING §24 marker")
        block = r'''# ------------------------------- 24b. v0.12.10 FINALIZATION (CI-caught)
m30f = read("app/src/main/java/com/samo/quizlite/MoonseekIndex.java")
import re as _r24b

def _java24(src):
    src = _r24b.sub(r"/\*.*?\*/", "", src, flags=_r24b.S)
    return _r24b.sub(r"(?m)^\s*//[^\n]*", "", src)

m30fc = _java24(m30f)
# Two @JavascriptInterface annotations on one method is a javac ERROR that
# javalang (syntax-only) cannot see. Strip comments, then count annotations
# within a small window before snapshotBase64.
_i = m30fc.index("public String snapshotBase64(String which)")
check(m30fc[max(0, _i - 120):_i].count("@JavascriptInterface") == 1,
      "snapshotBase64 must have EXACTLY ONE @JavascriptInterface annotation")
check("public static String snapshotKind(byte[] fileBytes)" in m30fc
      and '"magic":"QLJS1"' in m30fc,
      "snapshot import must detect QLJS1 by content, not by backend alone")
check('if ("js".equals(backend) && !"js".equals(kind))' in m30fc
      and 'if (!"js".equals(backend) && "js".equals(kind))' in m30fc,
      "both cross-engine directions must give an explicit actionable error")
check("MoonseekIndex.snapshotKind" in read("app/src/test/java/com/samo/quizlite/QuizLogicTest.java"),
      "snapshot format detection must have JVM tests")

'''
        c = c.replace(anchor, block + anchor, 1)
        open(CT, "w", encoding="utf-8").write(c)
        print("ui_contract: §24b finalization guards added")

    a = open(AU, encoding="utf-8").read()
    if "snapshot kind by content" not in a:
        line = '    # ------------------------------------------- 5d v0.12.10 engine + version'
        extra = '''    rec("ENGINE", "snapshot kind by content (export can be re-imported)",
        'public static String snapshotKind(byte[] fileBytes)' in
        open(os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/MoonseekIndex.java"),
             encoding="utf-8").read())

'''
        a = a.replace(line, extra + line, 1)
        open(AU, "w", encoding="utf-8").write(a)
        print("audit_surface: snapshot-kind guard added")

    # ------------------------------------------------------------ 4. JVM tests
    q = open(QT, encoding="utf-8").read()
    if "snapshotKind" not in q:
        anchor = "    @Test\n    public void unsupportedOrEmptyFileFailsGracefully() {"
        if anchor not in q:
            raise SystemExit("PATCH_MISSING QuizLogicTest anchor")
        block = '''    // ---------------------------------------------------------- v0.12.10
    @Test
    public void snapshotKindDetectsQljs1ByContent() {
        String json = "{\\"magic\\":\\"QLJS1\\",\\"docs\\":[]}";
        String b64 = java.util.Base64.getEncoder()
                .encodeToString(json.getBytes(java.nio.charset.StandardCharsets.UTF_8));
        assertEquals("js", MoonseekIndex.snapshotKind(
                b64.getBytes(java.nio.charset.StandardCharsets.UTF_8)));
        // Compact JSON with a space after the colon is also accepted.
        String b64sp = java.util.Base64.getEncoder().encodeToString(
                "{\\"magic\\": \\"QLJS1\\",\\"docs\\":[]}"
                        .getBytes(java.nio.charset.StandardCharsets.UTF_8));
        assertEquals("js", MoonseekIndex.snapshotKind(
                b64sp.getBytes(java.nio.charset.StandardCharsets.UTF_8)));
    }

    @Test
    public void snapshotKindRejectsMsk3AndEmpty() {
        assertEquals("empty", MoonseekIndex.snapshotKind(new byte[0]));
        assertEquals("empty", MoonseekIndex.snapshotKind(null));
        // MSK3 is a binary snapshot, not a QLJS1 JSON document.
        byte[] msk3 = new byte[]{0x4D, 0x53, 0x4B, 0x33, 0, 1, 2, 3, 9, 8, 7};
        assertEquals("wasm", MoonseekIndex.snapshotKind(msk3));
        assertEquals("wasm", MoonseekIndex.snapshotKind("随便一段文字".getBytes(
                java.nio.charset.StandardCharsets.UTF_8)));
    }

'''
        q = q.replace(anchor, block + anchor, 1)
        open(QT, "w", encoding="utf-8").write(q)
        print("QuizLogicTest: 2 snapshot-kind tests added")

    # --------------------------------------------------- 5. tidy walrus in gate
    g = open(CB, encoding="utf-8").read()
    if "ready_line :=" in g:
        g = g.replace('ready = re.search(r"ready=(\\w+)", ready_line := line)',
                      'ready = re.search(r"ready=(\\w+)", line)')
        open(CB, "w", encoding="utf-8").write(g)
        print("check_engine_boot: unused walrus removed")

    print("PATCH_FINALIZE_V01210_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
