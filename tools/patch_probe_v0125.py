#!/usr/bin/env python3
"""v0.12.5 in-WebView CI probe + workflow gate (idempotent)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WUA = os.path.join(ROOT, "app/src/main/java/com/samo/quizlite/WebUiActivity.java")
WF = os.path.join(ROOT, ".github/workflows/build.yml")
CT = os.path.join(ROOT, "tools/ui_contract.py")


def main():
    s = open(WUA, encoding="utf-8").read()
    if "WEBUI_V5_OK" not in s:
        a = '''            "if(!document.getElementById('applyAppearance')) throw new Error('apply button missing');" +
            "if(!document.getElementById('kbPluginProgress')) throw new Error('plugin progress missing');" +
            "QL.log('WEBUI_STATE_OK tabbars+animation+data+status+apply verified');" +
            "}catch(e){QL.log('WEBUI_STATE_FAILED '+e);}" +'''
        b = '''            "if(document.getElementById('applyAppearance')) throw new Error('v0.12.5 apply button must be GONE');" +
            "if(!document.getElementById('kbPluginProgress')) throw new Error('plugin progress missing');" +
            "QL.log('WEBUI_STATE_OK tabbars+transition+data+status+live-apply verified');" +
            "}catch(e){QL.log('WEBUI_STATE_FAILED '+e);}" +'''
        if a not in s:
            raise SystemExit("PATCH_MISSING state probe")
        s = s.replace(a, b, 1)

        a2 = '''            "if(!document.getElementById('view-data').classList.contains('ql-swipe-next'))" +
            " throw new Error('CSS tab animation class not applied');" +'''
        b2 = '''            "if(!/ql-(from-next|prep|run)/.test(document.getElementById('view-data').className))" +
            " throw new Error('v0.12.5 CSS transition state not applied');" +'''
        if a2 not in s:
            raise SystemExit("PATCH_MISSING animation class probe")
        s = s.replace(a2, b2, 1)

        a3 = '''            "QL.log('WEBUI_HARDEN_OK no demo data, no key leak, all rows wired');" +
            "}catch(e){QL.log('WEBUI_HARDEN_FAILED '+e);}" +

            "})()";'''
        b3 = '''            "QL.log('WEBUI_HARDEN_OK no demo data, no key leak, all rows wired');" +
            "}catch(e){QL.log('WEBUI_HARDEN_FAILED '+e);}" +
            // ---- v0.12.5 UI REWORK PROBE ----
            "try{" +
            "var ind=document.getElementById('segInd');" +
            "if(!ind) throw new Error('transform-driven seg indicator missing');" +
            "document.querySelector('[data-view=\\"data\\"]').click();" +
            "if(!ind.style.transform || ind.style.transform.indexOf('translate3d')<0)" +
            " throw new Error('seg indicator not moved by transform');" +
            "document.querySelector('[data-view=\\"answer\\"]').click();" +
            "if(document.querySelectorAll('.select3').length!==3)" +
            " throw new Error('unified select3 rows missing');" +
            "document.querySelector('[data-sheet=\\"dismiss\\"]').click();" +
            "if(document.querySelectorAll('#sheetOpts .opt3').length<5)" +
            " throw new Error('unified opt3 options missing');" +
            "document.getElementById('dlgCancel').click();" +
            "var chips=document.querySelectorAll('[data-chip=\\"color\\"]');" +
            "if(chips.length!==2) throw new Error('accent must be 跟随主题 / 自定义');" +
            "chips[1].click();" +
            "if(!document.getElementById('cpSv')) throw new Error('colour panel did not open');" +
            "document.getElementById('dlgCancel').click();" +
            "var fp=document.getElementById('fPrompt');" +
            "if(fp&&fp.tagName!=='TEXTAREA') throw new Error('system prompt not multiline');" +
            "var pr=document.querySelector('#profileList .radio');" +
            "if(pr&&getComputedStyle(pr,'::before').content==='none')" +
            " throw new Error('radio circle still invisible');" +
            "if(!document.querySelector('[data-del-profile]'))" +
            " throw new Error('per-row red delete icon missing');" +
            "QL.log('WEBUI_V5_OK indicator+transition+select3+opt3+colour+radio+delete');" +
            "}catch(e){QL.log('WEBUI_V5_FAILED '+e);}" +

            "})()";'''
        if a3 not in s:
            raise SystemExit("PATCH_MISSING harden probe end")
        s = s.replace(a3, b3, 1)
        open(WUA, "w", encoding="utf-8").write(s)
        print("WebUiActivity: v0.12.5 probe added")

    # ---- workflow gate ----
    w = open(WF, encoding="utf-8").read()
    if "WEBUI_V5_OK" not in w:
        a = '''            echo "WEBUI_HARDEN_OK no demo data / no key leak / all rows wired" | tee -a "$DIAG"
          fi'''
        b = '''            echo "WEBUI_HARDEN_OK no demo data / no key leak / all rows wired" | tee -a "$DIAG"
            if ! grep -q "WEBUI_V5_OK" "$DIAG"; then
              echo "::error::WebUI v0.12.5 rework probe did not pass"; exit 1
            fi
            if grep -q "WEBUI_V5_FAILED" "$DIAG"; then
              echo "::error::WebUI v0.12.5 rework probe threw"; exit 1
            fi
            echo "WEBUI_V5_OK indicator + transition + select3 + colour panel + radio" | tee -a "$DIAG"
          fi'''
        if a not in w:
            raise SystemExit("PATCH_MISSING workflow gate anchor")
        w = w.replace(a, b, 1)
        open(WF, "w", encoding="utf-8").write(w)
        print("build.yml: WEBUI_V5 gate added")

    # ---- contract tokens ----
    c = open(CT, encoding="utf-8").read()
    if "WEBUI_V5_OK" not in c:
        a = '''            "WEBUI_STATE_FAILED", "WEBUI_HARDEN_OK", "WEBUI_HARDEN_FAILED",
            "new Touch(",'''
        b = '''            "WEBUI_STATE_FAILED", "WEBUI_HARDEN_OK", "WEBUI_HARDEN_FAILED",
            "WEBUI_V5_OK", "WEBUI_V5_FAILED", "new Touch(",'''
        if a not in c:
            raise SystemExit("PATCH_MISSING contract tokens")
        c = c.replace(a, b, 1)
        a2 = '''check("WEBUI_HARDEN_OK" in wf2, "device smoke must assert the v0.12.4 hardening probe")'''
        b2 = '''check("WEBUI_HARDEN_OK" in wf2, "device smoke must assert the v0.12.4 hardening probe")
check("WEBUI_V5_OK" in wf2, "device smoke must assert the v0.12.5 rework probe")'''
        if a2 not in c:
            raise SystemExit("PATCH_MISSING workflow contract")
        c = c.replace(a2, b2, 1)
        open(CT, "w", encoding="utf-8").write(c)
        print("ui_contract: V5 tokens added")

    print("PATCH_PROBE_V0125_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
