#!/usr/bin/env python3
"""Orphan sweep: a public method with ZERO production callers.

v0.12.18 R13/R15. Three recurring root causes were all the same shape:
`EndpointNormalizer.modelsEndpoint`, `ModelListParser.parse` and
`TriggerGeometry.defaultPosition` each had JVM tests but NO production
caller, so "tests green" said nothing about the shipped behaviour.

This gate scans every public method, strips comments, and classifies each
zero-call method. New orphans are a hard failure; the existing pure-JDK
fixtures and framework callbacks are explicitly allow-listed with a reason.

    python3 tools/audit_orphans.py [--strict]
"""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite")
TESTS = os.path.join(ROOT, "app/src/test/java/com/samo/quizlite")
ASSETS = os.path.join(ROOT, "app/src/main/assets")


def code(s):
    s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
    return re.sub(r"(?m)^\s*//[^\n]*", "", s)


def main():
    files = sorted(glob.glob(os.path.join(JAVA, "*.java")))
    src = {os.path.basename(p): open(p, encoding="utf-8").read() for p in files}
    live = "\n".join(code(v) for v in src.values())
    tests = "\n".join(open(p, encoding="utf-8").read()
                      for p in glob.glob(os.path.join(TESTS, "*.java")))
    assets = ""
    for p in glob.glob(os.path.join(ASSETS, "**", "*"), recursive=True):
        if os.path.isfile(p) and not p.endswith((".wasm", ".so", ".apk", ".png")):
            try:
                assets += open(p, encoding="utf-8", errors="ignore").read()
            except OSError:
                pass

    # Framework callbacks / JS-bridge entry points are invoked by the OS or by
    # JavaScript strings, never by Java source. They are NOT orphans.
    FRAMEWORK = {
        "onAccessibilityEvent", "onInterrupt", "onReceive", "shouldInterceptRequest",
        "onServiceConnected", "onBindingDied", "onFatal", "onReady", "onResult", "onWarn",
        "wasmBase64", "snapshotBase64", "snapshotFile", "onStart", "onCreate",
        "onDestroy", "onResume", "onPause", "onActivityResult", "onSaveInstanceState",
        "onBackPressed", "onConfigurationChanged", "deliver", "run",
    }
    # Pure-JDK helpers kept as explicitly named JVM fixtures: they are tested,
    # side-effect free, and deliberately available for the next UI iteration.
    # A NEW entry here requires a reason in this table (reviewed, not hidden).
    FIXTURES = {
        "dismissLabel": "wired to state().dismissLabel in v0.12.18 (also JVM-tested)",
        "sampleAnswer": "pure-JDK preview text fixture, JVM-tested",
        "names": "ProfileCodec fixture, JVM-tested",
        "without": "ProfileCodec fixture, JVM-tested",
        "relative": "TimeText.relative fixture, JVM-tested",
        "seekToSize": "TriggerStyle seek mapping fixture, JVM-tested",
        "sizeToSeek": "TriggerStyle seek mapping fixture, JVM-tested",
        "ruleCount": "wired to state() in v0.12.18 (also JVM-tested)",
        "defaultPosition": "wired to QuizOverlay in v0.12.18 (also JVM-tested)",
        "splitStream": "legacy RagChunker facade, superseded by splitStreamWithStats",
        "total": "RagChunker.Stats accessor, JVM-tested",
        "bindingSummary": "RagLabels fixture, JVM-tested",
        "preview": "KnowledgeStore readEntry preview, JVM-tested",
        "stagger": "legacy native-UI Motion helper (v0.12.12 D3 residue)",
        "caption": "legacy native-UI Ui helper (v0.12.12 D3 residue)",
        "card": "legacy native-UI Ui helper (v0.12.12 D3 residue)",
        "dot": "legacy native-UI Ui helper (v0.12.12 D3 residue)",
        "endChevron": "legacy native-UI Ui helper (v0.12.12 D3 residue)",
        "note": "legacy native-UI Ui helper (v0.12.12 D3 residue)",
        "permBar": "legacy native-UI Ui helper (v0.12.12 D3 residue)",
        "statusDot": "legacy native-UI Ui helper (v0.12.12 D3 residue)",
        "confirm": "legacy native-UI UiSheet helper (v0.12.12 D3 residue)",
        "form": "legacy native-UI UiSheet helper (v0.12.12 D3 residue)",
        "prompt": "legacy native-UI UiSheet helper (v0.12.12 D3 residue)",
        "radio": "legacy native-UI UiSheet helper (v0.12.12 D3 residue)",
        "getScanDetections": "legacy PDF-scan stats getter (native screen removed)",
        "getScanDeepTaps": "legacy PDF-scan stats getter (native screen removed)",
    }

    rows = []
    for name, s in src.items():
        for m in re.finditer(
                r"public\s+(?:static\s+)?(?:final\s+)?(?:synchronized\s+)?"
                r"[\w<>\[\],.?]+\s+(\w+)\s*\(", code(s)):
            meth = m.group(1)
            # constructors / class-name lookalikes
            if name[:-5] == meth:
                continue
            occurrences = len(re.findall(r"\b" + re.escape(meth) + r"\s*\(", live)) - 1
            if occurrences > 0:
                continue
            in_test = len(re.findall(r"\b" + re.escape(meth) + r"\s*\(", tests))
            in_assets = len(re.findall(r"\b" + re.escape(meth) + r"\b", assets))
            if meth in FRAMEWORK:
                cls = "FRAMEWORK_CALLBACK"
            elif in_assets > 0:
                cls = "JS_BRIDGE"
            elif meth in FIXTURES:
                cls = "ALLOWED_FIXTURE"
            else:
                cls = "RISK"
            rows.append((cls, name, meth, in_test))

    risks = [r for r in rows if r[0] == "RISK"]
    print("ORPHAN_SWEEP %d public methods | %d zero-call | %d RISK" %
          (sum(len(re.findall(r"public\s+(?:static\s+)?(?:final\s+)?(?:synchronized\s+)?"
                              r"[\w<>\[\],.?]+\s+\w+\s*\(", code(s)))
               for s in src.values()),
           len(rows), len(risks)))
    for cls, name, meth, ntest in sorted(rows):
        if cls == "RISK":
            print("  RISK %-26s :: %-24s (test refs %d)" % (name, meth, ntest))
    if risks:
        print("ORPHAN_SWEEP_FAILED new public method with zero production callers")
        return 1
    print("ORPHAN_SWEEP_OK framework=%d fixtures=%d js_bridge=%d" %
          (sum(r[0] == "FRAMEWORK_CALLBACK" for r in rows),
           sum(r[0] == "ALLOWED_FIXTURE" for r in rows),
           sum(r[0] == "JS_BRIDGE" for r in rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
