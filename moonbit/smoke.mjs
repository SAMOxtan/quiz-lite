/*
 * QuizLite CI gate for the moonseek WasmGC engine.
 *
 * Verifies three things before the APK job is allowed to run:
 *   1. the wasm module instantiates with WasmGC + js-string builtins;
 *   2. every ms_* symbol that bridge.html calls actually exists in the ABI;
 *   3. Chinese BM25, per-app facet filtering and MSK3 snapshot round-trip work.
 *
 * Usage: node moonbit/smoke.mjs <path-to-web.wasm> [path-to-bridge.html]
 */
import fs from 'node:fs';
import path from 'node:path';

const wasmPath = process.argv[2] || 'app/src/main/assets/moonseek/web.wasm';
const bridgePath = process.argv[3] || 'app/src/main/assets/moonseek/bridge.html';

function assert(cond, msg) {
  if (!cond) { console.error('FAIL:', msg); process.exit(1); }
}

const bytes = fs.readFileSync(wasmPath);
console.log('wasm:', wasmPath, bytes.length, 'bytes');

let api;
try {
  const { instance } = await WebAssembly.instantiate(bytes, {}, {
    builtins: ['js-string'],
    importedStringConstants: '_',
  });
  api = instance.exports;
} catch (e) {
  console.error('FAIL: WasmGC instantiate:', String(e));
  process.exit(1);
}

// 1. ABI contract between bridge.html and the engine.
const bridge = fs.readFileSync(bridgePath, 'utf8');
// Collect every ms_* symbol the bridge mentions (ex.ms_x, api.ms_x,
// need().ms_x, and the documented ABI list) and require it to be exported.
const used = new Set([...bridge.matchAll(/\bms_[a-z0-9_]+\b/g)].map(m => m[0]));
assert(used.size >= 8, 'bridge.html references too few ms_* exports (parse problem?)');
for (const name of used) {
  assert(typeof api[name] === 'function', `missing wasm export: ${name}`);
}
console.log('ABI symbols verified:', [...used].sort().join(', '));

// 2. Engine behaviour.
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

// 3. Snapshot: the same byte format loads in native and wasm-gc builds.
const b64 = api.ms_save_b64();
assert(b64.length > 32, 'ms_save_b64 returned an empty snapshot');
api.ms_init();
assert(api.ms_count() === 0, 'ms_init did not clear the index');
assert(api.ms_load_b64(b64) === '', 'ms_load_b64 failed');
assert(api.ms_count() === 3, 'snapshot did not restore all documents');
const after = JSON.parse(api.ms_search('实践', 5));
assert(after.length > 0, 'search after snapshot restore returned nothing');
console.log('Snapshot round-trip:', b64.length, 'b64 chars, restored', api.ms_count(), 'docs');

// 4. Query syntax safety: terms are quoted by RagQuery, so brackets and
//    punctuation must never change the meaning of the query.
assert(typeof api.ms_search('"实践" OR "真理"', 5) === 'string', 'OR query syntax rejected');

console.log('OK: moonseek WasmGC engine smoke passed');
