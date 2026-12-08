package com.samo.quizlite.enhanced

import com.fasterxml.jackson.databind.PropertyNamingStrategies
import com.fasterxml.jackson.module.kotlin.jacksonObjectMapper
import io.xberg.ExtractionConfig
import io.xberg.ExtractInput
import io.xberg.Xberg
import kotlinx.coroutines.runBlocking
import java.io.File

/**
 * The ONLY contract between QuizLite and the on-demand parser APK.
 *
 * The host calls this by reflection:
 *   Class.forName("com.samo.quizlite.enhanced.Entry", true, dexClassLoader)
 *       .getMethod("parse", String::class.java, ByteArray::class.java)
 *       .invoke(null, fileName, bytes) as String
 *
 * xberg 1.5.5's Kotlin data classes have required constructor params and the
 * generated docs build them with Jackson instead of calling the constructor.
 * We follow that exact path, then read the result envelope reflectively so
 * field renames cannot break the plugin build.
 */
object Entry {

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

    private fun rowsOf(v: Any?): List<String> {
        val out = ArrayList<String>()
        val items = v as? Iterable<*> ?: return out
        for (item in items) out.add(textOf(item))
        return out
    }

    @JvmStatic
    fun parse(fileName: String, bytes: ByteArray): String {
        require(bytes.isNotEmpty()) { "empty input" }

        // Local file only. URL/crawl inputs are never used, so the parser opens
        // no network or SSRF surface. (The `url` object below is just config.)
        val ext = fileName.substringAfterLast('.', "bin")
        val tmp = File.createTempFile("ql_", ".$ext").apply {
            writeBytes(bytes)
            deleteOnExit()
        }
        return try {
            val mapper = jacksonObjectMapper()
                .setPropertyNamingStrategy(PropertyNamingStrategies.SNAKE_CASE)
            val inputJson = mapper.writeValueAsString(
                mapOf("kind" to "uri", "uri" to tmp.toURI().toString(),
                      "filename" to fileName)
            )
            val input: ExtractInput = mapper.readValue(inputJson, ExtractInput::class.java)
            val config: ExtractionConfig = mapper.readValue(
                "{\"url\":{\"crawl\":{\"ssrf\":{}}}}", ExtractionConfig::class.java
            )

            val output: Any = runBlocking { Xberg.extract(input, config) }
            val results = prop(output, "results", "getResults") as? Iterable<*>
            val doc = results?.firstOrNull()
                ?: throw IllegalStateException("xberg returned no document")

            val out = StringBuilder(textOf(prop(doc, "content", "text", "getContent")))

            // Tables are the whole point of "enhanced" parsing: flatten them to
            // plain rows so RagChunker / moonseek can index the cells as text.
            val tables = prop(doc, "tables", "getTables") as? Iterable<*>
            if (tables != null) {
                for (t in tables) {
                    if (t == null) continue
                    val rows = prop(t, "rows", "getRows") as? Iterable<*>
                    if (rows != null) {
                        for (r in rows) {
                            if (r == null) continue
                            val cells = rowsOf(prop(r, "cells", "getCells"))
                            out.append('\n').append(cells.joinToString(" | "))
                        }
                    } else {
                        out.append('\n').append(textOf(t))
                    }
                }
            }
            out.toString().trim()
        } finally {
            tmp.delete()
        }
    }
}
