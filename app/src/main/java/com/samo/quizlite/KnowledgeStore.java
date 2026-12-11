package com.samo.quizlite;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.StringReader;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.List;

/**
 * Local knowledge bases. Platform SQLite only, zero dependencies.
 *
 * Each library binds to one or more foreground package names (comma / newline / space
 * separated). A trailing dot means "prefix": "com.tencent." matches every Tencent app.
 * "*" is the global fallback; the moonseek indexer STACKS the general and specific groups.
 *
 * v0.10.1: the `content` column is now only a PREVIEW (max 8000 chars) for the
 * editor and the whole-library fallback. The untruncated text lives in an
 * app-private UTF-8 file (`kb_<id>.txt`), so a multi-megabyte enhanced-parse
 * result is no longer silently cut to the first 8000 characters before indexing.
 * `content_hash` lets the indexer skip unchanged documents.
 *
 * The API key is never stored here.
 */
public class KnowledgeStore extends SQLiteOpenHelper {
    private static final String DB_NAME = "quiz_lite_knowledge.db";
    private static final int DB_VERSION = 2;
    private static final String TABLE = "knowledge";

    /** Raised from 30: users import hundreds of documents. The list is still bounded
     *  so an accidental directory import cannot create an unbounded SQLite table. */
    public static final int MAX_LIBS = 1000;
    public static final int MAX_NAME_CHARS = 60;
    public static final int MAX_PACKAGES_CHARS = 600;
    /** Preview column cap. Full text is no longer capped; see the private file below. */
    public static final int MAX_CONTENT_CHARS = 8000;

    private static final String[] COLS = {
            "_id", "name", "packages", "content", "enabled", "updated_ts",
            "content_file", "content_chars", "content_hash"
    };

    private final Context app;

    public static class Entry {
        public long id;
        public String name = "";
        public String packages = "";
        public String content = "";        // preview, <= MAX_CONTENT_CHARS
        public boolean enabled = true;
        public long updatedTs;
        public String contentFile = "";    // private file holding the untruncated text, or ""
        public int contentChars;           // full-text length (not preview length)
        public String contentHash = "";    // sha256 of full text

        public boolean hasFullTextFile() { return contentFile != null && !contentFile.isEmpty(); }

        public String preview() {
            String s = content == null ? "" : content.replace('\n', ' ').trim();
            return s.length() > 90 ? s.substring(0, 90) + "…" : s;
        }

        public int charCount() {
            return contentChars > 0 ? contentChars : (content == null ? 0 : content.length());
        }
    }

    public KnowledgeStore(Context context) {
        super(context.getApplicationContext(), DB_NAME, null, DB_VERSION);
        this.app = context.getApplicationContext();
    }

