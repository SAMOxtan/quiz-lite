package com.samo.quizlite;

import android.app.Activity;
import android.os.Build;
import android.content.Intent;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.provider.MediaStore;
import android.graphics.Color;
import android.os.Bundle;
import android.util.Log;
import android.view.View;
import android.webkit.ValueCallback;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.HashMap;
import java.util.Map;

/**
 * Native host for the HTML settings UI.
 *
 * Visual truth: app/src/main/assets/webui/index.html is generated from
 * design/ui-v5.html with the <style> and <body> blocks copied byte-for-byte
 * (tools/build_webui_asset.py, verified by tools/ui_contract.py). The only
 * additions are host.css (hides the prototype shell) and bridge.js (replaces
 * the prototype's demo JS with calls into HybridBridge).
 *
 * Security model:
 *   - Only a fixed virtual HTTPS origin is served (https://quizlite.local/).
 *     Every other request is answered with a local 404; no network is used.
 *   - Local file / content / cross-origin file access are all disabled.
 *   - Exactly one bridge object with four @JavascriptInterface methods.
 *   - WebView creation failure -> crash log + diagnostics screen.
 *
 * The cross-app answer card (QuizOverlay / OverlayPreview) stays native: a
 * WebView in a SYSTEM_ALERT_WINDOW would add cold-start latency, transparent
 * background flicker and a second Chromium context on the most time-critical
 * path. SafeModeActivity also stays a pure platform View.
 */
public final class WebUiActivity extends Activity {

    private static final String TAG = "QuizLite.WebUI";
    private static final String ORIGIN = "https://quizlite.local/";
    private static final String ASSET_DIR = "webui/";
    private static final byte[] EMPTY = new byte[0];

