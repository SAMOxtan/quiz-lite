#!/usr/bin/env python3
"""CI fallback: if the minimal xberg feature set fails to compile, switch the
bridge manifest to the known-good `no-ort-target` set and let cargo-ndk retry.

Usage: patch_fallback.py <path/to/ql-xberg-bridge/Cargo.toml>
"""
import re
import sys

path = sys.argv[1]
src = open(path, encoding='utf-8').read()
replacement = 'features = ["no-ort-target", "excel", "tokio-runtime"]'
out, n = re.subn(r'features = \[[^\]]*\]', replacement, src, count=1, flags=re.S)
if n != 1:
    print('feature list not found', file=sys.stderr)
    sys.exit(1)
open(path, 'w', encoding='utf-8').write(out)
print('fallback applied:', replacement)
