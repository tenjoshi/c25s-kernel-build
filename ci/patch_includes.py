#!/usr/bin/env python3
"""Convert angle-bracket includes of sibling headers to quoted includes.

Some MTK/Oplus sources use #include <foo.h> for a header that sits in the
same directory (e.g. drivers/devfreq/helio-dvfsrc-ipi.c). kbuild does not
put the source directory on the include path, so the header is not found.
If the included header exists next to the source file and is not provided
by the kernel's standard include roots, rewrite it as #include "foo.h".

Usage: patch_includes.py [--dry-run] ROOT [ROOT...]
"""
import os
import re
import sys

INCLUDE = re.compile(r'^(\s*#\s*include\s*)<([^>]+)>', re.MULTILINE)

WORKSPACE = os.getcwd()
INCLUDE_ROOTS = [
    'include',
    'arch/arm64/include',
    'arch/arm64/include/generated',
    'drivers/misc/mediatek/include',
]


def walk(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != '.git']
        for fn in filenames:
            if fn.endswith(('.c', '.h')):
                yield os.path.join(dirpath, fn)


def in_kernel_headers(name):
    for r in INCLUDE_ROOTS:
        if os.path.isfile(os.path.join(WORKSPACE, r, name)):
            return True
    return False


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    dry = '--dry-run' in sys.argv
    roots = args or ['.']
    changed = []

    for root in roots:
        for path in walk(root):
            try:
                src = open(path, encoding='utf-8', errors='surrogateescape').read()
            except OSError:
                continue
            dirp = os.path.dirname(path)

            def repl(m):
                name = m.group(2)
                local = os.path.normpath(os.path.join(dirp, name))
                if not os.path.isfile(local):
                    return m.group(0)
                if in_kernel_headers(name):
                    return m.group(0)
                return m.group(1) + '"%s"' % name

            out = INCLUDE.sub(repl, src)
            if out != src:
                changed.append(path)
                if not dry:
                    open(path, 'w', encoding='utf-8',
                         errors='surrogateescape').write(out)

    print('local angle includes converted: %d' % len(changed))
    for p in changed[:60]:
        print('  inc:', p)
    if dry:
        print('(dry run: no files written)')


if __name__ == '__main__':
    main()
