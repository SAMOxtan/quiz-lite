#!/usr/bin/env python3
"""v0.12.11 batch 2/3 — WebUI (bridge.js) + design baseline.

No third-party components. All three reported problems are wiring issues:
  * topK options must come from state(), not a hardcoded JS list
  * the import form must carry importId so native can persist FULL text
  * rule editor must expose all 5 types + regex validation; the suggestion
    card must be driven by real FilterStatsStore data
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(ROOT, "app/src/main/assets/webui/bridge.js")
DES = os.path.join(ROOT, "design/ui-v5.html")


def rep(s, a, b, label, count=1):
    if a not in s:
        raise SystemExit("PATCH_MISSING " + label)
    return s.replace(a, b, count)


def main():
    j = open(JS, encoding="utf-8").read()

    # ---------------------------------------------------- 1. render hook
    j = rep(j,
'''    renderCounts(); renderLists(); renderDetailStatus();''',
'''    renderCounts(); renderLists(); renderDetailStatus(); renderSuggestions();''',
            "render() hook")

    j = rep(j,
'''  function renderCounts() {''',
'''  /* v0.12.11: the "推荐/建议屏蔽" card is data-driven. Previously it was
     the prototype's hardcoded demo copy and "添加规则" created a fake
     "底部广告条" rule regardless of what the user actually saw. */
  function renderSuggestions() {
    var card = byId('suggestCard');
    if (!card) { return; }
    var list = (S && S.suggestions) || [];
    show(card, list.length > 0);
    if (!list.length) { return; }
    var a = list[0] || {};
    setText('suggestTitle', a.pattern ? ('建议屏蔽「' + a.pattern + '」') : '建议屏蔽重复内容');
    setText('suggestDesc', a.reason || '该内容在多次读屏里重复出现且不变');
    setText('suggestMore', a.typeLabel
      ? (a.typeLabel + (list.length > 1 ? ' · 还有 ' + (list.length - 1) + ' 条建议' : ''))
      : '');
  }
  function renderCounts() {''',
            "renderSuggestions()")

    # ------------------------------------------- 2. topK single source
    j = rep(j,
'''  function openRagOptions() {
    openSheet('检索片段数', opts([3, 5, 8, 12].map(function (v) {
      return { value: String(v), label: v + ' 个片段', note: '每次答题参考的资料片段上限' };
    }), String(S.ragTopK || 5)), function (v) {''',
'''  function openRagOptions() {
    // v0.12.11: options come from state().ragTopKOptions (QuizPrefs is the
    // single source of truth). A hardcoded [3,5,8,12] here used to disagree
    // with the native clamp of 1..10, so picking 12 silently stored 10.
    var list = (S && S.ragTopKOptions && S.ragTopKOptions.length)
      ? S.ragTopKOptions : [S.ragTopK || 5];
    openSheet('检索片段数', opts(list.map(function (v) {
      return { value: String(v), label: v + ' 个片段', note: '每次答题参考的资料片段上限' };
    }), String(S.ragTopK || 5)), function (v) {''',
            "openRagOptions")

    # ------------------------------------------------- 3. rule editor form
    j = rep(j,
'''  function openRuleForm() {
    openSheet('新建读屏过滤规则',
      '<div class="field"><label>匹配文字</label><input class="input" id="qlRuleText" placeholder="例如 底部广告条"></div>' +
      '<div class="field"><label>按 App 包名（留空=全部 App）</label>' +
      '<input class="input" id="qlRulePkg" placeholder="例如 com.tencent.mm"></div>' +
      '<button class="btn primary full" data-rule-add="1">添加规则</button>',
      null);
  }''',
'''  function openRuleForm() {
    // v0.12.11: all five rule types + group + note are back. Types come from
    // state().ruleTypes (the same enum FilterRule.matches uses), so the editor
    // can never offer a type the engine does not understand.
    var types = (S && S.ruleTypes && S.ruleTypes.length) ? S.ruleTypes : [];
    var typeRows = types.map(function (t, i) {
      return '<button class="opt3' + (i === 0 ? ' on' : '') +
        '" data-ruletype="' + esc(t.value) + '">' +
        '<span class="opt3-radio"></span>' +
        '<span class="opt3-body"><span class="t">' + esc(t.label) + '</span>' +
        '<span class="d">' + esc(t.hint || '') + '</span></span></button>';
    }).join('');
    openSheet('新建读屏过滤规则',
      '<div class="inner-title">匹配类型</div>' + typeRows +
      '<div class="inner-title" style="margin-top:14px">作用范围</div>' +
      '<div class="chips" style="margin-bottom:10px">' +
        '<button class="chip on" data-rulegroup="all">全部 App</button>' +
        '<button class="chip" data-rulegroup="app">按 App</button></div>' +
      '<div class="field" id="qlRulePkgField" hidden>' +
        '<label>App 包名</label><input class="input" id="qlRulePkg" ' +
        'placeholder="例如 com.tencent.mm"></div>' +
      '<div class="field"><label>匹配内容</label>' +
        '<input class="input" id="qlRuleText" placeholder="例如 ^广告.*$ 或 com.foo:id/btn_ad"></div>' +
      '<div class="field"><label>备注（可选）</label>' +
        '<input class="input" id="qlRuleLabel" placeholder="例如 底部广告条"></div>' +
      '<button class="btn primary full" data-rule-add="1">添加规则</button>',
      null, '正则会在保存前校验；写错的规则不会误删内容');
  }''',
            "openRuleForm")

    # ----------------------------------------- 4. import form: full text
    j = rep(j,
'''    var id = e && e.id ? e.id : '';
    openSheet(title,
      '<div class="field"><label>名称</label><input class="input" id="kbFName" ' +''',
'''    var id = e && e.id ? e.id : '';
    var importId = e && e.importId ? e.importId : '';
    openSheet(title,
      '<input type="hidden" id="kbFImportId" value="' + esc(importId) + '">' +
      '<div class="field"><label>名称</label><input class="input" id="kbFName" ' +''',
            "kbForm hidden importId")

    j = rep(j,
'''        var r = act(id ? 'kb_update' : 'kb_add', {
          id: id, name: name.trim(), packages: pkg.trim(), content: text,
          enabled: true
        });''',
'''        // importId lets native persist the FULL staged document when the
        // preview was not edited. Editing the textarea wins over the file.
        var r = act(id ? 'kb_update' : 'kb_add', {
          id: id, name: name.trim(), packages: pkg.trim(), content: text,
          enabled: true, importId: (byId('kbFImportId') || {}).value || ''
        });''',
            "kbForm save payload")

    j = rep(j,
'''        kbForm('确认导入', {
          name: safeName, packages: '', content: res.text || ''
        }, null, '来自 ' + safeName + ' · 可改名后再保存');''',
'''        var cap = '来自 ' + safeName + ' · 可改名后再保存';
        if (res.importId && res.truncated) {
          cap = '来自 ' + safeName + ' · 全文 ' + (res.fullChars || 0) +
            ' 字，下方为预览；不改内容则保存完整文本';
        }
        if (res.engine === 'enhanced') {
          cap += ' · 已使用增强解析插件';
        }
        kbForm('确认导入', {
          name: safeName, packages: '', content: res.text || '',
          importId: res.importId || ''
        }, null, cap);''',
            "import callback")

    # ------------------------------------------------- 5. rule list detail
    j = rep(j,
'''          '<div class="body"><div class="t">' + esc(r.label || r.pattern) + '</div>' +
          '<div class="d">' + esc(r.typeLabel || r.type) + '</div></div>' +''',
'''          '<div class="body"><div class="t">' + esc(r.label || r.pattern) + '</div>' +
          '<div class="d">' + esc(r.typeLabel || r.type) + ' · ' +
          esc(r.pattern) + '</div></div>' +''',
            "rule row shows regex")

    # ------------------------------------------------------ 6. TARGET
    j = rep(j,
'''    '[data-rule-del], [data-rule-add], [data-theme], [data-val], [data-kbid], ' +''',
'''    '[data-rule-del], [data-rule-add], [data-ruletype], [data-rulegroup], ' +
    '[data-theme], [data-val], [data-kbid], ' +''',
            "TARGET selectors")

    # ------------------------------------------------- 7. click handlers
    j = rep(j,
'''      if (ds.ruleAdd) {
        var text = (byId('qlRuleText') || {}).value || '';
        var pkg = (byId('qlRulePkg') || {}).value || '';
        if (!text.trim()) { toast('请填写匹配文字'); return; }
        var ra = act('rule_add', { scopePkg: pkg.trim(), pattern: text.trim() });
        closeOverlays();
        if (ra.ok) { refresh(); toast('已添加规则'); } else { toast(ra.msg || '添加失败'); }
        return;
      }''',
'''      if (ds.ruleAdd) {
        var pattern = (byId('qlRuleText') || {}).value || '';
        var label = (byId('qlRuleLabel') || {}).value || '';
        var typeEl = document.querySelector('[data-ruletype].on');
        var groupEl = document.querySelector('[data-rulegroup].on');
        var appScoped = !!groupEl && groupEl.dataset.rulegroup === 'app';
        var pkg = appScoped ? ((byId('qlRulePkg') || {}).value || '') : '';
        var type = typeEl ? typeEl.dataset.ruletype : 'text_regex';
        if (!pattern.trim()) { toast('请填写匹配内容'); return; }
        if (appScoped && !pkg.trim()) { toast('请填写 App 包名'); return; }
        var ra = act('rule_add', {
          type: type, scopePkg: pkg.trim(),
          pattern: pattern.trim(), label: label.trim()
        });
        // Keep the sheet open on a validation error so the bad regex can be
        // fixed instead of silently discarded.
        if (!ra.ok) { toast(ra.msg || '添加失败'); return; }
        closeOverlays(); refresh(); toast('已添加规则');
        return;
      }
      if (ds.ruletype) {
        $$('[data-ruletype]').forEach(function (b) {
          b.classList.toggle('on', b === el);
        });
        return;
      }
      if (ds.rulegroup) {
        $$('[data-rulegroup]').forEach(function (b) {
          b.classList.toggle('on', b === el);
        });
        show(byId('qlRulePkgField'), ds.rulegroup === 'app');
        return;
      }''',
            "ruleAdd/ruletype/rulegroup handlers")

    j = rep(j,
'''      if (ds.ruletype || ds.rulegroup || ds.rulegroupNew || ds.ruleon !== undefined) {
        el.classList.toggle('on'); return;
      }''',
'''      if (ds.rulegroupNew || ds.ruleon !== undefined) {
        el.classList.toggle('on'); return;
      }''',
            "remove dead generic toggle")

    j = rep(j,
'''        case 'acceptSuggest':
          var ar = act('rule_add', { scopePkg: '', pattern: '底部广告条' });
          if (ar.ok) { refresh(); toast('已添加规则'); }
          show(byId('suggestCard'), false);
          break;
        case 'ignoreSuggest': show(byId('suggestCard'), false); break;''',
'''        case 'acceptSuggest': {
          var sugA = (S.suggestions || [])[0] || {};
          var ar = act('rule_accept', { id: sugA.id || '' });
          if (ar.ok) { refresh(); toast('已添加规则'); }
          else { toast(ar.msg || '添加失败'); }
          break;
        }
        case 'ignoreSuggest': {
          var sugI = (S.suggestions || [])[0] || {};
          var ig = act('rule_ignore', { id: sugI.id || '' });
          if (ig.ok) { refresh(); toast('已忽略建议'); }
          else { toast(ig.msg || '忽略失败'); }
          break;
        }''',
            "suggest actions")

    open(JS, "w", encoding="utf-8").write(j)
    print("bridge.js patched")

    # ------------------------------------------------------- design HTML
    d = open(DES, encoding="utf-8").read()
    d = rep(d,
'''              <div style="flex:1"><div style="font-size:14px;font-weight:700">建议过滤「底部广告条」</div>
                <div style="font-size:12px;color:var(--text-2);margin-top:2px">连续 3 次读屏内容相同 · 文字 6 字</div></div>''',
'''              <div style="flex:1"><div id="suggestTitle" style="font-size:14px;font-weight:700">正在检查重复控件…</div>
                <div id="suggestDesc" style="font-size:12px;color:var(--text-2);margin-top:2px">—</div>
                <div id="suggestMore" style="font-size:11px;color:var(--text-3);margin-top:4px"></div></div>''',
            "suggestCard neutral anchors")

    d = rep(d,
'''          <p class="perm-note">通用规则作用于所有界面，按 App 的规则第一列直接显示包名。顶部「按 App」只筛选后者。写错的正则会保留原文，不会误删。</p>''',
'''          <p class="perm-note">通用规则作用于所有界面，按 App 的规则第一列直接显示包名。可选用文本正则 / 精确文本 / 控件 ID / 控件类名 / 包名；正则在保存前校验，写错会拦截而不是误删内容。</p>''',
            "rule note")

    open(DES, "w", encoding="utf-8").write(d)
    print("design/ui-v5.html patched")

    # Regenerate the shipped asset so the byte-equality contract still holds.
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import build_webui_asset
    rc = build_webui_asset.main()
    if rc != 0:
        raise SystemExit("WEBUI_ASSET_BUILD_FAILED")
    print("PATCH_V01211_WEB_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
