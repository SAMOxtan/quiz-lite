package com.samo.quizlite;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.database.Cursor;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.OpenableColumns;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.BaseAdapter;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.ListView;
import android.widget.TextView;
import android.widget.Toast;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Create / edit / import knowledge bases bound to foreground app packages. */
public class KnowledgeActivity extends Activity {
    private static final int REQ_IMPORT = 41;

    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final List<KnowledgeStore.Entry> data = new ArrayList<>();

    private KnowledgeStore store;
    private KnowledgeAdapter adapter;
    private TextView stats;
    private volatile boolean alive = true;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_knowledge);
        store = new KnowledgeStore(this);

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
    }

    @Override
    protected void onResume() {
        super.onResume();
        reload();
    }

    @Override
    protected void onDestroy() {
        alive = false;
        io.shutdownNow();
        if (store != null) store.close();
        super.onDestroy();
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
                data.addAll(out);
                adapter.notifyDataSetChanged();
                stats.setText("共 " + out.size() + " 个 · 启用 " + on + " 个 · 最多 "
                        + KnowledgeStore.MAX_LIBS + " 个");
            });
        });
    }

    private void confirmClear() {
        new AlertDialog.Builder(this)
                .setTitle("清空知识库")
                .setMessage("删除本机保存的全部知识库，不可撤销。历史问答记录不受影响。")
                .setNegativeButton("取消", null)
                .setPositiveButton("确认清空", (d, w) -> io.execute(() -> {
                    store.clear();
                    runOnUiThread(() -> { reload(); toast("知识库已清空"); });
                }))
                .show();
    }

    // ------------------------------------------------------------------ editor

    private void openEditor(KnowledgeStore.Entry existing) {
        openEditor(existing, null, null);
    }

    /**
     * @param imported when non-null the dialog is pre-filled from a parsed file and shows
     *                 an extraction-quality note above the content.
     */
    private void openEditor(KnowledgeStore.Entry existing,
                            DocumentParser.Result imported, String fileName) {
        View v = LayoutInflater.from(this).inflate(R.layout.dialog_knowledge, null);
        EditText name = v.findViewById(R.id.k_name);
        EditText packages = v.findViewById(R.id.k_packages);
        EditText content = v.findViewById(R.id.k_content);
        CheckBox enabled = v.findViewById(R.id.k_enabled);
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
        } else if (imported != null) {
            String base = fileName == null ? "导入的知识库" : stripExt(fileName);
            name.setText(base);
            content.setText(imported.text);
            enabled.setChecked(true);
            delete.setVisibility(View.GONE);
            hint.setText(DocumentParser.qualityLabel(imported.quality) + " · " + imported.note
                    + "\n\n内容可直接在下面修改；单个库最多 "
                    + KnowledgeStore.MAX_CONTENT_CHARS + " 字。");
            hint.setTextColor(color(imported.quality == DocumentParser.Quality.GOOD
                    ? R.color.success_text : R.color.fail_text));
        } else {
            enabled.setChecked(true);
            delete.setVisibility(View.GONE);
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
                        runOnUiThread(() -> { reload(); toast("已删除"); });
                    }))
                    .show();
        });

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
            io.execute(() -> {
                long id = store.upsert(e);
                runOnUiThread(() -> {
                    if (id < 0) {
                        toast("最多只能建 " + KnowledgeStore.MAX_LIBS + " 个知识库，请先删掉一个");
                        return;
                    }
                    dialog.dismiss();
                    reload();
                    toast(imported == null ? "已保存" : "导入并保存成功");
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
        if (requestCode != REQ_IMPORT || resultCode != RESULT_OK || data == null) return;
        Uri uri = data.getData();
        if (uri == null) return;
        final String name = displayName(uri);
        toast("正在解析 " + name + " …");
        io.execute(() -> {
            byte[] bytes = readAll(uri);
            DocumentParser.Result parsed = DocumentParser.parse(name, bytes);
            runOnUiThread(() -> {
                if (!alive) return;
                if (!parsed.usable()) {
                    new AlertDialog.Builder(this)
                            .setTitle("导入失败")
                            .setMessage(name + "\n\n" + parsed.note
                                    + "\n\n支持格式：" + DocumentParser.SUPPORTED)
                            .setPositiveButton("知道了", null)
                            .show();
                    return;
                }
                openEditor(null, parsed, name);
            });
        });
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

    private byte[] readAll(Uri uri) {
        try (InputStream in = getContentResolver().openInputStream(uri)) {
            if (in == null) return new byte[0];
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[16384];
            int n;
            while ((n = in.read(buf)) > 0) {
                bos.write(buf, 0, n);
                if (bos.size() > DocumentParser.MAX_FILE_BYTES) break;
            }
            return bos.toByteArray();
        } catch (Throwable t) {
            return new byte[0];
        }
    }

    private static String stripExt(String name) {
        int dot = name.lastIndexOf('.');
        return dot > 0 ? name.substring(0, dot) : name;
    }

    private int color(int res) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) return getColor(res);
        return getResources().getColor(res);
    }

    private void toast(String s) { Toast.makeText(this, s, Toast.LENGTH_SHORT).show(); }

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
                h.badge.setBackgroundResource(R.drawable.bg_badge_ok);
                h.badge.setTextColor(color(R.color.success_text));
            } else {
                h.badge.setText("○ 停用");
                h.badge.setBackgroundResource(R.drawable.bg_chip);
                h.badge.setTextColor(color(R.color.text_secondary));
            }
            h.binding.setText("绑定：" + KnowledgeMatcher.bindingLabel(e.packages));
            h.preview.setText(e.preview().isEmpty() ? "（内容为空）" : e.preview());
            h.meta.setText(e.charCount() + " 字 · " + KnowledgeMatcher.tierLabel(topTier(e)));
            h.name.setAlpha(e.enabled ? 1f : 0.6f);

            if (fresh && position < 8 && !Motion.reduced(KnowledgeActivity.this)) {
                Motion.popIn(v, Math.min(position * 30, 180));
            }
            return v;
        }
    }

    private static int topTier(KnowledgeStore.Entry e) {
        int best = 0;
        for (String b : KnowledgeMatcher.parse(e.packages)) {
            int t = "*".equals(b) ? 1 : (b.endsWith(".") ? 2 : 3);
            if (t > best) best = t;
        }
        return best;
    }

    private static class Holder {
        TextView name, badge, binding, preview, meta;
    }
}
