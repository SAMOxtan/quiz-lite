#!/usr/bin/env python3
"""Reproducible end-to-end probe: 知识库 -> 增强解析产出 -> moonseek -> prompt.

Runs the real Java classes (RagChunker / RagQuery / RagLabels / RagPrompt) and
the real bridge.html dispatch against the committed moonseek WasmGC binary.
No Android SDK, no Gradle, no NDK, no network required.

    python3 integration/run_pipeline.py

Exit 0 only when every stage prints its OK marker.
"""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'app/src/main/java/com/samo/quizlite')
PURE = ['RagChunker.java', 'RagQuery.java', 'RagLabels.java',
        'RagPrompt.java', 'RagHit.java']


def run(cmd, **kw):
    print('+', ' '.join(cmd), flush=True)
    return subprocess.run(cmd, cwd=ROOT, check=True, **kw)


def main():
    classes = tempfile.mkdtemp(prefix='quizlite-pipeline-')
    docs = os.path.join(classes, 'docs.json')
    queries = os.path.join(classes, 'queries.json')
    hits = os.path.join(classes, 'hits.json')

    javac = ['java', '-m', 'jdk.compiler/com.sun.tools.javac.Main']
    run(javac + ['-d', classes] + [os.path.join(SRC, f) for f in PURE])
    run(javac + ['-cp', classes, '-d', classes,
                 os.path.join(ROOT, 'integration/PipelineProbe.java')])
    run(['java', '-cp', classes, 'PipelineProbe', 'gen', docs, queries])
    run(['node', 'integration/pipeline_bridge.mjs', docs, queries, hits])
    run(['java', '-cp', classes, 'PipelineProbe', 'verify', hits])
    print('PIPELINE_OK: knowledge -> parse -> moonseek -> prompt verified')
    return 0


if __name__ == '__main__':
    sys.exit(main())
