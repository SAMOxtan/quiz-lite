#!/usr/bin/env python3
"""v0.12.4 contract patch: fix §17 pointer + add §18 post-mortem guards."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "tools", "ui_contract.py")


def main():
    s = open(P, encoding="utf-8").read()

    def rep(a, b, label):
        nonlocal s
        if a not in s:
            raise SystemExit("PATCH_MISSING " + label)
        s = s.replace(a, b, 1)

    # ---- §17 assertions now point at the SHARED ConnTrust ------------------
    rep('''check('put(o, "configComplete", configComplete(a));' in hy
      and 'put(o, "connOk", connVerified(a));' in hy,
      "host must expose config + connection verification state")
check("markConn(true, a)" in hy and "markConn(false, a)" in hy,
      "test_connection must persist BOTH success and failure")
check("private static String connKey(LlmProfile a)" in hy,
      "verification must be bound to the exact profile (edits invalidate it)")''',
        '''ct = read("app/src/main/java/com/samo/quizlite/ConnTrust.java")
check('put(o, "configComplete", ConnTrust.complete(a));' in hy
      and 'put(o, "connOk", ConnTrust.verified(app, a));' in hy,
      "host must expose config + connection verification state")
check("ConnTrust.mark(app, true, a)" in hy and "ConnTrust.mark(app, false, a)" in hy,
      "test_connection must persist BOTH success and failure")
check("public static String key(LlmProfile a)" in ct,
      "verification must be bound to the exact profile (edits invalidate it)")
check("public static String label(Context c, LlmProfile a)" in ct,
      "one shared status wording for WebView and native")''', "§17 pointer")

    # ---- demo-data scan must target the SHIPPED asset, not the demo script
    rep('''for bait in ("4 个库", "23 片段", "128 条", "6 条启用", "员工手册.docx",
             "产品术语表.md", "微信 · 报销细则.xlsx", "已安装 v1.5.5",
             "api.deepseek.com · 已连接", "工作配置 · DeepSeek V3"):
    check(bait not in des, "demo data still hardcoded in design baseline: " + bait)''',
        '''# The prototype carries an intentionally fake DEMO <script>; it is stripped
# by build_webui_asset.py. Scan the SHIPPED asset instead -- that is the only
# DOM a user ever sees. (Scanning design/ui-v5.html raw caused false positives.)
shipped_body = re.search(r"<body[^>]*>(.*?)</body>",
                         read("app/src/main/assets/webui/index.html"), re.S).group(1)
for bait in ("4 个库", "23 片段", "128 条", "6 条启用", "员工手册.docx",
             "产品术语表.md", "微信 · 报销细则.xlsx", "已安装 v1.5.5",
             "api.deepseek.com · 已连接", "工作配置 · DeepSeek V3"):
    check(bait not in des, "demo data still hardcoded in design baseline: " + bait)
    check(bait not in shipped_body, "demo data leaked into the shipped asset: " + bait)''',
        "§17 shipped scan")

    # ---- new §18 -----------------------------------------------------------
    marker = "# ------------------------------------------------------------------ verdict"
    if marker not in s:
        raise SystemExit("PATCH_MISSING verdict marker")
    block = r'''# ------------------------------- 18. v0.12.4 POST-MORTEM HARDENING
# Same root causes, other render paths. These are the guards that would have
# caught the four residuals found by the cross-cutting sweep.
hy4 = read("app/src/main/java/com/samo/quizlite/HybridBridge.java")
ma4 = read("app/src/main/java/com/samo/quizlite/MainActivity.java")
ct4 = read("app/src/main/java/com/samo/quizlite/ConnTrust.java")
b4 = read("app/src/main/assets/webui/bridge.js")
ship4 = read("app/src/main/assets/webui/index.html")

# (a) ONE trust source for BOTH render paths. MainActivity used to write
#     "生效中" unconditionally while the WebView had the earned tri-state.
check("ConnTrust.label(this, p)" in ma4 and "ConnTrust.verified(this, p)" in ma4,
      "native fallback screen must use the SAME connection trust as the WebView")
check("+ \\"生效中\\"" not in ma4,
      "native model strip must not hardcode 生效中")
for stale in ("markConn(", "connPrefs()", "private static boolean configComplete(",
              "private boolean connVerified("):
    check(stale not in hy4, "duplicated connection helper remains: " + stale)
check("class ConnTrust" in ct4 and "quiz_lite_conn" in ct4,
      "ConnTrust must keep the v0.12.3 prefs file name (state continuity)")

# (b) NO plaintext secret in the WebView. state() carries only a boolean;
#     the form never receives nor resends a stored key.
check('put(o, "hasApiKey"' in hy4 and 'put(o, "apiKey"' not in hy4,
      "state() must NOT serialise the plaintext apiKey")
check("fk.value = ''" in b4 and "c.hasApiKey" in b4,
      "edit form must show an empty key with a 'keep stored' placeholder")
check("if (typedKey) { payload.apiKey = typedKey; }" in b4,
      "saveForm must only transmit a key the user actually typed")
check("sk-••" not in ship4, "no fake API key placeholder in the shipped DOM")

# (c) HONEST PRE-BRIDGE STATE. If __qlReady never runs, the DOM must not
#     claim success, contain demo values, or show switches that are ON.
for claim in (">2 项已就绪<", ">已授权</span>", ">已开启</span>",
              ">已保存</div>", 'value="工作配置"',
              'value="https://api.deepseek.com/v1"',
              'value="deepseek-chat"', 'id="permPill">2 / 2<'):
    check(claim not in ship4, "pre-bridge DOM still claims/fakes: " + claim)
check('id="permTitle">正在检查权限…' in ship4
      and 'id="permPill">—<' in ship4,
      "permission header must start in a neutral checking state")
check('<button class="sw on" data-sw aria-label=' not in ship4,
      "no switch may start ON before prefs are read")
check('id="fKey" type="password" placeholder=' in ship4,
      "API key input must start empty with a placeholder")

# (d) EVERY async action has an in-flight state AND a persistent result.
check("function asyncBegin(text)" in b4 and "function asyncEnd(ok, msg)" in b4,
      "one shared async status surface must exist")
async_calls = len(re.findall(r"actAsync\(", b4)) - 1  # minus the definition
check(async_calls >= 5, "expected several async action sites, found %d" % async_calls)
for site in ("case 'kbRebuild':", "function testConnection()", "function pluginAction(name)"):
    check(site in b4, "async site missing: " + site)
check("asyncBegin('正在增量重建索引…')" in b4,
      "index rebuild must show a persistent in-flight state")
check("asyncBegin('正在连接网关并拉取模型列表…')" in b4,
      "connection test must show a persistent in-flight state")
check("LABELS[name]" in b4, "plugin probe/toggle/uninstall must announce themselves")
check(b4.count("asyncEnd(") >= 4,
      "every async consumer must persist its result (success AND failure)")

# (e) The post-mortem itself must stay reproducible: an automated sweep that
#     lists all act/actAsync names, all state fields and all control bindings.
check(os.path.isfile(os.path.join(ROOT, "tools", "audit_surface.py")),
      "the cross-cutting surface audit script must be shipped")

'''
    s = s.replace(marker, block + marker, 1)
    open(P, "w", encoding="utf-8").write(s)
    print("PATCH_CONTRACT_V0124_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
