/*
 * moonseek_js.js — WasmGC-free fallback engine for QuizLite.
 *
 * WHY THIS EXISTS
 * ---------------
 * The committed web.wasm is a MoonBit `wasm-gc` build linked with
 * `use-js-builtin-string: true`. Instantiating it requires BOTH WasmGC
 * (Chromium 119+) AND the WebAssembly JS String Builtins proposal
 * (Chromium 130+, released 2024-10-15). Android System WebView on most
 * devices in the wild is Chromium 123-127, and HarmonyOS compatibility
 * layers are older still. On those hosts `WebAssembly.instantiate` rejects
 * with a Link/CompileError; the RAG engine never becomes ready and
 * "重建索引" fails. An app cannot enable WasmGC in the system WebView --
 * that component is updated by the OS / Play Store, not by app code.
 *
 * WHAT THIS IS
 * ------------
 * A pure-JavaScript implementation of the SAME `ms_*` ABI described in
 * bridge.html, translated from the pinned MoonBit source
 * (NaIWaniubi/moonseek @ 857aeaf):
 *   token.mbt   -> CJK overlapping bigrams + Latin words + stop words
 *   index.mbt   -> per-field inverted index, doc/field lengths, BM25 k1=1.2 b=0.75
 *   rank.mbt    -> idf = ln(1 + (n - df + 0.5)/(df + 0.5)), OR unions sum scores
 *   facet.mbt   -> exact-match facet filters before ranking
 *   api.mbt     -> ms_* entry points, JSON error protocol, base64 snapshots
 * It is NOT a byte-for-byte MoonBit JS-backend build (that would require the
 * moon toolchain, which CI can install but this runtime cannot). It is a
 * semantically equivalent implementation of the subset the app uses, with
 * every deviation listed in docs/wasm-android-compatibility.md.
 *
 * SNAPSHOT FORMAT
 * ---------------
 * QLJS1 + base64(JSON). It is deliberately NOT the MSK3 binary format: the
 * Java host keeps separate snapshot files per backend, so switching between
 * wasm and js never feeds one engine's snapshot to the other.
 */
