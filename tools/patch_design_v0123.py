#!/usr/bin/env python3
"""v0.12.3 design-baseline patch (run once).

Makes EVERY piece of demo copy a data-driven anchor, restyles select rows,
aligns accent chips with native ThemeColors.LABELS, and adds the missing
"apply" / plugin-progress affordances.

After running: apply_lucide_icons.py -> build_webui_asset.py.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "design", "ui-v5.html")


def main():
    src = open(P, encoding="utf-8").read()
    body_start = src.index("<body")
    head, body = src[:body_start], src[body_start:]

    def rep(a, b, label, count=1):
        nonlocal body
        n = body.count(a)
        if n < count:
            raise SystemExit("PATCH_MISSING %s (found %d, need %d)" % (label, n, count))
        body = body.replace(a, b, count)

    def empty_container(cid):
        nonlocal body
        m = re.search(r'(<div\b[^>]*\bid="%s"[^>]*>)' % re.escape(cid), body)
        if not m:
            raise SystemExit("PATCH_MISSING container " + cid)
        i, depth = m.end(), 1
        end_open = None
        while i < len(body) and depth:
            mo = re.search(r'<(/?)div\b[^>]*>', body[i:])
            if not mo:
                raise SystemExit("PATCH_UNBALANCED " + cid)
            depth += -1 if mo.group(1) else 1
            i += mo.end()
            if depth == 0:
                end_open = i - len(mo.group(0))
        if end_open is None:
            raise SystemExit("PATCH_UNBALANCED " + cid)
        body = body[:m.end()] + "\n" + body[end_open:]

    # ------------------------------------------------------------ A. counts
    rep('<div class="d">通用组 + 按 App · 4 个库 · 23 片段</div>',
        '<div class="d" id="kbNavDesc">暂无资料</div>', "kb nav desc")
    rep('<div class="d">6 条启用</div>',
        '<div class="d" id="ruleNavDesc">暂无规则</div>', "rule nav desc")
    rep('<div class="d">最近 30 天 128 条</div>',
        '<div class="d" id="histNavDesc">暂无记录</div>', "history nav desc")

    rep('<div class="t">4 个库 · 23 片段</div>',
        '<div class="t" id="kbOverviewCount">0 个库 · 0 片段</div>', "kb overview count")
    rep('<div class="d">索引已就绪 · 2 分钟前增量重建</div>',
        '<div class="d" id="kbOverviewDesc">尚未导入资料</div>', "kb overview desc")
    rep('<span class="pill">就绪</span>',
        '<span class="pill off" id="kbOverviewPill">待导入</span>', "kb overview pill")
    rep('<span id="ruleCount">4 条</span>',
        '<span id="ruleCount">0 条</span>', "rule count")

    for cid in ("kbList", "ruleList", "histList", "profileList"):
        empty_container(cid)

    rep('<div class="card" id="suggestCard" style="background:var(--brand-soft);border-color:transparent">',
        '<div class="card" id="suggestCard" hidden style="background:var(--brand-soft);border-color:transparent">',
        "suggest card hidden")

    # ------------------------------------------------------------ B. plugin
    rep('<div class="d" id="kbPluginLine">已安装 v1.5.5 · 9.0 MB</div>',
        '<div class="d" id="kbPluginLine">未安装 · 按需下载</div>', "plugin line")
    rep('<button class="mini" id="kbPluginEnable">停用</button>',
        '<button class="mini" id="kbPluginEnable" disabled>启用</button>', "plugin enable")
    rep('<button class="mini primary" id="kbPluginMain">更新</button>',
        '<button class="mini primary" id="kbPluginMain">安装</button>', "plugin main")
    anchor = body.find('<button class="mini primary" id="kbPluginMain">安装</button>')
    row_close = body.find('</div>', anchor)
    body = (body[:row_close] +
            '\n      <div class="plug-progress" id="kbPluginProgress" hidden>'
            '<span class="plug-spin"></span>'
            '<span id="kbPluginProgressText">准备中…</span></div>\n' +
            body[row_close:])

    # -------------------------------------------------- C. model tri-state
    rep('<div class="t" id="modelName">工作配置 · DeepSeek V3</div>',
        '<div class="t" id="modelName">未配置</div>', "model name")
    rep('<div class="d" id="modelMeta">api.deepseek.com · 已连接</div>',
        '<div class="d" id="modelMeta">请先在「管理模型配置」填写端点与模型</div>', "model meta")
    rep('<span class="dot" id="modelDot"></span>',
        '<span class="dot off" id="modelDot"></span>', "model dot")
    rep('<span class="pill" id="modelPill">生效中</span>',
        '<span class="pill warn" id="modelPill">未配置</span>', "model pill")
    rep('<div class="status"><span class="dot"></span>',
        '<div class="status off" id="detailStatus"><span class="dot off" id="detailDot"></span>',
        "detail status wrapper")
    rep('<div class="t">当前生效</div>',
        '<div class="t" id="detailStatusTitle">尚未验证</div>', "detail status title")
    rep('<div class="d" id="activeLabel">工作配置 · DeepSeek V3</div>',
        '<div class="d" id="activeLabel">未配置</div>', "active label")
    rep('<span class="pill">使用中</span>',
        '<span class="pill warn" id="detailPill">待验证</span>', "detail pill")

    # ------------------------------------------------------ D. accent chips
    rep('<button class="chip" data-chip="color">石墨</button>',
        '<button class="chip" data-chip="color">珊瑚</button>', "accent coral")
    rep('<button class="chip" data-chip="color">琥珀</button>',
        '<button class="chip" data-chip="color">紫罗兰</button>', "accent violet")
    rep('<button class="chip on" data-chip="color">靛蓝</button>',
        '<button class="chip" data-chip="color">跟随壁纸</button>\n'
        '                <button class="chip" data-chip="color">靛蓝</button>',
        "accent wallpaper")

    # ------------------------------------------------------ E. select rows
    for kind, cur_id, lab, val, icon, lab_old in [
        ("dismiss", "dismissCur", "自动收起时间", "10 秒", "history", "时间"),
        ("size", "sizeCur", "触发按钮直径", "48 dp", "rules", "直径"),
        ("timeout", "timeoutCur", "请求超时", "30 秒", "history", "秒"),
    ]:
        pat = re.compile(
            r'<button class="select" data-sheet="%s"><span class="lab">%s</span>\s*'
            r'<span class="cur" id="%s">%s</span><span class="chev">'
            r'<svg class="i" viewBox="0 0 24 24" aria-hidden="true">'
            r'<use href="#i-chev-down"></use></svg></span></button>'
            % (re.escape(kind), re.escape(lab_old), re.escape(cur_id), re.escape(val)))
        new = ('<button class="select2" data-sheet="%s">'
               '<span class="sel-ic"><svg class="i" viewBox="0 0 24 24" aria-hidden="true">'
               '<use href="#i-%s"></use></svg></span>'
               '<span class="sel-body"><span class="sel-lab">%s</span>'
               '<span class="cur" id="%s">%s</span></span>'
               '<span class="sel-chev"><svg class="i" viewBox="0 0 24 24" aria-hidden="true">'
               '<use href="#i-chev-down"></use></svg></span></button>'
               % (kind, icon, lab, cur_id, val))
        body, n = pat.subn(new, body, count=1)
        if n != 1:
            raise SystemExit("PATCH_MISSING select " + kind)

    # --------------------------------------------- F. apply-to-overlay button
    # Insert at the END of the appearance section, so no whitespace-sensitive
    # whole-card string has to match.
    sec_start = body.find('<section class="view" id="view-appearance"')
    if sec_start < 0:
        raise SystemExit("PATCH_MISSING appearance section")
    sec_end = body.find('</section>', sec_start)
    apply_html = (
        '\n    <div class="btnrow" style="margin-top:12px">'
        '<button class="btn primary full" id="applyAppearance">应用到悬浮窗</button></div>'
        ' <p class="perm-note" id="applyHint" style="margin-top:8px">'
        '改动即时写入；点此刷新已显示的悬浮按钮与答案卡。</p>\n  ')
    body = body[:sec_end] + apply_html + body[sec_end:]

    # ------------------------------------------------------------- G. CSS
    css_add = r'''
/* ---------------- v0.12.3: select2 / plugin progress / status tri-state --- */
.select2{width:100%;min-height:58px;display:flex;align-items:center;gap:12px;
  padding:8px 12px;border:1px solid var(--line);border-radius:var(--r-card);
  background:var(--surface);color:var(--text);font-family:inherit;text-align:left;
  cursor:pointer;transition:border-color .16s ease,transform .16s ease}
.select2:hover{border-color:var(--brand)}
.select2:active{transform:scale(.99)}
.select2 .sel-ic{width:34px;height:34px;flex:none;border-radius:11px;
  background:var(--brand-soft);display:grid;place-items:center;color:var(--brand)}
.select2 .sel-ic svg.i{width:18px;height:18px}
.select2 .sel-body{flex:1;display:flex;flex-direction:column;gap:2px;min-width:0}
.select2 .sel-lab{font-size:12px;color:var(--text-2)}
.select2 .cur{font-size:14px;font-weight:600;color:var(--text);
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.select2 .sel-chev{width:26px;height:26px;flex:none;border-radius:50%;
  background:var(--surface-2);display:grid;place-items:center;color:var(--text-2)}
.select2 .sel-chev svg.i{width:14px;height:14px}
.plug-progress{display:flex;align-items:center;gap:9px;margin-top:10px;
  padding:9px 12px;border-radius:12px;background:var(--brand-soft);
  color:var(--brand);font-size:12px;font-weight:600}
.plug-progress.err{background:rgba(192,88,76,.12);color:#C0584C}
.plug-progress.ok{background:rgba(44,140,122,.12);color:#2C8C7A}
.plug-spin{width:13px;height:13px;flex:none;border-radius:50%;
  border:2px solid currentColor;border-right-color:transparent;
  animation:ql-spin .8s linear infinite}
@keyframes ql-spin{to{transform:rotate(360deg)}}
.status.off .dot{background:var(--text-3)}
.status.pending .dot{background:#D89A3C}
.pill.warn{background:rgba(216,154,60,.14);color:#A66B18}
[data-theme="dark"] .pill.warn{background:rgba(216,154,60,.18);color:#E8B968}
.pill.off{background:var(--surface-2);color:var(--text-2)}
'''
    out = head + body
    if "</style>" not in out:
        raise SystemExit("PATCH_MISSING style close")
    out = out.replace("</style>", css_add + "\n</style>", 1)
    open(P, "w", encoding="utf-8").write(out)

    bait = ["4 个库", "23 片段", "128 条", "6 条启用", "员工手册.docx",
            "产品术语表.md", "微信 · 报销细则.xlsx", "已安装 v1.5.5",
            "api.deepseek.com · 已连接", "工作配置 · DeepSeek V3"]
    left = [x for x in bait if x in out]
    print("PATCH_DESIGN_OK bytes=%d residual_demo=%s" % (len(out.encode()), left or "NONE"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
