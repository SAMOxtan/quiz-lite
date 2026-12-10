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
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ScrollView;
import android.widget.ImageView;
import android.widget.TextView;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Local browsing of past Q&amp;A. All reads happen on a background thread. */
public class HistoryActivity extends Activity {

    /** Apply the user's light/dark override BEFORE any resource is resolved. */
    @Override
    protected void attachBaseContext(Context base) {
        super.attachBaseContext(ThemeAppearance.wrap(base));
    }

    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final List<HistoryStore.Entry> data = new ArrayList<>();
    private final List<HistoryStore.Entry> allData = new ArrayList<>();
    private final Set<Long> expanded = new HashSet<>();
    private int histFilter = 0;   // 0 all / 1 hit / 2 miss
    private int totalCount = 0;
    private TextView[] histChips;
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
        // .hist: tap toggles an INLINE .histdetail panel, not a platform dialog.
        list.setOnItemClickListener((parent, view, position, id) -> {
            if (position < 0 || position >= data.size()) return;
            long eid = data.get(position).id;
            if (expanded.contains(eid)) expanded.remove(eid);
            else expanded.add(eid);
            adapter.notifyDataSetChanged();
        });
        setupChips();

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
        try { Ui.normalizeTextMetrics(getWindow().getDecorView()); }
        catch (Throwable ignored) {}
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
                allData.clear();
                allData.addAll(result);
                totalCount = count;
                applyFilter();   // owns the subheading for BOTH search and hit filter
            });
        });
    }

    private void confirmClear() {
        UiSheet.confirm(this, getString(R.string.ui_confirm_clear_history),
                "将删除本机保存的全部问答记录，此操作不可撤销。API Key 本来就没有存进历史。",
                "确认清空", () -> io.execute(() -> {
                    store.clear();
                    runOnUiThread(() -> { reload(); toast("历史已清空"); });
                }));
    }

    private void setupChips() {
        histChips = new TextView[]{
                findViewById(R.id.hist_chip_all),
                findViewById(R.id.hist_chip_hit),
                findViewById(R.id.hist_chip_miss)};
        for (int i = 0; i < histChips.length; i++) {
            final int f = i;
            histChips[i].setOnClickListener(v -> {
                Motion.press(v);
                histFilter = f;
                updateChips();
                applyFilter();
            });
        }
        updateChips();
    }

    private void updateChips() {
        for (int i = 0; i < histChips.length; i++) {
            boolean on = i == histFilter;
            histChips[i].setBackgroundResource(on
                    ? R.drawable.bg_chip_on : R.drawable.bg_chip);
            histChips[i].setTextColor(color(on
                    ? R.color.accent : R.color.text_secondary));
        }
    }

    private void applyFilter() {
        data.clear();
        for (HistoryStore.Entry e : allData) {
            boolean hit = e.knowledge != null && !e.knowledge.isEmpty();
            if (histFilter == 1 && !hit) continue;
            if (histFilter == 2 && hit) continue;
            data.add(e);
        }
        adapter.notifyDataSetChanged();
        updateStats();
    }

    /** One subheading for search + hit filter, so switching chips gives feedback. */
    private void updateStats() {
        String kw = keyword == null ? "" : keyword.trim();
        if (!kw.isEmpty()) {
            stats.setText("匹配 " + data.size() + " 条 / 共 " + totalCount + " 条");
        } else if (histFilter == 1) {
            stats.setText("有资料命中 " + data.size() + " 条 / 共 " + totalCount + " 条");
        } else if (histFilter == 2) {
            stats.setText("未命中 " + data.size() + " 条 / 共 " + totalCount + " 条");
        } else {
            stats.setText("共 " + totalCount + " 条 · 仅存本机 · 最多保留 "
                    + HistoryStore.MAX_ROWS + " 条");
        }
    }

    /** .histdetail: answer + provenance chips + one copy action. */
    private void renderDetail(LinearLayout host, HistoryStore.Entry e) {
        host.removeAllViews();
        host.setBackgroundResource(R.drawable.bg_histdetail);
        int padH = Ui.dimen(this, R.dimen.histdetail_pad_h);
        int padV = Ui.dimen(this, R.dimen.histdetail_pad_v);
        host.setPadding(padH, padV, padH, padV);

        TextView ans = new TextView(this);
        ans.setText(e.ok
                ? (e.answer.isEmpty() ? "（模型返回为空）" : e.answer)
                : ("失败原因：" + (e.error.isEmpty() ? "未知" : e.error)));
        ans.setTextColor(color(R.color.answer_text));
        ans.setTextSize(Ui.sp(this, R.dimen.text_body));
        ans.setTextIsSelectable(true);
        host.addView(ans);

        if (e.knowledge != null && !e.knowledge.isEmpty()) {
            LinearLayout srcs = new LinearLayout(this);
            srcs.setOrientation(LinearLayout.HORIZONTAL);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT);
            lp.topMargin = Ui.dimen(this, R.dimen.space_1);
            host.addView(srcs, lp);
            for (String part : e.knowledge.split("[,、;；]")) {
                String n = part.trim();
                if (n.isEmpty()) continue;
                TextView chip = Ui.srcChip(this, n);
                LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(
                        0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
                cp.setMargins(0, 0, Ui.dimen(this, R.dimen.space_1), 0);
                srcs.addView(chip, cp);
            }
        } else {
            TextView miss = new TextView(this);
            miss.setText("本地资料未命中，仅依据界面文字作答。");
            miss.setTextColor(color(R.color.text_hint));
            miss.setTextSize(Ui.sp(this, R.dimen.text_caption));
            host.addView(miss);
        }

        TextView copy = new TextView(this);
        copy.setText("复制答案");
        copy.setGravity(android.view.Gravity.CENTER);
        copy.setMinHeight(Ui.dimen(this, R.dimen.touch_target));
        copy.setTextColor(color(R.color.accent));
        copy.setTextSize(Ui.sp(this, R.dimen.text_label));
        copy.setBackgroundResource(R.drawable.bg_btn_tonal_ripple);
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT);
        bp.topMargin = Ui.dimen(this, R.dimen.space_1);
        host.addView(copy, bp);
        copy.setOnClickListener(v -> {
            Motion.press(v);
            String text = e.ok ? e.answer : e.error;
            if (text == null || text.trim().isEmpty()) { toast("这条没有可复制的内容"); return; }
            ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
            if (cm != null) cm.setPrimaryClip(ClipData.newPlainText("轻答答案", text));
            toast("已复制");
        });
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
                h.chevron = v.findViewById(R.id.chevron);
                h.detail = v.findViewById(R.id.detail_host);
                v.setTag(h);
            } else {
                h = (Holder) v.getTag();
            }

            HistoryStore.Entry e = data.get(position);
            if (e.ok) {
                h.badge.setText("已回答");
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

            boolean open = expanded.contains(e.id);
            // Lucide chevron-down; expand rotates it 180° (same icon, one library).
            h.chevron.setRotation(open ? 180f : 0f);
            h.detail.setVisibility(open ? View.VISIBLE : View.GONE);
            if (open) renderDetail(h.detail, e);

            // 20-40ms stagger for the first screenful of cards; skipped when reduced motion.
            if (fresh && position < 8 && !Motion.reduced(HistoryActivity.this)) {
                Motion.popIn(v, Math.min(position * 30, 180));
            }
            return v;
        }
    }

    private static class Holder {
        TextView badge, time, pkg, question, answer, src, meta;
        ImageView chevron;
        LinearLayout detail;
    }
}
