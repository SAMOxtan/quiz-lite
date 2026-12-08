/*
 * End-to-end pipeline probe, engine half.
 *
 * Unlike moonbit/smoke.mjs (which calls the wasm exports directly), this
 * executes the REAL bridge.html script inside a VM with a fake MSHost, then
 * drives it through window.MS.exec() exactly the way MoonseekIndex.java does:
 *   init -> add(docs) -> save(b64) -> search(query,label,limit) -> init -> load
 * The docs and queries come from PipelineProbe.java, so this is a cross-language
 * test of the whole "knowledge base -> enhanced parse -> moonseek" data path.
 *
 * Usage: node integration/pipeline_bridge.mjs <docs.json> <queries.json> <hits.json>
 */
import fs from 'node:fs';
import vm from 'node:vm';

const [, , docsPath, queriesPath, hitsPath] = process.argv;
const root = new URL('..', import.meta.url).pathname;
const wasmPath = root + 'app/src/main/assets/moonseek/web.wasm';
const bridgePath = root + 'app/src/main/assets/moonseek/bridge.html';

const docs = JSON.parse(fs.readFileSync(docsPath, 'utf8'));
const queries = JSON.parse(fs.readFileSync(queriesPath, 'utf8'));
const wasmB64 = fs.readFileSync(wasmPath).toString('base64');

let readyResolve, readyReject;
const ready = new Promise((res, rej) => { readyResolve = res; readyReject = rej; });
const callbacks = new Map();
const logs = [];

const MSHost = {
  wasmBase64: () => wasmB64,
  snapshotBase64: () => '',
  onReady: (json) => { logs.push('onReady ' + json); readyResolve(); },
  onFatal: (msg) => { logs.push('onFatal ' + msg); readyReject(new Error(msg)); },
  onWarn: (msg) => logs.push('onWarn ' + msg),
  onResult: (cbId, json) => {
    const p = callbacks.get(cbId);
    if (p) { callbacks.delete(cbId); p(json); }
  },
};

