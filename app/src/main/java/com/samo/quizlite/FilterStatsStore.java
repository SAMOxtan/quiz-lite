package com.samo.quizlite;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * Local-only statistics for "this same control keeps showing the same text".
 *
 * One row per (foreground package, controlKey). Each read-session increments
 * `sessions`; the first time the text differs we set `varied=1` permanently, because
 * a control whose content changes is probably real content, not chrome.
 *
 * Nothing here leaves the device; no analytics SDK. The suggestion engine itself is
 * pure JDK in ScreenFilter.advice(), so the decision rule is unit-tested in CI.
 */
public class FilterStatsStore extends SQLiteOpenHelper {
    private static final String DB_NAME = "quiz_lite_filter_stats.db";
    private static final int DB_VERSION = 1;
    private static final String T_SEEN = "node_seen";
    private static final String T_IGNORED = "ignored";

    public static final int MAX_ROWS = 600;

    public FilterStatsStore(Context context) {
        super(context.getApplicationContext(), DB_NAME, null, DB_VERSION);
    }

    @Override public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE " + T_SEEN + " ("
                + "pkg TEXT NOT NULL, "
                + "key TEXT NOT NULL, "
                + "first_text TEXT, "
                + "sessions INTEGER NOT NULL DEFAULT 0, "
                + "varied INTEGER NOT NULL DEFAULT 0, "
                + "last_ts INTEGER, "
                + "PRIMARY KEY(pkg, key))");
        db.execSQL("CREATE TABLE " + T_IGNORED + " ("
                + "combo TEXT PRIMARY KEY)");
    }

    @Override public void onUpgrade(SQLiteDatabase db, int oldV, int newV) {
        db.execSQL("DROP TABLE IF EXISTS " + T_SEEN);
        db.execSQL("DROP TABLE IF EXISTS " + T_IGNORED);
        onCreate(db);
    }

    /** Record one read-session. `keys` is already de-duplicated by ScreenFilter.sessionKeys(). */
    public void record(String pkg, Map<String, String> keys, long ts) {
        if (pkg == null) pkg = "";
        if (keys == null || keys.isEmpty()) return;
        SQLiteDatabase db = null;
        try {
            db = getWritableDatabase();
            db.beginTransaction();
            for (Map.Entry<String, String> e : keys.entrySet()) {
                String key = e.getKey();
                String label = e.getValue() == null ? "" : e.getValue();
                Cursor cur = db.query(T_SEEN, new String[]{"first_text", "sessions", "varied"},
                        "pkg=? AND key=?", new String[]{pkg, key}, null, null, null);
                try {
                    if (cur != null && cur.moveToFirst()) {
                        String first = cur.getString(0);
                        int sessions = cur.getInt(1);
                        int varied = cur.getInt(2);
                        if (first == null) first = "";
                        if (!first.equals(label)) varied = 1;
                        ContentValues cv = new ContentValues();
                        cv.put("sessions", sessions + 1);
                        cv.put("varied", varied);
                        cv.put("last_ts", ts);
                        db.update(T_SEEN, cv, "pkg=? AND key=?", new String[]{pkg, key});
                    } else {
                        ContentValues cv = new ContentValues();
                        cv.put("pkg", pkg);
                        cv.put("key", key);
                        cv.put("first_text", label);
                        cv.put("sessions", 1);
                        cv.put("varied", 0);
                        cv.put("last_ts", ts);
                        db.insert(T_SEEN, null, cv);
                    }
                } finally {
                    if (cur != null) cur.close();
                }
            }
            // Bound the table: keep the most recently seen controls.
            db.execSQL("DELETE FROM " + T_SEEN + " WHERE (pkg||'|'||key) NOT IN ("
                    + "SELECT (pkg||'|'||key) FROM " + T_SEEN
                    + " ORDER BY last_ts DESC LIMIT " + MAX_ROWS + ")");
            db.setTransactionSuccessful();
        } catch (Throwable ignored) {
            // Statistics are best-effort; a failure must never break answering.
        } finally {
            if (db != null) {
                try { if (db.inTransaction()) db.endTransaction(); } catch (Throwable ignored) {}
            }
        }
    }

    /** Candidates for advice(); filtering/short-text checks happen in ScreenFilter.advice(). */
    public List<ScreenFilter.Seen> candidates() {
        List<ScreenFilter.Seen> out = new ArrayList<>();
        SQLiteDatabase db = null;
        Cursor c = null;
        try {
            db = getReadableDatabase();
            c = db.query(T_SEEN,
                    new String[]{"pkg", "key", "first_text", "sessions", "varied", "last_ts"},
                    "sessions>=? AND varied=0",
                    new String[]{String.valueOf(ScreenFilter.SUGGEST_MIN_SESSIONS)},
                    null, null, "sessions DESC, last_ts DESC", "200");
            if (c != null) {
                while (c.moveToNext()) {
                    out.add(new ScreenFilter.Seen(c.getString(0), c.getString(1),
                            c.getString(2) == null ? "" : c.getString(2),
                            c.getInt(3), c.getInt(4) != 0, c.getLong(5)));
                }
            }
        } catch (Throwable ignored) {
        } finally {
            if (c != null) { try { c.close(); } catch (Throwable ignored) {} }
        }
        return out;
    }

    public List<String> ignoredKeys() {
        List<String> out = new ArrayList<>();
        SQLiteDatabase db = null;
        Cursor c = null;
        try {
            db = getReadableDatabase();
            c = db.query(T_IGNORED, new String[]{"combo"}, null, null, null, null, null);
            if (c != null) while (c.moveToNext()) out.add(c.getString(0));
        } catch (Throwable ignored) {
        } finally {
            if (c != null) { try { c.close(); } catch (Throwable ignored) {} }
        }
        return out;
    }

    public void ignore(String pkg, String key) {
        SQLiteDatabase db = null;
        try {
            db = getWritableDatabase();
            ContentValues cv = new ContentValues();
            cv.put("combo", ScreenFilter.ignoredKey(pkg, key));
            db.insertWithOnConflict(T_IGNORED, null, cv, SQLiteDatabase.CONFLICT_REPLACE);
        } catch (Throwable ignored) {}
    }

    /** F5: packages the user has actually read, so a typo in a "按 App"
        rule produces feedback instead of a rule that can never fire. */
    public List<String> knownPackages() {
        List<String> out = new ArrayList<>();
        SQLiteDatabase db = null;
        Cursor c = null;
        try {
            db = getReadableDatabase();
            c = db.query(T_SEEN, new String[]{"pkg"}, null, null,
                    "pkg", null, null, null);
            if (c != null) while (c.moveToNext()) out.add(c.getString(0));
        } catch (Throwable ignored) {
        } finally {
            if (c != null) { try { c.close(); } catch (Throwable ignored) {} }
        }
        return out;
    }

    public void clear() {
        SQLiteDatabase db = null;
        try {
            db = getWritableDatabase();
            db.delete(T_SEEN, null, null);
            db.delete(T_IGNORED, null, null);
        } catch (Throwable ignored) {}
    }

}
