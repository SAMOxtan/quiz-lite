#!/usr/bin/env python3
"""Extract THIS version's changelog block from the top of README.md.

Used by .github/workflows/tag-release.yml when it creates an immutable
Release. Keeping the parser in a real file (instead of an inline heredoc in
the workflow) keeps the shell script parseable by actionlint and makes the
behaviour testable locally: python3 tools/release_notes.py README.md out.md

README convention: the newest version starts with a blockquote line
`> **vX.Y.Z ...` and every following line of that block is also a `>` line.
The block ends at the next `> **v...` header or the first non-quote line.
"""
import re
import sys


def extract(readme_path):
    buf, started = [], False
    with open(readme_path, encoding="utf-8") as f:
        for line in f.read().splitlines():
            if re.match(r"^> \*\*v\d", line):
                if started:
                    break
                started = True
                buf.append(line[2:] if line.startswith("> ") else line[1:])
                continue
            if not started:
                continue
            if not line.startswith(">"):
                break
            s = line[1:].lstrip()
            buf.append("" if s == "" else s)
    while buf and buf[-1] == "":
        buf.pop()
    return "\n".join(buf) + "\n"


def main():
    if len(sys.argv) != 3:
        print("usage: release_notes.py README.md OUT.md", file=sys.stderr)
        return 2
    text = extract(sys.argv[1])
    if not text.strip():
        print("no version block found in README.md", file=sys.stderr)
        return 1
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        f.write(text)
    print("RELEASE_NOTES_OK %d chars" % len(text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
