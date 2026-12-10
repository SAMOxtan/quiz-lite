/*
 * CI gate for the WasmGC-free JS fallback engine (moonseek_js.js).
 *
 * Runs the SAME behavioural assertions as smoke.mjs (Chinese BM25, per-app
 * facet filtering, snapshot round-trip, OR query safety) against the JS
 * implementation, and additionally asserts it exports every ms_* symbol
 * bridge.html references. This is what makes "重建索引 works on a WebView
 * without WasmGC" an executable claim rather than a promise.
 *
 * Usage: node moonbit/smoke_js.mjs [path-to-moonseek_js.js] [path-to-bridge.html]
 */
import fs from 'node:fs';
import vm from 'node:vm';

const jsPath = process.argv[2] || 'app/src/main/assets/moonseek/moonseek_js.js';
const bridgePath = process.argv[3] || 'app/src/main/assets/moonseek/bridge.html';

function assert(cond, msg) {
  if (!cond) { console.error('FAIL:', msg); process.exit(1); }
}

const code = fs.readFileSync(jsPath, 'utf8');
const sandbox = { window: {}, console };
vm.runInNewContext(code, sandbox, { filename: jsPath });
const api = sandbox.window.MSJS;
assert(api && typeof api === 'object', 'moonseek_js.js did not expose window.MSJS');
console.log('js engine:', jsPath, code.length, 'bytes');

// 1. ABI contract: every ms_* symbol bridge.html mentions must exist.
const bridge = fs.readFileSync(bridgePath, 'utf8');
const used = new Set([...bridge.matchAll(/\bms_[a-z0-9_]+\b/g)].map(m => m[0]));
// bridge.html also documents the full upstream ABI list.
assert(used.size >= 8, 'bridge.html references too few ms_* exports');
for (const name of used) {
  assert(typeof api[name] === 'function', `missing JS engine export: ${name}`);
}
console.log('ABI symbols verified:', [...used].sort().join(', '));

// 2. Engine behaviour (identical to smoke.mjs).
api.ms_init();
assert(api.ms_add('kb1:0', '政治 · 马原', '实践是检验真理的唯一标准，认识来源于实践并指导实践。') === '', 'ms_add failed');
assert(api.ms_add('kb1:1', '政治 · 毛中特', '新民主主义革命的总路线是无产阶级领导的反帝反封建革命。') === '', 'ms_add failed');
assert(api.ms_add('kb2:0', '英语 · 词汇', 'The quick brown fox jumps over the lazy dog.') === '', 'ms_add failed');
assert(api.ms_set_facets('kb1:0', JSON.stringify([['pkg', ['com.example.quiz', '*']]])) === '', 'facet failed');
assert(api.ms_set_facets('kb2:0', JSON.stringify([['pkg', ['com.example.other', '*']]])) === '', 'facet failed');

assert(api.ms_count() === 3, `ms_count expected 3, got ${api.ms_count()}`);
assert(api.ms_terms() > 0, 'ms_terms is zero');

const zh = JSON.parse(api.ms_search('实践 真理', 5));
assert(Array.isArray(zh) && zh.length > 0 && zh[0].id === 'kb1:0',
  'Chinese BM25 did not rank the right chunk first: ' + api.ms_search('实践 真理', 5));
console.log('Chinese BM25 hit:', zh[0].id, zh[0].score.toFixed(4));

const filtered = JSON.parse(api.ms_search_faceted_fields(
  '实践', JSON.stringify([['pkg', 'com.example.quiz']]), 5, 0, 'pkg'));
assert(filtered.hits && filtered.hits.length === 1 && filtered.hits[0].id === 'kb1:0',
  'per-app facet filter did not narrow to the bound group: ' + JSON.stringify(filtered));
console.log('Facet filter hits:', filtered.hits.length);

const globalHits = JSON.parse(api.ms_search_faceted_fields(
  '实践', JSON.stringify([['pkg', '*']]), 5, 0, 'pkg'));
assert(globalHits.hits && globalHits.hits.length >= 1, 'global "*" group returned nothing');

assert(api.ms_get('kb1:0', 'body').includes('实践'), 'ms_get did not return stored text');

// 3. Snapshot round-trip (QLJS1, backend-local format).
const b64 = api.ms_save_b64();
assert(b64.length > 32, 'ms_save_b64 returned an empty snapshot');
api.ms_init();
assert(api.ms_count() === 0, 'ms_init did not clear the index');
assert(api.ms_load_b64(b64) === '', 'ms_load_b64 failed: ' + api.ms_load_b64(b64));
assert(api.ms_count() === 3, 'snapshot did not restore all documents');
const after = JSON.parse(api.ms_search('实践', 5));
assert(after.length > 0, 'search after snapshot restore returned nothing');
console.log('Snapshot round-trip:', b64.length, 'b64 chars, restored', api.ms_count(), 'docs');

// 4. Query syntax safety + cross-format rejection.
assert(typeof api.ms_search('"实践" OR "真理"', 5) === 'string', 'OR query syntax rejected');
const orHits = JSON.parse(api.ms_search('"实践" OR "真理"', 5));
assert(orHits.length > 0, 'RagQuery.build() style OR query returned nothing');
assert(api.ms_load_b64('TVNLMyBzb21lIG90aGVyIGZvcm1hdA==') !== '',
  'an MSK3 snapshot must be rejected with a clear message, not silently loaded');
console.log('OR query hits:', orHits.length, '| foreign snapshot correctly rejected');

// 5. Delete + facet survival across snapshot.
api.ms_init();
api.ms_add('a:0', 'A', '测试内容');
api.ms_set_facets('a:0', JSON.stringify([['pkg', ['*']]]));
assert(api.ms_delete('a:0') === 1, 'ms_delete failed');
assert(api.ms_count() === 0, 'deleted doc still counted');
assert(JSON.parse(api.ms_search_faceted_fields('测试', JSON.stringify([['pkg', '*']]), 5, 0, 'pkg')).hits.length === 0,
  'deleted doc still searchable');

console.log('OK: moonseek JS fallback engine smoke passed');
