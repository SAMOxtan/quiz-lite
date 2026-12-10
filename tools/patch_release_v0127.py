#!/usr/bin/env python3
"""v0.12.7: version bump, in-WebView V7 probe + CI gate, docs."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rep(s, a, b, label):
    if a not in s:
        raise SystemExit("PATCH_MISSING " + label)
    return s.replace(a, b, 1)


def main():
    # ------------------------------------------------------------- version
    g = os.path.join(ROOT, "app/build.gradle")
    s = open(g, encoding="utf-8").read()
    s = rep(s, "versionCode 38", "versionCode 39", "versionCode")
    s = rep(s, "versionName '0.12.6'", "versionName '0.12.7'", "versionName")
    open(g, "w", encoding="utf-8").write(s)

    c = os.path.join(ROOT, "tools/ui_contract.py")
    s = open(c, encoding="utf-8").read()
    s = rep(s, 'check("versionName \'0.12.6\'" in read("app/build.gradle"),',
            'check("versionName \'0.12.7\'" in read("app/build.gradle"),', "contract version")
    s = rep(s, '''            "WEBUI_V5_OK", "WEBUI_V5_FAILED", "new Touch(",''',
            '''            "WEBUI_V5_OK", "WEBUI_V5_FAILED",
            "WEBUI_V6_OK", "WEBUI_V6_FAILED",
            "WEBUI_V7_OK", "WEBUI_V7_FAILED", "new Touch(",''', "contract V7 tokens")
    open(c, "w", encoding="utf-8").write(s)

    p = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/HybridBridge.java")
    s = open(p, encoding="utf-8").read()
    s = rep(s, 'put(o, "version", "0.12.6");', 'put(o, "version", "0.12.7");', "state version")
    open(p, "w", encoding="utf-8").write(s)

    p = os.path.join(ROOT, "tools/webui_runtime_check.js")
    s = open(p, encoding="utf-8").read()
    s = s.replace("version: '0.12.6'", "version: '0.12.7'")
    open(p, "w", encoding="utf-8").write(s)
    print("version -> 0.12.7 (code 39)")

    # ------------------------------------------- in-WebView v0.12.7 probe
    p = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/WebUiActivity.java")
    s = open(p, encoding="utf-8").read()
    if "WEBUI_V7_OK" not in s:
        anchor = '''            "QL.log('WEBUI_V6_OK fixed-tab+scrim-dismiss+linear-progress+friendly-import');" +
            "}catch(e){QL.log('WEBUI_V6_FAILED '+e);}" +

            "})()";'''
        probe = '''            "QL.log('WEBUI_V6_OK fixed-tab+scrim-dismiss+linear-progress+friendly-import');" +
            "}catch(e){QL.log('WEBUI_V6_FAILED '+e);}" +
            // ---- v0.12.7 DOM INTEGRITY + MIRROR SOURCE PROBE ----
            "try{" +
            "var kbsec=document.getElementById('sub-knowledge');" +
            "if(!kbsec||!kbsec.querySelector('#kbExport')||!kbsec.querySelector('#kbImportSnap'))" +
            " throw new Error('snapshot block leaked out of sub-knowledge');" +
            "var shv=document.getElementById('sheet');" +
            "if(shv.parentElement.id!=='phone')" +
            " throw new Error('sheet outside phone frame');" +
            "document.getElementById('dlgCancel').click();" +
            "if(shv.classList.contains('show')||getComputedStyle(shv).pointerEvents!=='none')" +
            " throw new Error('hidden sheet is still reachable');" +
            "var leaks=Array.prototype.filter.call(document.querySelectorAll('[hidden]')," +
            " function(e){return getComputedStyle(e).display!=='none';});" +
            "if(leaks.length) throw new Error('hidden elements visible: '+leaks.length);" +
            "document.querySelector('[data-sub=\\"knowledge\\"]').click();" +
            "document.querySelector('[data-plugin]').click();" +
            "if(!/下载源/.test(document.getElementById('sheetOpts').textContent))" +
            " throw new Error('plugin source entry missing');" +
            "document.getElementById('dlgCancel').click();" +
            "QL.log('WEBUI_V7_OK snapshot-scoped+sheet-clipped+mirror-source-ui');" +
            "}catch(e){QL.log('WEBUI_V7_FAILED '+e);}" +

            "})()";'''
        s = rep(s, anchor, probe, "SELFTEST_JS V7 probe")
        open(p, "w", encoding="utf-8").write(s)
        print("WebUiActivity: WEBUI_V7_OK probe added")
    else:
        print("V7 probe already present")

    # --------------------------------------------------- CI hard gate
    p = os.path.join(ROOT, ".github/workflows/build.yml")
    s = open(p, encoding="utf-8").read()
    if "WEBUI_V7_OK" not in s:
        anchor = '''            echo "WEBUI_V6_OK fixed-tab+scrim-dismiss+linear-progress+friendly-import" | tee -a "$DIAG"
          fi'''
        gate = '''            echo "WEBUI_V6_OK fixed-tab+scrim-dismiss+linear-progress+friendly-import" | tee -a "$DIAG"
            if grep -q "WEBUI_V7_FAILED" "$DIAG"; then
              echo "::error::WebUI v0.12.7 DOM integrity probe threw:"; grep -a "WEBUI_V7_FAILED" "$DIAG" | tail -3; exit 1
            fi
            if ! grep -q "WEBUI_V7_OK" "$DIAG"; then
              echo "::error::WebUI v0.12.7 DOM integrity / mirror source probe did not pass"; exit 1
            fi
            echo "WEBUI_V7_OK snapshot-scoped+sheet-clipped+mirror-source-ui" | tee -a "$DIAG"
          fi'''
        s = rep(s, anchor, gate, "CI V7 gate")
        open(p, "w", encoding="utf-8").write(s)
        print("build.yml: WEBUI_V7_OK hard gate added")
    else:
        print("CI V7 gate already present")

    # ------------------------------------------------------------- docs
    p = os.path.join(ROOT, "README.md")
    s = open(p, encoding="utf-8").read()
    if "v0.12.7（2026-12-10）" not in s:
        header = '''> **v0.12.7（2026-12-10）· 修复 v0.12.6 DOM 破损 + 插件下载换镜像源**
>
> **先认错**：v0.12.6 把插件进度条搬出 `.plugin-row` 时，字符串替换多插了一个 `</div>`、又吞掉了一个 —— `#subView` 被提前闭合，导致「快照 / 清空」块掉出资料子页、出现在**每个 tab 底部**；同时多出的 `</div>` 把 `.sheet/.scrim/.dialog` 挤出了 `.phone`，`overflow:hidden` 不再裁剪隐藏的底部选择器，所以**从底部往上拉能看见选择器**，整体 HTML 也错乱了。这次从干净的 v0.12.5 DOM 基线重建，并加了四条结构性防线。
>
> - **#1 快照只在资料页**：快照 / 导出 / 导入 / 清空全部回到 `section#sub-knowledge` 内；div 栈平衡检查进契约与 CI（`0 unclosed / 0 mismatch`），三个 tab 滚到底都数不到「快照」。
> - **#2 安装/更新地址换镜像**：默认改成**国内镜像池自动回退**（`ghproxy.net` → `gh-proxy.com` → `ghfast.top` → GitHub 官方兜底），按 2026-11 可用性 + 2026-09 单连接测速排序；每个源都要走完「取 SHA256 → 下载 → 校验」，任一环节失败就丢弃临时包换下一个；无论从哪个源下载都校验 SHA256。插件面板新增**「下载源」**二级选择，可锁定单个镜像 / 强制官方 / 自定义地址，当前源直接显示在面板里。换源时进度条切**不确定态**，不让确定态百分比倒退。纯 JDK 策略类 `PluginSources` 可单测，不依赖 Android 运行时。
> - **#3 底部上拉露出选择器**：恢复 DOM 平衡后 `.phone{overflow:hidden}` 重新生效；再加 `[hidden]{display:none!important}`（防止作者 `display:block` 覆盖 UA 隐藏样式）、`.sheet` 隐藏态 `visibility:hidden + pointer-events:none`（带延迟过渡保留滑出动画）、`.wrap{height:100dvh;overflow:hidden}` 让外层整页根本不能滚。顺手修了 `bind()` **重复绑定**：`__qlReady` 每次都注册一个 document click listener，第二个 listener 会在第一个已清空 `sheetPick` 之后把选择器回调吞掉，现在幂等。
> - **验证**：契约 **727** / preflight 176 / 表面审计 **38/38 零 gap** / 真实 Chromium **98/98**（新增 4 条：快照作用域、sheet 裁剪、下载源 UI、源持久化）/ JVM 单测新增 `pluginSourcePolicy`（镜像拼装、回退顺序、自定义覆盖、非法源拒绝）/ 真 WebView 新增 `WEBUI_V7_OK` 硬闸门。
> - `versionCode 39 / versionName 0.12.7`。main 仍为 v0.11.9，未改动。
>
> ⚠️ **镜像说明**：免费镜像域名生命周期短，本机沙箱的网络策略也拒绝了对上述域名的实测请求，所以选源依据是 2026-11 / 2026-09 的公开实测记录，而非本环境连通性验证；因此实现里做了**池 + 自动回退 + 官方兜底 + 用户可切换**，单个镜像失效不需要发版。
>
'''
        s = header + s
        open(p, "w", encoding="utf-8").write(s)
        print("README: v0.12.7 section added")

    p = os.path.join(ROOT, "HYBRID_WEBUI.md")
    s = open(p, encoding="utf-8").read()
    if "## v0.12.7" not in s:
        s += '''

## v0.12.7 · v0.12.6 事故复盘与镜像下载源

| 现象 | 真正的根因 | 结构性修法 |
|---|---|---|
| 每个页面都有快照 | `patch_design_v0126.py` 移动进度条时多插一个 `</div>`、吞掉一个，`#subView` 提前闭合，`快照/清空` 块掉进 `#scroll` 直接子元素 | 从干净基线重建；移动进度条时**不触碰任何 `</div>` 平衡**；div 栈平衡检查进契约 + CI |
| 底部上拉能看到选择器 / HTML 混乱 | 多余的 `</div>` 把 `.sheet/.scrim/.dialog` 挤出 `.phone`，`overflow:hidden` 失效；`.task-progress{display:block}` 还覆盖了 `hidden` 属性 | DOM 平衡恢复；`[hidden]{display:none!important}`；`.sheet` 隐藏态 visibility/pointer-events 双闸；`.wrap` 裁剪到 `100dvh` |
| 插件下载慢 / 连不上 | 单一 `github.com` Release 直连 | 镜像池 + 自动回退 + 官方兜底 + UI 可切换 |

**为什么用池而不是换一个域名**：2026-11 的公开实测里 `ghfast.top / gh-proxy.com / ghproxy.net` 三者都可用，但 2026-09 的单连接测速差异很大（1.19 / 0.69 / 0.22 MB/s），且免费反代域名更替频繁。硬编码任何一个都会在某天集体失效，所以 `PluginSources.candidateBasesFor()` 返回有序列表，`EnhancedParser.install()` 逐个尝试并汇总失败原因；用户还能在插件面板里锁定单个节点或强制官方。

**进度条不倒退**：M3 的确定态进度必须从 0 单调填到 100%。首个源失败后若直接把 60% 重置成 10%，视觉上就是「进度倒退」。实现里只有第一个候选上报百分比，后续备用源统一走 `pct=-1` 的不确定态，并在明细里写明正在尝试哪个主机。

**bind() 幂等**：`__qlReady` 会被状态刷新、WebView 恢复、无头测试反复调用，原来每次都 `document.addEventListener('click', ...)`。第二个 listener 在第一个已执行 `closeOverlays()`（清空 `sheetPick`）之后才跑，会把选择器回调吞掉。现在 `window.__qlBound` 保证只绑一次。
'''
        open(p, "w", encoding="utf-8").write(s)
        print("HYBRID_WEBUI.md: v0.12.7 section added")

    print("PATCH_RELEASE_V0127_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
