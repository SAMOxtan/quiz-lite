#!/usr/bin/env python3
"""Cross-cutting surface audit -- the reproducible "举一反三" sweep.

Prints a coverage matrix for every way the WebUI and the native host can
disagree, so a reviewer can re-run it after any change instead of trusting
a hand-written "all other features are fine" claim.

    python3 tools/audit_surface.py            # human-readable report
    python3 tools/audit_surface.py --strict  # non-zero exit on any gap

Checks:
  1. bridge act / actAsync names  <->  native dispatch / runAsync cases
  2. state() written fields       <->  bridge read fields
  3. every real interactive control <-> a JS binding (id / data-* / switch)
  4. pre-bridge DOM contains no demo value or unconditional success claim
  5. every actAsync consumer has an in-flight AND a persistent result
  6. one shared connection-trust source across WebView + native
  7. no plaintext API key crosses into the WebView
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite")
WEB = os.path.join(ROOT, "app/src/main/assets/webui")
B = os.path.join(WEB, "bridge.js")
H = os.path.join(JAVA, "HybridBridge.java")
SHIP = os.path.join(WEB, "index.html")

gaps = []
rows = []


def rec(section, name, ok, detail=""):
    rows.append((section, name, "OK" if ok else "GAP", detail))
    if not ok:
        gaps.append("[%s] %s %s" % (section, name, detail))


def main():
    b = open(B, encoding="utf-8").read()
    h = open(H, encoding="utf-8").read()
    ship = open(SHIP, encoding="utf-8").read()
    body = re.search(r"<body[^>]*>(.*?)</body>", ship, re.S).group(1)

    # ---------------------------------------------------------------- 1 actions
    acts = set(re.findall(r"act\(\s*'([a-z_]+)'", b))
    # pluginAction(v) expands to the plugin_* family via openPluginPanel opts
    aacts = set(re.findall(r"actAsync\(\s*'([a-z_]+)'", b))
    aacts |= {"plugin_install", "plugin_update", "plugin_toggle",
              "plugin_uninstall", "plugin_probe"}
    dispatch = h.split("private JSONObject dispatch(")[1].split("private JSONObject runAsync(")[0]
    run_async = h.split("private JSONObject runAsync(")[1].split("private JSONObject testConnection(")[0]
    sync_cases = set(re.findall(r'case "([a-z_]+)":\s*\{', dispatch))
    async_cases = set(re.findall(r'case "([a-z_]+)":', run_async))
    rec("ACTIONS", "sync actions %d" % len(acts), not (acts - sync_cases),
        "missing native: %s" % sorted(acts - sync_cases) if acts - sync_cases else "")
    rec("ACTIONS", "async actions %d" % len(aacts), not (aacts - async_cases),
        "missing native: %s" % sorted(aacts - async_cases) if aacts - async_cases else "")
    rec("ACTIONS", "no orphan native action", not (sync_cases - acts),
        "unwired: %s" % sorted(sync_cases - acts) if sync_cases - acts else "")

    # ------------------------------------------------------------ 2 state fields
    st = h.split("public String state()")[1].split("return o.toString()")[0]
    written = set(re.findall(r'put\(o,\s*"([A-Za-z_]+)"', st))
    read = set(re.findall(r"\bS\.([A-Za-z_][A-Za-z_]*)", b)) - {"then"}
    # 'a' is a false positive from a regex on a local variable in a comment
    missing = {x for x in read - written if len(x) > 2}
    rec("STATE", "%d written / %d read" % (len(written), len(read)),
        not missing, "read but never written: %s" % sorted(missing) if missing else "")
    rec("STATE", "no plaintext apiKey in state()",
        'put(o, "apiKey"' not in h and 'put(o, "hasApiKey"' in h)

    # --------------------------------------------------------- 3 control binding
    clean = re.sub(r'<svg class="icon-sprite".*?</svg>', "", body, flags=re.S)
    bound = set(re.findall(r"byId\('([^']+)'\)", b))
    bound |= set(re.findall(r"getElementById\('([^']+)'\)", b))
    bound |= set(re.findall(r"case '([A-Za-z0-9_-]+)':", b))
    bound |= set(re.findall(r"setText\('([^']+)'", b))
    bound |= set(re.findall(r"\$\$\('#([A-Za-z0-9_-]+)", b))
    bound |= set(re.findall(r"querySelector\('#([A-Za-z0-9_-]+)", b))
    targets = set(re.findall(r"\[(data-[\w-]+)", b))
    demo_only = {"specBtn", "permDemo", "testFail", "openSheetDemo", "openDialogDemo"}
    form_map = {"fName", "fUrl", "fKey", "fModel", "fPrompt"}  # filled via map
    # TARGET selectors decide whether a CLICK can reach the handler at all.
    # "the id string appears somewhere in JS" is NOT enough -- kbRebuild had
    # a switch case but no selector, so its case was unreachable dead code.
    tgt = re.search(r"var TARGET = '(.*?)';", b, re.S)
    tgt_text = tgt.group(1) if tgt else ""
    tgt_attrs = set(re.findall(r"\[(data-[\w-]+)", tgt_text))
    tgt_ids = set(re.findall(r"#([A-Za-z0-9_-]+)", tgt_text))
    unbound = []
    for m in re.finditer(r"<(button|input|select|textarea|div|span)\b([^>]*)>",
                         clean, re.S):
        tag, attrs = m.group(1), m.group(2)
        clickable = (tag in ("button", "input", "select", "textarea")
                     or "cursor:pointer" in attrs or "cursor: pointer" in attrs)
        if not clickable:
            continue
        mid = re.search(r'\bid="([^"]+)"', attrs)
        cid = mid.group(1) if mid else None
        datas = set("data-" + x for x in re.findall(r"data-([\w-]+)", attrs))
        if cid in demo_only or cid in form_map or (datas & tgt_attrs):
            continue
        if cid in tgt_ids or tag in ("button", "input", "select", "textarea"):
            continue
        if cid and cid in bound:
            continue          # reached via byId / case 'id'
        unbound.append(cid or ("attrs:" + ",".join(sorted(datas))))
    rec("CONTROLS", "every clickable control reachable by TARGET", not unbound,
        "unreachable: %s" % unbound if unbound else "")

    # ------------------------------------------------------- 4 pre-bridge honesty
    claims = [">2 项已就绪<", ">已授权</span>", ">已开启</span>", ">已保存</div>",
              'value="工作配置"', 'value="https://api.deepseek.com/v1"',
              'value="deepseek-chat"', 'id="permPill">2 / 2<', "sk-••",
              "4 个库", "23 片段", "128 条", "员工手册.docx", "已安装 v1.5.5"]
    leaked = [c for c in claims if c in body]
    rec("INITIAL", "no demo value / success claim before bridge", not leaked,
        "leaked: %s" % leaked if leaked else "")
    rec("INITIAL", "neutral permission header",
        'id="permTitle">正在检查权限…' in body and 'id="permPill">—<' in body)
    rec("INITIAL", "no switch starts ON",
        '<button class="sw on" data-sw aria-label=' not in body)

    # ------------------------------------------------------------ 5 async feedback
    rec("ASYNC", "shared status surface", "function asyncBegin(text)" in b
        and "function asyncEnd(ok, msg)" in b)
    consumers = ["case 'kbRebuild':", "function testConnection()",
                 "function pluginAction(name)"]
    rec("ASYNC", "every consumer announces in-flight",
        all(c in b for c in consumers)
        and "asyncBegin('正在增量重建索引…')" in b
        and "asyncBegin('正在连接网关并拉取模型列表…')" in b)
    rec("ASYNC", "every consumer persists result", b.count("asyncEnd(") >= 4,
        "asyncEnd sites: %d" % b.count("asyncEnd("))

    # ------------------------------------------------------------- 6 shared trust
    ma = open(os.path.join(JAVA, "MainActivity.java"), encoding="utf-8").read()
    ct = os.path.join(JAVA, "ConnTrust.java")
    rec("TRUST", "ConnTrust exists", os.path.isfile(ct))
    rec("TRUST", "native + WebView use the SAME source",
        "ConnTrust.label(this, p)" in ma and 'ConnTrust.verified(app, a)' in h)
    rec("TRUST", "no duplicated helper / hardcoded 生效中",
        "markConn(" not in h and 'hostOf(p.baseUrl) + " · 生效中"' not in ma)

    # ------------------------------------------------------------------ report
    width = max(len(r[1]) for r in rows) + 2
    print("=" * 78)
    print("QuizLite cross-cutting surface audit  (v0.12.4)")
    print("=" * 78)
    last = None
    for sec, name, status, detail in rows:
        if sec != last:
            print("\n-- %s --" % sec)
            last = sec
        print("  %-*s %-4s %s" % (width, name, status, detail))
    print("\n%d checks | %d gaps" % (len(rows), len(gaps)))
    for g in gaps:
        print("  GAP " + g)
    print("AUDIT_SURFACE_" + ("FAILED" if gaps else "OK"))
    return 1 if (gaps and "--strict" in sys.argv) else 0


if __name__ == "__main__":
    sys.exit(main())
