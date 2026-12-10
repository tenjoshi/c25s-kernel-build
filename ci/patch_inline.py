#!/usr/bin/env python3
"""Remove 'inline' from cross-TU function declarations/definitions.

The kernel tree defines 'inline' as __attribute__((always_inline)); a
function declared inline in a header but defined in another translation
unit then fails to compile at the call site with clang. Convert such
prototypes and their definitions into ordinary external functions.

Usage: patch_inline.py [--dry-run] ROOT [ROOT...]
Each ROOT is a source tree to patch (e.g. "." and "/path/vendor/oplus").
"""
import os
import re
import sys

PROTO = re.compile(
    r'^(?P<indent>[ \t]*)(?P<ext>extern[ \t]+)?inline[ \t]+'
    r'(?P<ret>[^;{}]+?)(?P<name>[A-Za-z_]\w*)[ \t]*\((?P<args>[^;{}]*)\)[ \t]*;[ \t]*$',
    re.MULTILINE,
)


def walk(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != '.git']
        for fn in filenames:
            if fn.endswith(('.c', '.h')):
                yield os.path.join(dirpath, fn)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    dry = '--dry-run' in sys.argv
    roots = args or ['.']
    names = set()
    changed = []

    for root in roots:
        for path in walk(root):
            try:
                src = open(path, encoding='utf-8', errors='surrogateescape').read()
            except OSError:
                continue

            def repl(m):
                names.add(m.group('name'))
                ext = m.group('ext') or ''
                return '%s%s%s%s(%s);' % (
                    m.group('indent'), ext, m.group('ret'),
                    m.group('name'), m.group('args'))

            out = PROTO.sub(repl, src)
            if out != src:
                changed.append((path, 'proto'))
                if not dry:
                    open(path, 'w', encoding='utf-8', errors='surrogateescape').write(out)

    print('prototypes converted: %d, function names: %d' % (len(changed), len(names)))
    for n in sorted(names):
        print('  proto:', n)

    if not names:
        return

    defs = []
    pats = {
        n: re.compile(r'^([ \t]*)inline[ \t]+([^;{}\n]*\b' + re.escape(n) + r'\s*\()',
                      re.MULTILINE)
        for n in names
    }
    for root in roots:
        for path in walk(root):
            try:
                src = open(path, encoding='utf-8', errors='surrogateescape').read()
            except OSError:
                continue
            out = src
            for n, pat in pats.items():
                out = pat.sub(lambda m: m.group(1) + m.group(2), out)
            if out != src:
                defs.append(path)
                if not dry:
                    open(path, 'w', encoding='utf-8', errors='surrogateescape').write(out)

    print('definition files changed: %d' % len(defs))
    for p in defs:
        print('  def:', p)
    if dry:
        print('(dry run: no files written)')


if __name__ == '__main__':
    main()
