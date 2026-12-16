# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180 on the Quest: takes files out of one of Google's Android emulator system images, for
qemu_root_34.sh (an Android C library and linker that qemu_check.sh runs the APK's code on).

  android_image.py system IMG OUT          the "system" partition of IMG written to OUT as a plain
                                           ext4 image. IMG is the emulator's system.img: a GPT disk
                                           whose "super" partition holds Android's logical
                                           partitions (liblp metadata: geometry, then a header, a
                                           partition table and an extent table)
  android_image.py apex APEX OUT           the file system inside an APEX (its apex_payload.img),
                                           from an .apex zip or a compressed .capex (a zip holding
                                           the .apex as original_apex)
  android_image.py relink ROOT             absolute symbolic links under ROOT (/apex/..., /system/...
                                           meant for the device) made relative, so they stay in ROOT
  android_image.py needs ROOT READELF LDPATH LIB...
                                           follows the NEEDED entries of LIB... (names, looked up in
                                           ROOT/system/lib64 and the LDPATH folders) through ROOT;
                                           prints each library it cannot find, exit 1 if any

The image is only read: nothing in it runs here. The same partition cut as deps/python/build.sh's
Android 10 root (qemu_root), which stays as it is.
"""
import os
import re
import shutil
import struct
import subprocess
import sys
import zipfile

LP_GEOMETRY_MAGIC = 0x616C4467
LP_HEADER_MAGIC = 0x414C5030
SECTOR = 512


def gpt_partitions(f):
    """{name: byte offset} of the GPT disk's partitions."""
    f.seek(SECTOR)
    hdr = f.read(92)
    if hdr[:8] != b"EFI PART":
        raise ValueError("not a GPT disk")
    lba, count, size = struct.unpack_from("<QII", hdr, 72)
    f.seek(lba * SECTOR)
    parts = {}
    for _ in range(count):
        e = f.read(size)
        first = struct.unpack_from("<Q", e, 32)[0]
        name = e[56:128].decode("utf-16-le").rstrip("\0")
        if name:
            parts[name] = first * SECTOR
    return parts


def logical_partition(f, super_offset, wanted):
    """[(byte offset, byte length)] of the logical partition `wanted` inside the super partition."""
    f.seek(super_offset + 4096)                 # 4 KiB reserved, then the geometry
    geometry = f.read(4096)
    if struct.unpack_from("<I", geometry, 0)[0] != LP_GEOMETRY_MAGIC:
        raise ValueError("no liblp geometry in the super partition")
    max_size = struct.unpack_from("<I", geometry, 40)[0]
    f.seek(super_offset + 3 * 4096)             # geometry and its backup, then the first metadata
    meta = f.read(max_size)
    if struct.unpack_from("<I", meta, 0)[0] != LP_HEADER_MAGIC:
        raise ValueError("no liblp metadata header")
    header_size = struct.unpack_from("<I", meta, 8)[0]
    (po, pn, ps), (eo, en, es) = struct.unpack_from("<III", meta, 80), struct.unpack_from("<III", meta, 92)
    tables = meta[header_size:]
    extents = [struct.unpack_from("<QIQI", tables, eo + i * es) for i in range(en)]
    for i in range(pn):
        e = tables[po + i * ps: po + (i + 1) * ps]
        if e[:36].rstrip(b"\0").decode("ascii", "replace") != wanted:
            continue
        first, num = struct.unpack_from("<II", e, 40)
        runs = []
        for sectors, kind, start, _ in extents[first:first + num]:
            if kind != 0:                       # 0 = linear (data on this disk); 1 = zero fill
                raise ValueError("unexpected extent kind %d" % kind)
            runs.append((super_offset + start * SECTOR, sectors * SECTOR))
        return runs
    raise ValueError("no logical partition %r" % wanted)


def cmd_system(img, out):
    with open(img, "rb") as f:
        parts = gpt_partitions(f)
        if "super" not in parts:
            raise ValueError("no super partition in %s (partitions: %s)" % (img, sorted(parts)))
        with open(out, "wb") as o:
            for offset, length in logical_partition(f, parts["super"], "system"):
                f.seek(offset)
                while length:
                    block = f.read(min(length, 1 << 24))
                    if not block:
                        raise ValueError("system.img ends inside the system partition")
                    o.write(block)
                    length -= len(block)


def cmd_apex(apex, out):
    with zipfile.ZipFile(apex) as z:
        names = z.namelist()
        if "original_apex" in names:            # .capex: the .apex is stored inside
            tmp = out + ".apex"
            with z.open("original_apex") as src, open(tmp, "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
            try:
                return cmd_apex(tmp, out)
            finally:
                os.remove(tmp)
        if "apex_payload.img" not in names:
            raise ValueError("%s has no apex_payload.img" % apex)
        with z.open("apex_payload.img") as src, open(out, "wb") as dst:
            shutil.copyfileobj(src, dst, 1 << 20)


def relative_target(root, link, target):
    """The relative link text that points from `link` (inside root) to what `target` means on the
    device (an absolute target is a device path, i.e. inside root). None when it leads out of root."""
    root = os.path.normpath(root)
    if target.startswith("/"):
        dest = os.path.normpath(os.path.join(root, target.lstrip("/")))
    else:
        dest = os.path.normpath(os.path.join(os.path.dirname(link), target))
    if dest != root and not dest.startswith(root + os.sep):
        return None
    return os.path.relpath(dest, os.path.dirname(link))


def cmd_relink(root):
    made, dropped = 0, 0
    for top, dirs, files in os.walk(root):
        for name in dirs + files:
            p = os.path.join(top, name)
            if not os.path.islink(p):
                continue
            target = os.readlink(p)
            rel = relative_target(root, p, target)
            if rel is None:                     # would point at the build machine's own files
                os.remove(p)
                dropped += 1
            elif target.startswith("/"):
                os.remove(p)
                os.symlink(rel, p)
                made += 1
    print("[Fission 180] qemu root: %d absolute links made relative, %d links out of the root removed"
          % (made, dropped))


NEEDED = re.compile(r"\(NEEDED\)\s+Shared library: \[([^\]]+)\]")


def cmd_needs(root, readelf, ldpath, libs):
    folders = [os.path.join(root, "system/lib64")] + [os.path.join(root, d.lstrip("/"))
                                                      for d in ldpath.split(":") if d]
    seen, missing, todo = set(), [], list(libs)
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        path = next((os.path.join(d, name) for d in folders if os.path.exists(os.path.join(d, name))), None)
        if path is None:
            missing.append(name)
            continue
        out = subprocess.run([readelf, "-d", path], capture_output=True, text=True).stdout
        todo.extend(NEEDED.findall(out))
    for name in sorted(missing):
        print("[Fission 180] qemu root: no %s (needed by the libraries checked)" % name)
    print("[Fission 180] qemu root: %d libraries followed from %d, %d missing"
          % (len(seen), len(libs), len(missing)))
    return 1 if missing else 0


def main(argv):
    if len(argv) == 4 and argv[1] == "system":
        cmd_system(argv[2], argv[3])
    elif len(argv) == 4 and argv[1] == "apex":
        cmd_apex(argv[2], argv[3])
    elif len(argv) == 3 and argv[1] == "relink":
        cmd_relink(argv[2])
    elif len(argv) >= 6 and argv[1] == "needs":
        return cmd_needs(argv[2], argv[3], argv[4], argv[5:])
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
