#!/usr/bin/env python3
"""v0.12.4 root-cause hardening (IDEMPOTENT).

Found by the post-mortem sweep: four residual instances of the SAME root
causes on paths v0.12.3 did not touch. Safe to re-run.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite")
WEB = os.path.join(ROOT, "app/src/main/assets/webui")
HB = os.path.join(JAVA, "HybridBridge.java")
MA = os.path.join(JAVA, "MainActivity.java")
DES = os.path.join(ROOT, "design/ui-v5.html")
BR = os.path.join(WEB, "bridge.js")


def rw(path, pairs):
    s = open(path, encoding="utf-8").read()
    for a, b, label in pairs:
        if a not in s:
            raise SystemExit("PATCH_MISSING %s in %s" % (label, os.path.basename(path)))
        s = s.replace(a, b, 1)
    open(path, "w", encoding="utf-8").write(s)
    print("patched", os.path.basename(path), len(pairs), "sites")


def main():
    # ============================================================ 1. HybridBridge
    s = open(HB, encoding="utf-8").read()
    if "ConnTrust.complete(a)" not in s:
        start = s.find("    private SharedPreferences connPrefs() {")
        end = s.find("    private static String labelForMode(String mode) {")
        if start < 0 or end < 0 or end <= start:
            raise SystemExit("PATCH_MISSING conn helper block")
        s = s[:start] + s[end:]
        s = s.replace("import android.content.SharedPreferences;\n", "", 1)
        s = s.replace('    /** Separate file so a corrupt/legacy value can never poison QuizPrefs. */\n'
                      '    private static final String CONN_FILE = "quiz_lite_conn";\n', "", 1)
        s = s.replace('put(o, "configComplete", configComplete(a));',
                      'put(o, "configComplete", ConnTrust.complete(a));', 1)
        s = s.replace('put(o, "connOk", connVerified(a));',
                      'put(o, "connOk", ConnTrust.verified(app, a));', 1)
        s = s.replace('put(o, "connTested", connPrefs().getBoolean("tested", false));',
                      'put(o, "connTested", ConnTrust.tested(app));', 1)
        s = s.replace('markConn(false, new QuizPrefs(app).activeProfile());',
                      'ConnTrust.mark(app, false, new QuizPrefs(app).activeProfile());', 1)
        s = s.replace('connPrefs().edit().putBoolean("tested", true).commit();',
                      'ConnTrust.setTested(app);')
        s = s.replace('markConn(false, a);', 'ConnTrust.mark(app, false, a);')
        s = s.replace('markConn(true, a);', 'ConnTrust.mark(app, true, a);')
        s = s.replace('markConn(false, a2);', 'ConnTrust.mark(app, false, a2);')
        old_pj = '        put(o, "apiKey", p.apiKey);'
        new_pj = ('        // SECURITY: the plaintext key must not enter the WebView JS heap/DOM.\n'
                  '        // config_save() falls back to the stored key when the field is empty.\n'
                  '        put(o, "hasApiKey", p.apiKey != null && !p.apiKey.isEmpty());')
        if old_pj not in s:
            raise SystemExit("PATCH_MISSING profileJson apiKey")
        s = s.replace(old_pj, new_pj, 1)
        open(HB, "w", encoding="utf-8").write(s)
        print("patched HybridBridge.java -> ConnTrust + no plaintext key")
    else:
        print("HybridBridge.java already hardened")

    # ============================================================ 2. MainActivity
    s = open(MA, encoding="utf-8").read()
    if "ConnTrust.label(this, p)" not in s:
        rw(MA, [(
            '''    private void updateModelStrip() {
        LlmProfile p = prefs.activeProfile();
        String m = p.model == null || p.model.isEmpty() ? "未设置模型" : p.model;
        if (modelStripName != null) modelStripName.setText(p.displayName() + " · " + m);
        if (modelStripMeta != null) modelStripMeta.setText(hostOf(p.baseUrl) + " · 生效中");
        updateActiveStrip();
    }''',
            '''    private void updateModelStrip() {
        LlmProfile p = prefs.activeProfile();
        String m = p.model == null || p.model.isEmpty() ? "未设置模型" : p.model;
        if (modelStripName != null) modelStripName.setText(p.displayName() + " · " + m);
        // Same EARNED status as the WebView: no config -> 未配置, untested ->
        // 待验证, real test passed -> 生效中. ConnTrust is the single source.
        if (modelStripMeta != null) {
            modelStripMeta.setText(hostOf(p.baseUrl) + " · " + ConnTrust.label(this, p));
        }
        if (modelDot != null) {
            modelDot.setBackgroundResource(ConnTrust.verified(this, p)
                    ? R.drawable.bg_dot_ok : R.drawable.bg_dot_off);
        }
        updateActiveStrip();
    }''', "native model strip")])
    else:
        print("MainActivity.java already hardened")

    # ============================================================ 3. design baseline
    d = open(DES, encoding="utf-8").read()
    if 'placeholder="例如：工作配置"' not in d:
        for a, b in [
            ('id="fName" value="工作配置"', 'id="fName" placeholder="例如：工作配置"'),
            ('id="fUrl" value="https://api.deepseek.com/v1" placeholder=',
             'id="fUrl" placeholder='),
            ('id="fKey" type="password" value="sk-••••••••••••"',
             'id="fKey" type="password" placeholder="留空表示不修改已保存的密钥"'),
            ('id="fModel" value="deepseek-chat" style="flex:1"',
             'id="fModel" placeholder="例如：deepseek-chat" style="flex:1"'),
            ('id="fPrompt" value="仅根据资料和界面文字作答"',
             'id="fPrompt" placeholder="可选：自定义系统提示词"'),
        ]:
            if a not in d:
                raise SystemExit("PATCH_MISSING design form: " + a)
            d = d.replace(a, b, 1)
        d = d.replace('<div class="t" id="permTitle">2 项已就绪</div>',
                      '<div class="t" id="permTitle">正在检查权限…</div>', 1)
        d = d.replace('<span class="pill" id="permPill">2 / 2</span>',
                      '<span class="pill" id="permPill">—</span>', 1)
        d = d.replace('<span class="pill" data-permstate>已开启</span>',
                      '<span class="pill" data-permstate>待检查</span>')
        d = d.replace('<span class="pill" data-permstate>已授权</span>',
                      '<span class="pill" data-permstate>待检查</span>')
        d = d.replace('<div class="toast" id="toast">已保存</div>',
                      '<div class="toast" id="toast"></div>', 1)
        d = d.replace('<button class="sw on" data-sw aria-label="悬浮按钮"></button>',
                      '<button class="sw" data-sw aria-label="悬浮按钮"></button>', 1)
        d = d.replace('<button class="sw on" data-sw aria-label="资料检索"></button>',
                      '<button class="sw" data-sw aria-label="资料检索"></button>', 1)
        d = d.replace('<button class="sw on" data-sw aria-label="读屏过滤"></button>',
                      '<button class="sw" data-sw aria-label="读屏过滤"></button>', 1)
        d = d.replace('<button class="chip on" data-chip="shape">圆形</button>',
                      '<button class="chip" data-chip="shape">圆形</button>', 1)
        d = d.replace('<button class="chip on" data-chip="theme">跟随系统</button>',
                      '<button class="chip" data-chip="theme">跟随系统</button>', 1)
        open(DES, "w", encoding="utf-8").write(d)
        print("patched design/ui-v5.html: honest pre-bridge initial state")
    else:
        print("design/ui-v5.html already hardened")

    # ============================================================ 4. bridge.js
    b = open(BR, encoding="utf-8").read()
    if "function asyncBegin(text)" not in b:
        old_fill = '''    var map = { fName: 'name', fUrl: 'baseUrl', fKey: 'apiKey', fModel: 'model', fPrompt: 'systemPrompt' };
    Object.keys(map).forEach(function (id) {
      var el = byId(id); if (el) { el.value = c[map[id]] || ''; }
    });'''
        new_fill = '''    var map = { fName: 'name', fUrl: 'baseUrl', fModel: 'model', fPrompt: 'systemPrompt' };
    Object.keys(map).forEach(function (id) {
      var el = byId(id); if (el) { el.value = c[map[id]] || ''; }
    });
    // state() never carries the plaintext key. An empty field means "keep the
    // stored key" (native config_save falls back to profile.apiKey).
    var fk = byId('fKey');
    if (fk) {
      fk.value = '';
      fk.placeholder = c.hasApiKey ? '已保存密钥，留空表示不修改'
                                   : '请输入 API Key（可选）';
    }'''
        if old_fill not in b:
            raise SystemExit("PATCH_MISSING fillForm")
        b = b.replace(old_fill, new_fill, 1)

        old_save = '''    var map = { fName: 'name', fUrl: 'baseUrl', fKey: 'apiKey', fModel: 'model', fPrompt: 'systemPrompt' };
    Object.keys(map).forEach(function (id) {
      payload[map[id]] = (byId(id) || {}).value || '';
    });'''
        new_save = '''    var map = { fName: 'name', fUrl: 'baseUrl', fModel: 'model', fPrompt: 'systemPrompt' };
    Object.keys(map).forEach(function (id) {
      payload[map[id]] = (byId(id) || {}).value || '';
    });
    // Only transmit a key the user actually typed; empty => keep stored key.
    var typedKey = (byId('fKey') || {}).value || '';
    if (typedKey) { payload.apiKey = typedKey; }'''
        if old_save not in b:
            raise SystemExit("PATCH_MISSING saveForm")
        b = b.replace(old_save, new_save, 1)

        marker = "  function pluginAction(name) {"
        helper = '''  // One shared status surface for ALL async work. v0.12.3 gave the plugin
  // install a progress strip but left rebuild/probe/toggle on a 2s toast --
  // the same "did nothing" symptom. Every actAsync path now reports both an
  // in-flight state and a PERSISTENT result (success AND failure).
  function asyncBegin(text) {
    var box = byId('kbPluginProgress');
    if (box) { show(box, true); box.classList.remove('err', 'ok'); }
    setText('kbPluginProgressText', text);
  }
  function asyncEnd(ok, msg) {
    var box = byId('kbPluginProgress');
    if (box) { box.classList.add(ok ? 'ok' : 'err'); }
    setText('kbPluginProgressText', (ok ? '完成 · ' : '失败 · ') + (msg || '未知原因'));
  }

'''
        if marker not in b:
            raise SystemExit("PATCH_MISSING pluginAction")
        b = b.replace(marker, helper + marker, 1)

        b = b.replace('''  function pluginAction(name) {
    var installing = name === 'plugin_install' || name === 'plugin_update';''',
                      '''  function pluginAction(name) {
    var installing = name === 'plugin_install' || name === 'plugin_update';
    if (!installing) {
      var LABELS = {
        plugin_toggle: '正在切换插件启用状态…',
        plugin_uninstall: '正在卸载插件…',
        plugin_probe: '正在自检插件与 native 库…'
      };
      asyncBegin(LABELS[name] || '正在处理…');
    }''', 1)

        old_tail = '''      refresh();
      if (!installing) { toast(r.msg || (r.ok ? '完成' : '失败')); }
    });
  }'''
        new_tail = '''      if (!installing) { asyncEnd(r.ok, r.msg || (r.ok ? '操作完成' : '操作失败')); }
      refresh();
      if (!installing) { toast(r.msg || (r.ok ? '完成' : '失败')); }
    });
  }'''
        if old_tail not in b:
            raise SystemExit("PATCH_MISSING pluginAction tail")
        b = b.replace(old_tail, new_tail, 1)

        old_rebuild = '''        case 'kbRebuild':
          toast('正在增量重建…');
          actAsync('rebuild', {}, function (r) { refresh(); toast(r.msg || (r.ok ? '重建完成' : '重建失败')); });
          break;'''
        new_rebuild = '''        case 'kbRebuild':
          asyncBegin('正在增量重建索引…');
          actAsync('rebuild', {}, function (r) {
            asyncEnd(r.ok, r.msg || (r.ok ? '索引重建完成' : '重建失败'));
            refresh(); toast(r.msg || (r.ok ? '重建完成' : '重建失败'));
          }); break;'''
        if old_rebuild not in b:
            raise SystemExit("PATCH_MISSING kbRebuild")
        b = b.replace(old_rebuild, new_rebuild, 1)

        old_test = '''      // The host persists the result, so the service-page strip must leave
      // "待验证" immediately instead of waiting for a full restart.
      refresh();'''
        new_test = '''      // The host persists the result, so the service-page strip must leave
      // "待验证" immediately instead of waiting for a full restart.
      asyncEnd(r.ok, r.msg || (r.ok ? '网关可达' : '连接失败'));
      refresh();'''
        if old_test not in b:
            raise SystemExit("PATCH_MISSING testConnection refresh")
        b = b.replace(old_test, new_test, 1)
        b = b.replace("""    show(box, true); t.textContent = '测试中…'; d.textContent = '正在连接网关';""",
                      """    show(box, true); t.textContent = '测试中…'; d.textContent = '正在连接网关';
    asyncBegin('正在连接网关并拉取模型列表…');""", 1)
        open(BR, "w", encoding="utf-8").write(b)
        print("patched bridge.js: key minimisation + async feedback on every path")
    else:
        print("bridge.js already hardened")

    print("PATCH_V0124_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