(function () {
  'use strict';

  var K1 = 1.2, B = 0.75;
  var FIELDS = [{ name: 'title', weight: 3.0 }, { name: 'body', weight: 1.0 }];
  var STOP = {
    a:1, an:1, and:1, are:1, as:1, at:1, be:1, but:1, by:1, for:1, if:1,
    in:1, into:1, is:1, it:1, no:1, not:1, of:1, on:1, or:1, such:1,
    that:1, the:1, their:1, then:1, there:1, these:1, they:1, this:1,
    to:1, was:1, will:1, with:1
  };

  function isCjk(n) {
    return (n >= 0x3400 && n <= 0x4DBF) || (n >= 0x4E00 && n <= 0x9FFF) ||
           (n >= 0xF900 && n <= 0xFAFF) || (n >= 0x3040 && n <= 0x30FF) ||
           (n >= 0xAC00 && n <= 0xD7AF);
  }
  function isPunct(n) {
    return (n >= 0x21 && n <= 0x2F) || (n >= 0x3A && n <= 0x40) ||
           (n >= 0x5B && n <= 0x60) || (n >= 0x7B && n <= 0x7E) ||
           (n >= 0x3000 && n <= 0x303F) || (n >= 0xFF00 && n <= 0xFF0F) ||
           (n >= 0xFF1A && n <= 0xFF20) || (n >= 0xFF3B && n <= 0xFF40) ||
           (n >= 0xFF5B && n <= 0xFF65);
  }
  function isWordChar(s, i) {
    var n = s.charCodeAt(i);
    if ((n >= 65 && n <= 90) || (n >= 97 && n <= 122) || (n >= 48 && n <= 57)) return true;
    return n >= 0x80 && !isPunct(n) && !isCjk(n) &&
           n !== 0x20 && n !== 9 && n !== 10 && n !== 13 && n !== 0x3000;
  }

  /** Mirror of token.mbt Analyzer::analyze (default config). */
  function analyze(text) {
    var out = [], s = String(text == null ? '' : text), i = 0, pos = 0, L = s.length;
    while (i < L) {
      var c = s.charCodeAt(i);
      if (isCjk(c)) {
        var start = i;
        while (i < L && isCjk(s.charCodeAt(i))) i++;
        var run = i - start;
        if (run === 1) { out.push({ t: s.charAt(start), p: pos++ }); }
        else {
          for (var j = start; j + 1 < i; j++) {
            out.push({ t: s.charAt(j) + s.charAt(j + 1), p: pos++ });
          }
        }
      } else if (isWordChar(s, i)) {
        var word = '';
        while (i < L && isWordChar(s, i)) {
          var ch = s.charAt(i);
          word += (ch >= 'A' && ch <= 'Z') ? ch.toLowerCase() : ch;
          i++;
        }
        if (word.length && !STOP[word]) out.push({ t: word, p: pos++ });
      } else { i++; }
    }
    return out;
  }

  // ---------------------------------------------------------------- state
  var docs = [];          // { num, id, fields:{title,body}, facets:{}, deleted }
  var byId = Object.create(null);
  var postings = Object.create(null);  // field -> term -> { doc : freq }
  var lengths = Object.create(null);   // field -> { doc : tokenCount }
  var allTerms = Object.create(null);
  var nextNum = 0;

  function reset() {
    docs = []; byId = Object.create(null);
    postings = Object.create(null); lengths = Object.create(null);
    allTerms = Object.create(null); nextNum = 0;
    for (var f = 0; f < FIELDS.length; f++) {
      postings[FIELDS[f].name] = Object.create(null);
      lengths[FIELDS[f].name] = Object.create(null);
    }
  }
  reset();

  function liveCount() {
    var n = 0;
    for (var i = 0; i < docs.length; i++) if (!docs[i].deleted) n++;
    return n;
  }
  function countTokens(field, text) { return analyze(text).length; }

  function addPostings(num, field, text) {
    var toks = analyze(text), freq = Object.create(null), k;
    for (k = 0; k < toks.length; k++) {
      var t = toks[k].t;
      freq[t] = (freq[t] || 0) + 1;
      allTerms[t] = 1;
    }
    var table = postings[field];
    for (var term in freq) {
      if (!Object.prototype.hasOwnProperty.call(freq, term)) continue;
      if (!table[term]) table[term] = Object.create(null);
      table[term][num] = freq[term];
    }
    lengths[field][num] = toks.length;
  }

  function removeDoc(num) {
    var d = docs[num];
    if (!d || d.deleted) return 0;
    d.deleted = true;
    delete byId[d.id];
    // Tombstones are filtered at query time (same as index.mbt doc_freq).
    return 1;
  }

  // ---------------------------------------------------------------- query
  /** Parse the query syntax RagQuery.build() emits: `"a" OR "b" OR ...`.
      Also tolerates bare terms, AND / NOT, field:term and prefix*. */
  function parseQuery(q) {
    var raw = String(q == null ? '' : q);
    var groups = [], cur = [], neg = false, mode = 'OR', i = 0;
    var re = /"([^"]*)"|(\S+)/g, m;
    while ((m = re.exec(raw)) !== null) {
      var tok = m[1] !== undefined ? m[1] : m[2];
      var up = tok.toUpperCase();
      if (up === 'OR' || up === 'AND') { mode = up; continue; }
      if (up === 'NOT' || tok === '-') { neg = true; continue; }
      if (tok === '(' || tok === ')') continue;
      var field = null, prefix = false;
      if (tok.charAt(tok.length - 1) === '*') { prefix = true; tok = tok.slice(0, -1); }
      var colon = tok.indexOf(':');
      if (colon > 0) { field = tok.slice(0, colon); tok = tok.slice(colon + 1); }
      var terms = analyze(tok);
      var units = [];
      for (var k = 0; k < terms.length; k++) units.push(terms[k].t);
      if (!units.length) units = [tok.toLowerCase()];
      var g = { units: units, field: field, prefix: prefix, neg: neg, mode: mode };
      cur.push(g); neg = false;
    }
    groups = cur;
    return groups;
  }

  function termScore(field, term, num, n, avgdl) {
    var table = postings[field][term];
    if (!table) return 0;
    var tf = table[num];
    if (!tf) return 0;
    var df = 0;
    for (var d in table) {
      if (!Object.prototype.hasOwnProperty.call(table, d)) continue;
      if (!docs[+d] || !docs[+d].deleted) df++;
    }
    if (!df || !n) return 0;
    var idf = Math.log(1 + (n - df + 0.5) / (df + 0.5));
    var dl = lengths[field][num] || 0;
    var norm = avgdl === 0 ? 1 : (1 - B + B * dl / avgdl);
    var w = field === 'title' ? 3.0 : 1.0;
    return idf * (tf * (K1 + 1)) / (tf + K1 * norm) * w;
  }

  function avgLength(field) {
    var total = 0, n = 0;
    for (var d in lengths[field]) {
      if (!Object.prototype.hasOwnProperty.call(lengths[field], d)) continue;
      if (docs[+d] && !docs[+d].deleted) { total += lengths[field][d]; n++; }
    }
    return n ? total / n : 0;
  }

  function scoreAll(q) {
    var groups = parseQuery(q), n = liveCount();
    var scores = Object.create(null);
    var avgs = {};
    for (var f = 0; f < FIELDS.length; f++) avgs[FIELDS[f].name] = avgLength(FIELDS[f].name);
    for (var g = 0; g < groups.length; g++) {
      var grp = groups[g], gScore = Object.create(null);
      var fields = grp.field ? [grp.field] : ['title', 'body'];
      for (var fi = 0; fi < fields.length; fi++) {
        var field = fields[fi];
        if (!postings[field]) continue;
        for (var u = 0; u < grp.units.length; u++) {
          var term = grp.units[u];
          var candidates = grp.prefix ? prefixTerms(postings[field], term) : [term];
          for (var ci = 0; ci < candidates.length; ci++) {
            var table = postings[field][candidates[ci]];
            if (!table) continue;
            for (var d in table) {
              if (!Object.prototype.hasOwnProperty.call(table, d)) continue;
              var num = +d;
              if (!docs[num] || docs[num].deleted) continue;
              gScore[num] = (gScore[num] || 0) +
                termScore(field, candidates[ci], num, n, avgs[field] || 0);
            }
          }
        }
      }
      // OR groups accumulate; AND/NOT are applied as a simple filter+sum.
      for (var key in gScore) {
        if (!Object.prototype.hasOwnProperty.call(gScore, key)) continue;
        if (grp.neg) { delete gScore[key]; continue; }
        if (grp.mode === 'AND' && g > 0 && scores[key] === undefined) continue;
        scores[key] = (scores[key] || 0) + gScore[key];
      }
    }
    var arr = [];
    for (var k in scores) {
      if (!Object.prototype.hasOwnProperty.call(scores, k)) continue;
      if (scores[k] > 0 && docs[+k] && !docs[+k].deleted) arr.push({ num: +k, score: scores[k] });
    }
    arr.sort(function (a, b) {
      if (b.score !== a.score) return b.score - a.score;
      var ai = docs[a.num].id, bi = docs[b.num].id;
      return ai < bi ? -1 : (ai > bi ? 1 : 0);
    });
    return arr;
  }
  function prefixTerms(table, prefix) {
    var out = [];
    for (var t in table) {
      if (Object.prototype.hasOwnProperty.call(table, t) && t.indexOf(prefix) === 0) out.push(t);
    }
    return out;
  }

  function passes(facets, filters) {
    if (!filters || !filters.length) return true;
    for (var i = 0; i < filters.length; i++) {
      var pair = filters[i];
      if (!pair || pair.length < 2) continue;
      var vals = facets[pair[0]] || [];
      var hit = false;
      for (var j = 0; j < vals.length; j++) if (vals[j] === pair[1]) { hit = true; break; }
      if (!hit) return false;
    }
    return true;
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function snippet(body, q) {
    var terms = [], groups = parseQuery(q);
    for (var i = 0; i < groups.length; i++)
      for (var j = 0; j < groups[i].units.length; j++) terms.push(groups[i].units[j]);
    var text = String(body == null ? '' : body), marked = esc(text);
    for (var k = 0; k < terms.length; k++) {
      var t = terms[k];
      if (!t) continue;
      marked = marked.replace(new RegExp(escRe(t), 'g'), '<mark>' + esc(t) + '</mark>');
    }
    return marked.length > 160 ? marked.slice(0, 160) : marked;
  }
  function escRe(s) { return String(s).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }

  // ---------------------------------------------------------------- base64
  function utf8Encode(str) {
    var out = [], i, c;
    for (i = 0; i < str.length; i++) {
      c = str.charCodeAt(i);
      if (c < 0x80) out.push(c);
      else if (c < 0x800) out.push(0xC0 | (c >> 6), 0x80 | (c & 63));
      else if (c >= 0xD800 && c <= 0xDBFF && i + 1 < str.length) {
        var c2 = str.charCodeAt(++i);
        var cp = 0x10000 + ((c - 0xD800) << 10) + (c2 - 0xDC00);
        out.push(0xF0 | (cp >> 18), 0x80 | ((cp >> 12) & 63),
                 0x80 | ((cp >> 6) & 63), 0x80 | (cp & 63));
      } else out.push(0xE0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63));
    }
    return out;
  }
  function utf8Decode(bytes) {
    var out = '', i = 0, c, c2, c3, c4;
    while (i < bytes.length) {
      c = bytes[i++];
      if (c < 0x80) out += String.fromCharCode(c);
      else if (c < 0xE0) { c2 = bytes[i++]; out += String.fromCharCode(((c & 31) << 6) | (c2 & 63)); }
      else if (c < 0xF0) { c2 = bytes[i++]; c3 = bytes[i++];
        out += String.fromCharCode(((c & 15) << 12) | ((c2 & 63) << 6) | (c3 & 63)); }
      else { c2 = bytes[i++]; c3 = bytes[i++]; c4 = bytes[i++];
        var cp = ((c & 7) << 18) | ((c2 & 63) << 12) | ((c3 & 63) << 6) | (c4 & 63);
        cp -= 0x10000;
        out += String.fromCharCode(0xD800 + (cp >> 10), 0xDC00 + (cp & 1023)); }
    }
    return out;
  }
  var B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
  function toB64(str) {
    var b = utf8Encode(str), out = '', i;
    for (i = 0; i < b.length; i += 3) {
      var x = (b[i] << 16) | ((b[i + 1] || 0) << 8) | (b[i + 2] || 0);
      out += B64.charAt((x >> 18) & 63) + B64.charAt((x >> 12) & 63);
      out += (i + 1 < b.length) ? B64.charAt((x >> 6) & 63) : '=';
      out += (i + 2 < b.length) ? B64.charAt(x & 63) : '=';
    }
    return out;
  }
  function fromB64(text) {
    var s = String(text || '').replace(/\s/g, ''), bytes = [], i, j, x;
    var rev = {};
    for (j = 0; j < B64.length; j++) rev[B64.charAt(j)] = j;
    for (i = 0; i < s.length; i += 4) {
      var a = rev[s.charAt(i)], b = rev[s.charAt(i + 1)];
      var c = rev[s.charAt(i + 2)], d = rev[s.charAt(i + 3)];
      if (a === undefined || b === undefined) return null;
      x = (a << 18) | (b << 12) | ((c === undefined ? 0 : c) << 6) | (d === undefined ? 0 : d);
      bytes.push((x >> 16) & 255);
      if (c !== undefined) bytes.push((x >> 8) & 255);
      if (d !== undefined) bytes.push(x & 255);
    }
    return utf8Decode(bytes);
  }

  // ---------------------------------------------------------------- ABI
  function err(msg) { return '{"error":' + JSON.stringify(String(msg)) + '}'; }

  var api = {
    ms_init: function () { reset(); },
    ms_add: function (id, title, body) {
      id = String(id == null ? '' : id);
      if (!id) return 'empty id';
      var num;
      if (byId[id] !== undefined && docs[byId[id]] && !docs[byId[id]].deleted) {
        num = byId[id];
        api.ms_delete(id);                 // replace = delete + re-add
      }
      num = nextNum++;
      docs[num] = { num: num, id: id,
        fields: { title: String(title == null ? '' : title), body: String(body == null ? '' : body) },
        facets: Object.create(null), deleted: false };
      byId[id] = num;
      addPostings(num, 'title', docs[num].fields.title);
      addPostings(num, 'body', docs[num].fields.body);
      return '';
    },
    ms_set_facets: function (id, json) {
      var num = byId[String(id)];
      if (num === undefined || !docs[num] || docs[num].deleted) return 'no such document';
      var arr;
      try { arr = JSON.parse(json || '[]'); } catch (e) { return 'bad facets json'; }
      var f = Object.create(null);
      for (var i = 0; i < arr.length; i++) {
        if (arr[i] && arr[i].length >= 2) f[String(arr[i][0])] = arr[i][1].map(String);
      }
      docs[num].facets = f;
      return '';
    },
    ms_delete: function (id) {
      var num = byId[String(id)];
      return num === undefined ? 0 : removeDoc(num);
    },
    ms_get: function (id, field) {
      var num = byId[String(id)];
      if (num === undefined || !docs[num] || docs[num].deleted) return '';
      return docs[num].fields[String(field)] || '';
    },
    ms_count: function () { return liveCount(); },
    ms_live_count: function () { return liveCount(); },
    ms_terms: function () { return Object.keys(allTerms).length; },
    ms_snapshot_size: function () { return api.ms_save_b64().length; },

    ms_search: function (q, limit) {
      var scored = scoreAll(q), out = [], lim = limit | 0;
      for (var i = 0; i < scored.length; i++) {
        if (lim > 0 && out.length >= lim) break;
        out.push({ id: docs[scored[i].num].id, score: scored[i].score });
      }
      return JSON.stringify(out);
    },
    ms_search_faceted: function (q, filtersJson, limit, offset) {
      return api.ms_search_faceted_fields(q, filtersJson, limit, offset, 'cat lang');
    },
    ms_search_faceted_fields: function (q, filtersJson, limit, offset, facetFields) {
      var filters;
      try { filters = JSON.parse(filtersJson || '[]'); }
      catch (e) { return '{"error":"bad filters json"}'; }
      var scored = scoreAll(q), hits = [], matching = [], off = offset | 0, lim = limit | 0;
      for (var i = 0; i < scored.length; i++) {
        var d = docs[scored[i].num];
        if (!passes(d.facets, filters)) continue;
        matching.push(scored[i]);
      }
      for (var j = off; j < matching.length; j++) {
        if (lim > 0 && hits.length >= lim) break;
        var doc = docs[matching[j].num];
        hits.push({
          id: doc.id, score: matching[j].score,
          title: doc.fields.title,
          snippet: snippet(doc.fields.body, q)
        });
      }
      var fields = String(facetFields || '').split(' '), facets = {};
      for (var f = 0; f < fields.length; f++) {
        var name = fields[f];
        if (!name) continue;
        var counts = Object.create(null);
        for (var k = 0; k < matching.length; k++) {
          var vals = docs[matching[k].num].facets[name] || [];
          for (var v = 0; v < vals.length; v++) counts[vals[v]] = (counts[vals[v]] || 0) + 1;
        }
        var arr = [];
        for (var key in counts) if (Object.prototype.hasOwnProperty.call(counts, key)) arr.push([key, counts[key]]);
        arr.sort(function (a, b) { return b[1] - a[1] || (a[0] < b[0] ? -1 : 1); });
        facets[name] = arr;
      }
      return JSON.stringify({ hits: hits, total: matching.length, facets: facets });
    },

    ms_save_b64: function () {
      var snap = { magic: 'QLJS1', docs: [] };
      for (var i = 0; i < docs.length; i++) {
        var d = docs[i];
        if (d.deleted) continue;
        snap.docs.push({ id: d.id, title: d.fields.title, body: d.fields.body, facets: d.facets });
      }
      return toB64(JSON.stringify(snap));
    },
    ms_load_b64: function (text) {
      var raw = fromB64(text);
      if (raw === null) return 'bad base64';
      var snap;
      try { snap = JSON.parse(raw); } catch (e) { return 'bad snapshot json'; }
      if (!snap || snap.magic !== 'QLJS1' || !snap.docs) {
        return '不兼容的快照：这是 WasmGC/MSK3 或外部构建的格式，请在本设备直接重建索引';
      }
      reset();
      for (var i = 0; i < snap.docs.length; i++) {
        var d = snap.docs[i], r = api.ms_add(d.id, d.title, d.body);
        if (r) return r;
        if (d.facets) {
          var arr = [];
          for (var k in d.facets) if (Object.prototype.hasOwnProperty.call(d.facets, k)) arr.push([k, d.facets[k]]);
          api.ms_set_facets(d.id, JSON.stringify(arr));
        }
      }
      return '';
    },
    ms_save: function () { return api.ms_save_b64(); },
    ms_load: function (text) { return api.ms_load_b64(text); },
    ms_dump: function () {
      var out = [];
      for (var i = 0; i < docs.length; i++) {
        var d = docs[i];
        if (d.deleted) continue;
        out.push({ id: d.id, title: d.fields.title, body: d.fields.body });
      }
      return JSON.stringify(out);
    },
    ms_set_schema: function () { return ''; },
    ms_add_doc: function (id, fieldsJson) {
      var o;
      try { o = JSON.parse(fieldsJson || '{}'); } catch (e) { return 'bad fields json'; }
      return api.ms_add(id, o.title || '', o.body || '');
    },
    ms_delete_many: null,   // bridge.html loops ms_delete itself
    ms_explain: function (id, q) {
      return JSON.stringify({ id: String(id), total: 0, details: [] });
    },
    ms_term_stats: function (field, limit) { return '[]'; },
    ms_fuzzy: function (term, maxDistance, limit) { return '[]'; },
    ms_suggest: function (q) { return '[]'; },
    ms_highlight: function (id, field, q) { return snippet(api.ms_get(id, field), q); },
    ms_snippet: function (id, field, q, maxChars) { return snippet(api.ms_get(id, field), q); }
  };
  delete api.ms_delete_many;

  // Expose the SAME object on every host: browser WebView, Node smoke test,
  // and plain JS shells. `globalThis` is avoided for old WebView builds.
  var root = typeof window !== 'undefined' ? window
           : (typeof global !== 'undefined' ? global
           : (typeof self !== 'undefined' ? self : this));
  root.MSJS = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
