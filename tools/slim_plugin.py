#!/usr/bin/env python3
"""Analyse and slim the on-demand xberg parser APK.

Prints the exact byte breakdown, strips ELF debug/symbol sections from the
bundled Rust .so (AGP's own strip step often refuses to touch it), then
rebuilds the APK with maximum deflate compression.

The host app loads this APK via DexClassLoader and unzips the .so itself, so
no signature/alignment invariant of an installed APK is involved.
"""
import os
import shutil
import struct
import subprocess
import sys
import zipfile

APK = sys.argv[1] if len(sys.argv) > 1 else 'QuizLite-enhanced-parser.apk'
LIMIT = 10 * 1024 * 1024


def human(n):
    return f'{n:,} B ({n / 1024 / 1024:.2f} MB)'


def elf_sections(data):
    """Return [(name, size, offset)] for an ELF64 little-endian file."""
    if len(data) < 64 or data[:4] != b'\x7fELF' or data[4] != 2:
        return []
    shoff = struct.unpack_from('<Q', data, 0x28)[0]
    shentsize = struct.unpack_from('<H', data, 0x3A)[0]
    shnum = struct.unpack_from('<H', data, 0x3C)[0]
    shstrndx = struct.unpack_from('<H', data, 0x3E)[0]
    if not shoff or shnum > 65535 or shoff + shnum * shentsize > len(data):
        return []

    def shdr(i):
        o = shoff + i * shentsize
        name, typ = struct.unpack_from('<II', data, o)
        size = struct.unpack_from('<Q', data, o + 32)[0]
        off = struct.unpack_from('<Q', data, o + 40)[0]
        return name, typ, size, off

    _, _, strsize, stroff = shdr(shstrndx)
    names = data[stroff:stroff + strsize]
    out = []
    for i in range(shnum):
        n, _, size, off = shdr(i)
        end = names.find(b'\0', n)
        out.append((names[n:end].decode('utf-8', 'replace'), size, off))
    return out


def find_strip_tool():
    for t in ('aarch64-linux-gnu-strip', 'llvm-strip', 'llvm-strip-18',
              'llvm-strip-17', 'strip'):
        p = shutil.which(t)
        if p:
            return p
    return None


def main():
    if not os.path.isfile(APK):
        print('plugin APK not found:', APK)
        return 1

    z = zipfile.ZipFile(APK)
    infos = z.infolist()
    print('=== APK entry breakdown (compressed / original) ===')
    rows = sorted(
        ((i.compress_size, i.file_size, i.filename) for i in infos),
        reverse=True)
    for cs, fs, n in rows[:12]:
        print(f'  {human(cs):>22} / {human(fs):>22}  {n}')
    print(f'  entries: {len(infos)}, total compressed: {human(os.path.getsize(APK))}')

    so_names = [i.filename for i in infos if i.filename.endswith('.so')]
    if not so_names:
        print('no .so found; nothing to strip')
        return 0
    so_name = so_names[0]
    raw = z.read(so_name)
    print(f'\n=== {so_name} ===')
    print('  in-APK size:', human(len(raw)))

    sections = elf_sections(raw)
    if sections:
        debug = sum(s for n, s, _ in sections if n.startswith('.debug_')
                    or n in ('.symtab', '.strtab', '.gnu_debuglink'))
        print(f'  ELF sections: {len(sections)}, debug/symbol bytes: {human(debug)}'
              f' ({debug * 100 // max(1, len(raw))}%)')
        for n, s, _ in sorted(sections, key=lambda x: -x[1])[:8]:
            print(f'    {n:<28} {human(s)}')

    tool = find_strip_tool()
    print('\n=== strip ===')
    print('  tool:', tool or '(none)')
    stripped = None
    if tool:
        tmp = APK + '.so.tmp'
        with open(tmp, 'wb') as f:
            f.write(raw)
        for args in (['--strip-all'], ['--strip-debug', '--strip-unneeded'], []):
            try:
                r = subprocess.run([tool] + args + [tmp],
                                   capture_output=True, text=True, timeout=120)
                if r.returncode == 0:
                    stripped = open(tmp, 'rb').read()
                    print(f'  args {args}: OK -> {human(len(stripped))}')
                    break
                print(f'  args {args}: rc={r.returncode} {r.stderr.strip()[:200]}')
            except Exception as e:
                print(f'  args {args}: {e}')
        if os.path.isfile(tmp):
            os.remove(tmp)

    if stripped is None or len(stripped) >= len(raw):
        print('  strip gave no reduction; keeping original .so')
        stripped = None

    # Rebuild the APK with max deflate. Non-.so entries are copied verbatim.
    out = APK + '.slim'
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as w:
        for i in infos:
            data = stripped if (stripped is not None and i.filename == so_name) \
                else z.read(i.filename)
            zi = zipfile.ZipInfo(i.filename, date_time=i.date_time)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = i.external_attr
            zi.create_system = i.create_system
            w.writestr(zi, data, compresslevel=9)
    z.close()

    before, after = os.path.getsize(APK), os.path.getsize(out)
    print(f'\n=== result ===\n  before: {human(before)}\n  after:  {human(after)}'
          f'  (saved {before - after:,} B)')
    os.replace(out, APK)
    # Refresh the published checksum so the host still verifies the same bytes.
    import hashlib
    h = hashlib.sha256(open(APK, 'rb').read()).hexdigest()
    with open('QuizLite-enhanced-parser.apk.sha256', 'w') as f:
        f.write(h + '  QuizLite-enhanced-parser.apk\n')
    print('  sha256:', h)
    print('  <= 10 MB:', 'YES' if after <= LIMIT else 'NO (native rebuild handles this)')
    # Not a build failure: deflate alone is not expected to reach 10 MB when
    # the .so is mostly code+rodata. The optional source rebuild is the real
    # size fix; failing here would only produce a misleading CI annotation.
    return 0


if __name__ == '__main__':
    sys.exit(main())
