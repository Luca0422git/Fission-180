# SPDX-License-Identifier: LGPL-2.1-or-later
"""Does the judge see a mistake? (README.md; run by fc.sh)

A few parts are made in Fission 180 and held against recipes that are wrong on purpose: every step left out in turn,
every size a little off. Each must be noticed. Prints "sees ok" or "sees BAD <what>", then "sees done <n>".

    NIGHT_SEED     whose parts (default 0)
    NIGHT_SECONDS  how long (default 50)"""

import copy
import os
import sys
import tempfile
import time

import judge
import lane_tools
import recipe as recipes
import sums

LITTLE = 0.05  # mm (a taper: degrees x 4)


def sizes(step, at=""):
    """The names of its numbers that are sizes or places."""
    out = []
    for key, value in step.items():
        name = at + key
        if key in ("uses", "id", "off", "corners", "of") and not (key == "corners" and at):
            continue
        if isinstance(value, dict):
            out += sizes(value, name + ".") if key == "shape" else []
        elif isinstance(value, list):
            out += _listed(value, name)
        elif isinstance(value, float) and value:
            out.append(name)
    return out


def _listed(value, name):
    out = []
    for i, one in enumerate(value):
        if isinstance(one, list):
            out += _listed(one, "%s.%d" % (name, i))
        elif isinstance(one, float):
            out.append("%s.%d" % (name, i))
    return out


def wrongs(steps):
    """[(what is wrong with it, steps)]"""
    out = []
    for step in steps[1:]:
        out.append(("without %s" % step["id"], recipes.apply(steps, {"off": step["id"]})))
    for step in steps:
        for name in sizes(step):
            where = step
            for key in name.split("."):
                where = where[int(key) if isinstance(where, list) else key]
            more = LITTLE * (4 if "taper" in name or "angle" in name or "turn" in name else 1)
            out.append(("%s.%s %g for %g" % (step["id"], name, where + more, where), recipes.apply(steps, {"set": step["id"], "to": {name: where + more}})))
    return out


def same(steps, other):
    """The change changes nothing that can be seen: what it is about is off, or inside of something."""
    import numpy as np

    one, two = recipes.Part(steps), recipes.Part(other)
    box = recipes.box_of(steps)
    low, high = box
    P = low + np.random.default_rng(11).random((400_000, 3)) * (high - low)
    near = P[np.abs(one(P)) < 1.0]
    P = sums.onto(one, near)
    return float(np.abs(two(P)).max()) < 2.0 * judge.OFF


def main():
    until = time.monotonic() + float(os.environ.get("NIGHT_SECONDS", 50))
    seed, number, tried, missed = int(os.environ.get("NIGHT_SEED", 0)), 0, 0, 0
    parts = 0
    with tempfile.TemporaryDirectory() as folder:
        while time.monotonic() < until:
            number += 1
            recipe = recipes_made(seed, number)
            steps = copy.deepcopy(recipe["steps"])
            lane = lane_tools.Lane(folder)
            try:
                lane.start("sees%d" % number)
                for step in steps:
                    lane.step(steps, step)
                shape = lane.shape()
                if judge.compare(shape, steps):
                    continue  # (a wrong part: night.py's business)
            except Exception:
                continue
            finally:
                if "shape" in locals():
                    shape = shape.copy()
                lane.end()
            parts += 1
            for what, other in wrongs(steps):
                if time.monotonic() > until:
                    break
                try:
                    if judge.compare(shape, other):
                        tried += 1
                    elif not same(steps, other):
                        tried, missed = tried + 1, missed + 1
                        print("sees BAD %d/%d: %s" % (seed, number, what), flush=True)
                except sums.CannotSay:
                    continue
    print("sees ok" if not missed else "sees missed %d" % missed)
    print("sees done %d in %d parts" % (tried, parts), flush=True)


def recipes_made(seed, number):
    import make

    return make.recipe(seed, number)


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    os._exit(0)
