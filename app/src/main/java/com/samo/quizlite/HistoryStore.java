package com.samo.quizlite;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;

import java.util.ArrayList;
import java.util.List;

/**
 * Local-only Q&amp;A history. Uses the platform SQLiteOpenHelper, so the APK still has
 * zero third-party dependencies. The API key is NEVER stored here.
 *
 * The table is capped at 200 rows: the oldest rows are deleted after every insert.
 */
public class HistoryStore extends SQLiteOpenHelper {
    private static final String DB_NAME = "quiz_lite_history.db";
    private static final int DB_VERSION = 2;   // v2 adds the "knowledge" column
    private static final String TABLE = "history";

    public static final int MAX_ROWS = 200;
    public static final int MAX_QUESTION_CHARS = 2000;
    public static final int MAX_ANSWER_CHARS = 4000;

    private static final String[] COLS = {
            "_id", "ts", "pkg", "question", "answer", "ok", "elapsed_ms", "model", "error",
            "knowledge"
    };

    public static class Entry {
        public long id;
        public long ts;
        public String pkg = "";
        public String question = "";
        public String answer = "";
        public boolean ok;
        public long elapsedMs;
        public String model = "";
        public String error = "";
        /** Name(s) of the knowledge base(s) injected for this run; empty = none. */
        public String knowledge = "";

        /** First line(s) of the screen text, flattened, for the list preview. */
        public String questionPreview() {
            String s = question == null ? "" : question.replace('\n', ' ').trim();
            return s.length() > 110 ? s.substring(0, 110) + "…" : s;
        }

        public String answerPreview() {
            String s = (answer == null ? "" : answer).replace('\n', ' ').trim();
            if (s.isEmpty() && error != null && !error.isEmpty()) s = error;
            return s.length() > 160 ? s.substring(0, 160) + "…" : s;
        }
    }

    public HistoryStore(Context context) {
        super(context.getApplicationContext(), DB_NAME, null, DB_VERSION);
    }

    @Override
    public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE " + TABLE + " ("
                + "_id INTEGER PRIMARY KEY AUTOINCREMENT, "
                + "ts INTEGER NOT NULL, "
                + "pkg TEXT, "
                + "question TEXT, "
                + "answer TEXT, "
                + "ok INTEGER NOT NULL DEFAULT 0, "
                + "elapsed_ms INTEGER NOT NULL DEFAULT 0, "
                + "model TEXT, "
                + "error TEXT, "
                + "knowledge TEXT)");
        db.execSQL("CREATE INDEX idx_history_ts ON " + TABLE + " (ts DESC)");
    }

    @Override
    public void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) {
        if (oldVersion < 2) {
            // Additive migration: never destroy existing Q&A history.
            db.execSQL("ALTER TABLE " + TABLE + " ADD COLUMN knowledge TEXT");
        }
    }

    public long add(Entry e) {
        SQLiteDatabase db = getWritableDatabase();
        ContentValues v = new ContentValues();
        v.put("ts", e.ts <= 0 ? System.currentTimeMillis() : e.ts);
        v.put("pkg", safe(e.pkg, 200));
        v.put("question", cap(e.question, MAX_QUESTION_CHARS));
        v.put("answer", cap(e.answer, MAX_ANSWER_CHARS));
        v.put("ok", e.ok ? 1 : 0);
        v.put("elapsed_ms", e.elapsedMs);
        v.put("model", safe(e.model, 120));
        v.put("error", cap(e.error, 1000));
        v.put("knowledge", safe(e.knowledge, 200));
        long id = db.insert(TABLE, null, v);
        // Keep only the newest MAX_ROWS rows; screen text can be long, so do not grow forever.
        db.delete(TABLE,
                "_id NOT IN (SELECT _id FROM " + TABLE + " ORDER BY _id DESC LIMIT "
                        + MAX_ROWS + ")", null);
        return id;
    }

    public List<Entry> list(String keyword, int limit) {
        String selection = null;
        String[] args = null;
        if (keyword != null && !keyword.trim().isEmpty()) {
            String like = "%" + keyword.trim() + "%";
            selection = "question LIKE ? OR answer LIKE ? OR pkg LIKE ? OR model LIKE ? "
                    + "OR error LIKE ? OR knowledge LIKE ?";
            args = new String[]{like, like, like, like, like, like};
        }
        Cursor c = getReadableDatabase().query(
                TABLE, COLS, selection, args, null, null,
                "ts DESC, _id DESC", String.valueOf(Math.max(1, limit)));
        return fromCursor(c);
    }

    public Entry get(long id) {
        Cursor c = getReadableDatabase().query(
                TABLE, COLS, "_id=?", new String[]{String.valueOf(id)},
                null, null, null, "1");
        List<Entry> rows = fromCursor(c);
        return rows.isEmpty() ? null : rows.get(0);
    }

    public int count() {
        Cursor c = getReadableDatabase().rawQuery("SELECT COUNT(*) FROM " + TABLE, null);
        int n = 0;
        try {
            if (c.moveToFirst()) n = c.getInt(0);
        } finally {
            c.close();
        }
        return n;
    }

    public int delete(long id) {
        return getWritableDatabase().delete(TABLE, "_id=?", new String[]{String.valueOf(id)});
    }

    public int clear() {
        return getWritableDatabase().delete(TABLE, null, null);
    }

    private static List<Entry> fromCursor(Cursor c) {
        List<Entry> out = new ArrayList<>();
        if (c == null) return out;
        int kIdx = c.getColumnIndex("knowledge");
        try {
            while (c.moveToNext()) {
                Entry e = new Entry();
                e.id = c.getLong(0);
                e.ts = c.getLong(1);
                e.pkg = c.getString(2) == null ? "" : c.getString(2);
                e.question = c.getString(3) == null ? "" : c.getString(3);
                e.answer = c.getString(4) == null ? "" : c.getString(4);
                e.ok = c.getInt(5) != 0;
                e.elapsedMs = c.getLong(6);
                e.model = c.getString(7) == null ? "" : c.getString(7);
                e.error = c.getString(8) == null ? "" : c.getString(8);
                e.knowledge = kIdx >= 0 && c.getString(kIdx) != null
                        ? c.getString(kIdx) : "";
                out.add(e);
            }
        } finally {
            c.close();
        }
        return out;
    }

    /** Distinct foreground packages seen in history, newest first. Used by the binding picker. */
    public List<String> distinctPackages() {
        Cursor c = getReadableDatabase().rawQuery(
                "SELECT pkg, MAX(ts) AS last FROM " + TABLE
                        + " WHERE pkg IS NOT NULL AND pkg <> '' GROUP BY pkg"
                        + " ORDER BY last DESC LIMIT 30", null);
        List<String> out = new ArrayList<>();
        try {
            while (c.moveToNext()) {
                String p = c.getString(0);
                if (p != null && !p.trim().isEmpty()) out.add(p.trim());
            }
        } finally {
            c.close();
        }
        return out;
    }

    private static String cap(String s, int max) {
        if (s == null) return "";
        return s.length() > max ? s.substring(0, max) + "…" : s;
    }

    private static String safe(String s, int max) {
        return cap(s == null ? "" : s.trim(), max);
    }
}
