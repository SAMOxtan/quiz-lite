#!/usr/bin/env python3
"""v0.12.11 batch 3b — close the adjacent gaps found by the sweep.

* a freshly installed plugin stayed DISABLED, so the next import still used
  the built-in parser (exactly the reported symptom for a new install);
* if the plugin failed on a >12 MB file, the fallback fed a TRUNCATED byte[]
  to the built-in parser and produced garbage;
* staged import files accumulated across process restarts;
* accepting an advice twice could create a duplicate rule.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HB = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/HybridBridge.java")


def rep(s, a, b, label, count=1):
    if a not in s:
        raise SystemExit("PATCH_MISSING " + label)
    return s.replace(a, b, count)


def main():
    h = open(HB, encoding="utf-8").read()

    # 1) auto-enable on FIRST install only. An update must never re-enable a
    #    plugin the user deliberately turned off.
    h = rep(h,
'''            case "plugin_install": case "plugin_update": {
                try {
                    Log.i(TAG, "plugin install start (download + sha256 verify)");''',
'''            case "plugin_install": case "plugin_update": {
                // A freshly installed plugin must be usable immediately: the
                // old code left `enabled=false`, so the very next import
                // silently fell back to the built-in parser. Never re-enable
                // on an UPDATE -- that would override an explicit user choice.
                final boolean wasInstalled = EnhancedParser.installed(app);
                try {
                    Log.i(TAG, "plugin install start (download + sha256 verify)");''',
            "wasInstalled")

    h = rep(h,
'''                    JSONObject out = result(r.ok, r.ok
                            ? ("已安装并校验 v" + EnhancedParser.installedVersion(app))
                            : r.message);''',
'''                    if (r.ok && !wasInstalled && !r.alreadyLatest) {
                        EnhancedParser.setEnabled(app, true);
                        Log.i(TAG, "first plugin install -> auto-enabled");
                    }
                    JSONObject out = result(r.ok, r.ok
                            ? ("已安装并校验 v" + EnhancedParser.installedVersion(app))
                            : r.message);''',
            "auto enable")

    # 2) never feed a truncated byte[] to the built-in parser
    h = rep(h,
'''        if (!enhanced) {
            byte[] bytes = readAll(raw, DocumentParser.MAX_FILE_BYTES);
            if (bytes.length == 0) {
                deleteQuietly(txt);
                return result(false, "文件超过 12 MB，内置解析无法处理；请安装并启用增强解析插件");
            }''',
'''        if (!enhanced) {
            // parseToFile may have been handed a 64 MB file. Feeding the
            // first 12 MB of a broken ZIP to the built-in parser produces
            // garbage, so refuse loudly instead of silently truncating.
            if (raw.length() > DocumentParser.MAX_FILE_BYTES) {
                deleteQuietly(txt);
                return result(false, "增强解析未成功，且文件超过 12 MB 内置上限；"
                        + "请在「增强解析插件 → 自检」确认插件可用后重试");
            }
            byte[] bytes = readAll(raw, DocumentParser.MAX_FILE_BYTES);
            if (bytes.length == 0) {
                deleteQuietly(txt);
                return result(false, "文件读取失败，未写入知识库");
            }''',
            "no truncated fallback")

    # 3) clean orphan staged files from previous launches
    h = rep(h,
'''    public HybridBridge(Activity activity, Callback callback) {
        this.activity = activity;
        this.app = activity.getApplicationContext();
        this.callback = callback;
    }''',
'''    public HybridBridge(Activity activity, Callback callback) {
        this.activity = activity;
        this.app = activity.getApplicationContext();
        this.callback = callback;
        cleanupStaleImportFiles();
    }

    /** PendingImport lives only in memory; anything left on disk from a
        killed process is an orphan, never a document waiting for Save. */
    private void cleanupStaleImportFiles() {
        java.io.File[] fs = app.getFilesDir().listFiles();
        if (fs == null) return;
        for (java.io.File f : fs) {
            String n = f.getName();
            if (n.startsWith("import_raw_") || n.startsWith("import_text_")
                    || n.startsWith("import_clean_")) deleteQuietly(f);
        }
    }''',
            "stale cleanup")

    # 4) dedup on accept
    h = rep(h,
'''                if ("rule_accept".equals(name)) {
                    String err = found.rule.validate();
                    if (err != null) return result(false, err);
                    FilterRuleStore.upsert(app, found.rule);
                }''',
'''                if ("rule_accept".equals(name)) {
                    String err = found.rule.validate();
                    if (err != null) return result(false, err);
                    boolean exists = false;
                    for (FilterRule r : FilterRuleStore.load(app)) {
                        if (r.type.equals(found.rule.type)
                                && r.scopePkg.equals(found.rule.scopePkg)
                                && r.pattern.equals(found.rule.pattern)) {
                            exists = true;
                            break;
                        }
                    }
                    if (!exists) FilterRuleStore.upsert(app, found.rule);
                }''',
            "advice dedup")

    open(HB, "w", encoding="utf-8").write(h)
    print("PATCH_V01211_HARDEN_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
