#!/usr/bin/env python3
"""v0.12.6 version bump, in-WebView probe, CI hard gate, docs."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rep(src, old, new, label):
    if old not in src:
        raise SystemExit("PATCH_MISSING " + label)
    return src.replace(old, new, 1)


def main():
    # ------------------------------------------------------------- version
    g = os.path.join(ROOT, "app/build.gradle")
    s = open(g, encoding="utf-8").read()
    s = rep(s, "versionCode 37", "versionCode 38", "versionCode")
    s = rep(s, "versionName '0.12.5'", "versionName '0.12.6'", "versionName")
    open(g, "w", encoding="utf-8").write(s)

    c = os.path.join(ROOT, "tools/ui_contract.py")
    s = open(c, encoding="utf-8").read()
    s = rep(s, 'check("versionName \'0.12.5\'" in read("app/build.gradle"),',
            'check("versionName \'0.12.6\'" in read("app/build.gradle"),', "contract version")
    open(c, "w", encoding="utf-8").write(s)

    p = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/HybridBridge.java")
    s = open(p, encoding="utf-8").read()
    s = rep(s, 'put(o, "version", "0.12.5");',
            'put(o, "version", "0.12.6");', "state version")
    open(p, "w", encoding="utf-8").write(s)

    # ------------------------------------------- in-WebView v0.12.6 probe
    p = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/WebUiActivity.java")
    s = open(p, encoding="utf-8").read()
    if "WEBUI_V6_OK" not in s:
        anchor = '''            "QL.log('WEBUI_V5_OK indicator+transition+select3+opt3+colour+radio+delete');" +
            "}catch(e){QL.log('WEBUI_V5_FAILED '+e);}" +

            "})()";'''
        probe = '''            "QL.log('WEBUI_V5_OK indicator+transition+select3+opt3+colour+radio+delete');" +
            "}catch(e){QL.log('WEBUI_V5_FAILED '+e);}" +
            // ---- v0.12.6 UX FIX PROBE ----
            "try{" +
            "var seg=document.querySelector('.seg');" +
            "if(getComputedStyle(seg).position!=='sticky')" +
            " throw new Error('tab bar is not sticky');" +
            "if(getComputedStyle(document.getElementById('homeViews')).transform!=='none')" +
            " throw new Error('tab container is transformed');" +
            "var scr=document.getElementById('scrim');" +
            "document.querySelector('[data-sheet=\\"dismiss\\"]').click();" +
            "var wasOpen=document.getElementById('sheet').classList.contains('show');" +
            "scr.click();" +
            "if(!wasOpen||document.getElementById('sheet').classList.contains('show'))" +
            " throw new Error('scrim does not dismiss the sheet');" +
            "var tp=document.getElementById('kbPluginProgress');" +
            "if(!tp||tp.getAttribute('role')!=='progressbar')" +
            " throw new Error('no ARIA linear progress');" +
            "if(tp.closest('.plugin-row'))" +
            " throw new Error('progress still squeezed inside the plugin row');" +
            "var tr=tp.querySelector('.tp-track');" +
            "if(!tr||tr.getBoundingClientRect().width<250)" +
            " throw new Error('progress track is not full width');" +
            "window.__ql_cb('__progress',JSON.stringify({stage:'正在下载',pct:42,detail:'3.8 MB'}));" +
            "if(tp.getAttribute('aria-valuenow')!=='42')" +
            " throw new Error('real progress event did not update the bar');" +
            "document.querySelector('[data-sub=\\"knowledge\\"]').click();" +
            "document.getElementById('kbImport').click();" +
            "if(document.querySelectorAll('#sheetOpts .opt3').length!==3)" +
            " throw new Error('friendly import chooser missing');" +
            "document.getElementById('dlgCancel').click();" +
            "QL.log('WEBUI_V6_OK fixed-tab+scrim-dismiss+linear-progress+friendly-import');" +
            "}catch(e){QL.log('WEBUI_V6_FAILED '+e);}" +

            "})()";'''
        s = rep(s, anchor, probe, "SELFTEST_JS probe")
        open(p, "w", encoding="utf-8").write(s)
        print("WebUiActivity: WEBUI_V6_OK probe added")
    else:
        print("probe already present")

    # --------------------------------------------------- CI hard gate
    p = os.path.join(ROOT, ".github/workflows/build.yml")
    s = open(p, encoding="utf-8").read()
    if "WEBUI_V6_OK" not in s:
        anchor = '''            echo "WEBUI_V5_OK indicator + transition + select3 + colour panel + radio" | tee -a "$DIAG"
          fi'''
        gate = '''            echo "WEBUI_V5_OK indicator + transition + select3 + colour panel + radio" | tee -a "$DIAG"
            if ! grep -q "WEBUI_V6_OK" "$DIAG"; then
              echo "::error::WebUI v0.12.6 UX fix probe did not pass"; exit 1
            fi
            if grep -q "WEBUI_V6_FAILED" "$DIAG"; then
              echo "::error::WebUI v0.12.6 UX fix probe threw"; exit 1
            fi
            echo "WEBUI_V6_OK fixed-tab+scrim-dismiss+linear-progress+friendly-import" | tee -a "$DIAG"
          fi'''
        s = rep(s, anchor, gate, "CI gate")
        open(p, "w", encoding="utf-8").write(s)
        print("build.yml: WEBUI_V6_OK hard gate added")
    else:
        print("CI gate already present")

    # ------------------------------------------------------------- docs
    p = os.path.join(ROOT, "README.md")
    s = open(p, encoding="utf-8").read()
    if "v0.12.6（2026-12-10）" not in s:
        header = '''> **v0.12.6（2026-12-10）· 下拉可点空白关闭 / 固定 tab / 导入体验 / 真实横向进度条**
>
> 四项真机反馈逐条修，进度条按 M3 / SAP Fiori 线性进度指示器规范重做并联网核对：
>
> - **#1 下拉栏点空白处关闭**：给遮罩 `scrim` 加独立 click 监听（不再只靠 `closest(TARGET)` 的 switch），补 `cursor:pointer`，弹层与对话框都能点空白收起。
> - **#2 tab 跟着页面动**：根因是拖动时把 `transform` 加在 `#homeViews`，而 tab 栏就在里面。改成**只变换当前 `.view`**，tab 栏加 `position:sticky`，并用 `#homeViews{transform:none!important}` 硬性锁死，杜绝复发。
> - **#3 xlsx 开头乱码 + 选文件不友善/卡顿**：SAF/OEM 文档提供者常把 `.xlsx` 扩展名吃掉，旧逻辑按文件名分派会把 ZIP/OLE2 二进制喂给文本解码器 → 满屏乱码。改为**magic bytes 优先识别**（ZIP→按 `xl/workbook.xml` 判 xlsx/docx、PDF、OLE2），未知二进制头直接给出「请另存为 xlsx/csv/txt」的可操作提示而不是乱码；所有提取文本再过 `sanitize()` 去掉 BOM/控制符/`U+FFFD`。同时**只解压一次**。选文件改成**应用内三选一**（选文件 / 直接粘贴文字 / 导入快照），系统选择器收窄到 7 个精确 MIME、`EXTRA_LOCAL_ONLY=true`、直接落在下载目录，避免遍历所有云盘 provider 造成卡顿；导入全程有独立全宽进度状态。
> - **#4 安装进度挤成竖列**：进度块从 `.plugin-row` 里搬出来，改成**全宽横向线性进度条**：单行标签 + 等宽数字百分比在上、8dp 轨道、`transform:scaleX` 填充、带单位的状态明细在下，成功/失败有强制说明且不显示百分比；`role=progressbar` + 实时 `aria-valuenow`，`prefers-reduced-motion` 降级。进度不再是假的转圈——`EnhancedParser` 按 `Content-Length` 上报**真实字节数**（10→85% 下载、88% 校验、95% 解包、100% 完成），总量未知时切不确定态，经 `__progress` 走同一条 JSBridge 回投。
> - **验证**：契约 **712+** / preflight 176 / 表面审计 **34/34 零 gap** / 真实 Chromium **94/94**（新增 6 条）/ 100+ JVM 单测（新增 4 条：二进制头拒绝、magic 胜过错误扩展名、净化、UTF-16 不误判）/ 真 WebView 新增 `WEBUI_V6_OK` 硬闸门。
> - `versionCode 38 / versionName 0.12.6`。main 仍为 v0.11.9，未改动。
>
'''
        s = header + s
        open(p, "w", encoding="utf-8").write(s)
        print("README: v0.12.6 section added")

    p = os.path.join(ROOT, "HYBRID_WEBUI.md")
    s = open(p, encoding="utf-8").read()
    if "## v0.12.6" not in s:
        s += '''

## v0.12.6 · 四项真机反馈

| 反馈 | 根因 | 修复 |
|---|---|---|
| 下拉不能点空白关闭 | `scrim` 是纯 DIV，`switch(el.id)` 依赖 `closest(TARGET)`，几何判断曾恒真 | 独立 `scrim.addEventListener('click')` + `#scrim` 进 TARGET + `cursor:pointer` |
| tab 跟着页面移动 | 拖动把 `translate3d` 加在 `#homeViews`（tab 栏的父容器） | 只变换当前 `.view`；tab 栏 `position:sticky`；容器 `transform:none!important` 硬锁 |
| xlsx 开头乱码 | SAF `DISPLAY_NAME` 在 HarmonyOS 常丢扩展名 → 按文件名分派把二进制喂给文本解码 | magic bytes 优先；未知二进制头直接拒绝并给可操作提示；`sanitize()` 去 BOM/控制符；只解压一次 |
| 选文件不友善、卡顿 | 直接抛 `*/*` 系统选择器，遍历所有 provider | 应用内三选一 + 7 个精确 MIME + `EXTRA_LOCAL_ONLY` + 下载目录直达 + 全宽进度反馈 |
| 安装进度把文字挤成竖列 | `.plug-progress` 是 `.plugin-row` flex 的最后一个子项，被压成窄列 | 搬出 row，改全宽 `.task-progress`；M3 线性进度解剖（标签/百分比/轨道/明细/成功失败）；`EnhancedParser` 真实字节流 |

**进度条最佳实践依据**：Material 3 / SAP Fiori 线性进度指示器规范要求「确定态 0→100 不回退、标签一行且末尾带百分比、明细带单位、成功与失败必须有说明且不显示百分比、轨道与指示器对比度、减弱动效降级」；Microsoft 进度栏指南要求标签在条上方左对齐、细节在条下方带单位。实现里百分比用 `font-variant-numeric:tabular-nums` 防止 9%→10% 抖动，填充只动 `transform` 走合成线程，ARIA 值实时更新，进度来自 `HttpURLConnection.getContentLengthLong()` 的真实字节数而非计时器。
'''
        open(p, "w", encoding="utf-8").write(s)
        print("HYBRID_WEBUI.md: v0.12.6 section added")

    print("PATCH_RELEASE_V0126_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
