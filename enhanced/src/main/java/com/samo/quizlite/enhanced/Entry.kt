package com.samo.quizlite.enhanced

import io.xberg.ExtractionConfig
import io.xberg.ExtractInput
import io.xberg.ExtractInputKind
import io.xberg.Xberg
import java.io.File

/**
 * The ONLY contract between QuizLite and the on-demand parser APK.
 *
 * The host calls this by reflection:
 *   Class.forName("com.samo.quizlite.enhanced.Entry", true, dexClassLoader)
 *       .getMethod("parse", String::class.java, ByteArray::class.java)
 *       .invoke(null, fileName, bytes) as String
 *
 * No shared module, no interface on the host classpath. The result envelope
 * is read reflectively so a minor xberg field/type change cannot break the
 * APK build; only the top-level extract() call is compile-time bound.
 */
object Entry {

    /** Tolerate Kotlin property naming differences across xberg releases. */
    private fun prop(any: Any, vararg names: String): Any? {
        for (n in names) {
            for (m in any.javaClass.methods) {
                if (m.name == n && m.parameterCount == 0) {
                    try { return m.invoke(any) } catch (_: Throwable) { }
                }
            }
        }
        return null
    }

    private fun textOf(v: Any?): String = when (v) {
        null -> ""
        is String -> v
        else -> v.toString()
    }

    @JvmStatic
    fun parse(fileName: String, bytes: ByteArray): String {
        require(bytes.isNotEmpty()) { "empty input" }

        // Xberg's Android binding takes a URI. Write to a temp file and pass a
        // file:// path; URL/crawl inputs are deliberately never used, so the
        // parser opens no network surface at all.
        val ext = fileName.substringAfterLast('.', "bin")
        val tmp = File.createTempFile("ql_", ".$ext").apply {
            writeBytes(bytes)
            deleteOnExit()
        }
        return try {
            val output = Xberg.extract(
                ExtractInput(kind = ExtractInputKind.URI, uri = tmp.toURI().toString()),
                ExtractionConfig()
            )
            val results = prop(output, "results", "getResults") as? Iterable<*>
            val doc = results?.firstOrNull()
                ?: throw IllegalStateException("xberg returned no document")

            val out = StringBuilder(textOf(prop(doc, "content", "text", "getContent")))

            // Tables are the whole point of "enhanced" parsing. Walk them
            // reflectively and flatten to plain rows so RagChunker / moonseek
            // can index the cells exactly like any other text.
            val tables = prop(doc, "tables", "getTables") as? Iterable<*>
            for (t in tables.orEmpty()) {
                if (t == null) continue
                val rows = prop(t, "rows", "getRows") as? Iterable<*>
                if (rows != null) {
                    for (r in rows) {
                        if (r == null) continue
                        val cells = prop(r, "cells", "getCells") as? Iterable<*>
                        out.append('\n').append(cells.orEmpty().joinToString(" | ") { textOf(it) })
                    }
                } else {
                    out.append('\n').append(textOf(t))
                }
            }
            out.toString().trim()
        } finally {
            tmp.delete()
        }
    }
}
