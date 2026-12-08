#!/usr/bin/env python3
"""Replace lib/arm64-v8a/*.so inside the plugin APK with a slim rebuild.

Usage: swap_so.py <plugin.apk> <new_libxberg_jni.so>

The host app unzips the .so itself; no installed-APK signature or alignment
invariant applies. The published .sha256 is refreshed in the same step.
"""
import hashlib
import os
import sys
import zipfile


def main():
    apk, so = sys.argv[1], sys.argv[2]
    data = open(so, 'rb').read()
    assert data[:4] == b'\x7fELF', 'not an ELF file'
    z = zipfile.ZipFile(apk)
    infos = z.infolist()
    targets = [i.filename for i in infos
               if i.filename.startswith('lib/arm64-v8a/') and i.filename.endswith('.so')]
    assert len(targets) == 1, f'expected exactly one arm64 .so, got {targets}'
    target = targets[0]
    print(f'replacing {target}: old={len(z.read(target)):,} new={len(data):,} bytes')

    out = apk + '.swapped'
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as w:
        for i in infos:
            payload = data if i.filename == target else z.read(i.filename)
            zi = zipfile.ZipInfo(i.filename, date_time=i.date_time)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = i.external_attr
            zi.create_system = i.create_system
            w.writestr(zi, payload, compresslevel=9)
    z.close()
    os.replace(out, apk)

    h = hashlib.sha256(open(apk, 'rb').read()).hexdigest()
    with open('QuizLite-enhanced-parser.apk.sha256', 'w') as f:
        f.write(h + '  QuizLite-enhanced-parser.apk\n')
    size = os.path.getsize(apk)
    print(f'new APK: {size:,} B ({size / 1024 / 1024:.2f} MB), sha256={h}')
    print('<= 10 MB:', 'YES' if size <= 10 * 1024 * 1024 else 'NO')
    return 0


if __name__ == '__main__':
    sys.exit(main())
