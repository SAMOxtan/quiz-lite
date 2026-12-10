#!/usr/bin/env python3
"""Final v0.12.5 polish: legacy-WebView HSL syntax + auto index rebuild."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DES = os.path.join(ROOT, "design/ui-v5.html")
BR = os.path.join(ROOT, "app/src/main/assets/webui/bridge.js")
HB = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/HybridBridge.java")


def main():
    d = open(DES, encoding="utf-8").read()
    if "hsl(230, 100%, 50%)" not in d:
        a = "background:linear-gradient(to top,#000,transparent),\n             linear-gradient(to right,#fff,hsl(230 100% 50%))"
        b = "background:linear-gradient(to top,#000,transparent),\n             linear-gradient(to right,#fff,hsl(230, 100%, 50%))"
        if a not in d:
            raise SystemExit("PATCH_MISSING design hsl")
        d = d.replace(a, b, 1)
        open(DES, "w", encoding="utf-8").write(d)
        print("design: hsl -> legacy comma syntax")

    b = open(BR, encoding="utf-8").read()
    if "hsl(' + Math.round(cp.h * 360) + ', 100%, 50%)" not in b:
        a = "'linear-gradient(to right,#fff,hsl(' + Math.round(cp.h * 360) + ' 100% 50%))'"
        c = "'linear-gradient(to right,#fff,hsl(' + Math.round(cp.h * 360) + ', 100%, 50%))'"
        if a not in b:
            raise SystemExit("PATCH_MISSING bridge hsl")
        b = b.replace(a, c, 1)
        b = b.replace("closeOverlays(); refresh(); toast(id ? '已更新资料' : '已添加资料');",
                      "closeOverlays(); refresh();\n        toast((id ? '已更新资料' : '已添加资料') + '，索引正在增量更新');", 1)
        open(BR, "w", encoding="utf-8").write(b)
        print("bridge: hsl + save hint")

    h = open(HB, encoding="utf-8").read()
    if "io.execute(this::rebuildIndex)" not in h:
        a = '''                case "config_new": case "kb_toggle": case "rule_add":
                case "rule_delete": case "rule_toggle":
                case "kb_add": case "kb_update": case "kb_delete":
                    QuizController.onSettingsChanged(app);
                    break;'''
        c = '''                case "config_new": case "kb_toggle": case "rule_add":
                case "rule_delete": case "rule_toggle":
                    QuizController.onSettingsChanged(app);
                    break;
                case "kb_add": case "kb_update": case "kb_delete": case "kb_clear":
                    QuizController.onSettingsChanged(app);
                    // Keep the local index honest without blocking the tap.
                    io.execute(this::rebuildIndex);
                    break;'''
        if a not in h:
            raise SystemExit("PATCH_MISSING side effects kb")
        h = h.replace(a, c, 1)
        open(HB, "w", encoding="utf-8").write(h)
        print("HybridBridge: KB writes trigger a background index rebuild")

    print("PATCH_FINAL_V0125_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
