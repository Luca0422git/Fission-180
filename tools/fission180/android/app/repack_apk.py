# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180: a patch release's APK: the base release's APK with the patch's Fission module.

A patch release changes only Fission 180's own files (src/Mod/Fission180), so its PC files are the
base release's with the new module put in (repack_module.sh). The APK works the same way: the
base APK's libraries, Java, FreeCAD and Python stay; only assets/f180/fission.zip (the module,
laid out the way stage.py lays it out: each .py with its __pycache__/*.cpython-311.pyc next to
it), the install plan's stamp (a new stamp makes FissionActivity unpack the new files at the next
start, into a fresh folder: the user's designs live elsewhere) and the version in the manifest
change. Then patch_apk.sh aligns, signs and checks it.

    python3.11 -I repack_apk.py repack --base BASE.apk --module DIR --version VERSION
                                       --out UNSIGNED.apk [--version-code N]
    python3 -I repack_apk.py info --apk APK      (JSON: package, version code and name, stamp,
                                                  the module's core and commit)

DIR is a Fission180 module folder (make_quick_update.sh's Fission180/: the source tree with
build_info.py and core_info.py written). VERSION must be the one in DIR/VERSION. The version
name becomes <VERSION>-quest; the version code yyDDDHHMM (UTC, now) as build_apk.sh makes it,
and it must be higher than the base's (Android and the store refuse a lower one).

Refuses (exit 1, a sentence): a module with a native library in it (that needs a full build), a
module whose core is not the base APK's (both known), an APK without the install plan or
fission.zip, a manifest it cannot read. The manifest edit and the module layout are unit tested
(Fission180Tests/unit/test_repack_apk.py).
"""

import argparse
import datetime
import hashlib
import io
import json
import os
import py_compile
import re
import stat
import struct
import sys
import tempfile
import zipfile

PY_TAG = "cpython-311"                      # stage.py's: the APK's Python is 3.11
ZIP_DATE = (2026, 1, 1, 0, 0, 0)            # stage.py's fixed entry date
FISSION_ZIP = "assets/f180/fission.zip"
PLAN = "assets/f180/install.txt"
MANIFEST = "AndroidManifest.xml"
MODULE_REL = "Mod/Fission180"
ATTR_VERSION_CODE = 0x0101021B              # android:versionCode
ATTR_VERSION_NAME = 0x0101021C              # android:versionName
ATTR_PACKAGE_NAME = "package"               # the manifest's own attribute (no resource id)
_SIGNATURE_FILE = re.compile(r"^META-INF/([^/]+\.(SF|RSA|DSA|EC)|MANIFEST\.MF)$", re.I)


class RepackError(Exception):
    """Why the APK cannot be repacked, in a sentence."""


def log(msg):
    print("[Fission 180] repack_apk: %s" % msg, flush=True)


# -- the binary manifest (Android's compiled XML) ---------------------------------------------
# Chunks: RES_XML_TYPE (0x0003) holds a string pool (0x0001), a resource map (0x0180: the
# resource id of the first strings, the attribute names) and the nodes. Only the <manifest>
# element's versionCode (an integer) and versionName (a string) change: the code in place, the
# name as a new string at the end of the pool, so no other index moves.

_RES_STRING_POOL = 0x0001
_RES_XML = 0x0003
_RES_XML_START_ELEMENT = 0x0102
_RES_XML_RESOURCE_MAP = 0x0180
_UTF8_FLAG = 0x100
_TYPE_STRING = 0x03
_TYPE_INT_DEC = 0x10
_TYPE_INT_HEX = 0x11
_NO_INDEX = 0xFFFFFFFF


def _chunks(data, start, end):
    off = start
    while off < end:
        if off + 8 > end:
            raise RepackError("the manifest is cut short")
        ctype, hsize, csize = struct.unpack_from("<HHI", data, off)
        if csize < 8 or off + csize > end:
            raise RepackError("the manifest has a broken chunk at %d" % off)
        yield off, ctype, hsize, csize
        off += csize


def _decode_pool(data, off):
    _t, hsize, csize = struct.unpack_from("<HHI", data, off)
    count, styles, flags, strings_start, _styles_start = struct.unpack_from("<IIIII", data, off + 8)
    if styles:
        raise RepackError("the manifest's string pool has styles (not expected, not handled)")
    offsets = struct.unpack_from("<%dI" % count, data, off + hsize)
    utf8 = bool(flags & _UTF8_FLAG)
    out = []
    for rel in offsets:
        at = off + strings_start + rel
        if utf8:
            n = data[at]
            at += 2 if n & 0x80 else 1
            blen = data[at]
            if blen & 0x80:
                blen = ((blen & 0x7F) << 8) | data[at + 1]
                at += 2
            else:
                at += 1
            out.append(data[at:at + blen].decode("utf-8"))
        else:
            (n,) = struct.unpack_from("<H", data, at)
            at += 2
            if n & 0x8000:
                (low,) = struct.unpack_from("<H", data, at)
                n = ((n & 0x7FFF) << 16) | low
                at += 2
            out.append(data[at:at + 2 * n].decode("utf-16-le"))
    return out, flags, csize


def _encode_string(text, utf8):
    if utf8:
        raw = text.encode("utf-8")
        units = len(text.encode("utf-16-le")) // 2

        def length(n):
            if n > 0x7FFF:
                raise RepackError("a manifest string is too long")
            return bytes([0x80 | (n >> 8), n & 0xFF]) if n > 0x7F else bytes([n])
        return length(units) + length(len(raw)) + raw + b"\0"
    raw = text.encode("utf-16-le")
    n = len(raw) // 2
    head = struct.pack("<HH", 0x8000 | (n >> 16), n & 0xFFFF) if n > 0x7FFF else struct.pack("<H", n)
    return head + raw + b"\0\0"


def _encode_pool(strings, flags):
    utf8 = bool(flags & _UTF8_FLAG)
    offsets, body = [], bytearray()
    for s in strings:
        offsets.append(len(body))
        body += _encode_string(s, utf8)
    while len(body) % 4:
        body += b"\0"
    hsize = 28
    strings_start = hsize + 4 * len(strings)
    size = strings_start + len(body)
    return (struct.pack("<HHI", _RES_STRING_POOL, hsize, size)
            + struct.pack("<IIIII", len(strings), 0, flags, strings_start, 0)
            + struct.pack("<%dI" % len(strings), *offsets) + bytes(body))


def _manifest_parts(data):
    """(pool offset, strings, flags, resource map, offset of <manifest>'s attributes, count, size)."""
    if len(data) < 8:
        raise RepackError("the manifest is empty")
    ctype, hsize, total = struct.unpack_from("<HHI", data, 0)
    if ctype != _RES_XML or total != len(data):
        raise RepackError("the manifest is not Android's compiled XML")
    pool = strings = flags = None
    resmap = []
    for off, ct, chs, cs in _chunks(data, hsize, total):
        if ct == _RES_STRING_POOL and pool is None:
            pool = off
            strings, flags, _ = _decode_pool(data, off)
        elif ct == _RES_XML_RESOURCE_MAP:
            resmap = list(struct.unpack_from("<%dI" % ((cs - chs) // 4), data, off + chs))
        elif ct == _RES_XML_START_ELEMENT:
            _ns, name, attr_start, attr_size, attr_count = struct.unpack_from("<IIHHH", data, off + chs)
            if strings is None or strings[name] != "manifest":
                raise RepackError("the manifest's first element is not <manifest>")
            return pool, strings, flags, resmap, off + chs + attr_start, attr_count, attr_size
    raise RepackError("the manifest has no <manifest> element")


def _attributes(data, parts):
    _pool, strings, _flags, resmap, at, count, size = parts
    for k in range(count):
        a = at + k * size
        _ns, name, raw, _vsize, _res0, dtype, value = struct.unpack_from("<IIIHBBI", data, a)
        rid = resmap[name] if name < len(resmap) else None
        yield a, (strings[name] if name < len(strings) else ""), rid, raw, dtype, value


def manifest_info(data):
    """{package, version_code, version_name} from a compiled AndroidManifest.xml."""
    parts = _manifest_parts(data)
    strings = parts[1]
    info = {"package": None, "version_code": None, "version_name": None}
    for _a, name, rid, raw, dtype, value in _attributes(data, parts):
        if rid == ATTR_VERSION_CODE and dtype in (_TYPE_INT_DEC, _TYPE_INT_HEX):
            info["version_code"] = value
        elif rid == ATTR_VERSION_NAME and dtype == _TYPE_STRING:
            info["version_name"] = strings[value]
        elif rid is None and name == ATTR_PACKAGE_NAME and dtype == _TYPE_STRING:
            info["package"] = strings[value]
    return info


def set_manifest_version(data, code, name):
    """The manifest with versionCode ``code`` and versionName ``name`` (both must be there)."""
    data = bytearray(data)
    parts = _manifest_parts(bytes(data))
    pool, strings, flags = parts[0], list(parts[1]), parts[2]
    found_code = found_name = False
    new_index = len(strings)
    strings.append(name)
    for a, _n, rid, raw, dtype, _value in _attributes(bytes(data), parts):
        if rid == ATTR_VERSION_CODE and dtype in (_TYPE_INT_DEC, _TYPE_INT_HEX):
            if raw != _NO_INDEX:
                raise RepackError("the manifest keeps versionCode as text too (not handled)")
            struct.pack_into("<I", data, a + 16, int(code))
            found_code = True
        elif rid == ATTR_VERSION_NAME and dtype == _TYPE_STRING:
            struct.pack_into("<I", data, a + 8, new_index)    # rawValue
            struct.pack_into("<I", data, a + 16, new_index)   # typed value
            found_name = True
    if not (found_code and found_name):
        raise RepackError("the manifest has no versionCode or versionName to change")
    _t, _h, old_size = struct.unpack_from("<HHI", data, pool)
    new_pool = _encode_pool(strings, flags)
    out = bytes(data[:pool]) + new_pool + bytes(data[pool + old_size:])
    out = bytearray(out)
    struct.pack_into("<I", out, 4, len(out))
    return bytes(out)


# -- the module, laid out as stage.py lays it out ---------------------------------------------

def _is_elf(path):
    with open(path, "rb") as fh:
        return fh.read(4) == b"\x7fELF"


def module_files(module_dir):
    """[(rel inside the module, source path)] that the APK carries: stage.py's rule for
    Mod/Fission180 (no Fission180Tests, no compiled files) and what FreeCAD's install leaves out
    (CMakeLists.txt, the build's recipe)."""
    out = []
    for root, dirs, files in os.walk(module_dir):
        dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", "Fission180Tests"))
        for name in sorted(files):
            path = os.path.join(root, name)
            rel = os.path.relpath(path, module_dir).replace(os.sep, "/")
            if name.endswith((".pyc", ".pyo")) or rel == "CMakeLists.txt":
                continue
            if os.path.islink(path) and not os.path.exists(path):
                continue
            if _is_elf(path):
                raise RepackError("the module has a native library (%s): that needs a full build" % rel)
            out.append((rel, path))
    return out


def module_zip(module_dir, runtime_home):
    """(fission.zip bytes, file count, unpacked bytes): every file under Mod/Fission180, each .py
    with __pycache__/<name>.cpython-311.pyc (unchecked hash: Python never reads the .py), the
    entries sorted, fixed dates, deflate 9 (stage.py's compile_cached and write())."""
    if sys.version_info[:2] != (3, 11):
        raise RepackError("the module is compiled for the APK's Python 3.11: run this with python3.11 "
                          "(this is %d.%d)" % sys.version_info[:2])
    entries = {}
    with tempfile.TemporaryDirectory() as tmp:
        for rel, src in module_files(module_dir):
            dest = MODULE_REL + "/" + rel
            with open(src, "rb") as fh:
                entries[dest] = fh.read()
            if rel.endswith(".py"):
                d, f = os.path.split(dest)
                pyc = d + "/__pycache__/" + f[:-3] + "." + PY_TAG + ".pyc"
                cfile = os.path.join(tmp, "c.pyc")
                py_compile.compile(src, cfile=cfile, dfile=runtime_home + "/" + dest, doraise=True,
                                   invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
                with open(cfile, "rb") as fh:
                    entries[pyc] = fh.read()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel in sorted(entries):
            info = zipfile.ZipInfo(rel, date_time=ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            z.writestr(info, entries[rel], compresslevel=9)
    return buf.getvalue(), len(entries), sum(len(v) for v in entries.values())


def new_plan(plan, stamp, count, unpacked):
    """install.txt with the new stamp and fission.zip's new file count and size."""
    lines, seen_stamp, seen_zip = [], False, False
    for line in plan.splitlines():
        op = line.split("\t")
        if op[0] == "stamp":
            line, seen_stamp = "stamp\t" + stamp, True
        elif op[0] == "zip" and len(op) == 5 and op[1] == "f180/fission.zip":
            line, seen_zip = "\t".join(op[:3] + [str(count), str(unpacked)]), True
        lines.append(line)
    if not (seen_stamp and seen_zip):
        raise RepackError("the APK's install plan has no stamp or no fission.zip line")
    return "\n".join(lines) + "\n"


def module_value(files, rel, name):
    """A NAME = "..." value from a module file (core_info.py, build_info.py), or ""."""
    text = files.get(rel)
    if text is None:
        return ""
    found = re.search(r'^%s\s*=\s*"([^"]*)"' % re.escape(name), text, re.M)
    return found.group(1) if found else ""


def _module_texts_from_zip(raw_zip):
    out = {}
    with zipfile.ZipFile(io.BytesIO(raw_zip)) as z:
        for rel in ("fission180/core_info.py", "fission180/build_info.py", "VERSION"):
            try:
                out[rel] = z.read(MODULE_REL + "/" + rel).decode("utf-8")
            except KeyError:
                pass
    return out


def _module_texts_from_dir(module_dir):
    out = {}
    for rel in ("fission180/core_info.py", "fission180/build_info.py", "VERSION"):
        path = os.path.join(module_dir, rel)
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as fh:
                out[rel] = fh.read()
    return out


def same_core(base_core, new_core):
    """True unless both cores are known and differ (a prefix of the other counts as the same)."""
    a, b = (base_core or "").strip().lower(), (new_core or "").strip().lower()
    return not a or not b or a.startswith(b) or b.startswith(a)


def info(apk):
    with zipfile.ZipFile(apk) as z:
        names = set(z.namelist())
        if MANIFEST not in names:
            raise RepackError("%s has no AndroidManifest.xml" % apk)
        out = manifest_info(z.read(MANIFEST))
        out["stamp"] = None
        if PLAN in names:
            for line in z.read(PLAN).decode("utf-8").splitlines():
                if line.startswith("stamp\t"):
                    out["stamp"] = line.split("\t", 1)[1]
        texts = _module_texts_from_zip(z.read(FISSION_ZIP)) if FISSION_ZIP in names else {}
    out["core"] = module_value(texts, "fission180/core_info.py", "CORE")
    out["commit"] = module_value(texts, "fission180/build_info.py", "COMMIT")
    out["module_version"] = (texts.get("VERSION") or "").strip()
    return out


def version_code_now(now=None):
    now = now or datetime.datetime.now(datetime.timezone.utc)
    return int(now.strftime("%y%j%H%M"))


def repack(base, module_dir, version, out, version_code=None):
    texts = _module_texts_from_dir(module_dir)
    module_version = (texts.get("VERSION") or "").strip()
    if module_version != version:
        raise RepackError("the module says version %s, not %s" % (module_version or "none", version))
    with zipfile.ZipFile(base) as zin:
        names = zin.namelist()
        for need in (MANIFEST, PLAN, FISSION_ZIP):
            if need not in names:
                raise RepackError("the base APK has no %s (is it a Fission 180 APK?)" % need)
        manifest = zin.read(MANIFEST)
        old = manifest_info(manifest)
        if not old["package"] or old["version_code"] is None or not old["version_name"]:
            raise RepackError("the base APK's manifest has no package, versionCode or versionName")
        base_texts = _module_texts_from_zip(zin.read(FISSION_ZIP))
        base_core = module_value(base_texts, "fission180/core_info.py", "CORE")
        new_core = module_value(texts, "fission180/core_info.py", "CORE")
        if not same_core(base_core, new_core):
            raise RepackError("the base APK was built with core %s, the module is for core %s: this "
                              "patch needs the full build" % (base_core, new_core))
        code = int(version_code) if version_code else version_code_now()
        if code <= old["version_code"]:
            raise RepackError("version code %d is not higher than the base's %d" % (code, old["version_code"]))
        name = version + "-quest"
        runtime_home = "/data/user/0/%s/files/f180" % old["package"]
        raw_zip, count, unpacked = module_zip(module_dir, runtime_home)
        plan = zin.read(PLAN).decode("utf-8")
        old_stamp = next((l.split("\t", 1)[1] for l in plan.splitlines() if l.startswith("stamp\t")), "")
        digest = hashlib.sha256(old_stamp.encode("utf-8") + b"\0" + raw_zip).hexdigest()[:16]
        stamp = "%s-%s" % (name, digest)
        replaced = {
            MANIFEST: set_manifest_version(manifest, code, name),
            PLAN: new_plan(plan, stamp, count, unpacked).encode("utf-8"),
            FISSION_ZIP: raw_zip,
        }
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        dropped = []
        with zipfile.ZipFile(out + ".part", "w") as zout:
            for item in zin.infolist():
                if _SIGNATURE_FILE.match(item.filename):
                    dropped.append(item.filename)
                    continue
                new = zipfile.ZipInfo(item.filename, date_time=item.date_time)
                new.compress_type = item.compress_type
                new.external_attr = item.external_attr
                new.create_system = item.create_system
                data = replaced.get(item.filename)
                zout.writestr(new, zin.read(item) if data is None else data)
    os.replace(out + ".part", out)
    result = {
        "base_version_name": old["version_name"], "base_version_code": old["version_code"],
        "version_name": name, "version_code": code, "stamp": stamp, "package": old["package"],
        "module_files": count, "module_bytes": unpacked, "base_core": base_core, "core": new_core,
        "dropped_signature_files": dropped,
    }
    log("%s (%d) -> %s (%d): %d module files, stamp %s" % (
        old["version_name"], old["version_code"], name, code, count, stamp))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="what", required=True)
    rp = sub.add_parser("repack")
    rp.add_argument("--base", required=True)
    rp.add_argument("--module", required=True)
    rp.add_argument("--version", required=True)
    rp.add_argument("--out", required=True)
    rp.add_argument("--version-code", type=int)
    rp.add_argument("--report")
    ip = sub.add_parser("info")
    ip.add_argument("--apk", required=True)
    args = parser.parse_args(argv)
    try:
        if args.what == "info":
            print(json.dumps(info(args.apk), indent=1, sort_keys=True))
            return 0
        result = repack(args.base, args.module, args.version, args.out, args.version_code)
        if args.report:
            with open(args.report, "w", encoding="utf-8") as fh:
                json.dump(result, fh, indent=1, sort_keys=True)
        return 0
    except (RepackError, OSError, zipfile.BadZipFile) as exc:
        print("::error::[Fission 180] repack_apk: %s" % exc)
        print("[Fission 180] repack_apk: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
