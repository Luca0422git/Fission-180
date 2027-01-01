# SPDX-License-Identifier: LGPL-2.1-or-later
"""Some recipes made by hand in one window, one after the other (README.md): run by win.sh as a scenario of
Fission180Tests/gui, whose harness waits for the program after every click. After the first one that goes wrong the
window closes: what is left of the batch gets a fresh one. NIGHT_RECIPES and NIGHT_OUT as in one.py."""

import json
import os
import sys
import time

sys.path.insert(0, os.environ["NIGHT"])

import FreeCAD as App  # noqa: E402
import lane_clicks  # noqa: E402
import one  # noqa: E402
import sums  # noqa: E402
from Fission180Tests.gui import beginner_input as b  # noqa: E402
from Fission180Tests.gui import harness as h  # noqa: E402

OUT = open(os.environ["NIGHT_OUT"], "a", encoding="utf-8")
TODO = [json.loads(line) for line in open(os.environ["NIGHT_RECIPES"], encoding="utf-8")]
now = {}


def say(**line):
    OUT.write(json.dumps(line) + "\n")
    OUT.flush()
    os.fsync(OUT.fileno())


def begin():
    lane_clicks.first_start()
    more()


def more():
    """The next recipe, if there is one."""
    if not TODO:
        say(stage="done")
        return
    recipe = TODO.pop(0)
    key = "%s/%s" % (recipe["seed"], recipe["number"])
    now.update(recipe=recipe, key=key, began=time.time(), lane=lane_clicks.Lane(b.s["folder"]))
    now["stages"] = one.playing(recipe, now["lane"], lambda what: say(recipe=key, stage="doing", what=what))
    h.add_steps([stage])


def stage():
    try:
        next(now["stages"])
    except StopIteration as over:
        ended(*(over.value or ("end", [])))
    except sums.CannotSay as why:
        say(recipe=now["key"], stage="skipped", why=str(why))
        say(stage="closed")
    else:
        h.add_steps([stage])


def ended(what, faults):
    say(recipe=now["key"], stage=what, faults=faults, seconds=round(time.time() - now["began"], 2), drawn=now["recipe"])
    if faults:
        h.shot("%s-wrong" % now["key"].replace("/", "-"))
        kept = os.path.join(os.environ["FISSION180_SMOKE_OUT"], "%s-wrong.FCStd" % now["key"].replace("/", "-"))
        try:  # (the design as it stood, to look into)
            App.ActiveDocument.saveCopy(kept)
        except Exception as why:
            say(recipe=now["key"], stage="doing", what="not kept: %s" % why)
        say(stage="closed")
        return
    b.close_front()
    if b.dialog() is not None:  # (never saved)
        b.button("Don't Save")
        h.settle()
    more()


b.beginner()
os.environ["FISSION180_USER_DEFAULTS"] = os.environ.get("NIGHT_USER_DEFAULTS", "0")
h.run("window", [begin], check_errors_each_step=False, paced_by="state")
