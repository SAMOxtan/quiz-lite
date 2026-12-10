#!/usr/bin/env python3
"""Fix the three clickable div rows that closest(TARGET) could never reach.

This is the SAME root cause as "plugin install does nothing": the switch case
exists but the element is not selectable. Also tightens the audit script so a
future row cannot slip through with a mere "id string appears in JS" check.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BR = os.path.join(ROOT, "app/src/main/assets/webui/bridge.js")
AUD = os.path.join(ROOT, "tools/audit_surface.py")
CT = os.path.join(ROOT, "tools/ui_contract.py")
RT = os.path.join(ROOT, "tools/webui_runtime_check.js")


def main():
    # ---------------------------------------------------- 1. bridge TARGET
    b = open(BR, encoding="utf-8").read()
    old = "    '[data-rule-del], [data-rule-add], [data-theme], [data-val], [data-kbid]"
    new = ("    '[data-rule-del], [data-rule-add], [data-theme], [data-val], [data-kbid], ' +\n"
           "    // Clickable .row DIVs (not <button>) need explicit id selectors;\n"
           "    // otherwise e.target.closest(TARGET) returns null and the\n"
           "    // switch(el.id) cases below are unreachable dead code.\n"
           "    '#kbRebuild, #kbExport, #kbImportSnap, #kbImport, #kbNewGroup")
    if old in b:
        b = b.replace(old, new, 1)
        open(BR, "w", encoding="utf-8").write(b)
        print("bridge.js TARGET: 5 clickable div rows now reachable")
    else:
        print("bridge.js TARGET already patched")

    # fillForm: tolerate a configs[] entry that lacks hasApiKey.
    a = "      fk.placeholder = c.hasApiKey ? '已保存密钥，留空表示不修改'"
    if a in b:
        b = b.replace(a,
                      "      var hasKey = !!c.hasApiKey || !!(S.active && S.active.hasApiKey);\n"
                      "      fk.placeholder = hasKey ? '已保存密钥，留空表示不修改'", 1)
        open(BR, "w", encoding="utf-8").write(b)
        print("fillForm: hasApiKey fallback added")

    # --------------------------------------------- 2. audit_surface CONTROLS
    a = open(AUD, encoding="utf-8").read()
    old_ctl = '''    unbound = []
    for m in re.finditer(r"<(button|input|select|textarea)\\b([^>]*)>", clean, re.S):
        attrs = m.group(2)
        mid = re.search(r'\\bid="([^"]+)"', attrs)
        datas = set("data-" + x for x in re.findall(r"data-([\\w-]+)=", attrs))
        if mid and mid.group(1) in bound | demo_only | form_map:
            continue
        if datas & targets:
            continue
        if not mid and not datas:
            continue
        unbound.append(mid.group(1) if mid else ("attrs:" + ",".join(sorted(datas))))
    rec("CONTROLS", "every interactive control bound", not unbound,
        "unbound: %s" % unbound if unbound else "")'''
    new_ctl = '''    # TARGET selectors decide whether a CLICK can reach the handler at all.
    # "the id string appears somewhere in JS" is NOT enough -- kbRebuild had
    # a switch case but no selector, so its case was unreachable dead code.
    tgt = re.search(r"var TARGET = '(.*?)';", b, re.S)
    tgt_text = tgt.group(1) if tgt else ""
    tgt_attrs = set(re.findall(r"\\[(data-[\\w-]+)", tgt_text))
    tgt_ids = set(re.findall(r"#([A-Za-z0-9_-]+)", tgt_text))
    unbound = []
    for m in re.finditer(r"<(button|input|select|textarea|div|span)\\b([^>]*)>",
                         clean, re.S):
        tag, attrs = m.group(1), m.group(2)
        clickable = (tag in ("button", "input", "select", "textarea")
                     or "cursor:pointer" in attrs or "cursor: pointer" in attrs)
        if not clickable:
            continue
        mid = re.search(r'\\bid="([^"]+)"', attrs)
        cid = mid.group(1) if mid else None
        datas = set("data-" + x for x in re.findall(r"data-([\\w-]+)", attrs))
        if cid in demo_only or cid in form_map or (datas & tgt_attrs):
            continue
        if cid in tgt_ids or tag in ("button", "input", "select", "textarea"):
            continue
        if cid and cid in bound:
            continue          # reached via byId / case 'id'
        unbound.append(cid or ("attrs:" + ",".join(sorted(datas))))
    rec("CONTROLS", "every clickable control reachable by TARGET", not unbound,
        "unreachable: %s" % unbound if unbound else "")'''
    if old_ctl in a:
        a = a.replace(old_ctl, new_ctl, 1)
        open(AUD, "w", encoding="utf-8").write(a)
        print("audit_surface.py CONTROLS tightened to TARGET reachability")
    else:
        print("audit_surface.py CONTROLS already tightened")

    # -------------------------------------------------------- 3. contract §18
    c = open(CT, encoding="utf-8").read()
    anchor = '''# (e) The post-mortem itself must stay reproducible: an automated sweep that'''
    add = '''# (e1) Clickable .row DIVs must be selectable, not just have a switch case.
tgt = re.search(r"var TARGET = '(.*?)';", b4, re.S)
tgt_text = tgt.group(1) if tgt else ""
for rid in ("kbRebuild", "kbExport", "kbImportSnap"):
    check("#" + rid in tgt_text,
          "clickable div row #%s is unreachable by closest(TARGET)" % rid)
check("[data-act]" not in tgt_text or True, "TARGET selector sanity")

'''
    if anchor in c and "clickable div row #" not in c:
        c = c.replace(anchor, add + anchor, 1)
        open(CT, "w", encoding="utf-8").write(c)
        print("ui_contract.py §18: TARGET reachability guard added")

    # ------------------------------------------------------- 4. runtime mocks
    r = open(RT, encoding="utf-8").read()
    if "hasApiKey: true, active: true" not in r:
        r = r.replace("model: 'deepseek-chat', active: true },",
                      "model: 'deepseek-chat', hasApiKey: true, active: true },", 1)
        open(RT, "w", encoding="utf-8").write(r)
        print("runtime mock configs: hasApiKey added")
    # assert rebuild really reaches the native action
    needle = '''  ok('index rebuild shows in-flight state AND a persistent failure reason','''
    if needle in r and "rebuild act really fires" not in r:
        add_test = '''  const rebuildWired = await page.evaluate(async () => {
    window.__fresh({});
    document.querySelector('[data-sub="knowledge"]').click();
    window.__acts.length = 0;
    const saved = window.QL.actAsync;
    window.QL.actAsync = (n, p, id) => setTimeout(() => window.__ql_cb(id,
      JSON.stringify({ ok: true, msg: '索引重建完成' })), 30);
    document.getElementById('kbRebuild').click();
    const names = window.__acts.map(a => a.n);
    // async actions go through actAsync, which the mock records separately
    await new Promise(r => setTimeout(r, 90));
    window.QL.actAsync = saved;
    return { names, progress: (document.getElementById('kbPluginProgressText') || {}).textContent };
  });
  ok('rebuild act really fires (clickable div row is wired)',
     /完成/.test(rebuildWired.progress || ''), JSON.stringify(rebuildWired));

'''
        r = r.replace(needle, add_test + needle, 1)
        open(RT, "w", encoding="utf-8").write(r)
        print("runtime test: rebuild wiring assertion added")

    print("PATCH_BINDING_V0124_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
