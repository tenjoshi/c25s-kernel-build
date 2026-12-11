#!/usr/bin/env python3
"""Repack a C25s boot image with a new gzip kernel.

The stock boot image stores the kernel gzipped. Replacing that section and
rebuilding the page-aligned layout keeps ramdisk/second/DTB/cmdline intact;
the bootloader on this device does not verify the legacy header id, so it is
left as-is (verified by flashing this exact method on the device).

Usage: repack_boot.py <base_boot.img> <Image> <out_boot.img>
"""
import gzip
import hashlib
import io
import struct
import sys


def u32(b, off):
    return struct.unpack_from("<I", b, off)[0]


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    base_path, image_path, out_path = sys.argv[1:4]
    b = open(base_path, "rb").read()
    if b[:8] != b"ANDROID!":
        sys.exit("base is not an Android boot image")
    page = u32(b, 36)
    header_version = u32(b, 40)
    if header_version != 2:
        sys.exit("expected boot header v2, got %d" % header_version)
    ks, rs, ss = u32(b, 8), u32(b, 16), u32(b, 24)
    dtb_size = u32(b, 1648)

    def align(n):
        return (n + page - 1) // page * page

    ko = page
    ro = ko + align(ks)
    so = ro + align(rs)
    dto = so + align(ss)
    ramdisk = b[ro:ro + rs]
    second = b[so:so + ss]
    dtb = b[dto:dto + dtb_size]
    if len(dtb) != dtb_size or dtb_size <= 0:
        sys.exit("bad dtb section")

    image = open(image_path, "rb").read()
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=6, mtime=0) as g:
        g.write(image)
    kernel_gz = buf.getvalue()

    parts = [kernel_gz, ramdisk, second, dtb]
    total = page + sum(align(len(p)) for p in parts)
    out = bytearray(total)
    out[:page] = b[:page]
    struct.pack_into("<I", out, 8, len(kernel_gz))
    off = page
    for p in parts:
        out[off:off + len(p)] = p
        off += align(len(p))
    if len(out) < len(b):
        out += b"\x00" * (len(b) - len(out))
    out = bytes(out)

    ks2 = u32(out, 8)
    ro2 = page + align(ks2)
    so2 = ro2 + align(u32(out, 16))
    dto2 = so2 + align(u32(out, 24))
    checks = [
        ("gunzip(kernel) == Image", gzip.decompress(out[page:page + ks2]) == image),
        ("ramdisk unchanged", out[ro2:ro2 + len(ramdisk)] == ramdisk),
        ("second unchanged", out[so2:so2 + len(second)] == second),
        ("dtb unchanged", out[dto2:dto2 + dtb_size] == dtb),
        ("cmdline unchanged", out[64:576] == b[64:576]),
        ("extra_cmdline unchanged", out[608:1632] == b[608:1632]),
        ("dtb_addr unchanged", out[1652:1660] == b[1652:1660]),
        ("size unchanged", len(out) == len(b)),
    ]
    for name, ok in checks:
        print("%-28s %s" % (name, "OK" if ok else "FAIL"))
    if not all(ok for _, ok in checks):
        sys.exit("verification failed")
    with open(out_path, "wb") as f:
        f.write(out)
    print("kernel (gz) bytes:", ks2)
    print("boot sha256:", hashlib.sha256(out).hexdigest())


if __name__ == "__main__":
    main()
