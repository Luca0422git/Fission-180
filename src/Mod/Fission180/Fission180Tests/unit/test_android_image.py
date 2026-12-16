# SPDX-License-Identifier: LGPL-2.1-or-later
"""tools/fission180/android/app/android_image.py: what qemu_root_34.sh takes out of Google's Android
emulator image (the Android 14 root qemu_check.sh runs the APK's code on). Runs without FreeCAD and
without the 700 MB image: small disks, APEX zips and link trees made here, laid out as Android's."""

import importlib.util
import io
import os
import shutil
import struct
import sys
import tempfile
import unittest
import unittest.mock
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPO = os.path.abspath(os.path.join(ROOT, "..", "..", ".."))
TOOL = os.path.join(REPO, "tools", "fission180", "android", "app", "android_image.py")


def load_tool():
    if not os.path.isfile(TOOL):
        raise unittest.SkipTest("tools/ is not here (an installed Fission 180)")
    spec = importlib.util.spec_from_file_location("android_image", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_disk(path, partitions, super_lba=64):
    """A GPT disk with one "super" partition holding liblp metadata for `partitions`
    ([(name, bytes)]); each logical partition's data is stored in two extents, out of order."""
    meta_tables = io.BytesIO()
    entries, extents, data = [], [], io.BytesIO()
    data_start = 64 * 1024                          # bytes into the super partition
    for name, payload in partitions:
        half = (len(payload) // 2) // 512 * 512
        pieces = [payload[:half], payload[half:]]
        offsets = {}
        for i in (1, 0):                            # the second half is written first
            offsets[i] = data_start + data.tell()
            data.write(pieces[i])
        first = len(extents)
        extents += [(len(pieces[i]) // 512, 0, offsets[i] // 512, 0) for i in (0, 1)]
        entries.append(name.encode().ljust(36, b"\0") + struct.pack("<I", 0)
                       + struct.pack("<II", first, len(pieces)) + struct.pack("<I", 0))
    ext_bytes = b"".join(struct.pack("<QIQI", *e) for e in extents)
    part_bytes = b"".join(entries)
    meta_tables.write(part_bytes + ext_bytes)
    header_size = 128
    header = bytearray(header_size)
    struct.pack_into("<I", header, 0, 0x414C5030)
    struct.pack_into("<I", header, 8, header_size)
    struct.pack_into("<III", header, 80, 0, len(entries), 52)
    struct.pack_into("<III", header, 92, len(part_bytes), len(extents), 24)
    meta = bytes(header) + meta_tables.getvalue()
    geometry = bytearray(4096)
    struct.pack_into("<I", geometry, 0, 0x616C4467)
    struct.pack_into("<I", geometry, 40, 4096)
    super_part = bytearray(data_start) + data.getvalue()
    super_part[4096:8192] = geometry
    super_part[3 * 4096:3 * 4096 + len(meta)] = meta
    gpt = bytearray(super_lba * 512)
    gpt[512:520] = b"EFI PART"
    struct.pack_into("<QII", gpt, 512 + 72, 2, 2, 128)
    entry = bytearray(128)
    last = super_lba + len(super_part) // 512 - 1
    struct.pack_into("<QQ", entry, 32, super_lba, last)
    entry[56:56 + 10] = "super".encode("utf-16-le")
    vb = bytearray(128)
    struct.pack_into("<QQ", vb, 32, 34, 35)
    vb[56:56 + 12] = "vbmeta".encode("utf-16-le")
    gpt[1024:1024 + 128] = vb
    gpt[1024 + 128:1024 + 256] = entry
    with open(path, "wb") as f:
        f.write(bytes(gpt) + bytes(super_part))


class AndroidImageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="f180-android-image-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def path(self, *parts):
        return os.path.join(self.tmp, *parts)

    def test_system_partition_cut_from_super(self):
        system = bytes(range(256)) * 32             # 8 KiB, two extents of 4 KiB
        vendor = b"V" * 2048
        make_disk(self.path("system.img"), [("vendor", vendor), ("system", system)])
        self.tool.cmd_system(self.path("system.img"), self.path("system.ext4"))
        with open(self.path("system.ext4"), "rb") as f:
            self.assertEqual(f.read(), system)

    def test_disk_without_system_or_gpt_is_refused(self):
        make_disk(self.path("vendor-only.img"), [("vendor", b"V" * 2048)])
        with self.assertRaises(ValueError):
            self.tool.cmd_system(self.path("vendor-only.img"), self.path("out"))
        with open(self.path("plain.img"), "wb") as f:
            f.write(b"\0" * 4096)
        with self.assertRaises(ValueError):
            self.tool.cmd_system(self.path("plain.img"), self.path("out"))

    def apex(self, path, payload):
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("apex_manifest.pb", b"m")
            z.writestr("apex_payload.img", payload)

    def test_apex_payload_from_apex_and_capex(self):
        self.apex(self.path("a.apex"), b"payload-1")
        self.tool.cmd_apex(self.path("a.apex"), self.path("a.img"))
        with open(self.path("a.img"), "rb") as f:
            self.assertEqual(f.read(), b"payload-1")
        self.apex(self.path("inner.apex"), b"payload-2")
        with zipfile.ZipFile(self.path("b.capex"), "w") as z:
            z.write(self.path("inner.apex"), "original_apex")
        self.tool.cmd_apex(self.path("b.capex"), self.path("b.img"))
        with open(self.path("b.img"), "rb") as f:
            self.assertEqual(f.read(), b"payload-2")
        self.assertFalse(os.path.exists(self.path("b.img.apex")))   # the unpacked .apex is gone
        with zipfile.ZipFile(self.path("c.apex"), "w") as z:
            z.writestr("other", b"x")
        with self.assertRaises(ValueError):
            self.tool.cmd_apex(self.path("c.apex"), self.path("c.img"))

    @unittest.skipIf(os.name == "nt", "symbolic links")
    def test_relink_keeps_links_inside_the_root(self):
        root = self.path("root")
        os.makedirs(os.path.join(root, "system", "lib64"))
        os.makedirs(os.path.join(root, "apex", "com.android.runtime", "lib64", "bionic"))
        libc = os.path.join(root, "apex", "com.android.runtime", "lib64", "bionic", "libc.so")
        open(libc, "w").close()
        lib64 = os.path.join(root, "system", "lib64")
        os.symlink("/apex/com.android.runtime/lib64/bionic/libc.so", os.path.join(lib64, "libc.so"))
        os.symlink("libc.so", os.path.join(lib64, "libc-alias.so"))             # relative, inside
        os.symlink("/../../../etc/passwd", os.path.join(lib64, "abs-escape.so"))
        os.symlink("../../../etc/passwd", os.path.join(lib64, "rel-escape.so"))
        with unittest.mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            self.tool.cmd_relink(root)
        self.assertIn("1 absolute links made relative, 2 links out of the root removed", out.getvalue())
        self.assertEqual(os.readlink(os.path.join(lib64, "libc.so")),
                         os.path.join("..", "..", "apex", "com.android.runtime", "lib64", "bionic", "libc.so"))
        self.assertEqual(os.path.realpath(os.path.join(lib64, "libc.so")), os.path.realpath(libc))
        self.assertEqual(os.readlink(os.path.join(lib64, "libc-alias.so")), "libc.so")
        self.assertFalse(os.path.lexists(os.path.join(lib64, "abs-escape.so")))
        self.assertFalse(os.path.lexists(os.path.join(lib64, "rel-escape.so")))

    @unittest.skipIf(os.name == "nt", "a shell script stands in for llvm-readelf")
    def test_needs_follows_libraries_through_the_root(self):
        root = self.path("root")
        lib64 = os.path.join(root, "system", "lib64")
        i18n = os.path.join(root, "apex", "com.android.i18n", "lib64")
        os.makedirs(lib64)
        os.makedirs(i18n)
        needs = {os.path.join(lib64, "libandroid.so"): ["libc.so", "libicu.so"],
                 os.path.join(lib64, "libc.so"): [],
                 os.path.join(i18n, "libicu.so"): ["libc.so", "libgone.so"]}
        for lib, deps in needs.items():
            with open(lib, "w") as f:
                f.write("".join(" 0x1 (NEEDED)             Shared library: [%s]\n" % d for d in deps))
        readelf = self.path("readelf")
        with open(readelf, "w") as f:
            f.write('#!/bin/sh\ncat "$2"\n')
        os.chmod(readelf, 0o755)
        with unittest.mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            rc = self.tool.cmd_needs(root, readelf, "/apex/com.android.i18n/lib64", ["libandroid.so"])
        self.assertEqual(rc, 1)
        self.assertIn("no libgone.so", out.getvalue())
        self.assertIn("4 libraries followed from 1, 1 missing", out.getvalue())
        with unittest.mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            rc = self.tool.cmd_needs(root, readelf, "", ["libc.so"])
        self.assertEqual(rc, 0)

if __name__ == "__main__":
    sys.exit(unittest.main())
