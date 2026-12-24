# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180: both pivy fixes reached the C++ wrapper SWIG generated (the same gates as the Quest
build's tools/fission180/android/deps/pivy/build.sh, check_wrapper).

Usage: python check_wrapper.py BUILD_DIR   (pivy's CMake build folder; run by build.sh / build.bat)

- pivy-typemaps-leak.patch: no Python str is turned into a bytes object that is never released
  (PyBytes_AsString(PyUnicode_AsEncodedString(...))) in any wrapper (coin, soqt); in coin's only
  SoSFImage.setValue and SoSFImage3.setValue still encode a str, and release it; the name lists of
  SoMFName / SoMFString.setValues are released after the call.
- pivy-cast-type-cache.patch: both type queries of cast_internal() go through pivy_type_query().
Exit 0 when all hold, 1 (with the reason) otherwise.
"""
import os
import re
import sys


def log(msg):
    print(f"[Fission 180] pivy wrapper: {msg}", flush=True)


def wrappers(build_dir):
    found = {}
    for root, _dirs, files in os.walk(build_dir):
        for name in files:
            if name.endswith("PYTHON_wrap.cxx"):
                found[name] = os.path.join(root, name)
    return found


def main(argv):
    if len(argv) != 2:
        log(__doc__)
        return 2
    found = wrappers(argv[1])
    coin = found.get("coinPYTHON_wrap.cxx")
    if not coin:
        log(f"FAILED: no coinPYTHON_wrap.cxx under {argv[1]} (found: {sorted(found)})")
        return 1
    bad = []
    for name, path in sorted(found.items()):
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        n = text.count("PyBytes_AsString(PyUnicode_AsEncodedString")
        if n:
            bad.append(f"{name}: {n} leaking str -> bytes conversions (pivy-typemaps-leak.patch not applied?)")
        if path != coin:
            continue
        n = text.count("PyUnicode_AsEncodedString")
        if n != 2:
            bad.append(f"{name}: expected 2 PyUnicode_AsEncodedString (SoSFImage, SoSFImage3), found {n}")
        if "if (b_pixels != pixels) { Py_XDECREF(b_pixels); }" not in text:
            bad.append(f"{name}: SoSFImage's str pixels are not released")
        if not re.search(r"Py_XDECREF\(keep\d+\);", text):
            bad.append(f"{name}: the name lists of SoMFName/SoMFString.setValues are not released")
        n = text.count("swig_type = pivy_type_query(")
        if n != 2:
            bad.append(f"{name}: cast_internal() does not query through pivy_type_query() ({n} of 2;"
                       " pivy-cast-type-cache.patch not applied?)")
        if re.search(r"swig_type = SWIG_TypeQuery\((ptr_type|cast_name)\)", text):
            bad.append(f"{name}: cast_internal() still calls SWIG_TypeQuery() directly")
    if bad:
        for line in bad:
            log("FAILED: " + line)
        return 1
    log(f"both fixes are in ({', '.join(sorted(found))}): no leaking str conversion;"
        " cast_internal() remembers its type queries")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
