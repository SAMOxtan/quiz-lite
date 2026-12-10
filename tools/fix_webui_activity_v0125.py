#!/usr/bin/env python3
"""Repair WebUiActivity v0.12.5 host changes (idempotent).

Order matters: the SAF picker block must be inserted AFTER fallbackToNative
is rewritten, otherwise replacing [fallbackStart, onResume) swallows it.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/WebUiActivity.java")
ANCHOR = "    @Override\n    protected void onResume() {"

SAF = '''    /** SAF picker: the WebUI is the ONLY UI; the system file picker is a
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

'''

FALLBACK = '''    private void fallbackToNative(Throwable t) {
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


def main():
    s = open(P, encoding="utf-8").read()

    if "import android.net.Uri;" not in s:
        s = s.replace("import android.content.Intent;\n",
                      "import android.content.Intent;\nimport android.net.Uri;\n", 1)
    if "REQ_FILE" not in s:
        s = s.replace("    private WebView web;\n    private HybridBridge bridge;\n",
                      "    private static final int REQ_FILE = 71;\n"
                      "    private WebView web;\n    private HybridBridge bridge;\n"
                      "    private String pendingKind = \"\", pendingCb = \"\";\n", 1)
    s = s.replace("WebView creation failure -> crash log + native MainActivity fallback.",
                  "WebView creation failure -> crash log + diagnostics screen.", 1)

    # 1) rewrite fallback first
    a2 = "    private void fallbackToNative(Throwable t) {"
    if a2 in s:
        start = s.find(a2)
        end = s.find(ANCHOR, start)
        if end < 0:
            raise SystemExit("PATCH_MISSING onResume anchor after fallback")
        s = s[:start] + FALLBACK + s[end:]

    # 2) insert SAF picker AFTER fallback rewrite
    if "void openFilePicker(" not in s:
        if ANCHOR not in s:
            raise SystemExit("PATCH_MISSING onResume anchor for SAF")
        s = s.replace(ANCHOR, SAF + ANCHOR, 1)

    # 3) deep link from the overlay shortcut: ?view=history
    old_load = '            web.loadUrl(ORIGIN + "index.html");'
    new_load = '''            String extraView = null;
            try { extraView = getIntent().getStringExtra("ql_view"); } catch (Throwable ignored) {}
            web.loadUrl(ORIGIN + "index.html"
                    + (extraView != null && !extraView.isEmpty() ? "?view=" + extraView : ""));'''
    if old_load in s:
        s = s.replace(old_load, new_load, 1)

    open(P, "w", encoding="utf-8").write(s)
    print("FIX_WEBUI_ACTIVITY_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
