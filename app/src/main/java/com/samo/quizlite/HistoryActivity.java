package com.samo.quizlite;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.os.Build;
import android.os.Bundle;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.BaseAdapter;
import android.widget.EditText;
import android.widget.ListView;
import android.widget.ScrollView;
import android.widget.TextView;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Local browsing of past Q&amp;A. All reads happen on a background thread. */
public class HistoryActivity extends Activity {
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final List<HistoryStore.Entry> data = new ArrayList<>();
    private final SimpleDateFormat fmt =
            new SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.getDefault());

    private HistoryStore store;
    private HistoryAdapter adapter;
    private TextView stats;
    private EditText search;
    private volatile long requestSeq = 0L;
    private volatile String keyword = "";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_history);
        store = new HistoryStore(this);

        ListView list = findViewById(R.id.list);
        View empty = findViewById(R.id.empty);
        stats = findViewById(R.id.header_sub);
        search = findViewById(R.id.search);

        ThemeColors.apply(this, 0);
        applyEdgeToEdge();

        adapter = new HistoryAdapter();
        list.setAdapter(adapter);
        list.setEmptyView(empty);
        list.setOnItemClickListener((parent, view, position, id) -> {
            if (position >= 0 && position < data.size()) showDetail(data.get(position));
        });

        search.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void onTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void afterTextChanged(Editable s) {
                keyword = s == null ? "" : s.toString();
                reload();
            }
        });

        findViewById(R.id.back).setOnClickListener(v -> { Motion.press(v); finish(); });
        findViewById(R.id.clear).setOnClickListener(v -> { Motion.press(v); confirmClear(); });
        findViewById(R.id.empty_action).setOnClickListener(v -> { Motion.press(v); finish(); });
        Motion.popIn(findViewById(R.id.search), 60);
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

    @Override
    protected void onResume() {
        super.onResume();
        reload();
    }

    @Override
    protected void onDestroy() {
        io.shutdownNow();
        if (store != null) store.close();
        super.onDestroy();
    }

    private void reload() {
        final long seq = ++requestSeq;
        final String kw = keyword;
        io.execute(() -> {
            List<HistoryStore.Entry> rows;
            int total;
            try {
                rows = store.list(kw, 300);
                total = store.count();
            } catch (Throwable t) {
                rows = new ArrayList<>();
                total = 0;
            }
            final List<HistoryStore.Entry> result = rows;
            final int count = total;
            runOnUiThread(() -> {
                if (seq != requestSeq) return;
                data.clear();
                data.addAll(result);
                adapter.notifyDataSetChanged();
                stats.setText(kw.trim().isEmpty()
                        ? "共 " + count + " 条 · 仅存本机 · 最多保留 " + HistoryStore.MAX_ROWS + " 条"
                        : "匹配 " + result.size() + " 条 / 共 " + count + " 条");
            });
        });
    }

    private void confirmClear() {
        new AlertDialog.Builder(this)
                .setTitle("清空历史问答")
                .setMessage("将删除本机保存的全部问答记录，此操作不可撤销。\n\nAPI Key 本来就没有存进历史，无需担心泄露。")
                .setNegativeButton("取消", null)
                .setPositiveButton("确认清空", (d, w) -> io.execute(() -> {
                    store.clear();
                    runOnUiThread(() -> { reload(); toast("历史已清空"); });
                }))
                .show();
    }

    private void showDetail(HistoryStore.Entry e) {
        ScrollView scroll = new ScrollView(this);
        TextView body = new TextView(this);
        body.setText(buildDetail(e));
        body.setTextIsSelectable(true);
        body.setTextSize(Ui.sp(this, R.dimen.text_body));
        body.setTextColor(color(R.color.text_primary));
        body.setLineSpacing(6f, 1f);
        int pad = (int) (18 * getResources().getDisplayMetrics().density);
        body.setPadding(pad, pad / 2, pad, pad);
        scroll.addView(body);

        new AlertDialog.Builder(this)
                .setTitle((e.ok ? "✓ 已回答" : "! 未成功") + " · " + fmt.format(new Date(e.ts)))
                .setView(scroll)
                .setNegativeButton("关闭", null)
                .setNeutralButton("删除这条", (d, w) -> io.execute(() -> {
                    store.delete(e.id);
                    runOnUiThread(this::reload);
                }))
                .setPositiveButton("复制答案", (d, w) -> {
                    String text = e.ok ? e.answer : e.error;
                    if (text == null || text.trim().isEmpty()) { toast("这条没有可复制的内容"); return; }
                    ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                    if (cm != null) cm.setPrimaryClip(ClipData.newPlainText("轻答答案", text));
                    toast("已复制");
                })
                .show();
    }

    private String buildDetail(HistoryStore.Entry e) {
        StringBuilder b = new StringBuilder();
        b.append("时间：").append(fmt.format(new Date(e.ts))).append('\n');
        b.append("前台应用：").append(e.pkg.isEmpty() ? "未知" : e.pkg).append('\n');
        b.append("模型：").append(e.model.isEmpty() ? "未记录" : e.model).append('\n');
        b.append("耗时：").append(String.format(Locale.getDefault(), "%.1f", e.elapsedMs / 1000f))
                .append(" 秒\n");
        b.append("结果：").append(e.ok ? "成功" : "失败").append('\n');
        b.append("知识库：").append(e.knowledge.isEmpty() ? "未命中 / 未启用" : e.knowledge)
                .append("\n\n");
        b.append("── 界面文字 ──\n");
        b.append(e.question.isEmpty() ? "（未读到文字）" : e.question).append("\n\n");
        b.append("── 答案 ──\n");
        if (e.ok) b.append(e.answer.isEmpty() ? "（模型返回为空）" : e.answer);
        else b.append("失败原因：").append(e.error.isEmpty() ? "未知" : e.error);
        return b.toString();
    }

    private int color(int res) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) return getColor(res);
        return getResources().getColor(res);
    }

    private void toast(String s) { UiToast.show(this, s); }

    private class HistoryAdapter extends BaseAdapter {
        private final LayoutInflater inflater = LayoutInflater.from(HistoryActivity.this);

        @Override public int getCount() { return data.size(); }
        @Override public Object getItem(int p) { return data.get(p); }
        @Override public long getItemId(int p) { return data.get(p).id; }

        @Override
        public View getView(int position, View convertView, ViewGroup parent) {
            boolean fresh = convertView == null;
            View v = fresh ? inflater.inflate(R.layout.item_history, parent, false) : convertView;
            Holder h;
            if (fresh) {
                h = new Holder();
                h.badge = v.findViewById(R.id.badge);
                h.time = v.findViewById(R.id.time);
                h.pkg = v.findViewById(R.id.pkg);
                h.question = v.findViewById(R.id.question);
                h.answer = v.findViewById(R.id.answer);
                h.src = v.findViewById(R.id.src);
                h.meta = v.findViewById(R.id.meta);
                v.setTag(h);
            } else {
                h = (Holder) v.getTag();
            }

            HistoryStore.Entry e = data.get(position);
            if (e.ok) {
                h.badge.setText("✓ 已回答");
                h.badge.setBackgroundResource(R.drawable.bg_pill_ok);
                h.badge.setTextColor(color(R.color.success_text));
            } else {
                h.badge.setText("! 未成功");
                h.badge.setBackgroundResource(R.drawable.bg_pill_warn);
                h.badge.setTextColor(color(R.color.fail_text));
            }
            h.time.setText(TimeText.relative(e.ts, System.currentTimeMillis()));
            h.pkg.setText("前台：" + (e.pkg.isEmpty() ? "未知" : e.pkg));
            h.question.setText(e.questionPreview().isEmpty()
                    ? "（这次没有读到界面文字）" : e.questionPreview());
            h.answer.setText(e.answerPreview());
            if (e.knowledge.isEmpty()) {
                h.src.setVisibility(View.GONE);
            } else {
                h.src.setVisibility(View.VISIBLE);
                h.src.setText("资料 · " + e.knowledge);
            }
            h.meta.setText(String.format(Locale.getDefault(), "耗时 %.1fs · %s",
                    e.elapsedMs / 1000f, e.model.isEmpty() ? "模型未记录" : e.model));

            // 20-40ms stagger for the first screenful of cards; skipped when reduced motion.
            if (fresh && position < 8 && !Motion.reduced(HistoryActivity.this)) {
                Motion.popIn(v, Math.min(position * 30, 180));
            }
            return v;
        }
    }

    private static class Holder {
        TextView badge, time, pkg, question, answer, src, meta;
    }
}
