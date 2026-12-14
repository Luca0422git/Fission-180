# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180 on the Quest (W4b): FissionActivity's install step, for trying the shell off-device.

    python3.11 -I emulate_activity.py ASSETS FILES NATIVE_LIBS  > env.sh

The same steps as android/src/org/fission180/FissionActivity.java prepare()/install(): read
ASSETS/f180/install.txt, unpack every listed zip into FILES/f180.new (paths kept inside it), link
each native Python module to NATIVE_LIBS/<library>, create the empty files, write the stamp (build
id + library folder) last, swap FILES/f180.new in as FILES/f180. Prints the environment the
activity sets, as shell exports. Used by linux_smoke.sh and qemu_check.sh.
"""
import os
import shutil
import sys
import zipfile


def inside(root, rel):
    p = os.path.realpath(os.path.join(root, rel))
    r = os.path.realpath(root)
    if p != r and not p.startswith(r + os.sep):
        raise SystemExit("[Fission 180] path outside the app folder: %s" % rel)
    return os.path.join(root, rel)


def main():
    assets, files, nld = sys.argv[1:4]
    plan = [l.rstrip("\n").split("\t") for l in open(os.path.join(assets, "f180", "install.txt"), encoding="utf-8")
            if l.strip() and not l.startswith("#")]
    home = os.path.join(files, "f180")
    stamp_id = [op[1] for op in plan if op[0] == "stamp"][0]
    stamp = stamp_id + "\n" + nld + "\n"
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
    print("export F180_HOME=%s F180_USER=%s F180_NATIVE_LIBS=%s F180_BUILD=%s" % (home, user, nld, stamp_id))
    for op in plan:
        if op[0] == "env":
            print("export %s=%s" % (op[1], op[2].replace("${F180_HOME}", home).replace("${F180_USER}", user)
                                    .replace("${F180_NATIVE_LIBS}", nld)))
    print("[Fission 180] install step: %d links, stamp %s" % (links, stamp_id), file=sys.stderr)


if __name__ == "__main__":
    main()
