# SPDX-License-Identifier: LGPL-2.1-or-later
"""tools/fission180/android/app/repack_apk.py: a patch release's APK is the base release's APK with
the new Fission module (docs/fission180/quest-native/apk-releases.md). The compiled manifest's
version edit, the module's layout (stage.py's rule), the install plan's new stamp, the refusals.
Runs without FreeCAD, Android's tools or the network (the whole repack only under Python 3.11,
the APK's: it compiles the module for it)."""

import importlib.util
import io
import os
import struct
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", ".."))
TOOL = os.path.join(ROOT, "tools", "fission180", "android", "app", "repack_apk.py")

ANDROID_NS = "http://schemas.android.com/apk/res/android"


def load_tool():
    if not os.path.isfile(TOOL):
        raise unittest.SkipTest("tools/ is not here (an installed Fission 180)")
    spec = importlib.util.spec_from_file_location("repack_apk", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _pool(strings, utf8):
    """A string pool chunk, written here by hand (not with the tool's own encoder)."""
    body, offsets = bytearray(), []
    for s in strings:
        offsets.append(len(body))
        if utf8:
            raw = s.encode("utf-8")
            body += bytes([len(s), len(raw)]) + raw + b"\0"
        else:
            body += struct.pack("<H", len(s)) + s.encode("utf-16-le") + b"\0\0"
    while len(body) % 4:
        body += b"\0"
    start = 28 + 4 * len(strings)
    return (struct.pack("<HHI", 1, 28, start + len(body))
            + struct.pack("<IIIII", len(strings), 0, 0x100 if utf8 else 0, start, 0)
            + struct.pack("<%dI" % len(strings), *offsets) + bytes(body))


def manifest(version_code=263510152, version_name="0.1.0-beta.4.5.0-quest", utf8=False):
    """A compiled AndroidManifest.xml: <manifest android:versionCode android:versionName package>
    then an <application> element, the way aapt2 writes them (attribute names first in the pool,
    with their resource ids in the resource map)."""
    strings = ["versionCode", "versionName", "package", "manifest", "application", ANDROID_NS,
               "android", version_name, "org.fission180.Fission180"]
    resmap = [0x0101021B, 0x0101021C]
    attrs = [(5, 0, 0xFFFFFFFF, 0x10, version_code), (5, 1, 7, 0x03, 7), (0xFFFFFFFF, 2, 8, 0x03, 8)]

    def element(name, attributes):
        ext = struct.pack("<IIHHHHHH", 0xFFFFFFFF, name, 20, 20, len(attributes), 0, 0, 0)
        body = b"".join(struct.pack("<IIIHBBI", ns, n, raw, 8, 0, t, v) for ns, n, raw, t, v in attributes)
        return struct.pack("<HHIII", 0x0102, 16, 16 + len(ext) + len(body), 1, 0xFFFFFFFF) + ext + body

    chunks = (_pool(strings, utf8)
              + struct.pack("<HHI", 0x0180, 8, 8 + 4 * len(resmap)) + struct.pack("<2I", *resmap)
              + element(3, attrs) + element(4, []))
    return struct.pack("<HHI", 3, 8, 8 + len(chunks)) + chunks


PLAN = ("# Fission 180: FissionActivity's install plan (written by stage.py). Tab-separated.\n"
        "stamp\t0.1.0-beta.4.5.0-quest-0ca905e069d94f91\n"
        "zip\tf180/fission.zip\t.\t3\t100\n"
        "zip\tf180/freecad.zip\t.\t2105\t60753227\n"
        "link\tlib/Part.so\tlibpym.lib.Part.so\n"
        "env\tF180_FLAVOR\tfission\n")


def module_tree(root, version="0.1.0-beta.4.5.1", core=""):
    files = {
        "Init.py": "x = 1\n",
        "VERSION": version + "\n",
        "LINE": "main\n",
        "CMakeLists.txt": "# the build's recipe\n",
        "fission180/__init__.py": "",
        "fission180/core_info.py": 'CORE = "%s"\n' % core,
        "fission180/build_info.py": 'COMMIT = "abcdef12"\nDATE = "2026-12-17"\n',
        "fission180/icons/a.svg": "<svg/>",
        "fission180/__pycache__/old.cpython-311.pyc": "stale",
        "Fission180Tests/unit/test_x.py": "assert False\n",
    }
    for rel, text in files.items():
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    return root


def base_apk(path, core="", version_code=263510152):
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as z:
        z.writestr("Mod/Fission180/VERSION", "0.1.0-beta.4.5.0\n")
        z.writestr("Mod/Fission180/fission180/core_info.py", 'CORE = "%s"\n' % core)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("AndroidManifest.xml", manifest(version_code), zipfile.ZIP_DEFLATED)
        z.writestr("classes.dex", b"dex\n" * 10, zipfile.ZIP_DEFLATED)
        z.writestr("lib/arm64-v8a/libx.so", b"\x7fELF" + b"\0" * 60, zipfile.ZIP_STORED)
        z.writestr("assets/f180/install.txt", PLAN, zipfile.ZIP_DEFLATED)
        z.writestr("assets/f180/fission.zip", inner.getvalue(), zipfile.ZIP_STORED)
        z.writestr("assets/f180/freecad.zip", b"PK-freecad", zipfile.ZIP_STORED)
        z.writestr("META-INF/FISSION1.SF", b"sig", zipfile.ZIP_DEFLATED)
        z.writestr("META-INF/FISSION1.RSA", b"sig", zipfile.ZIP_DEFLATED)
        z.writestr("META-INF/MANIFEST.MF", b"sig", zipfile.ZIP_DEFLATED)
        z.writestr("META-INF/version-control-info.textproto", b"kept", zipfile.ZIP_DEFLATED)
    return path


class ManifestTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()

    def test_reads_package_and_version(self):
        for utf8 in (False, True):
            info = self.tool.manifest_info(manifest(utf8=utf8))
            self.assertEqual(info, {"package": "org.fission180.Fission180", "version_code": 263510152,
                                    "version_name": "0.1.0-beta.4.5.0-quest"})

    def test_sets_version_code_and_name_and_keeps_every_other_string(self):
        for utf8 in (False, True):
            old = manifest(utf8=utf8)
            new = self.tool.set_manifest_version(old, 263521130, "0.1.0-beta.4.5.1-quest")
            self.assertEqual(self.tool.manifest_info(new), {
                "package": "org.fission180.Fission180", "version_code": 263521130,
                "version_name": "0.1.0-beta.4.5.1-quest"})
            self.assertEqual(struct.unpack_from("<I", new, 4)[0], len(new))
            old_parts, new_parts = self.tool._manifest_parts(old), self.tool._manifest_parts(new)
            # the old strings keep their indexes (the resource map and other elements point at them)
            self.assertEqual(new_parts[1][:len(old_parts[1])], old_parts[1])
            self.assertEqual(new_parts[1][-1], "0.1.0-beta.4.5.1-quest")
            self.assertEqual(new_parts[3], old_parts[3])
            # what follows the pool (resource map and both elements) is the same, but for the values
            self.assertEqual(len(new) - len(old), len(_pool(new_parts[1], utf8)) - len(_pool(old_parts[1], utf8)))

    def test_a_long_version_name(self):
        name = "0.1.0-beta." + "9" * 200 + "-quest"
        new = self.tool.set_manifest_version(manifest(), 263521130, name)
        self.assertEqual(self.tool.manifest_info(new)["version_name"], name)

    def test_refuses_what_is_not_a_compiled_manifest(self):
        for data in (b"", b"<?xml version='1.0'?><manifest/>", manifest()[:-4]):
            with self.assertRaises(self.tool.RepackError):
                self.tool.set_manifest_version(data, 1, "x")


class ModuleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()

    def test_the_files_the_apk_carries(self):
        with tempfile.TemporaryDirectory() as tmp:
            module_tree(tmp)
            rels = [rel for rel, _path in self.tool.module_files(tmp)]
        self.assertEqual(rels, ["Init.py", "LINE", "VERSION", "fission180/__init__.py",
                                "fission180/build_info.py", "fission180/core_info.py",
                                "fission180/icons/a.svg"])

    def test_refuses_a_native_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            module_tree(tmp)
            with open(os.path.join(tmp, "fission180", "fast.so"), "wb") as fh:
                fh.write(b"\x7fELF\x02\x01\x01")
            with self.assertRaises(self.tool.RepackError) as caught:
                self.tool.module_files(tmp)
            self.assertIn("full build", str(caught.exception))

    def test_module_zip_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            module_tree(tmp)
            if sys.version_info[:2] != (3, 11):
                with self.assertRaises(self.tool.RepackError):
                    self.tool.module_zip(tmp, "/data/user/0/p/files/f180")
                return
            raw, count, unpacked = self.tool.module_zip(tmp, "/data/user/0/p/files/f180")
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            names = z.namelist()
            self.assertEqual(names, sorted(names))
            self.assertIn("Mod/Fission180/fission180/__pycache__/core_info.cpython-311.pyc", names)
            self.assertIn("Mod/Fission180/__pycache__/Init.cpython-311.pyc", names)
            self.assertNotIn("Mod/Fission180/fission180/__pycache__/old.cpython-311.pyc", names)
            self.assertFalse([n for n in names if "Fission180Tests" in n or n.endswith("CMakeLists.txt")])
            self.assertEqual(count, len(names))
            self.assertEqual(unpacked, sum(i.file_size for i in z.infolist()))
            self.assertTrue(all(i.date_time == (2026, 1, 1, 0, 0, 0) for i in z.infolist()))

    def test_new_plan(self):
        plan = self.tool.new_plan(PLAN, "0.1.0-beta.4.5.1-quest-1234", 7, 900)
        self.assertIn("stamp\t0.1.0-beta.4.5.1-quest-1234\n", plan)
        self.assertIn("zip\tf180/fission.zip\t.\t7\t900\n", plan)
        self.assertIn("zip\tf180/freecad.zip\t.\t2105\t60753227\n", plan)
        self.assertEqual(len(plan.splitlines()), len(PLAN.splitlines()))
        with self.assertRaises(self.tool.RepackError):
            self.tool.new_plan(PLAN.replace("stamp", "#stamp"), "s", 1, 1)

    def test_same_core(self):
        self.assertTrue(self.tool.same_core("7222acf2bd", "7222acf2bd"))
        self.assertTrue(self.tool.same_core("7222acf2bd", "7222acf"))
        self.assertTrue(self.tool.same_core("", "7222acf2bd"))
        self.assertFalse(self.tool.same_core("7222acf2bd", "cac9877a23"))

    def test_version_code_is_build_apks(self):
        import datetime
        when = datetime.datetime(2026, 12, 17, 21, 30, tzinfo=datetime.timezone.utc)
        self.assertEqual(self.tool.version_code_now(when), 263512130)


@unittest.skipUnless(sys.version_info[:2] == (3, 11), "the repack compiles for the APK's Python 3.11")
class RepackTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()

    def run_repack(self, tmp, version="0.1.0-beta.4.5.1", code=263600000, base_core="", core=""):
        module_tree(os.path.join(tmp, "m"), core=core)
        base_apk(os.path.join(tmp, "base.apk"), core=base_core)
        out = os.path.join(tmp, "out", "new.apk")
        return out, self.tool.repack(os.path.join(tmp, "base.apk"), os.path.join(tmp, "m"), version, out, code)

    def test_repack(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, result = self.run_repack(tmp, base_core="7222acf2bd", core="7222acf2bd")
            info = self.tool.info(out)
            with zipfile.ZipFile(out) as z:
                names = z.namelist()
                plan = z.read("assets/f180/install.txt").decode("utf-8")
                stored = {i.filename: i.compress_type for i in z.infolist()}
                freecad = z.read("assets/f180/freecad.zip")
        self.assertEqual(info["version_code"], 263600000)
        self.assertEqual(info["version_name"], "0.1.0-beta.4.5.1-quest")
        self.assertEqual(info["module_version"], "0.1.0-beta.4.5.1")
        self.assertEqual(info["core"], "7222acf2bd")
        self.assertEqual(info["commit"], "abcdef12")
        self.assertTrue(info["stamp"].startswith("0.1.0-beta.4.5.1-quest-"))
        self.assertEqual(info["stamp"], result["stamp"])
        self.assertNotEqual(info["stamp"], "0.1.0-beta.4.5.0-quest-0ca905e069d94f91")
        self.assertIn("zip\tf180/fission.zip\t.\t%d\t%d" % (result["module_files"], result["module_bytes"]), plan)
        # the old signature goes (apksigner signs again); everything else stays, stored stays stored
        self.assertFalse([n for n in names if n.endswith((".SF", ".RSA", "MANIFEST.MF"))])
        self.assertIn("META-INF/version-control-info.textproto", names)
        self.assertEqual(stored["lib/arm64-v8a/libx.so"], zipfile.ZIP_STORED)
        self.assertEqual(stored["assets/f180/fission.zip"], zipfile.ZIP_STORED)
        self.assertEqual(freecad, b"PK-freecad")
        self.assertEqual(sorted(result["dropped_signature_files"]),
                         ["META-INF/FISSION1.RSA", "META-INF/FISSION1.SF", "META-INF/MANIFEST.MF"])

    def test_refuses_another_core(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(self.tool.RepackError) as caught:
                self.run_repack(tmp, base_core="7222acf2bd", core="cac9877a23")
            self.assertIn("full build", str(caught.exception))

    def test_refuses_a_lower_version_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(self.tool.RepackError):
                self.run_repack(tmp, code=263510152)

    def test_refuses_another_version_than_the_modules(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(self.tool.RepackError):
                self.run_repack(tmp, version="0.1.0-beta.4.5.2")

    def test_main_says_why(self):
        with tempfile.TemporaryDirectory() as tmp:
            base_apk(os.path.join(tmp, "base.apk"))
            module_tree(os.path.join(tmp, "m"))
            err = io.StringIO()
            out = io.StringIO()
            import contextlib
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
                code = self.tool.main(["repack", "--base", os.path.join(tmp, "base.apk"), "--module",
                                       os.path.join(tmp, "m"), "--version", "0.1.0-beta.4.5.2",
                                       "--out", os.path.join(tmp, "o.apk")])
            self.assertEqual(code, 1)
            self.assertIn("[Fission 180] repack_apk: the module says version", err.getvalue())


if __name__ == "__main__":
    unittest.main()
