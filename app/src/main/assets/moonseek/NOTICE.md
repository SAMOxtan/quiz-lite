# moonseek WasmGC engine

This directory bundles a pre-built WasmGC engine so `./gradlew assembleDebug`
works offline and without a MoonBit toolchain.

- **Project**: [NaIWaniubi/moonseek](https://github.com/NaIWaniubi/moonseek)
- **Pinned commit**: `857aeaf9a5fa2918abbd3fe9763a0cce82761022` (2026-11-15)
- **Version**: `0.17.5`
- **License**: Apache-2.0 (see `LICENSE` in this directory)
- **Source of `web.wasm`**: `demo/web.wasm` at the pinned commit, produced by

  ```sh
  moon check --target wasm-gc --deny-warn
  moon build --target wasm-gc --release
  cp _build/wasm-gc/release/build/web/web.wasm demo/web.wasm
  ```

  The engine is `web/api.mbt` from that repository, compiled with
  `use-js-builtin-string` for the wasm-gc target. Its exported ABI is frozen:
  `ms_init / ms_add / ms_set_facets / ms_search_faceted_fields / ms_get /
  ms_save_b64 / ms_load_b64 / ms_count / ms_terms / ms_delete`.

- **`bridge.html`** is QuizLite's own thin host: it receives the exact wasm
  bytes over `JavascriptInterface` (file:// pages cannot `fetch()` sibling
  assets), instantiates with
  `WebAssembly.instantiate(bytes, {}, { builtins: ['js-string'], importedStringConstants: '_' })`,
  restores the persisted MSK3 snapshot, and marshals JSON commands.

## Runtime requirement

WasmGC + JS String Builtins must be available in the system WebView
(Chromium 119+ / Firefox 120+ / Safari 18.2+ equivalents). `bridge.html`
reports a fatal error through `MSHost.onFatal()` otherwise, and QuizLite
surfaces it on the answer card instead of silently dropping retrieval.

## Rebuilding

`moonbit/smoke.mjs` is the CI gate: it verifies every `ms_*` symbol used by
the bridge, Chinese BM25 ranking, per-app facet filtering and the snapshot
round-trip. The `engine` job of `.github/workflows/build.yml` rebuilds from
the pinned source and replaces this `web.wasm`; if that toolchain step is
unavailable, the committed binary is used and the smoke test still runs.
