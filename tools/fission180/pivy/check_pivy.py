# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180: does this pivy have Fission 180's two fixes? Run it with the Python that uses it:

    python check_pivy.py [--installed]   (exit 0: both fixes are in; 1: not, with the reason)

Run by the pivy package's own test (recipe.yaml), by build_pc_pivy.sh on the FreeCAD environment
after putting the package in, and by the build workflow on what was packed (the Linux AppDir, the
Windows bundle's bin/python.exe). Takes about a second; prints one line per check.
--installed (build_pc_pivy.sh, the build workflow): pivy's licence text is there too, LICENSE in
pivy's folder (pivy_into_env.py install puts it there; the package's own test has none).

1. pivy-typemaps-leak.patch: a field looked up by name (t.getField("translation"), which every
   node.field read does), setName(str) and SoType.fromName(str) keep no memory (unpatched: 36-44
   bytes per call, a bytes object of the name); an SbName passed in stays owned by Python
   (unpatched: disowned, its C++ object never freed).
2. pivy-cast-type-cache.patch: getField("translation") costs about as much as a cast to a type SWIG
   knows (coin.cast(f, "SoSFVec3f")): patched about 2-3 times, unpatched about 60 times (a scan of
   all of pivy's SWIG types per returned node or field). The limit is 15 times, the best of 5 rounds.
3. Same answers: the Python types of returned fields and nodes are unchanged.
"""
import gc
import os
import sys
import time
import tracemalloc

CALLS = 20000
SPEED_LIMIT = 15.0


def log(msg):
    print(f"[Fission 180] pivy check: {msg}", flush=True)


def bytes_per_call(fn, calls=CALLS):
    for _ in range(200):
        fn()
    gc.collect()
    tracemalloc.start()
    before = tracemalloc.get_traced_memory()[0]
    for _ in range(calls):
        fn()
    gc.collect()
    after = tracemalloc.get_traced_memory()[0]
    tracemalloc.stop()
    return (after - before) / calls


def best_us(fn, calls=2000, rounds=5):
    best = None
    for _ in range(rounds):
        start = time.perf_counter()
        for _ in range(calls):
            fn()
        us = (time.perf_counter() - start) / calls * 1e6
        best = us if best is None else min(best, us)
    return best


def main():
    import pivy
    from pivy import coin

    log(f"pivy {pivy.__version__}, Coin {coin.SoDB.getVersion()}, Python {sys.version.split()[0]},"
        f" {coin._coin.__file__}")
    failed = []

    t = coin.SoTransform()
    t.ref()
    sep = coin.SoSeparator()
    sep.ref()
    sep.addChild(t)
    field = t.getField("translation")

    # 3. the same answers
    got = {
        't.getField("translation")': type(t.getField("translation")).__name__,
        "t.translation": type(t.translation).__name__,
        "sep.getChild(0)": type(sep.getChild(0)).__name__,
        'coin.cast(field, "SFVec3f")': type(coin.cast(field, "SFVec3f")).__name__,
    }
    want = {
        't.getField("translation")': "SoSFVec3f",
        "t.translation": "SoSFVec3f",
        "sep.getChild(0)": "SoTransform",
        'coin.cast(field, "SFVec3f")': "SoSFVec3f",
    }
    for key, name in want.items():
        if got[key] != name:
            failed.append(f"{key} is a {got[key]}, expected {name}")
    if t.getField("nosuchfield") is not None:
        failed.append('t.getField("nosuchfield") is not None')
    log("types: " + ", ".join(f"{k} -> {v}" for k, v in got.items()))

    # 1. no memory kept per call
    for name, fn in (
        ('t.getField("translation")', lambda: t.getField("translation")),
        ('t.setName("abc")', lambda: t.setName("abc")),
        ('SoType.fromName("SoTransform")', lambda: coin.SoType.fromName("SoTransform")),
    ):
        b = bytes_per_call(fn)
        log(f"{name}: {b:.1f} bytes kept per call ({CALLS} calls; unpatched pivy: 36-44)")
        if b > 2.0:
            failed.append(f"{name} keeps {b:.1f} bytes per call (pivy-typemaps-leak.patch missing)")
    sbname = coin.SbName("translation")
    t.getField(sbname)
    if not sbname.thisown:
        failed.append("an SbName passed to getField() was disowned (pivy-typemaps-leak.patch missing)")
    else:
        log("an SbName passed to getField() stays owned by Python")

    # 2. the type query of every returned field is remembered
    lookup = best_us(lambda: t.getField("translation"))
    cast = best_us(lambda: coin.cast(field, "SoSFVec3f"))
    ratio = lookup / cast if cast > 0 else float("inf")
    log(f'getField("translation") {lookup:.2f} us, coin.cast(field, "SoSFVec3f") {cast:.2f} us:'
        f" {ratio:.1f} times (limit {SPEED_LIMIT:g}; unpatched pivy about 60)")
    if ratio > SPEED_LIMIT:
        failed.append(f"getField() costs {ratio:.1f} times a known cast (pivy-cast-type-cache.patch missing)")

    sep.unref()
    t.unref()

    if "--installed" in sys.argv[1:]:
        licence = os.path.join(os.path.dirname(pivy.__file__), "LICENSE")
        try:
            with open(licence, encoding="utf-8") as handle:
                text = handle.read()
            why = "" if "Permission to use, copy, modify, and distribute" in text else "not pivy's ISC licence"
        except (OSError, ValueError) as exc:
            why = str(exc)
        if why:
            failed.append(f"pivy's licence text, {licence}: {why} (pivy_into_env.py install puts it there)")
        else:
            log(f"pivy's licence text: {licence}")
    if failed:
        for line in failed:
            log("FAILED: " + line)
        return 1
    log("both fixes are in")
    return 0


if __name__ == "__main__":
    sys.exit(main())
