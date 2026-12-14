# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180 on the Quest (W4b): FissionActivity's install step, for trying the shell off-device.

    python3.11 -I emulate_activity.py ASSETS FILES NATIVE_LIBS [RESULTS]  > env.sh

The same steps as android/src/org/fission180/FissionActivity.java startPreparing()/install(): the
results folder first (RESULTS, default FILES/results: F180_RESULTS_DIR and install-status.txt), read
ASSETS/f180/install.txt, unpack every listed zip into FILES/f180.new (paths kept inside it), link
each native Python module to NATIVE_LIBS/<library>, create the empty files, write the stamp (build
id + library folder) last, swap FILES/f180.new in as FILES/f180. Prints the environment the
activity sets, as shell exports. Used by linux_smoke.sh and qemu_check.sh (which also source
deps/common.sh: no name here may be one of common.sh's, hence F180_BUILD_ID, not F180_BUILD, which
is common.sh's build folder). The activity's own Java runs on the PC in activity_hosttest.sh.
"""
import os
import re
import shlex
import shutil
import sys
import zipfile


def inside(root, rel):
    p = os.path.realpath(os.path.join(root, rel))
    r = os.path.realpath(root)
    if p != r and not p.startswith(r + os.sep):
        raise SystemExit("[Fission 180] path outside the app folder: %s" % rel)
    return os.path.join(root, rel)


def status(results, text):
    """install-status.txt, as the activity writes it (whole file replaced)."""
    tmp = os.path.join(results, "install-status.txt.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("[Fission 180] " + text)
    os.replace(tmp, os.path.join(results, "install-status.txt"))


def main():
    assets, files, nld = sys.argv[1:4]
    results = sys.argv[4] if len(sys.argv) > 4 else os.path.join(files, "results")
    os.makedirs(results, exist_ok=True)
    plan = [l.rstrip("\n").split("\t") for l in open(os.path.join(assets, "f180", "install.txt"), encoding="utf-8")
            if l.strip() and not l.startswith("#")]
    home = os.path.join(files, "f180")
    stamp_id = [op[1] for op in plan if op[0] == "stamp"][0]
    stamp = stamp_id + "\n" + nld + "\n"
    status(results, "unpacking: files for build %s\nIf this stays the last line, the unpack failed or was cut short\n"
           % stamp_id)
    fresh = os.path.join(files, "f180.new")
    shutil.rmtree(fresh, ignore_errors=True)
    os.makedirs(fresh)
    links = 0
    for op in plan:
        if op[0] == "zip":
            dest = inside(fresh, op[2])
            with zipfile.ZipFile(os.path.join(assets, op[1])) as z:
                for i in z.infolist():
                    inside(dest, i.filename)
                z.extractall(dest)
        elif op[0] == "link":
            p = inside(fresh, op[1])
            os.makedirs(os.path.dirname(p), exist_ok=True)
            os.symlink(os.path.join(nld, op[2]), p)
            links += 1
        elif op[0] == "touch":
            p = inside(fresh, op[1])
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").close()
    with open(os.path.join(fresh, ".f180-stamp"), "w") as f:
        f.write(stamp)
    shutil.rmtree(home, ignore_errors=True)
    os.rename(fresh, home)
    user = os.path.join(files, "user")
    os.makedirs(user, exist_ok=True)
    status(results, "ready: files for build %s unpacked (%d links)\n" % (stamp_id, links))
    exports = [("F180_HOME", home), ("F180_USER", user), ("F180_NATIVE_LIBS", nld), ("F180_BUILD_ID", stamp_id),
               ("F180_RESULTS_DIR", results)]
    for op in plan:
        if op[0] == "env":
            exports.append((op[1], op[2].replace("${F180_HOME}", home).replace("${F180_USER}", user)
                            .replace("${F180_NATIVE_LIBS}", nld)))
    # The scripts source deps/common.sh and then this output: a name of common.sh's here would
    # silently replace its value (F180_BUILD once did: the build folder became the build id).
    common = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "deps", "common.sh")
    taken = set(re.findall(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=", open(common, encoding="utf-8").read(), re.M))
    clash = sorted(name for name, _ in exports if name in taken)
    if clash:
        raise SystemExit("[Fission 180] emulate_activity: %s would replace deps/common.sh's variable(s) of the same "
                         "name in the scripts that source both" % ", ".join(clash))
    for name, value in exports:
        print("export %s=%s" % (name, shlex.quote(value)))
    print("[Fission 180] install step: %d links, stamp %s" % (links, stamp_id), file=sys.stderr)


if __name__ == "__main__":
    main()
