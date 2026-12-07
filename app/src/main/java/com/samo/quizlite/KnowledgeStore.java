package com.samo.quizlite;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;

import java.util.ArrayList;
import java.util.List;

/**
 * Local knowledge bases. Platform SQLite only, zero dependencies.
 *
 * Each library binds to one or more foreground package names (comma / newline / space
 * separated). A trailing dot means "prefix": "com.tencent." matches every Tencent app.
 * "*" is the global fallback used when no specific library matches.
 *
 * The API key is never stored here; content is capped so a runaway paste cannot bloat
 * the database or the prompt.
 */
public class KnowledgeStore extends SQLiteOpenHelper {
    private static final String DB_NAME = "quiz_lite_knowledge.db";
    private static final int DB_VERSION = 1;
    private static final String TABLE = "knowledge";

    public static final int MAX_LIBS = 30;
    public static final int MAX_NAME_CHARS = 60;
    public static final int MAX_PACKAGES_CHARS = 600;
    /** Keep in sync with DocumentParser.MAX_OUTPUT_CHARS (pure-JDK parser). */
    public static final int MAX_CONTENT_CHARS = 8000;

    private static final String[] COLS = {
            "_id", "name", "packages", "content", "enabled", "updated_ts"
    };

    public static class Entry {
        public long id;
        public String name = "";
        public String packages = "";
        public String content = "";
        public boolean enabled = true;
        public long updatedTs;

        public String preview() {
            String s = content == null ? "" : content.replace('\n', ' ').trim();
            return s.length() > 90 ? s.substring(0, 90) + "…" : s;
        }

        public int charCount() { return content == null ? 0 : content.length(); }
    }

    public KnowledgeStore(Context context) {
        super(context.getApplicationContext(), DB_NAME, null, DB_VERSION);
    }

    @Override
    public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE " + TABLE + " ("
                + "_id INTEGER PRIMARY KEY AUTOINCREMENT, "
                + "name TEXT NOT NULL, "
                + "packages TEXT, "
                + "content TEXT, "
                + "enabled INTEGER NOT NULL DEFAULT 1, "
                + "updated_ts INTEGER NOT NULL)");
        db.execSQL("CREATE INDEX idx_knowledge_ts ON " + TABLE + " (updated_ts DESC)");
    }

    @Override
    public void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) {
        db.execSQL("DROP TABLE IF EXISTS " + TABLE);
        onCreate(db);
    }

    /** @return row id, or -1 when the library cap would be exceeded on a new insert. */
    public long upsert(Entry e) {
        SQLiteDatabase db = getWritableDatabase();
        if (e.id <= 0 && count() >= MAX_LIBS) return -1;
        ContentValues v = new ContentValues();
        v.put("name", cap(e.name, MAX_NAME_CHARS));
        v.put("packages", cap(e.packages == null ? "" : e.packages.trim(), MAX_PACKAGES_CHARS));
        v.put("content", cap(e.content, MAX_CONTENT_CHARS));
        v.put("enabled", e.enabled ? 1 : 0);
        v.put("updated_ts", System.currentTimeMillis());
        if (e.id > 0) {
            db.update(TABLE, v, "_id=?", new String[]{String.valueOf(e.id)});
            return e.id;
        }
        return db.insert(TABLE, null, v);
    }

    public List<Entry> list() {
        return query(null);
    }

    public List<Entry> listEnabled() {
        return query("enabled=1");
    }

    private List<Entry> query(String selection) {
        Cursor c = getReadableDatabase().query(
                TABLE, COLS, selection, null, null, null,
                "updated_ts DESC, _id DESC", null);
        List<Entry> out = new ArrayList<>();
        if (c == null) return out;
        try {
            while (c.moveToNext()) {
                Entry e = new Entry();
                e.id = c.getLong(0);
                e.name = str(c, 1);
                e.packages = str(c, 2);
                e.content = str(c, 3);
                e.enabled = c.getInt(4) != 0;
                e.updatedTs = c.getLong(5);
                out.add(e);
            }
        } finally {
            c.close();
        }
        return out;
    }

    public Entry get(long id) {
        Cursor c = getReadableDatabase().query(
                TABLE, COLS, "_id=?", new String[]{String.valueOf(id)},
                null, null, null, "1");
        List<Entry> rows = new ArrayList<>();
        if (c != null) {
            try {
                while (c.moveToNext()) {
                    Entry e = new Entry();
                    e.id = c.getLong(0);
                    e.name = str(c, 1);
                    e.packages = str(c, 2);
                    e.content = str(c, 3);
                    e.enabled = c.getInt(4) != 0;
                    e.updatedTs = c.getLong(5);
                    rows.add(e);
                }
            } finally { c.close(); }
        }
        return rows.isEmpty() ? null : rows.get(0);
    }

    public int count() { return countWhere(null); }

    public int enabledCount() { return countWhere("enabled=1"); }

    private int countWhere(String where) {
        Cursor c = getReadableDatabase().query(
                TABLE, new String[]{"COUNT(*)"}, where, null, null, null, null);
        int n = 0;
        try { if (c.moveToFirst()) n = c.getInt(0); } finally { c.close(); }
        return n;
    }

    public int delete(long id) {
        return getWritableDatabase().delete(TABLE, "_id=?", new String[]{String.valueOf(id)});
    }

    public int clear() {
        return getWritableDatabase().delete(TABLE, null, null);
    }

    private static String str(Cursor c, int i) {
        return c.getString(i) == null ? "" : c.getString(i);
    }

    private static String cap(String s, int max) {
        if (s == null) return "";
        return s.length() > max ? s.substring(0, max) : s;
    }
}
