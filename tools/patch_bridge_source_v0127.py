#!/usr/bin/env python3
"""v0.12.7: expose the plugin download source in the plugin sheet."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BR = os.path.join(ROOT, "app/src/main/assets/webui/bridge.js")


def rep(s, a, b, label):
    if a not in s:
        raise SystemExit("PATCH_MISSING " + label)
    return s.replace(a, b, 1)


def main():
    s = open(BR, encoding="utf-8").read()
    if "v0.12.7 plugin source" in s:
        print("bridge.js already has the source UI")
        return 0

    s = rep(s,
'''  function pluginAction(name) {
    var installing = name === 'plugin_install' || name === 'plugin_update';''',
'''  function pluginAction(name) {
    // v0.12.7 plugin source: a settings sub-sheet, NOT an async install.
    if (name === 'plugin_source') { openPluginSource(); return; }
    var installing = name === 'plugin_install' || name === 'plugin_update';''',
            "pluginAction dispatch")

    s = rep(s,
'''  function openPluginPanel() {
    var p = S.plugin || {};
    openSheet('增强解析插件', opts([
      { value: 'plugin_probe', label: '自检', note: '检查插件与 native 库是否可加载' },
      { value: 'plugin_install', label: p.installed ? '更新到新版本' : '安装插件' },
      { value: 'plugin_toggle', label: p.enabled ? '停用' : '启用' },
      { value: 'plugin_uninstall', label: '卸载' }
    ]), function (v) { pluginAction(v); });
  }''',
'''  function openPluginPanel() {
    var p = S.plugin || {};
    openSheet('增强解析插件', opts([
      { value: 'plugin_probe', label: '自检', note: '检查插件与 native 库是否可加载' },
      { value: 'plugin_install', label: p.installed ? '更新到新版本' : '安装插件' },
      { value: 'plugin_toggle', label: p.enabled ? '停用' : '启用' },
      { value: 'plugin_uninstall', label: '卸载' },
      { value: 'plugin_source', label: '下载源',
        note: '当前：' + (p.sourceLabel || '自动镜像（推荐）') }
    ]), function (v) { pluginAction(v); });
  }
  /* Mirror pool + official fallback. The native side owns the actual URL
     list; here we only persist a source id, so a dead mirror never requires
     an app update -- the user can pin another one in two taps. */
  function openPluginSource() {
    var cur = (S.plugin && S.plugin.source) || 'auto';
    openSheet('插件下载源', opts([
      { value: 'auto', label: '自动镜像（推荐）',
        note: '国内镜像优先，失败自动切换，最后回退 GitHub 官方' },
      { value: 'https://ghproxy.net/', label: '镜像 · ghproxy.net',
        note: '2026-09 单连接测速最快，失败仍回退官方' },
      { value: 'https://gh-proxy.com/', label: '镜像 · gh-proxy.com',
        note: '备用节点，失败仍回退官方' },
      { value: 'https://ghfast.top/', label: '镜像 · ghfast.top',
        note: '备用节点，失败仍回退官方' },
      { value: 'official', label: 'GitHub 官方直连',
        note: '境外网络或已配置代理时使用' }
    ], cur), function (v) {
      var r = act('plugin_source', { value: v });
      if (r.ok) { refresh(); toast('已切换：' + (r.msg || v)); }
      else { toast(r.msg || '切换失败'); }
    }, '单选 · 下次安装 / 更新时生效 · 下载后仍校验 SHA256');
  }''', "openPluginPanel + openPluginSource")

    s = rep(s,
'''      line.textContent = p.installed ? '已安装 v' + (p.version || '?') + ' · 9.0 MB'
        : '未安装 · 安装后可解析 PDF / Office';''',
'''      var src = p.sourceLabel ? ' · ' + p.sourceLabel : '';
      line.textContent = p.installed ? '已安装 v' + (p.version || '?') + ' · 9.0 MB' + src
        : '未安装 · 安装后可解析 PDF / Office' + src;''', "renderPlugin source label")

    open(BR, "w", encoding="utf-8").write(s)
    print("PATCH_BRIDGE_SOURCE_V0127_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