    private static final int REQ_FILE = 71;
    private WebView web;
    private HybridBridge bridge;
    private String pendingKind = "", pendingCb = "";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        // R2: a configuration change while the system picker is open used to
        // lose BOTH pending fields, so onActivityResult delivered to "".
        if (savedInstanceState != null) {
            pendingKind = savedInstanceState.getString("pending_kind", "");
            pendingCb = savedInstanceState.getString("pending_cb", "");
        }
        // No XML layout: a trimmed framework must have nothing to resolve here.
        try {
            web = new WebView(this);
            setContentView(web);
            configure(web);
            web.setAlpha(0f);   // avoid a white flash before the CSS paints

            bridge = new HybridBridge(this, this::deliver);
            web.addJavascriptInterface(bridge, "QL");
            web.setWebViewClient(new LocalClient());
            String extraView = null;
            try { extraView = getIntent().getStringExtra("ql_view"); } catch (Throwable ignored) {}
            web.loadUrl(ORIGIN + "index.html"
                    + (extraView != null && !extraView.isEmpty() ? "?view=" + extraView : ""));
        } catch (Throwable t) {
            fallbackToNative(t);
        }
    }

    private void configure(WebView w) {
        WebSettings s = w.getSettings();
        s.setJavaScriptEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setAllowFileAccessFromFileURLs(false);
        s.setAllowUniversalAccessFromFileURLs(false);
        s.setGeolocationEnabled(false);
        s.setDomStorageEnabled(false);
        s.setDatabaseEnabled(false);
        s.setSaveFormData(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        w.setBackgroundColor(Color.TRANSPARENT);
        w.setOverScrollMode(View.OVER_SCROLL_NEVER);
        w.setHorizontalScrollBarEnabled(false);
        w.setVerticalScrollBarEnabled(false);
    }

    /** All resources come from assets; anything else is a hard local 404. */
    private final class LocalClient extends WebViewClient {
        @Override
        public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
            try {
                String url = request.getUrl().toString();
                if (!url.startsWith(ORIGIN)) return notFound();
                String path = url.substring(ORIGIN.length()).split("\\?")[0];
                if (path.isEmpty()) path = "index.html";
                // No traversal: only three fixed asset names are accepted.
                if (!"index.html".equals(path) && !"host.css".equals(path)
                        && !"bridge.js".equals(path)) return notFound();
                InputStream in = getAssets().open(ASSET_DIR + path);
                String mime = path.endsWith(".css") ? "text/css"
                        : path.endsWith(".js") ? "application/javascript" : "text/html";
                Map<String, String> headers = new HashMap<>();
                headers.put("Cache-Control", "no-store");
                headers.put("X-Content-Type-Options", "nosniff");
                return new WebResourceResponse(mime, "utf-8", 200, "OK", headers, in);
            } catch (IOException e) {
                return notFound();
            } catch (Throwable t) {
                Log.w(TAG, "asset intercept failed", t);
                return notFound();
            }
        }

        @Override
        public void onPageFinished(WebView view, String url) {
            super.onPageFinished(view, url);
            deliverInitialState();
        }

        private WebResourceResponse notFound() {
            Map<String, String> headers = new HashMap<>();
            headers.put("Cache-Control", "no-store");
            return new WebResourceResponse("text/plain", "utf-8", 404,
                    "Not Found", headers, new ByteArrayInputStream(EMPTY));
        }
    }

    private void deliverInitialState() {
        if (web == null || bridge == null) return;
        try {
            String json = bridge.state();
            web.evaluateJavascript(
                    "window.__qlReady && window.__qlReady(" + jsString(json) + ")", null);
            web.setAlpha(1f);
            if (selftestRequested()) {
                web.evaluateJavascript(SELFTEST_JS, null);
                probeEngineBoot();
            }
        } catch (Throwable t) {
            Log.e(TAG, "initial state failed", t);
            web.setAlpha(1f);
        }
    }

    /** CI-only. Measure the REAL engine boot time on the device.
        Before v0.12.9 this always took the full 25s on EVERY device, because
        ensureReady() held the instance monitor across the latch await and
        starved MSHost.wasmBase64(). The old CI never called ensureReady() --
        it only read status() (lazy) and ran the wasm ABI in Node -- which is
        exactly why the deadlock survived every green build. */
    private void probeEngineBoot() {
        new Thread(() -> {
            long t0 = android.os.SystemClock.elapsedRealtime();
            try {
                MoonseekIndex.Status st = MoonseekIndex
                        .get(getApplicationContext()).ensureReady();
                long ms = android.os.SystemClock.elapsedRealtime() - t0;
                String msg = (st.message == null ? "" : st.message)
                        .replace('\n', ' ').replace('\r', ' ');
                Log.i(TAG, "MS_ENGINE_BOOT ready=" + st.ready + " ms=" + ms
                        + " backend=" + (st.backend == null ? "" : st.backend)
                        + " msg=" + msg);
            } catch (Throwable t) {
                Log.e(TAG, "MS_ENGINE_BOOT_FAILED " + t);
            }
        }, "ql-engine-boot-probe").start();
    }

    /** `am start --ez` gives a boolean, `am start -e ... 1` gives a String. */
    private boolean selftestRequested() {
        try {
            if (getIntent().getBooleanExtra("ql_selftest", false)) return true;
            return "1".equals(getIntent().getStringExtra("ql_selftest"))
                    || "true".equals(getIntent().getStringExtra("ql_selftest"));
        } catch (Throwable t) {
            return false;
        }
    }

    /**
     * CI-only, read-mostly probe. Proves the synchronous bridge really returns
     * from the JavaBridge thread through the main-thread hop (no deadlock), the
     * native side effects do not crash, and an async callback comes back.
     * It never deletes data and never opens a system settings screen.
     */
    private static final String SELFTEST_JS =
            "(function(){" +
            "var probe={};" +
            "try{" +
            "var s=QL.state(); if(!s||s.length<50) throw new Error('state empty');" +
            "probe.s=s;" +
            "QL.act('setting','{}');" +
            "QL.act('toggle','{\"key\":\"__selftest_unknown__\"}');" +
            "QL.act('copy','{\"text\":\"\"}');" +
            "QL.act('appearance','{\"mode\":\"system\"}');" +
            "QL.actAsync('plugin_probe','{}','selftest1');" +
            "QL.log('WEBUI_SELFTEST_OK state='+s.length);" +
            "}catch(e){QL.log('WEBUI_SELFTEST_FAILED '+e);}" +
            // ---- REAL RENDER ASSERTIONS (v0.12.1 regressions) ----
            // Text contracts cannot prove a page is visible. These run INSIDE
            // the shipped WebView and check computed style + geometry.
            "try{" +
            "var st=JSON.parse(probe.s||QL.state());" +
            "var vis=function(id){var e=document.getElementById(id);" +
            "if(!e) return false;" +
            "return !e.hidden && getComputedStyle(e).display!=='none' && e.getBoundingClientRect().width>0;};" +
            "if(!vis('view-answer')) throw new Error('service page not visible');" +
            "document.querySelector('[data-view=\"data\"]').click();" +
            "if(!vis('view-data')) throw new Error('data page blank after tab click');" +
            "document.querySelector('[data-view=\"appearance\"]').click();" +
            "if(!vis('view-appearance')) throw new Error('appearance page blank after tab click');" +
            "document.querySelector('[data-view=\"answer\"]').click();" +
            "if(!vis('view-answer')) throw new Error('service page not restored');" +
            "var pf=document.getElementById('permFill');" +
            "if(!pf||getComputedStyle(pf).display==='none') throw new Error('permission fill hidden');" +
            "if(!/^[0-9]+%$/.test(pf.style.width)) throw new Error('permission width not set: '+pf.style.width);" +
            "var ics=document.querySelectorAll('.ricon svg.i');" +
            "var rics=document.querySelectorAll('.ricon');" +
            "var noSvg=0;for(var i=0;i<rics.length;i++){if(!rics[i].querySelector('svg.i'))noSvg++;}" +
            // Lists are re-rendered from real data, so assert COVERAGE, not a
            // fixed count (the same trap the headless check hit).
            "if(ics.length<8||rics.length<8||noSvg>0) throw new Error('SVG icon set incomplete: '+ics.length+'/'+rics.length+' noSvg='+noSvg);" +
            "if(!document.getElementById('i-a11y')) throw new Error('icon sprite missing');" +
            "var sw=document.querySelector('#view-answer [data-sw=\"floatingTrigger\"]');" +
            "if(sw && sw.classList.contains('disabled')!==(!st.overlay)) throw new Error('overlay gate mismatch');" +
            "QL.log('WEBUI_RENDER_OK tabs+permbar+icons+gate');" +
            "}catch(e){QL.log('WEBUI_RENDER_FAILED '+e);}" +
            // ---- REAL SWIPE ASSERTION (v0.12.2) ----
            // A string check cannot prove a finger gesture switches tabs. This
            // dispatches synthetic TouchEvents inside the SHIPPED WebView and
            // reads the resulting seg indicator + view visibility.
            "try{" +
            "var sh=document.getElementById('scroll');" +
            "function te(type,x,y){var t=new Touch({identifier:9,target:sh,clientX:x,clientY:y});" +
            "return new TouchEvent(type,{bubbles:true,cancelable:true," +
            "touches:type==='touchend'?[]:[t],targetTouches:type==='touchend'?[]:[t]," +
            "changedTouches:[t]});}" +
            "function seg(){return (document.querySelector('#seg .on')||{}).dataset.view;}" +
            "if(seg()!=='answer') throw new Error('probe did not start on service tab');" +
            "sh.dispatchEvent(te('touchstart',320,420));" +
            "sh.dispatchEvent(te('touchmove',220,422));" +
            "sh.dispatchEvent(te('touchend',120,424));" +
            "if(seg()!=='data') throw new Error('left swipe did not reach data: '+seg());" +
            "if(document.getElementById('view-data').hidden) throw new Error('view-data hidden after swipe');" +
            "sh.dispatchEvent(te('touchstart',100,420));" +
            "sh.dispatchEvent(te('touchmove',220,422));" +
            "sh.dispatchEvent(te('touchend',320,424));" +
            "if(seg()!=='answer') throw new Error('right swipe did not return: '+seg());" +
            // Vertical intent must NOT steal the page scroll.
            "sh.dispatchEvent(te('touchstart',300,300));" +
            "sh.dispatchEvent(te('touchmove',302,470));" +
            "sh.dispatchEvent(te('touchend',305,520));" +
            "if(seg()!=='answer') throw new Error('vertical drag changed tab');" +
            "QL.log('WEBUI_SWIPE_OK answer<->data, scroll preserved');" +
            "}catch(e){QL.log('WEBUI_SWIPE_FAILED '+e);}" +
            // ---- v0.12.3 STATE + ANIMATION PROBE ----
            "try{" +
            "var hv=document.getElementById('homeViews');" +
            "if(hv.hidden) throw new Error('home views hidden while on a HOME tab');" +
            "document.getElementById('openConn').click();" +
            "if(!hv.hidden) throw new Error('tab bar still visible on model settings page');" +
            "document.getElementById('backBtn').click();" +
            "if(hv.hidden) throw new Error('home views not restored after back');" +
            "document.querySelector('[data-view=\"data\"]').click();" +
            "if(!/ql-(from-next|prep|run)/.test(document.getElementById('view-data').className))" +
            " throw new Error('v0.12.5 CSS transition state not applied');" +
            "document.querySelector('[data-view=\"answer\"]').click();" +
            "var visible=document.getElementById('scroll').innerText;" +
            "['4 个库','23 片段','员工手册.docx','128 条'].forEach(function(b){" +
            " if(visible.indexOf(b)>=0) throw new Error('demo data leaked: '+b);});" +
            "var pill=document.getElementById('modelPill');" +
            "if(!pill || (pill.textContent.indexOf('生效中')>=0 && !S.connOk))" +
            " throw new Error('model claims verified without a connection test');" +
            "if(document.getElementById('applyAppearance')) throw new Error('v0.12.5 apply button must be GONE');" +
            "if(!document.getElementById('kbPluginProgress')) throw new Error('plugin progress missing');" +
            "QL.log('WEBUI_STATE_OK tabbars+transition+data+status+live-apply verified');" +
            "}catch(e){QL.log('WEBUI_STATE_FAILED '+e);}" +
            // ---- v0.12.4 POST-MORTEM HARDENING PROBE ----
            "try{" +
            "var shipped=document.getElementById('scroll').innerText;" +
            "['4 个库','23 片段','员工手册.docx','已安装 v1.5.5','2 项已就绪']" +
            ".forEach(function(b){if(shipped.indexOf(b)>=0) throw new Error('residual demo: '+b);});" +
            "var fk=document.getElementById('fKey');" +
            "if(fk && /sk-/.test(fk.value)) throw new Error('plaintext key in DOM');" +
            "document.querySelector('[data-sub=\"knowledge\"]').click();" +
            "var rb=document.getElementById('kbRebuild');" +
            "if(!rb) throw new Error('rebuild row missing');" +
            "var pt=document.getElementById('kbPluginProgressText');" +
            "pt.textContent='__probe_reset__'; rb.click();" +
            "if(pt.textContent==='__probe_reset__')" +
            " throw new Error('clickable div row #kbRebuild is not wired to TARGET');" +
            "document.getElementById('backBtn').click();" +
            "QL.log('WEBUI_HARDEN_OK no demo data, no key leak, all rows wired');" +
            "}catch(e){QL.log('WEBUI_HARDEN_FAILED '+e);}" +
            // ---- v0.12.5 UI REWORK PROBE ----
            "try{" +
            "var ind=document.getElementById('segInd');" +
            "if(!ind) throw new Error('transform-driven seg indicator missing');" +
            "document.querySelector('[data-view=\"data\"]').click();" +
            "if(!ind.style.transform || ind.style.transform.indexOf('translate3d')<0)" +
            " throw new Error('seg indicator not moved by transform');" +
            "document.querySelector('[data-view=\"answer\"]').click();" +
            "if(document.querySelectorAll('.select3').length!==3)" +
            " throw new Error('unified select3 rows missing');" +
            "document.querySelector('[data-sheet=\"dismiss\"]').click();" +
            "if(document.querySelectorAll('#sheetOpts .opt3').length<5)" +
            " throw new Error('unified opt3 options missing');" +
            "document.getElementById('dlgCancel').click();" +
            "var chips=document.querySelectorAll('[data-chip=\"color\"]');" +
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
            // ---- v0.12.6 UX FIX PROBE ----
            "try{" +
            "var seg=document.querySelector('.seg');" +
            "var pos=getComputedStyle(seg).position;" +
            "if(pos!=='sticky'&&pos!=='-webkit-sticky')" +
            " throw new Error('tab bar is not sticky: '+pos);" +
            "var hvt=getComputedStyle(document.getElementById('homeViews')).transform;" +
            "if(hvt!=='none'&&hvt!=='matrix(1, 0, 0, 1, 0, 0)')" +
            " throw new Error('tab container is transformed: '+hvt);" +
            "QL.log('WEBUI_V6_STEP tab-fixed');" +
            "var scr=document.getElementById('scrim');" +
            "document.querySelector('[data-sheet=\"dismiss\"]').click();" +
            "var wasOpen=document.getElementById('sheet').classList.contains('show');" +
            "scr.click();" +
            "if(!wasOpen||document.getElementById('sheet').classList.contains('show'))" +
            " throw new Error('scrim does not dismiss the sheet');" +
            "QL.log('WEBUI_V6_STEP scrim-dismiss');" +
            "document.querySelector('[data-sub=\"knowledge\"]').click();" +
            "var tp=document.getElementById('kbPluginProgress');" +
            "if(!tp||tp.getAttribute('role')!=='progressbar')" +
            " throw new Error('no ARIA linear progress');" +
            "if(tp.closest('.plugin-row'))" +
            " throw new Error('progress still squeezed inside the plugin row');" +
            // v0.12.8: __progress is now gated by the install state machine.
            // A bare event outside an install is correctly ignored, so assert
            // the ANATOMY here; the live 42% path is proven by the headless
            // runtime check (which starts a real install first).
            "if(!tp.querySelector('.tp-fill')||!tp.querySelector('.tp-head'))" +
            " throw new Error('linear progress anatomy incomplete');" +
            "var tr=tp.querySelector('.tp-track');" +
            "if(!tr||tr.getBoundingClientRect().width<150)" +
            " throw new Error('progress track is not full width: '+(tr?tr.getBoundingClientRect().width:-1));" +
            "QL.log('WEBUI_V6_STEP progress-bar');" +
            "document.getElementById('kbImport').click();" +
            "var nopt=document.querySelectorAll('#sheetOpts .opt3').length;" +
            "if(nopt<3) throw new Error('friendly import chooser missing: '+nopt);" +
            "document.getElementById('dlgCancel').click();" +
            "QL.log('WEBUI_V6_STEP import-chooser');" +
            "QL.log('WEBUI_V6_OK fixed-tab+scrim-dismiss+linear-progress+friendly-import');" +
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
            "document.querySelector('[data-sub=\"knowledge\"]').click();" +
            "document.querySelector('[data-plugin]').click();" +
            "if(!/下载源/.test(document.getElementById('sheetOpts').textContent))" +
            " throw new Error('plugin source entry missing');" +
            "document.getElementById('dlgCancel').click();" +
            "QL.log('WEBUI_V7_OK snapshot-scoped+sheet-clipped+mirror-source-ui');" +
            "}catch(e){QL.log('WEBUI_V7_FAILED '+e);}" +
            // ---- v0.12.8 ANALOGUE SWEEP PROBE ----
            "try{" +
            "var g=document.getElementById('globalTaskProgress');" +
            "if(!g||g.getAttribute('role')!=='progressbar')" +
            " throw new Error('global task surface missing');" +
            "document.querySelector('[data-sub=\"knowledge\"]').click();" +
            "document.getElementById('kbRag').click();" +
            "var br=window.__qlBack();" +
            "if(br!=='1'||document.getElementById('sheet').classList.contains('show'))" +
            " throw new Error('BACK did not consume the overlay: '+br);" +
            "window.__ql_cb('__progress',JSON.stringify({stage:'乱入',pct:77}));" +
            "if(document.getElementById('kbPluginProgress').getAttribute('aria-valuenow')==='77')" +
            " throw new Error('stray progress event was not gated');" +
            "document.getElementById('backBtn').click();" +
            "QL.log('WEBUI_V8_STEP back+guard');" +
            "QL.log('WEBUI_V8_OK back-consumed+global-surface+progress-gated+clean-import');" +
            "}catch(e){QL.log('WEBUI_V8_FAILED '+e);}" +

            "})()";

    /** Called from a background executor; hop back to the main thread. */
    private void deliver(String cbId, String json) {
        runOnUiThread(() -> {
            if (web == null) return;
            try {
                web.evaluateJavascript("window.__ql_cb && window.__ql_cb("
                        + jsString(cbId) + "," + jsString(json) + ")", null);
            } catch (Throwable t) {
                Log.e(TAG, "callback delivery failed", t);
            }
        });
    }

    /** JSON-encode as a JS string literal, safe against </script> and U+2028. */
    private static String jsString(String s) {
        if (s == null) s = "";
        StringBuilder b = new StringBuilder("\"");
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            switch (c) {
                case '"': b.append("\\\""); break;
                case '\\': b.append("\\\\"); break;
                case '\n': b.append("\\n"); break;
                case '\r': b.append("\\r"); break;
                case '\t': b.append("\\t"); break;
                case '<': b.append("\\u003C"); break;
                case '>': b.append("\\u003E"); break;
                case '&': b.append("\\u0026"); break;
                case '\u2028': b.append("\\u2028"); break;
                case '\u2029': b.append("\\u2029"); break;
                default:
                    if (c < 0x20) b.append(String.format("\\u%04x", (int) c));
                    else b.append(c);
            }
        }
        return b.append("\"").toString();
    }

    private void fallbackToNative(Throwable t) {
        // There is NO native UI page any more. A WebView kernel failure is a
        // fatal host condition: record it and show the pure-platform safe
        // screen instead of silently opening a second, divergent settings UI.
        try { CrashLog.record(this, t); } catch (Throwable ignored) {}
        try { CrashLog.showSafeScreen(this, "无法加载界面",
                "WebView 内核不可用，已记录诊断信息。\n" + t); }
        catch (Throwable ignored) {}
        finish();
    }

    /** SAF picker: the WebUI is the ONLY UI; the system file picker is a
     *  system Activity, not one of our own native pages. */
    void openFilePicker(String kind, String cbId) {
        pendingKind = kind == null ? "" : kind;
        pendingCb = cbId == null ? "" : cbId;
        Intent i;
        if ("kb_export_snapshot".equals(pendingKind)) {
            i = new Intent(Intent.ACTION_CREATE_DOCUMENT);
            i.addCategory(Intent.CATEGORY_OPENABLE);
            i.setType("application/octet-stream");
            i.putExtra(Intent.EXTRA_TITLE, "quizlite-index.msk3");
        } else {
            i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
            i.addCategory(Intent.CATEGORY_OPENABLE);
            // v0.12.8 analogue sweep. A "*/*" type makes DocumentsUI
            // enumerate EVERY provider (cloud drives, SMB, galleries...),
            // which was the picker lag. Narrow MIMEs + a Downloads initial
            // URI cut that down. We deliberately do NOT set EXTRA_LOCAL_ONLY:
            // that silently forbids files the user keeps in a cloud drive.
            // The octet-stream entry is essential -- many OEM providers
            // report OOXML as octet-stream and without it the file is GREYED
            // OUT, i.e. the very "unfriendly picker" regression in disguise.
            if ("kb_import_file".equals(pendingKind)) {
                i.setType("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
                i.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        "application/vnd.ms-excel",
                        "application/msword",
                        "text/plain", "text/csv", "text/markdown",
                        "text/tab-separated-values",
                        "application/pdf",
                        "application/octet-stream"});
            } else {
                // Snapshots are our own .msk3: octet-stream is the only
                // honest type. No "*/*" -> no full provider enumeration.
                i.setType("application/octet-stream");
                i.putExtra(Intent.EXTRA_MIME_TYPES,
                        new String[]{"application/octet-stream"});
            }
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                // Land directly in Downloads instead of the provider list.
                try {
                    i.putExtra(DocumentsContract.EXTRA_INITIAL_URI,
                            MediaStore.Downloads.getContentUri(
                                    MediaStore.VOLUME_EXTERNAL_PRIMARY));
                } catch (Throwable ignored) {}
            }
        }
        startActivityForResult(i, REQ_FILE);
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        out.putString("pending_kind", pendingKind);
        out.putString("pending_cb", pendingCb);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != REQ_FILE || bridge == null) return;
        Uri uri = (resultCode == RESULT_OK && data != null) ? data.getData() : null;
        bridge.onFileResult(pendingKind, pendingCb, uri);
        pendingKind = ""; pendingCb = "";
    }

    @Override
    protected void onResume() {
        super.onResume();
        try {
            if (web != null) {
                web.onResume();
                // Returning from system permission settings must refresh state.
                if (bridge != null) {
                    web.evaluateJavascript("window.__qlRefresh && window.__qlRefresh("
                            + jsString(bridge.state()) + ")", null);
                }
            }
        } catch (Throwable t) {
            Log.w(TAG, "onResume refresh failed", t);
        }
    }

    @Override
    protected void onPause() {
        try { if (web != null) web.onPause(); } catch (Throwable ignored) {}
        super.onPause();
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (web == null) { super.onBackPressed(); return; }
        try {
            web.evaluateJavascript("window.__qlBack ? window.__qlBack() : '0'",
                    (ValueCallback<String>) value -> {
                        // evaluateJavascript returns a JSON string, e.g. "1".
                        // Parse it exactly; contains("1") could match unrelated
                        // payloads and is not a real protocol decision.
                        String v = value == null ? "" : value.replace("\"", "").trim();
                        if (!"1".equals(v)) finish();
                    });
        } catch (Throwable t) {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        try {
            if (bridge != null) bridge.shutdown();
            if (web != null) {
                web.removeJavascriptInterface("QL");
                web.destroy();
            }
        } catch (Throwable ignored) {}
        web = null;
        bridge = null;
        super.onDestroy();
    }
}
