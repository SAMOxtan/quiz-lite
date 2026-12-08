# 本地检索层（MoonBit / moonseek）

QuizLite 的检索核心不在这个目录，也不在 Java 里。它在
`app/src/main/assets/moonseek/web.wasm`：一个纯 MoonBit 编译的 WasmGC 模块，
通过无界面的 WebView 在设备本地运行。

## 分工

| 层 | 负责 |
|---|---|
| `moonseek/web.wasm` | 免词典中文 bigram 分词、BM25(k1/b)、facet 前置过滤、排序、MSK3 快照 |
| `bridge.html` | WasmGC 实例化、JSON 命令编解码、快照恢复 |
| `MoonseekIndex.java` | WebView 宿主、命令队列、快照落盘 |
| `RagChunker / RagQuery / RagLabels / RagPrompt` | 切块、查询构造、包名标签、提示词组装（纯 Java，无检索实现） |

**没有 Java 版检索实现**：引擎不可用时 QuizLite 会明确提示并空上下文作答，
不会退回到整块资料注入。

## CI：默认不重编译引擎

`web.wasm` 已经随仓库提交，并用本目录的 `WASM_SHA256` 锁定字节。`build.yml` 是**单 job**，正常路径只有：

1. `checkout`（wasm 随源码一起来，不需要跨 job artifact）
2. 校验 `sha256sum` 与 `WASM_SHA256` 一致
3. `node moonbit/smoke.mjs` — ABI / 中文 BM25 / facet / 快照硬闸门
4. JVM 单测 → `assembleDebug` → 发 Release

**不 clone 上游、不装 MoonBit 工具链、不跑 `moon build`**。原因很实际：MoonBit 仍是 pre-1.0，全新工具链若不先 `moon update`，registry 缓存里解析不到 pin commit 依赖的 `moonbitlang/async@0.22.4`（前两轮 CI 就都卡在这里并回退）；补上 `moon update` 后可以编过，但产物既然已经可复现地锁定，每次重编仍然只是多花几十秒、多一个受上游 registry 影响的网络依赖点。

### 什么时候才需要重编

只在**升级 moonseek** 时：手动运行 workflow，勾选 `rebuild_engine`。

（刻意**不用** commit message 里的标记触发——文档里只要提到那个标记就会误触发一整轮编译，已经踩过一次。）

这时才会 clone `MOONSEEK_REF`、装工具链、`moon update` + `moon build --target wasm-gc --release`，并对新二进制**再跑一遍 smoke**。重编产物只在**那一次 run 的 APK** 里生效，不会推回仓库；要永久升级必须同时提交新的 `web.wasm` 和 `WASM_SHA256`，否则下次默认路径会因哈希不一致直接失败（这是防「换了引擎没换锁」的硬闸门）。

源码重编失败会发 `::warning::` 并把 `moon-*.log` 贴进 run summary，APK 仍用已提交的 wasm，不阻断发布。Release 说明里会记录引擎 sha256 与本次是否重编。

## 本地验证

```sh
node moonbit/smoke.mjs app/src/main/assets/moonseek/web.wasm
```

需要 Node 24+（WasmGC + `js-string` builtins）。脚本会检查 bridge 里用到的
每个 `ms_*` 导出、中文 BM25 排序、按 App facet 过滤、以及快照往返。

## 大批量资料

单文档几十 MB、资料上千份时，不要在手机上全量建索引。用 moonseek 的
**native 二进制**在电脑上建好 MSK3 快照，拷到手机，用知识库页的
「导入快照」载入——native 与 wasm-gc 共用同一份字节格式。
