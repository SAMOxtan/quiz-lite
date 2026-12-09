package com.samo.quizlite;

import android.app.Activity;
import android.content.Context;
import android.app.AlertDialog;
import android.content.Intent;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.OpenableColumns;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.BaseAdapter;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.ListView;
import android.widget.TextView;

import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

/** Create / edit / import knowledge bases bound to foreground app packages. */
public class KnowledgeActivity extends Activity {

    /** Apply the user's light/dark override BEFORE any resource is resolved. */
    @Override
    protected void attachBaseContext(Context base) {
        super.attachBaseContext(ThemeAppearance.wrap(base));
    }

    private static final int REQ_IMPORT = 41;
    private static final int REQ_SNAPSHOT = 42;
    private static final int REQ_EXPORT = 43;

    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final List<KnowledgeStore.Entry> data = new ArrayList<>();

    private KnowledgeStore store;
    private KnowledgeAdapter adapter;
    private TextView stats;
    private TextView pluginLine, pluginEnable, pluginMain;
    private TextView kbChipAll, kbChipGeneral, kbChipApp;
    private int kbFilter = 0;   // 0 all, 1 general, 2 app-scoped
    private QuizPrefs prefs;
    private Bitmap activePreview;
    private AlertDialog progressDialog;
    private volatile boolean alive = true;
    /** Extracted UTF-8 text waiting for the user to press Save. Moved into the KB on save. */
    private volatile File pendingTextFile;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_knowledge);
        store = new KnowledgeStore(this);
        prefs = new QuizPrefs(this);

        ListView list = findViewById(R.id.list);
        View empty = findViewById(R.id.empty);
        stats = findViewById(R.id.header_sub);

        ThemeColors.apply(this, 0);
        applyEdgeToEdge();

        adapter = new KnowledgeAdapter();
        list.setAdapter(adapter);
        list.setEmptyView(empty);
        list.setOnItemClickListener((parent, view, position, id) -> {
            if (position >= 0 && position < data.size()) openEditor(data.get(position));
        });

        findViewById(R.id.back).setOnClickListener(v -> { Motion.press(v); finish(); });
        findViewById(R.id.clear).setOnClickListener(v -> { Motion.press(v); confirmClear(); });
        findViewById(R.id.add).setOnClickListener(v -> { Motion.press(v); openEditor(null); });
        findViewById(R.id.import_file).setOnClickListener(v -> { Motion.press(v); pickFile(); });
        findViewById(R.id.empty_action).setOnClickListener(v -> { Motion.press(v); openEditor(null); });
        findViewById(R.id.rebuild_index).setOnClickListener(v -> {
            Motion.press(v);
            rebuildIndex();
        });
        findViewById(R.id.import_snapshot).setOnClickListener(v -> {
            Motion.press(v);
            pickSnapshot();
        });
        findViewById(R.id.rag_status).setOnClickListener(v -> openRagOptions());
        findViewById(R.id.export_snapshot).setOnClickListener(v -> {
            Motion.press(v); exportSnapshot();
        });
        findViewById(R.id.import_snapshot_row).setOnClickListener(v -> {
            Motion.press(v); pickSnapshot();
        });
        findViewById(R.id.enhanced_status).setOnClickListener(v -> openEnhancedOptions());

        pluginLine = findViewById(R.id.kb_plugin_line);
        pluginEnable = findViewById(R.id.kb_plugin_enable);
        pluginMain = findViewById(R.id.kb_plugin_main);
        findViewById(R.id.plugin_title_row).setOnClickListener(v -> openEnhancedOptions());
        pluginEnable.setOnClickListener(v -> toggleEnhanced());
        pluginMain.setOnClickListener(v -> downloadEnhanced());

        kbChipAll = findViewById(R.id.kb_chip_all);
        kbChipGeneral = findViewById(R.id.kb_chip_general);
        kbChipApp = findViewById(R.id.kb_chip_app);
        kbChipAll.setOnClickListener(v -> setKbFilter(0));
        kbChipGeneral.setOnClickListener(v -> setKbFilter(1));
        kbChipApp.setOnClickListener(v -> setKbFilter(2));
        updateKbChips();

        updateRagStatus();
        updateEnhancedStatus();

        // Hybrid WebUI: ql_action makes the forwarded button actually RUN its
        // native counterpart (file picker / snapshot export / new entry),
        // instead of merely opening this page and requiring a second tap.
        String webAction = getIntent().getStringExtra("ql_action");
        if (webAction != null && !webAction.isEmpty()) {
            findViewById(android.R.id.content).post(() -> runWebUiAction(webAction));
        }

    }

    /** Two-row plugin control: description carries no status tag, the two
     *  inline buttons express installed/enabled state by their labels. */
    private void updateEnhancedStatus() {
        io.execute(() -> {
            boolean has = EnhancedParser.installed(KnowledgeActivity.this);
            String ver = has ? EnhancedParser.installedVersion(KnowledgeActivity.this) : "";
            boolean on = has && EnhancedParser.enabled(KnowledgeActivity.this);
            runOnUiThread(() -> {
                if (alive) renderPlugin(has, ver, on);
            });
        });
    }

    private void renderPlugin(boolean has, String ver, boolean on) {
        if (pluginLine != null) {
            pluginLine.setText(has
                    ? ("已安装 " + (ver == null || ver.isEmpty() ? "" : "v" + ver) + " · 9.0 MB")
                    : "未安装 · 可解析 PDF / Office / 表格");
        }
        if (pluginEnable != null) {
            pluginEnable.setText(on ? "停用" : "启用");
            pluginEnable.setEnabled(has);
            pluginEnable.setAlpha(has ? 1f : 0.5f);
        }
        if (pluginMain != null) pluginMain.setText(has ? "更新" : "安装");
        TextView legacy = findViewById(R.id.enhanced_status);
        if (legacy != null) legacy.setText(has ? "已安装" : "未安装");
    }

    private void toggleEnhanced() {
        if (!EnhancedParser.installed(this)) { toast("请先安装插件"); return; }
        boolean on = !EnhancedParser.enabled(this);
        EnhancedParser.setEnabled(this, on);
        toast(on ? "已启用" : "已停用");
        updateEnhancedStatus();
    }

    /** Tap the plugin title for self-check, custom URL and uninstall. Enable
     *  and install live on the row itself, not buried in a menu. */
    private void openEnhancedOptions() {
        boolean has = EnhancedParser.installed(this);
        CharSequence[] items = has
                ? new CharSequence[]{"自检", "设置下载地址", "卸载插件"}
                : new CharSequence[]{"设置下载地址"};
        UiSheet.select(this, "增强解析插件", items, -1, which -> {
            if (!has) { if (which == 0) editEnhancedUrl(); return; }
            switch (which) {
                case 0:
                    toast("自检：" + EnhancedParser.probe(this));
                    updateEnhancedStatus();
                    break;
                case 1: editEnhancedUrl(); break;
                case 2:
                    UiSheet.confirm(this, "卸载插件？",
                            "已导入的资料不受影响，之后导入将回退内置解析。", "卸载", () -> {
                                EnhancedParser.uninstall(this);
                                toast("已卸载");
                                updateEnhancedStatus();
                            });
                    break;
                default: break;
            }
        });
    }

    private void editEnhancedUrl() {
        UiSheet.prompt(this, "插件包下载地址", "到文件名之前，以 / 结尾",
                EnhancedParser.baseUrl(this), url -> {
                    if (url.isEmpty()) return;
                    EnhancedParser.setBaseUrl(this, url);
                    toast("下载地址已保存");
                });
    }

    private void downloadEnhanced() {
        AlertDialog dlg = new AlertDialog.Builder(this)
                .setTitle("正在下载增强解析插件")
                .setMessage("下载插件包 → 校验 SHA256 → 解出原生库。约 9 MB。")
                .setCancelable(false)
                .show();
        io.execute(() -> {
            EnhancedParser.InstallResult r = new EnhancedParser.InstallResult();
            try {
                r = EnhancedParser.install(KnowledgeActivity.this);
            } catch (Throwable t) {
                r.message = "下载失败：" + (t.getMessage() == null ? "网络错误" : t.getMessage());
            }
            final EnhancedParser.InstallResult out = r;
            runOnUiThread(() -> {
                try { if (dlg.isShowing()) dlg.dismiss(); } catch (Throwable ignored) {}
                if (!alive) return;
                if (out.ok) EnhancedParser.setEnabled(KnowledgeActivity.this, true);
                toast(out.message);
                updateEnhancedStatus();
            });
        });
    }

    /** Tap the status row for the retrieval budget. */
    private void openRagOptions() {
        MoonseekIndex.Status st = MoonseekIndex.get(this).status();
        String[] options = {"3 个片段（省流量）", "5 个片段（默认）",
                "8 个片段（资料较杂）", "10 个片段（上限）"};
        int[] values = {3, 5, 8, 10};
        int checked = 1;
        for (int i = 0; i < values.length; i++) if (values[i] == prefs.getRagTopK()) checked = i;
        String info = (st.ready ? "已就绪：" + st.docs + " 个片段"
                : "引擎不可用：" + st.message);
        UiSheet.select(this, "本地检索 · 注入片段数", options,
                new CharSequence[]{info, "", "", ""}, checked, which -> {
                    prefs.setRagTopK(values[which]);
                    toast("已设为 " + values[which] + " 个片段");
                });
    }

    @Override
    protected void onResume() {
        super.onResume();
        reload();
        updateRagStatus();
        try { Ui.normalizeTextMetrics(getWindow().getDecorView()); }
        catch (Throwable ignored) {}
    }

    @Override
    protected void onDestroy() {
        alive = false;
        io.shutdownNow();
        releasePreview();
        cleanupPendingText();
        if (progressDialog != null && progressDialog.isShowing()) {
            try { progressDialog.dismiss(); } catch (Throwable ignored) {}
            progressDialog = null;
        }
        if (store != null) store.close();
        super.onDestroy();
    }

    private void releasePreview() {
        if (activePreview != null && !activePreview.isRecycled()) {
            try { activePreview.recycle(); } catch (Throwable ignored) {}
        }
        activePreview = null;
    }

    private void applyEdgeToEdge() {
        ThemeColors.applySystemBarAppearance(getWindow(), ThemeColors.isDark(this));
        View header = findViewById(R.id.header);
        header.setPadding(header.getPaddingLeft(),
                header.getPaddingTop() + ThemeColors.statusBarHeight(this),
                header.getPaddingRight(), header.getPaddingBottom());
        ListView list = findViewById(R.id.list);
        list.setPadding(list.getPaddingLeft(), list.getPaddingTop(),
                list.getPaddingRight(),
                list.getPaddingBottom() + ThemeColors.navigationBarHeight(this));
    }

    private void reload() {
        io.execute(() -> {
            List<KnowledgeStore.Entry> rows;
            int enabled;
            try {
                rows = store.list();
                enabled = store.enabledCount();
            } catch (Throwable t) {
                rows = new ArrayList<>();
                enabled = 0;
            }
            final List<KnowledgeStore.Entry> out = rows;
            final int on = enabled;
            runOnUiThread(() -> {
                if (!alive) return;
                data.clear();
                for (KnowledgeStore.Entry e : out) {
                    boolean app = isAppScoped(e);
                    if (kbFilter == 1 && app) continue;
                    if (kbFilter == 2 && !app) continue;
                    data.add(e);
                }
                adapter.notifyDataSetChanged();
                stats.setText("共 " + out.size() + " 个 · 启用 " + on + " 个");
            });
        });
    }

    // ------------------------------------------------------------------ grouping

    private void setKbFilter(int f) {
        kbFilter = f;
        updateKbChips();
        reload();
    }

    private void updateKbChips() {
        if (kbChipAll == null) return;
        applyChip(kbChipAll, kbFilter == 0);
        applyChip(kbChipGeneral, kbFilter == 1);
        applyChip(kbChipApp, kbFilter == 2);
    }

    private void applyChip(TextView v, boolean on) {
        // .chip / .chip.on from the shared component layer.
        v.setBackgroundResource(on ? R.drawable.bg_chip_on : R.drawable.bg_chip);
        v.setTextColor(color(on ? R.color.accent : R.color.text_secondary));
    }

    /** An empty or wildcard binding belongs to the general group. */
    private static boolean isAppScoped(KnowledgeStore.Entry e) {
        String p = e.packages;
        return p != null && !p.trim().isEmpty() && !p.contains("*");
    }

    // ------------------------------------------------------------------ moonseek index

    /** Show the actual WasmGC engine state instead of silently degrading. */
    private void updateRagStatus() {
        io.execute(() -> {
            MoonseekIndex.Status st = MoonseekIndex.get(getApplicationContext()).ensureReady();
            runOnUiThread(() -> {
                if (!alive) return;
                TextView v = findViewById(R.id.rag_status);
                if (v == null) return;
                TextView overview = findViewById(R.id.kb_overview_title);
                TextView pill = findViewById(R.id.kb_overview_pill);
                if (overview != null) {
                    overview.setText(data.size() + " 个库 · " + st.docs + " 个片段");
                }
                if (pill != null) {
                    pill.setText(st.ready ? "就绪" : "未就绪");
                    pill.setBackgroundResource(st.ready
                            ? R.drawable.bg_pill_ok : R.drawable.bg_pill_warn);
                    pill.setTextColor(color(st.ready
                            ? R.color.success_text : R.color.fail_text));
                }
                if (st.ready) {
                    v.setText("索引已就绪" + (st.restored ? " · 快照恢复" : ""));
                    v.setTextColor(color(R.color.text_hint));
                } else {
                    String m = st.message.length() > 60
                            ? st.message.substring(0, 60) + "…" : st.message;
                    v.setText("索引未就绪：" + m);
                    v.setTextColor(color(R.color.text_hint));
                }
            });
        });
    }

    /**
     * Full rebuild from every enabled local library. Runs off the UI thread;
     * the engine writes one atomic MSK3 snapshot at the end so a restart does
     * not need to re-parse the original documents.
     */
    private void rebuildIndex() {
        AlertDialog dlg = new AlertDialog.Builder(this)
                .setTitle("正在建立本地索引")
                .setMessage("读取资料 → 切分片段 → moonseek BM25 建索引 → 保存快照…")
                .setCancelable(false)
                .show();
        io.execute(() -> {
            int chunks = -1;
            String error = "";
            final List<String> truncated = new ArrayList<>();
            try {
                List<MoonseekIndex.Source> sources = new ArrayList<>();
                List<BufferedReader> readers = new ArrayList<>();
                try {
                    for (KnowledgeStore.Entry e : store.listEnabled()) {
                        MoonseekIndex.Source s = new MoonseekIndex.Source();
                        s.id = e.id;
                        s.name = e.name;
                        s.packages = e.packages;
                        s.content = e.content;
                        s.hash = e.contentHash.isEmpty()
                                ? KnowledgeStore.sha256(e.content) : e.contentHash;
                        try { s.reader = store.openReader(e); }
                        catch (Exception ignored) { s.reader = null; }
                        if (s.reader != null) readers.add(s.reader);
                        sources.add(s);
                    }
                    chunks = MoonseekIndex.get(getApplicationContext()).rebuild(sources,
                            new MoonseekIndex.Progress() {
                                @Override public void on(int n, String name) {
                                    runOnUiThread(() -> {
                                        if (dlg.isShowing()) {
                                            dlg.setMessage("本次新增索引 " + n + " 个片段\n当前：" + name
                                                    + "\n\n未改动的资料会跳过；大批量资料也可在电脑上"
                                                    + "用 moonseek 原生版预建快照后导入。");
                                        }
                                    });
                                }
                                @Override public void onTruncated(String name) {
                                    if (!truncated.contains(name)) truncated.add(name);
                                }
                            });
                } finally {
                    // MoonseekIndex closes readers it consumes; close the rest
                    // (e.g. unchanged docs or an early failure) so no FD leaks.
                    for (BufferedReader r : readers) {
                        try { r.close(); } catch (Exception ignored) {}
                    }
                }
            } catch (Throwable t) {
                error = t.getMessage() == null ? t.getClass().getSimpleName() : t.getMessage();
            }
            final int n = chunks;
            final String err = error;
            runOnUiThread(() -> {
                try { if (dlg.isShowing()) dlg.dismiss(); } catch (Throwable ignored) {}
                if (!alive) return;
                if (n >= 0) {
                    String msg = "索引完成：" + n + " 个片段";
                    if (!truncated.isEmpty()) {
                        msg += "\n⚠ " + truncated.size() + " 份资料超过单文档 "
                                + RagChunker.MAX_CHUNKS_PER_DOC + " 片段上限，尾部未入库："
                                + String.join("、", truncated.subList(0,
                                        Math.min(3, truncated.size())))
                                + (truncated.size() > 3 ? " 等" : "")
                                + "。建议拆分成多份文档。";
                    }
                    toast(msg);
                } else toast("索引失败：" + err);
                updateRagStatus();
            });
        });
    }

    private void pickSnapshot() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType("*/*");
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        try {
            startActivityForResult(i, REQ_SNAPSHOT);
        } catch (Exception e) {
            toast("打不开文件选择器，请确认已安装文件管理 App");
        }
    }

    /** Export the atomic MSK3 snapshot through SAF. */
    private void exportSnapshot() {
        Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType("application/octet-stream");
        i.putExtra(Intent.EXTRA_TITLE, "quizlite-index.msk3");
        try {
            startActivityForResult(i, REQ_EXPORT);
        } catch (Exception e) {
            toast("打不开文件选择器，请确认已安装文件管理 App");
        }
    }

    private void writeSnapshot(Uri uri) {
        io.execute(() -> {
            File src = MoonseekIndex.get(getApplicationContext()).snapshotFile();
            if (!src.isFile()) {
                runOnUiThread(() -> toast("还没有可导出的索引，先重建一次"));
                return;
            }
            try (java.io.InputStream in = new java.io.FileInputStream(src);
                 java.io.OutputStream out = getContentResolver().openOutputStream(uri)) {
                if (out == null) throw new java.io.IOException("no output stream");
                byte[] buf = new byte[8192];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                out.flush();
                runOnUiThread(() -> toast("快照已导出"));
            } catch (Throwable t) {
                runOnUiThread(() -> toast("导出失败：" + t.getMessage()));
            }
        });
    }

    /** Import a pre-built MSK3 index (binary or base64 text), no re-parsing on device. */
    private void importSnapshot(Uri uri) {
        io.execute(() -> {
            byte[] bytes = readLarge(uri);
            String msg;
            try {
                MoonseekIndex.Status st =
                        MoonseekIndex.get(getApplicationContext()).loadSnapshot(bytes);
                msg = st.ready ? "快照已载入：" + st.docs + " 个片段" : "快照载入失败：" + st.message;
            } catch (Throwable t) {
                msg = "快照载入失败：" + (t.getMessage() == null ? "格式不正确" : t.getMessage());
            }
            final String out = msg;
            runOnUiThread(() -> {
                if (!alive) return;
                toast(out);
                updateRagStatus();
            });
        });
    }

    /** Snapshots can be much larger than a single document; allow 64 MB. */
    private byte[] readLarge(Uri uri) {
        try (InputStream in = getContentResolver().openInputStream(uri)) {
            if (in == null) return new byte[0];
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[32768];
            int n;
            while ((n = in.read(buf)) > 0) {
                bos.write(buf, 0, n);
                if (bos.size() > 64 * 1024 * 1024) break;
            }
            return bos.toByteArray();
        } catch (Throwable t) {
            return new byte[0];
        }
    }

    private void confirmClear() {
        new AlertDialog.Builder(this)
                .setTitle("清空知识库")
                .setMessage("删除本机保存的全部知识库，不可撤销。历史问答记录不受影响。")
                .setNegativeButton("取消", null)
                .setPositiveButton("确认清空", (d, w) -> io.execute(() -> {
                    store.clear();
                    MoonseekIndex.get(getApplicationContext()).clear();
                    runOnUiThread(() -> { reload(); toast("知识库与本地索引已清空"); updateRagStatus(); });
                }))
                .show();
    }

    // ------------------------------------------------------------------ editor

    private void openEditor(KnowledgeStore.Entry existing) {
        openEditor(existing, null, null, null);
    }

    private void openEditor(KnowledgeStore.Entry existing,
                            DocumentParser.Result imported, String fileName) {
        openEditor(existing, imported, fileName, null);
    }

    /**
     * @param imported when non-null the dialog is pre-filled from a parsed file and shows
     *                 an explicit extraction-quality card (metrics, scan preview, OCR demand).
     * @param scan     platform rendering probe result, only for PDF imports.
     */
    private void openEditor(KnowledgeStore.Entry existing,
                            DocumentParser.Result imported, String fileName,
                            PdfScanProbe.Result scan) {
        View v = LayoutInflater.from(this).inflate(R.layout.dialog_knowledge, null);
        EditText name = v.findViewById(R.id.k_name);
        EditText packages = v.findViewById(R.id.k_packages);
        EditText content = v.findViewById(R.id.k_content);
        UiSwitch enabled = v.findViewById(R.id.k_enabled);
        TextView hint = v.findViewById(R.id.k_hint);
        TextView pick = v.findViewById(R.id.pick_pkg);
        TextView delete = v.findViewById(R.id.k_delete);
        TextView save = v.findViewById(R.id.k_save);

        if (existing != null) {
            name.setText(existing.name);
            packages.setText(existing.packages);
            content.setText(existing.content);
            enabled.setChecked(existing.enabled);
            delete.setVisibility(View.VISIBLE);
            if (existing.hasFullTextFile()) {
                hint.setText("全文 " + existing.charCount() + " 字，编辑框只显示前 "
                        + KnowledgeStore.MAX_CONTENT_CHARS + " 字预览。"
                        + "仅改名称或绑定而不动内容，会保留全文；一旦编辑内容，"
                        + "就会以编辑框里的文字替换整份资料。");
            }
        } else if (imported != null) {
            String base = fileName == null ? "导入的知识库" : stripExt(fileName);
            name.setText(base);
            content.setText(imported.text);
            enabled.setChecked(true);
            delete.setVisibility(View.GONE);
            long fullChars = imported.fullChars > 0 ? imported.fullChars
                    : (imported.fullText.isEmpty() ? imported.text.length()
                                                   : imported.fullText.length());
            String sizeNote = fullChars > KnowledgeStore.MAX_CONTENT_CHARS
                    ? "\n\n全文 " + fullChars + " 字；编辑框仅显示前 "
                      + KnowledgeStore.MAX_CONTENT_CHARS + " 字预览，不修改内容直接保存会"
                      + "保留全文并全部参与索引。"
                    : "\n\n共 " + fullChars + " 字，可直接在下面修改。";
            hint.setText(DocumentParser.qualityLabel(imported.quality) + " · "
                    + imported.note + sizeNote);
            hint.setTextColor(color(imported.quality == DocumentParser.Quality.GOOD
                    ? R.color.success_text : R.color.fail_text));
        } else {
            enabled.setChecked(true);
            delete.setVisibility(View.GONE);
        }

        View qualityBox = v.findViewById(R.id.k_quality_box);
        TextView qualityTitle = v.findViewById(R.id.k_quality);
        TextView qualityDetail = v.findViewById(R.id.k_quality_detail);
        ImageView preview = v.findViewById(R.id.k_preview);
        TextView deep = v.findViewById(R.id.k_deep);

        if (imported != null) {
            qualityBox.setVisibility(View.VISIBLE);
            boolean scanLike = scan != null
                    && scan.verdict == PdfScanProbe.Verdict.LIKELY_SCAN;
            boolean ok = !scanLike && imported.metrics.usable()
                    && imported.quality == DocumentParser.Quality.GOOD;
            qualityTitle.setText(scanLike ? "✗ 疑似扫描件（无可用文字层）"
                    : imported.metrics.verdictLabel());
            qualityTitle.setTextColor(color(ok ? R.color.success_text : R.color.fail_text));

            StringBuilder detail = new StringBuilder();
            detail.append(imported.metrics.shortLine());
            if (scan != null) detail.append('\n').append(scan.message);
            detail.append('\n').append(imported.metrics.advice());
            qualityDetail.setText(detail.toString());

            if (scan != null && scan.preview != null) {
                releasePreview();
                activePreview = scan.preview;
                preview.setImageBitmap(activePreview);
                preview.setVisibility(View.VISIBLE);
            }
            if (scan != null && scan.verdict != PdfScanProbe.Verdict.TEXT_OK) {
                deep.setVisibility(View.VISIBLE);
                deep.setOnClickListener(btn -> {
                    Motion.press(btn);
                    prefs.bumpScanDeepTap();
                    toast("已记录需求。端侧 OCR 包尚未内置，当前请另存为 txt / docx 后导入");
                });
            }
        }

        pick.setOnClickListener(btn -> {
            Motion.press(btn);
            pickPackageFromHistory(pkg -> {
                String cur = packages.getText().toString().trim();
                if (cur.contains(pkg)) return;
                packages.setText(cur.isEmpty() ? pkg : cur + "\n" + pkg);
            });
        });

        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle(existing == null ? "新建知识库" : "编辑知识库")
                .setView(v)
                .setNegativeButton("取消", null)
                .create();

        delete.setOnClickListener(btn -> {
            if (existing == null) return;
            new AlertDialog.Builder(this)
                    .setTitle("删除「" + existing.name + "」")
                    .setMessage("删除后不会再注入这个知识库。历史问答记录不受影响。")
                    .setNegativeButton("取消", null)
                    .setPositiveButton("删除", (d, w) -> io.execute(() -> {
                        store.delete(existing.id);
                        dialog.dismiss();
                        runOnUiThread(() -> { reload(); toast("已删除"); rebuildIndex(); });
                    }))
                    .show();
        });

        // Remember what the editor started with: if the user only changes the
        // name / binding, we must NOT replace a multi-megabyte full text with
        // the 8000-char preview that happens to sit in the EditText.
        final String baseText = content.getText().toString();

        save.setOnClickListener(btn -> {
            Motion.press(btn);
            String n = name.getText().toString().trim();
            String p = packages.getText().toString().trim();
            String c = content.getText().toString();
            if (n.isEmpty()) { toast("请填名称"); return; }
            if (p.isEmpty()) {
                toast("还没绑定前台 App 包名：填 * 表示所有 App，或从历史里选一个");
                return;
            }
            if (c.trim().isEmpty()) { toast("知识库内容不能为空"); return; }
            KnowledgeStore.Entry e = new KnowledgeStore.Entry();
            e.id = existing == null ? 0 : existing.id;
            e.name = n;
            e.packages = p;
            e.content = c;
            e.enabled = enabled.isChecked();
            final boolean edited = !c.equals(baseText);
            final File streamedFile = (!edited && imported != null
                    && !imported.fullTextPath.isEmpty())
                    ? new File(imported.fullTextPath) : null;
            final String fullToStore;
            if (streamedFile != null) {
                fullToStore = null;                       // handled by the File overload
            } else if (!edited && imported != null && !imported.fullText.isEmpty()) {
                fullToStore = imported.fullText;          // legacy enhanced parse
            } else if (!edited && existing != null && existing.hasFullTextFile()) {
                fullToStore = null;                       // metadata-only, keep the file
            } else {
                fullToStore = c;                          // user edited -> that is the text
            }
            io.execute(() -> {
                long id = streamedFile != null
                        ? store.upsert(e, streamedFile)
                        : store.upsert(e, fullToStore);
                runOnUiThread(() -> {
                    if (id < 0) {
                        toast("保存失败：知识库已达 " + KnowledgeStore.MAX_LIBS
                                + " 个上限，或全文写入异常（已自动保留原资料）");
                        return;
                    }
                    dialog.dismiss();
                    cleanupPendingText();     // already moved into kb_<id>.txt
                    reload();
                    toast(imported == null ? "已保存" : "导入并保存成功");
                    rebuildIndex();
                });
            });
        });

        dialog.show();
    }

    private interface PkgPicker { void onPick(String pkg); }

    private void pickPackageFromHistory(PkgPicker picker) {
        io.execute(() -> {
            HistoryStore hs = null;
            final List<String> pkgs = new ArrayList<>();
            try {
                hs = new HistoryStore(this);
                pkgs.addAll(hs.distinctPackages());
            } catch (Throwable ignored) {
            } finally {
                if (hs != null) { try { hs.close(); } catch (Throwable ignored) {} }
            }
            runOnUiThread(() -> {
                if (!alive) return;
                if (pkgs.isEmpty()) {
                    toast("历史里还没有记录：先答一次题，这里就会列出那个 App 的包名");
                    return;
                }
                List<String> options = new ArrayList<>(pkgs);
                options.add("*（所有 App）");
                new AlertDialog.Builder(this)
                        .setTitle("选一个前台 App 包名")
                        .setItems(options.toArray(new String[0]), (d, which) -> {
                            String s = options.get(which);
                            picker.onPick(s.startsWith("*") ? "*" : s);
                        })
                        .setNegativeButton("取消", null)
                        .show();
            });
        });
    }

    // ------------------------------------------------------------------ import

    private void pickFile() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType("*/*");
        i.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{
                "text/*", "application/pdf",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "application/vnd.ms-excel", "application/msword",
                "application/octet-stream"
        });
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        try {
            startActivityForResult(i, REQ_IMPORT);
        } catch (Exception e) {
            toast("打不开文件选择器，请确认已安装文件管理 App");
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_SNAPSHOT) {
            if (resultCode == RESULT_OK && data != null && data.getData() != null) {
                importSnapshot(data.getData());
            }
            return;
        }
        if (requestCode == REQ_EXPORT) {
            if (resultCode == RESULT_OK && data != null && data.getData() != null) {
                writeSnapshot(data.getData());
            }
            return;
        }
        if (requestCode != REQ_IMPORT || resultCode != RESULT_OK || data == null) return;
        Uri uri = data.getData();
        if (uri == null) return;
        final String name = displayName(uri);
        final AtomicBoolean cancelled = new AtomicBoolean(false);

        progressDialog = new AlertDialog.Builder(this)
                .setTitle("正在导入")
                .setMessage(name + "\n读取文件 → 解析文字 → 检查质量…")
                .setCancelable(false)
                .setNegativeButton("取消", (d, w) -> cancelled.set(true))
                .show();

        io.execute(() -> {
            // SAF: always via ContentResolver.openInputStream, never uri.getPath().
            // v0.10.2: the raw bytes are STREAMED to a private file, never held
            // in a byte[] on the Java heap. The enhanced plugin reads that file
            // via Rust and writes extracted text to another file; only a short
            // status string crosses JNI. No persistent URI grant is taken.
            int maxBytes = EnhancedParser.enabled(KnowledgeActivity.this)
                    ? 64 * 1024 * 1024 : DocumentParser.MAX_FILE_BYTES;
            long stamp = System.nanoTime();
            File raw = new File(getFilesDir(), "import_raw_" + stamp + ".bin");
            File txt = new File(getFilesDir(), "import_text_" + stamp + ".txt");
            long staged = stageImport(uri, raw, maxBytes);
            if (staged < 0) {
                deleteQuietly(raw);
                runOnUiThread(() -> toast("文件超过 " + (maxBytes / 1024 / 1024) + " MB 上限"));
                finishImport(); return;
            }
            if (staged == 0 || cancelled.get() || !alive) {
                deleteQuietly(raw); finishImport(); return;
            }

            DocumentParser.Result parsed = parseDocument(name, raw, txt, staged);
            PdfScanProbe.Result scan = null;
            // The enhanced engine already resolved PDFs (incl. OCR-capable
            // builds); the built-in scan probe would only produce false alarms.
            if (!lastEnhancedUsed && isPdfFile(raw, staged)) {
                byte[] bytes = readAllFile(raw, DocumentParser.MAX_FILE_BYTES);
                int chars = parsed.text == null ? 0 : parsed.text.trim().length();
                scan = PdfScanProbe.probe(KnowledgeActivity.this, bytes, chars);
                // A garbled text layer is NOT a scan: the quality gate already refused it.
                // Reporting it as "no text layer" would send the user to OCR when the real
                // fix is re-saving / re-exporting the file.
                if (parsed.metrics.verdict == ExtractionQuality.Verdict.GARBLED) {
                    scan.verdict = PdfScanProbe.Verdict.UNREADABLE;
                    scan.message = "检测到文字层但乱码过多，已由质量闸门拒绝入库；"
                            + "这不是扫描件，无需 OCR。";
                    recycleScanPreview(scan);
                } else if (scan.verdict == PdfScanProbe.Verdict.LIKELY_SCAN) {
                    prefs.bumpScanDetection();
                    parsed.metrics.markNoTextLayer();
                }
            }
            deleteQuietly(raw);            // only the built-in PDF probe needed it
            if (cancelled.get() || !alive) {
                recycleScanPreview(scan);
                cleanupPendingText();
                finishImport();
                return;
            }

            final DocumentParser.Result p = parsed;
            final PdfScanProbe.Result s = scan;
            runOnUiThread(() -> {
                if (!alive) { recycleScanPreview(s); return; }
                dismissProgress();
                if (s != null && s.verdict == PdfScanProbe.Verdict.LIKELY_SCAN) {
                    showScanDialog(name, p, s);
                    return;
                }
                if (!p.usable()) {
                    recycleScanPreview(s);
                    showImportFailure(name, p, s);
                    return;
                }
                openEditor(null, p, name, s);
            });
        });
    }

    private static boolean isPdfBytes(byte[] b) {
        return b != null && b.length >= 5
                && b[0] == '%' && b[1] == 'P' && b[2] == 'D' && b[3] == 'F';
    }

    private static void recycleScanPreview(PdfScanProbe.Result s) {
        if (s != null && s.preview != null && !s.preview.isRecycled()) {
            try { s.preview.recycle(); } catch (Throwable ignored) {}
            s.preview = null;
        }
    }

    private void finishImport() { runOnUiThread(this::dismissProgress); }

    private void dismissProgress() {
        if (progressDialog != null) {
            try { progressDialog.dismiss(); } catch (Throwable ignored) {}
            progressDialog = null;
        }
    }

    private void showImportFailure(String name, DocumentParser.Result p,
                                   PdfScanProbe.Result s) {
        StringBuilder msg = new StringBuilder();
        msg.append(name).append("\n\n").append(p.note);
        if (s != null) msg.append("\n\n").append(s.message);
        msg.append("\n\n").append(p.metrics.shortLine())
                .append("\n\n支持格式：").append(DocumentParser.SUPPORTED);
        new AlertDialog.Builder(this)
                .setTitle("导入失败 · 未写入知识库")
                .setMessage(msg.toString())
                .setPositiveButton("知道了", null)
                .show();
    }

    /** Explicit scan failure: show the rendered first page + a "deep recognition" button.
     *  No OCR is performed; the tap only records local demand for a future optional pack. */
    private void showScanDialog(String name, DocumentParser.Result p,
                                PdfScanProbe.Result s) {
        View v = LayoutInflater.from(this).inflate(R.layout.dialog_scan, null);
        TextView title = v.findViewById(R.id.scan_title);
        TextView detail = v.findViewById(R.id.scan_detail);
        ImageView preview = v.findViewById(R.id.scan_preview);
        TextView deep = v.findViewById(R.id.scan_deep);

        title.setText("✗ 疑似扫描件 / 无文字层：" + name);
        detail.setText(s.message
                + "\n\n" + p.metrics.shortLine()
                + "\n" + p.metrics.advice()
                + "\n\n为了不把乱码塞进知识库，本次没有写入任何内容。");

        if (s.preview != null) {
            releasePreview();
            activePreview = s.preview;
            s.preview = null;
            preview.setImageBitmap(activePreview);
        } else {
            preview.setVisibility(View.GONE);
        }

        AlertDialog d = new AlertDialog.Builder(this)
                .setView(v)
                .setPositiveButton("关闭", null)
                .create();

        deep.setOnClickListener(btn -> {
            Motion.press(btn);
            prefs.bumpScanDeepTap();
            toast("已记录一次端侧 OCR 需求（本地计数，不联网）");
            deep.setText("✓ 需求已记录（" + prefs.getScanDeepTaps() + " 次）");
        });
        d.show();
    }

    private String displayName(Uri uri) {
        Cursor c = null;
        try {
            c = getContentResolver().query(uri, null, null, null, null);
            if (c != null && c.moveToFirst()) {
                int idx = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (idx >= 0) {
                    String s = c.getString(idx);
                    if (s != null && !s.trim().isEmpty()) return s;
                }
            }
        } catch (Throwable ignored) {
        } finally {
            if (c != null) { try { c.close(); } catch (Throwable ignored) {} }
        }
        String path = uri.getLastPathSegment();
        return path == null ? "imported.txt" : path;
    }

    private byte[] readAll(Uri uri, int maxBytes) {
        try (InputStream in = getContentResolver().openInputStream(uri)) {
            if (in == null) return new byte[0];
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[16384];
            int n;
            while ((n = in.read(buf)) > 0) {
                bos.write(buf, 0, n);
                if (bos.size() > maxBytes) break;
            }
            return bos.toByteArray();
        } catch (Throwable t) {
            return new byte[0];
        }
    }

    /** Enhanced parser first; ANY failure silently falls back to the built-in one. */
    private boolean lastEnhancedUsed;

    /**
     * Prefer the streaming path: Rust reads `raw` and writes UTF-8 text to
     * `txt`. The Java heap only ever holds an 8000-char preview, so a 20 MB
     * document costs the same memory as a one-line note.
     */
    private DocumentParser.Result parseDocument(String name, File raw, File txt, long rawSize) {
        EnhancedParser.FileResult fr = EnhancedParser.parseToFile(this, name, raw, txt);
        if (fr.supported && fr.ok) {
            lastEnhancedUsed = true;
            pendingTextFile = txt;
            DocumentParser.Result r = new DocumentParser.Result();
            r.fullTextPath = txt.getAbsolutePath();
            r.fullChars = fr.chars;
            r.tables = fr.tables;
            r.text = readPreview(txt, KnowledgeStore.MAX_CONTENT_CHARS);
            r.quality = DocumentParser.Quality.GOOD;
            r.note = "增强解析（xberg 1.5.5，流式）：完整提取正文"
                    + (fr.tables > 0 ? "与 " + fr.tables + " 张表格" : "")
                    + "；全文未进 Java 内存";
            r.detected = "增强解析";
            try (BufferedReader q = textReader(txt)) {
                r.metrics = ExtractionQuality.ofReader(q);
            } catch (Exception e) {
                r.metrics = ExtractionQuality.of(r.text);
            }
            return r;
        }

        // Old plugin / plugin failure: fall back to the byte[] path. The
        // built-in parser is capped at 12 MB, so this stays bounded.
        byte[] bytes = readAllFile(raw, DocumentParser.MAX_FILE_BYTES);
        String text = EnhancedParser.parse(this, name, bytes);
        lastEnhancedUsed = text != null;
        if (text == null) return DocumentParser.parse(name, bytes);

        DocumentParser.Result r = new DocumentParser.Result();
        r.fullText = text;
        r.fullChars = text.length();
        r.text = text.length() > KnowledgeStore.MAX_CONTENT_CHARS
                ? text.substring(0, KnowledgeStore.MAX_CONTENT_CHARS) : text;
        r.quality = DocumentParser.Quality.GOOD;
        r.note = "增强解析（xberg 1.5.5）：完整提取正文与表格";
        r.detected = "增强解析";
        r.metrics = ExtractionQuality.of(r.text);
        return r;
    }

    // ------------------------------------------------------------------ staging helpers

    /** Stream a content:// URI to a private file; never builds a giant byte[]. */
    private long stageImport(Uri uri, File dst, long maxBytes) {
        try (InputStream in = getContentResolver().openInputStream(uri);
             FileOutputStream out = new FileOutputStream(dst)) {
            if (in == null) return 0;
            byte[] buf = new byte[32768];
            long total = 0;
            int n;
            while ((n = in.read(buf)) > 0) {
                out.write(buf, 0, n);
                total += n;
                if (total > maxBytes) {
                    out.flush();
                    return -1;
                }
            }
            out.flush();
            return total;
        } catch (Throwable t) {
            return 0;
        }
    }

    private static BufferedReader textReader(File f) throws Exception {
        return new BufferedReader(new InputStreamReader(
                new FileInputStream(f), StandardCharsets.UTF_8));
    }

    /** Read only the first `limit` characters, holding at most that many in memory. */
    private static String readPreview(File f, int limit) {
        StringBuilder b = new StringBuilder();
        try (BufferedReader r = textReader(f)) {
            String line;
            boolean first = true;
            while ((line = r.readLine()) != null && b.length() < limit) {
                if (!first) b.append('\n');
                first = false;
                int room = limit - b.length();
                b.append(line, 0, Math.min(line.length(), room));
            }
        } catch (Exception ignored) {}
        return b.toString();
    }

    private static byte[] readAllFile(File f, int maxBytes) {
        try (FileInputStream in = new FileInputStream(f);
             ByteArrayOutputStream bos = new ByteArrayOutputStream()) {
            byte[] buf = new byte[32768];
            int n;
            while ((n = in.read(buf)) > 0) {
                bos.write(buf, 0, n);
                if (bos.size() > maxBytes) return new byte[0];
            }
            return bos.toByteArray();
        } catch (Throwable t) {
            return new byte[0];
        }
    }

    private static boolean isPdfFile(File f, long size) {
        if (size < 5) return false;
        try (FileInputStream in = new FileInputStream(f)) {
            byte[] h = new byte[5];
            return in.read(h) == 5 && h[0] == '%' && h[1] == 'P'
                    && h[2] == 'D' && h[3] == 'F';
        } catch (Throwable t) {
            return false;
        }
    }

    private void cleanupPendingText() {
        File f = pendingTextFile;
        pendingTextFile = null;
        deleteQuietly(f);
    }

    private static void deleteQuietly(File f) {
        if (f != null && f.isFile() && !f.delete()) { /* best effort */ }
    }

    private static String stripExt(String name) {
        int dot = name.lastIndexOf('.');
        return dot > 0 ? name.substring(0, dot) : name;
    }

    private int color(int res) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) return getColor(res);
        return getResources().getColor(res);
    }

    private void toast(String s) { UiToast.show(this, s); }

    // ------------------------------------------------------------------ adapter

    private class KnowledgeAdapter extends BaseAdapter {
        private final LayoutInflater inflater = LayoutInflater.from(KnowledgeActivity.this);

        @Override public int getCount() { return data.size(); }
        @Override public Object getItem(int p) { return data.get(p); }
        @Override public long getItemId(int p) { return data.get(p).id; }

        @Override
        public View getView(int position, View convertView, ViewGroup parent) {
            boolean fresh = convertView == null;
            View v = fresh ? inflater.inflate(R.layout.item_knowledge, parent, false) : convertView;
            Holder h;
            if (fresh) {
                h = new Holder();
                h.name = v.findViewById(R.id.name);
                h.badge = v.findViewById(R.id.badge);
                h.binding = v.findViewById(R.id.binding);
                h.preview = v.findViewById(R.id.preview);
                h.meta = v.findViewById(R.id.meta);
                v.setTag(h);
            } else {
                h = (Holder) v.getTag();
            }

            KnowledgeStore.Entry e = data.get(position);
            h.name.setText(e.name);
            if (e.enabled) {
                h.badge.setText("✓ 启用");
                h.badge.setBackgroundResource(R.drawable.bg_pill_ok);
                h.badge.setTextColor(color(R.color.success_text));
            } else {
                h.badge.setText("○ 停用");
                h.badge.setBackgroundResource(R.drawable.bg_chip);
                h.badge.setTextColor(color(R.color.text_secondary));
            }
            h.binding.setText("绑定：" + KnowledgeMatcher.bindingLabel(e.packages));
            h.preview.setText(e.preview().isEmpty() ? "（内容为空）" : e.preview());
            h.meta.setText(e.charCount() + " 字 · 检索：" + RagLabels.bindingSummary(e.packages));
            h.name.setAlpha(e.enabled ? 1f : 0.6f);

            if (fresh && position < 8 && !Motion.reduced(KnowledgeActivity.this)) {
                Motion.popIn(v, Math.min(position * 30, 180));
            }
            return v;
        }
    }

    private static class Holder {
        TextView name, badge, binding, preview, meta;
    }

    /** Executed only when the WebUI forwarded a concrete action. */
    private void runWebUiAction(String action) {
        try {
            int id;
            switch (action) {
                case "import_file":      id = R.id.import_file; break;
                case "export_snapshot":  id = R.id.export_snapshot; break;
                case "import_snapshot":  id = R.id.import_snapshot; break;
                case "new_group":        id = R.id.add; break;
                default: return;
            }
            android.view.View v = findViewById(id);
            if (v != null) v.performClick();
        } catch (Throwable ignored) {
            // Cosmetic integration: a missing view must never break the page.
        }
    }

}
