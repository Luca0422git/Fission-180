#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Writes src/Mod/Fission180/fission180/lattice_stiffness_data.py: how stiff each lattice shape is, from
fission180/lattice_stiffness.py's own calculation of one cell. Needed again only when a shape changes.

    python3 tools/fission180/make_lattice_stiffness.py [--keep FILE.json] [shape ...]

It takes hours; --keep holds what is done, so it can be stopped and started again."""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.join(HERE, "..", "..", "src", "Mod", "Fission180")
sys.path.insert(0, MODULE)

from fission180 import lattice_core, lattice_stiffness as stiffness  # noqa: E402

HEAD = '''# SPDX-License-Identifier: LGPL-2.1-or-later
"""How stiff each lattice shape is (written by tools/fission180/make_lattice_stiffness.py: do not edit).
TABLE[shape][Poisson's ratio][share] = lattice_stiffness.NUMBERS, in the order of its POISSONS and SHARES."""

TABLE = {
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shapes", nargs="*")
    parser.add_argument("--keep", default="")
    asked = parser.parse_args()
    done = {}
    if asked.keep and os.path.isfile(asked.keep):
        with open(asked.keep, encoding="utf-8") as handle:
            done = json.load(handle)
    for nu in (0.35, 0.25, 0.45):
        for shape in asked.shapes or lattice_core.SHAPES:
            for share in stiffness.SHARES:
                key = "%s %g %g" % (shape, nu, share)
                if key in done:
                    continue
                grids = (32, 48) if share < 0.2 else stiffness.GRIDS
                done[key] = stiffness.worked_out(shape, share, nu, grids)
                print(key, " ".join("%.5f" % v for v in done[key]), flush=True)
                if asked.keep:
                    with open(asked.keep, "w", encoding="utf-8") as handle:
                        json.dump(done, handle)
    if asked.shapes:
        return
    path = os.path.join(MODULE, "fission180", "lattice_stiffness_data.py")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(HEAD)
        for shape in lattice_core.SHAPES:
            handle.write('    "%s": (\n' % shape)
            for nu in stiffness.POISSONS:
                handle.write("        (\n")
                for share in stiffness.SHARES:
                    row = done["%s %g %g" % (shape, nu, share)]
                    handle.write("            (%s),\n" % ", ".join("%.6g" % v for v in row))
                handle.write("        ),\n")
            handle.write("    ),\n")
        handle.write("}\n")


if __name__ == "__main__":
    main()
