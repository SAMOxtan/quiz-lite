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

## CI

`.github/workflows/build.yml` 拆成两个 job：

1. `engine` — 按 `MOONSEEK_REF` 拉取固定源码，装 MoonBit 工具链，
   `moon check --target wasm-gc` + `moon build --target wasm-gc --release`，
   产物覆盖 `web.wasm`，再跑本目录的 `smoke.mjs` 做 ABI 闸门，
   最后把 wasm 作为 artifact 上传。
2. `apk` — 下载该 artifact 放进 assets，再跑 JVM 单测、`assembleDebug`、
   Release 发布。

源码编译失败时 workflow 会发 `::warning::` 并退回仓库内已提交的预编译
`web.wasm`，但 **smoke 测试仍是硬闸门**，ABI 不匹配就一定失败。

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