// Extract the <script> body from bridge.html and run it verbatim.
const html = fs.readFileSync(bridgePath, 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const window = {};
const sandbox = {
  window,
  MSHost,
  WebAssembly,
  atob,
  setTimeout,
  clearTimeout,
  console,
  JSON,
  Uint8Array,
  String, Number, Boolean, Array, Object, Error, Math, Date, Promise, RegExp,
};
sandbox.window = window;
window.MSHost = MSHost;
vm.createContext(sandbox);
vm.runInContext(script, sandbox, { filename: 'bridge.html' });

await Promise.race([
  ready,
  new Promise((_, rej) => setTimeout(() => rej(new Error('boot timeout')), 15000)),
]);
console.log('BOOT OK:', logs.join(' | '));

let seq = 0;
function exec(cmd, args) {
  return new Promise((resolve) => {
    const cb = 'probe' + (++seq);
    callbacks.set(cb, (json) => {
      const r = JSON.parse(json);
      if (!r.ok) console.error('CMD FAIL', cmd, r.error);
      resolve(r);
    });
    window.MS.exec(cmd, JSON.stringify(args || {}), cb);
    setTimeout(() => {
      if (callbacks.has(cb)) { callbacks.delete(cb); resolve({ ok: false, error: 'timeout ' + cmd }); }
    }, 10000);
  });
}

const results = {};
results.init = await exec('init', {});
results.add = await exec('add', { docs: docs.docs });
console.log('ADD:', results.add.ok, 'count=', results.add.data && results.add.data.count,
            'of', docs.docs.length, 'chunks');

results.save = await exec('save', {});
const b64 = results.save.data && results.save.data.b64;
console.log('SAVE:', results.save.ok, 'b64 chars=', b64 ? b64.length : 0);

// Per-label search, mirroring MoonseekIndex.search()'s loop.
const hits = [];
const perLabel = {};
for (const c of queries.candidates) {
  const r = await exec('search', { query: queries.query, label: c.label, limit: c.limit });
  const hs = (r.data && r.data.hits) || [];
  perLabel[c.label] = hs.length;
  console.log('SEARCH', c.label, 'limit=' + c.limit, '->', hs.length, 'hits');
  for (const h of hs.slice(0, c.quota)) {
    hits.push({ id: h.id, score: h.score, source: h.source, body: h.body, label: c.label });
  }
}

// Issue #1: the unique tail marker sits AFTER char 8000 of a 12k+ document.
// If only the SQLite preview were indexed, this search would return nothing.
const tailRes = await exec('search', {
  query: queries.tailQuery, label: 'com.tencent.mm', limit: 8,
});
const tailHits = (tailRes.data && tailRes.data.hits) || [];
console.log('TAIL SEARCH (full-text tail):', tailHits.length, 'hits');
for (const h of tailHits.slice(0, 3)) {
  hits.push({ id: h.id, score: h.score, source: h.source, body: h.body,
              label: 'com.tencent.mm' });
}
const tailMarkerIndexed = tailHits.some(h => (h.body || '').includes('文末密钥ABCD'));

// Issue #5: incremental rebuild drops a changed document's chunks in ONE call.
const beforeDelete = (await exec('ping', {})).data.count;
const victimIds = docs.docs.filter(d => d.id.startsWith('kb3:')).map(d => d.id);
results.delete_many = await exec('delete_many', { ids: victimIds });
const afterDelete = (await exec('ping', {})).data.count;
console.log('DELETE_MANY:', beforeDelete, '->', afterDelete,
            'expected -' + victimIds.length, 'ok=', results.delete_many.ok);
const incrementalDeleteOk = results.delete_many.ok
    && afterDelete === beforeDelete - victimIds.length;

// Snapshot round-trip through the bridge's load command (restores everything,
// including the chunk we just deleted -- proving save/load is lossless).
results.reinit = await exec('init', {});
results.load = await exec('load', { b64 });
results.ping = await exec('ping', {});
const restored = results.ping.data && results.ping.data.count;
console.log('LOAD:', results.load.ok, 'ping count=', restored);

// Raw-ABI control: does ms_search_faceted_fields actually return `title`?
// bridge.html reads h.title for the citation; if the field is absent every
// source name degrades to "本地资料".
let rawHasTitle = null;
{
  const { instance } = await WebAssembly.instantiate(
    fs.readFileSync(wasmPath), {},
    { builtins: ['js-string'], importedStringConstants: '_' });
  const ex = instance.exports;
  ex.ms_init();
  ex.ms_add('raw:0', 'RAW TITLE', '交通费 300 元 上限');
  ex.ms_set_facets('raw:0', JSON.stringify([['pkg', ['*']]]));
  const raw = JSON.parse(ex.ms_search_faceted_fields(
    '交通费', JSON.stringify([['pkg', '*']]), 5, 0, 'pkg'));
  rawHasTitle = !!raw.hits && raw.hits.length > 0 && 'title' in raw.hits[0];
  console.log('RAW ABI hits[0] =', JSON.stringify(raw.hits && raw.hits[0]));
  console.log('RAW ABI has title field:', rawHasTitle);
}

fs.writeFileSync(hitsPath, JSON.stringify({
  hits,
  perLabel,
  snapshotChars: b64 ? b64.length : 0,
  docCount: results.add.data && results.add.data.count,
  restoredCount: restored,
  rawHasTitle,
  query: queries.query,
  commands: Object.fromEntries(Object.entries(results).map(([k, v]) => [k, v.ok])),
  tailMarkerIndexed,
  incrementalDeleteOk,
}, null, 2));

const fails = [];
if (!results.init.ok || !results.add.ok || !results.save.ok || !results.load.ok) fails.push('a bridge command failed');
if (!b64 || b64.length < 32) fails.push('snapshot empty');
if (restored !== docs.docs.length) fails.push('snapshot did not restore all ' + docs.docs.length + ' chunks');
if (hits.length === 0) fails.push('no hits across any label');
if (!tailMarkerIndexed) fails.push('full text beyond 8000 chars was NOT indexed');
if (!incrementalDeleteOk) fails.push('delete_many incremental rebuild command broken');

if (fails.length) {
  for (const f of fails) console.error('FAIL:', f);
  console.error('BRIDGE_PROBE_FAILED');
  process.exit(1);
}
console.log('BRIDGE_PROBE_OK all commands ok, hits=' + hits.length);