    @Override
    public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE " + TABLE + " ("
                + "_id INTEGER PRIMARY KEY AUTOINCREMENT, "
                + "name TEXT NOT NULL, "
                + "packages TEXT, "
                + "content TEXT, "
                + "enabled INTEGER NOT NULL DEFAULT 1, "
                + "updated_ts INTEGER NOT NULL, "
                + "content_file TEXT, "
                + "content_chars INTEGER NOT NULL DEFAULT 0, "
                + "content_hash TEXT)");
        db.execSQL("CREATE INDEX idx_knowledge_ts ON " + TABLE + " (updated_ts DESC)");
    }

    @Override
    public void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) {
        if (oldVersion < 2) {
            // Additive only: never drop the table, old knowledge bases survive.
            // PRAGMA check makes this idempotent -- a partially-upgraded DB
            // from an intermediate build must not fail with
            // "duplicate column name" and brick the knowledge screen.
            java.util.Set<String> cols = new java.util.HashSet<>();
            Cursor ci = null;
            try {
                ci = db.rawQuery("PRAGMA table_info(" + TABLE + ")", null);
                int idx = ci.getColumnIndex("name");
                while (ci.moveToNext()) {
                    if (idx >= 0) cols.add(ci.getString(idx));
                }
            } catch (Throwable ignored) {
            } finally {
                if (ci != null) { try { ci.close(); } catch (Throwable ignored) {} }
            }
            if (!cols.contains("content_file"))
                db.execSQL("ALTER TABLE " + TABLE + " ADD COLUMN content_file TEXT");
            if (!cols.contains("content_chars"))
                db.execSQL("ALTER TABLE " + TABLE
                        + " ADD COLUMN content_chars INTEGER NOT NULL DEFAULT 0");
            if (!cols.contains("content_hash"))
                db.execSQL("ALTER TABLE " + TABLE + " ADD COLUMN content_hash TEXT");
            // Old rows: full text == preview, so backfill the length/hash columns.
            Cursor c = db.query(TABLE, new String[]{"_id", "content"}, null, null,
                    null, null, null);
            if (c != null) {
                try {
                    while (c.moveToNext()) {
                        String text = c.getString(1) == null ? "" : c.getString(1);
                        ContentValues v = new ContentValues();
                        v.put("content_chars", text.length());
                        v.put("content_hash", sha256(text));
                        db.update(TABLE, v, "_id=?", new String[]{String.valueOf(c.getLong(0))});
                    }
                } finally { c.close(); }
            }
        }
    }

    /**
     * Insert or update one library.
     *
     * @param fullText untruncated text to persist, or {@code null} to leave the
     *                 stored full text untouched (metadata-only edit, e.g. the
     *                 user only changed the package binding of a large document).
     * @return row id, or -1 when the library cap would be exceeded on a new insert.
     */
    public long upsert(Entry e, String fullText) {
        SQLiteDatabase db = getWritableDatabase();
        if (e.id <= 0 && count() >= MAX_LIBS) return -1;
        long id;
        db.beginTransaction();
        try {
            ContentValues meta = new ContentValues();
            meta.put("name", cap(e.name, MAX_NAME_CHARS));
            meta.put("packages", cap(e.packages == null ? "" : e.packages.trim(), MAX_PACKAGES_CHARS));
            meta.put("enabled", e.enabled ? 1 : 0);
            meta.put("updated_ts", System.currentTimeMillis());

            if (e.id > 0) {
                db.update(TABLE, meta, "_id=?", new String[]{String.valueOf(e.id)});
                id = e.id;
            } else {
                // content is NOT NULL-free, but the preview is written below in
                // the same transaction, so insert an empty placeholder first.
                meta.put("content", "");
                meta.put("content_file", "");
                meta.put("content_chars", 0);
                meta.put("content_hash", "");
                id = db.insert(TABLE, null, meta);
                if (id < 0) { db.setTransactionSuccessful(); return -1; }
            }

            if (fullText != null) {
                String text = fullText;
                String file = "";
                if (text.length() > MAX_CONTENT_CHARS) {
                    file = writeFullText(id, text);
                } else {
                    deleteFullTextFile(id);   // a previous big file is now stale
                }
                // If the private file could not be written, keep the WHOLE text
                // in the column instead of silently truncating it. Rare, but
                // losing the tail of a 20 MB document would be far worse.
                String preview = (file.isEmpty() && text.length() > MAX_CONTENT_CHARS)
                        ? text : cap(text, MAX_CONTENT_CHARS);
                ContentValues body = new ContentValues();
                body.put("content", preview);
                body.put("content_file", file);
                body.put("content_chars", text.length());
                body.put("content_hash", sha256(text));
                db.update(TABLE, body, "_id=?", new String[]{String.valueOf(id)});
            }
            db.setTransactionSuccessful();
        } finally {
            db.endTransaction();
        }
        return id;
    }

    /** Compatibility overload: treat the preview as the full text. */
    public long upsert(Entry e) { return upsert(e, e.content == null ? "" : e.content); }

    // ------------------------------------------------------------------ streaming full text

    private static final class FileMeta {
        String preview = "";
        int chars;
        String hash = "";
    }

    /** One streaming pass: SHA-256 over bytes + UTF-8 char count + 8000-char preview. */
    private static FileMeta inspect(File f) throws IOException {
        FileMeta m = new FileMeta();
        MessageDigest md;
        try { md = MessageDigest.getInstance("SHA-256"); }
        catch (Exception e) { throw new IOException("SHA-256 unavailable", e); }
        StringBuilder preview = new StringBuilder();
        int chars = 0;
        try (FileInputStream fis = new FileInputStream(f);
             java.security.DigestInputStream dis = new java.security.DigestInputStream(fis, md);
             BufferedReader r = new BufferedReader(new InputStreamReader(dis, StandardCharsets.UTF_8))) {
            String line;
            boolean first = true;
            while ((line = r.readLine()) != null) {
                if (!first) {
                    chars++;
                    if (preview.length() < MAX_CONTENT_CHARS) preview.append('\n');
                }
                first = false;
                chars += line.length();
                int room = MAX_CONTENT_CHARS - preview.length();
                if (room > 0) preview.append(line, 0, Math.min(line.length(), room));
            }
        }
        m.preview = preview.toString();
        m.chars = chars;
        StringBuilder h = new StringBuilder();
        for (byte x : md.digest()) h.append(String.format("%02x", x & 0xff));
        m.hash = h.toString();
        return m;
    }

    /**
     * Store an ALREADY-EXTRACTED full-text file without ever materialising the
     * document as a Java String. The Rust bridge writes it; here we only
     * inspect it (streaming), rename it to `kb_&lt;id&gt;.txt`, and record metadata.
     *
     * This is the path used by enhanced parsing of multi-megabyte documents.
     *
     * @param fullTextFile a private UTF-8 file; it will be MOVED (not copied)
     * @return row id, or -1 on failure
     */
    public long upsert(Entry e, File fullTextFile) {
        if (fullTextFile == null || !fullTextFile.isFile()) return upsert(e, (String) null);
        SQLiteDatabase db = getWritableDatabase();
        // 1) Metadata-only pass obtains/creates the row id without touching
        //    body columns (a large document must not be replaced by a preview).
        long id = upsert(e, (String) null);
        if (id < 0) return -1;
        try {
            FileMeta meta = inspect(fullTextFile);
            File target = fullTextFile(id);
            if (target.isFile() && !target.delete()) { /* replaced by rename below */ }
            if (!fullTextFile.renameTo(target)) {
                // Different filesystem or rename blocked: stream-copy instead.
                try (FileInputStream in = new FileInputStream(fullTextFile);
                     FileOutputStream out = new FileOutputStream(target)) {
                    byte[] buf = new byte[32768];
                    int n;
                    while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                }
            }
            if (!fullTextFile.delete() && fullTextFile.isFile()) { /* best effort */ }
            ContentValues body = new ContentValues();
            body.put("content", meta.preview);
            body.put("content_file", target.getName());
            body.put("content_chars", meta.chars);
            body.put("content_hash", meta.hash);
            db.update(TABLE, body, "_id=?", new String[]{String.valueOf(id)});
            return id;
        } catch (Throwable t) {
            android.util.Log.w("QuizLite.Kb", "streaming full-text upsert failed", t);
            return -1;
        }
    }

    public List<Entry> list() { return query(null); }

    public List<Entry> listEnabled() { return query("enabled=1"); }

    /** v0.12.21: docIds ("kb<entryId>") that retrieval is allowed to serve.
        Read fresh on every answer so a toggle takes effect immediately. */
    public static java.util.Set<String> enabledDocIds(Context c) {
        KnowledgeStore store = new KnowledgeStore(c);
        try {
            java.util.Set<String> out = new java.util.HashSet<>();
            for (Entry e : store.listEnabled()) out.add("kb" + e.id);
            return out;
        } finally {
            try { store.close(); } catch (Throwable ignored) {}
        }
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
                e.contentFile = str(c, 6);
                e.contentChars = c.getInt(7);
                e.contentHash = str(c, 8);
                if (e.contentChars == 0) e.contentChars = e.content.length();
                if (e.contentHash.isEmpty()) e.contentHash = sha256(e.content);
                out.add(e);
            }
        } finally { c.close(); }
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
                    e.contentFile = str(c, 6);
                    e.contentChars = c.getInt(7);
                    e.contentHash = str(c, 8);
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
        deleteFullTextFile(id);
        return getWritableDatabase().delete(TABLE, "_id=?", new String[]{String.valueOf(id)});
    }

    public int clear() {
        File dir = app.getFilesDir();
        File[] fs = dir.listFiles((d, n) -> n.startsWith("kb_") && n.endsWith(".txt"));
        if (fs != null) for (File f : fs) { if (!f.delete()) { /* best effort */ } }
        return getWritableDatabase().delete(TABLE, null, null);
    }

    // ------------------------------------------------------------------ full text files

    private File fullTextFile(long id) {
        return new File(app.getFilesDir(), "kb_" + id + ".txt");
    }

    private String writeFullText(long id, String text) {
        File f = fullTextFile(id);
        File tmp = new File(app.getFilesDir(), "kb_" + id + ".txt.tmp");
        try (FileOutputStream out = new FileOutputStream(tmp)) {
            out.write(text.getBytes(StandardCharsets.UTF_8));
            out.flush();
            if (f.isFile() && !f.delete()) { /* rename below will still replace */ }
            if (!tmp.renameTo(f)) {
                // Fallback: write directly to the target if rename is unavailable.
                try (FileOutputStream direct = new FileOutputStream(f)) {
                    direct.write(text.getBytes(StandardCharsets.UTF_8));
                }
                if (!tmp.delete()) { /* best effort */ }
            }
            return f.getName();
        } catch (IOException e) {
            // Never lose the data: keep the preview and let the caller know via chars.
            android.util.Log.w("QuizLite.Kb", "full text file write failed", e);
            return "";
        }
    }

    private void deleteFullTextFile(long id) {
        File f = fullTextFile(id);
        if (f.isFile() && !f.delete()) { /* best effort */ }
        File tmp = new File(app.getFilesDir(), "kb_" + id + ".txt.tmp");
        if (tmp.isFile() && !tmp.delete()) { /* best effort */ }
    }

    /**
     * Stream the UNTRUNCATED text of a library. Falls back to the preview column
     * for old rows or when the private file could not be written.
     * Caller must close the reader.
     */
    public BufferedReader openReader(Entry e) throws IOException {
        if (e != null && e.hasFullTextFile()) {
            File f = new File(app.getFilesDir(), e.contentFile);
            if (f.isFile()) {
                return new BufferedReader(new InputStreamReader(
                        new FileInputStream(f), StandardCharsets.UTF_8));
            }
        }
        return new BufferedReader(new StringReader(e == null || e.content == null ? "" : e.content));
    }

    // ------------------------------------------------------------------ helpers

    public static String sha256(String s) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            byte[] d = md.digest((s == null ? "" : s).getBytes(StandardCharsets.UTF_8));
            StringBuilder b = new StringBuilder(d.length * 2);
            for (byte x : d) b.append(String.format("%02x", x & 0xff));
            return b.toString();
        } catch (Exception e) {
            return "";   // never block an import on a digest failure
        }
    }

    private static String str(Cursor c, int i) {
        return c.getString(i) == null ? "" : c.getString(i);
    }

    private static String cap(String s, int max) {
        if (s == null) return "";
        return s.length() > max ? s.substring(0, max) : s;
    }
}
