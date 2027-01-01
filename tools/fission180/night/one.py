# SPDX-License-Identifier: LGPL-2.1-or-later
"""Some recipes in this process, one after the other, through the tools (README.md). Run by fc.sh; by the environment:

    NIGHT_RECIPES   a file with one recipe a line (JSON)
    NIGHT_OUT       a file that gets one line per finished stage (JSON), written at once: what a crash leaves behind
    NIGHT_SHRINK    seconds per recipe: cuts each one down to the steps that matter, instead (a line "small")"""

import copy
import json
import os
import sys
import tempfile
import time
import traceback

import FreeCAD as App
import judge
import recipe as recipes
import sums
from lane_tools import Refused


class Steps:
    """The shapes of the steps in the timeline: making one step must leave those before it as they were. (OpenCASCADE's
    merging of faces once moved curves that they share.)"""

    def __init__(self):
        self.known = {}

    def spoiled(self, built):
        """What is wrong with them; `built`: the last thing done was a new step, so that no other may have changed."""
        now, out = {}, []
        for obj in App.ActiveDocument.Objects:
            if not obj.isDerivedFrom("PartDesign::Feature") or obj.Shape.isNull() or not obj.Shape.Solids:
                continue
            now[obj.Name] = volume, sound = obj.Shape.Volume, obj.Shape.isValid()
            before = self.known.get(obj.Name)
            if before is None:
                continue
            if built and abs(volume - before[0]) > 1e-4 * abs(before[0]) + 1e-3:
                out.append(["spoiled", "%s was %.2f mm3 before this step was made, and is %.2f now" % (obj.Label, before[0], volume)])
            elif before[1] and not sound:
                out.append(["spoiled", "%s was sound before, and FreeCAD calls it invalid now" % obj.Label])
        self.known = now
        return out[:3]


def playing(recipe, lane, doing=lambda what: None):
    """One recipe from its first step to its last change, one stage per next() -> (stage, faults) of the first that
    differs, or None. A hand's places are written into the recipe as it goes (lane_clicks.py).

    CannotSay: this one has no calculated answer."""
    steps, edits = recipe["steps"], recipe["edits"]
    doing("start")
    lane.start("night%s" % recipe["number"])
    timeline = Steps()
    yield
    for n in range(len(steps) + len(edits)):
        k = n - len(steps)
        stage = "step %d %s" % (n + 1, steps[n]["id"]) if k < 0 else "edit %d %s" % (k + 1, json.dumps(edits[k]))
        doing(stage)
        faults = []
        if k >= 0 and recipes.carries_along(recipes.states(recipe)[k], edits[k]):
            raise sums.CannotSay("an outline drawn onto an edge of the part goes along with that edge")
        try:
            if k < 0:
                lane.step(steps, steps[n])
            else:
                lane.change(recipes.states(recipe)[k], edits[k])
        except sums.CannotSay:
            raise
        except Refused as why:
            if "made of one solid" in str(why):
                raise sums.CannotSay("a crumb came off before (compare() found it right), and there is no Shell for two") from None
            if "falls into" in str(why) and recipes.falls_apart(steps[: n + 1] if k < 0 else recipes.states(recipe)[k + 1]):
                raise sums.CannotSay("the walls would hang on nothing, and Fission 180 says so") from None
            faults = [["refused", str(why)]]
        except Exception:
            faults = [["error", traceback.format_exc()]]
        faults += lane.trouble()
        if faults:
            return stage, faults
        red = lane.red()
        if red and "shell" in str(red).lower() and recipes.falls_apart(steps[: n + 1] if k < 0 else recipes.states(recipe)[k + 1]):
            raise sums.CannotSay("the walls would hang on nothing now, and Fission 180 says so")
        faults = [["red", "in error: %s" % "; ".join(red)]] if red else []
        faults += timeline.spoiled(k < 0)
        faults += [list(fault) for fault in judge.compare(lane.shape(), steps[: n + 1] if k < 0 else recipes.states(recipe)[k + 1])]
        if faults:
            now = steps[: n + 1] if k < 0 else recipes.states(recipe)[k + 1]
            if recipes.only_touches(now):
                raise sums.CannotSay("a boss touches the part along a line only, and Fission 180 made it a body of its own")
            return stage, faults
        yield
    return None


def play(recipe, folder, doing=lambda what: None):
    """All of it at once, through the tools."""
    import lane_tools

    lane = lane_tools.Lane(folder)
    stages = playing(recipe, lane, doing)
    try:
        while True:
            next(stages)
    except StopIteration as over:
        return over.value
    finally:
        lane.end()


def smaller(recipe, stage):
    """Recipes with one thing less than this one (which fails at `stage`), the biggest bites first."""
    n = int(stage.split()[1])
    if stage.startswith("step") and (len(recipe["steps"]) > n or recipe["edits"]):
        yield dict(recipe, steps=recipe["steps"][:n], edits=[])
    if stage.startswith("edit") and len(recipe["edits"]) > n:
        yield dict(recipe, edits=recipe["edits"][:n])
    for k in range(len(recipe["edits"])):
        yield dict(recipe, edits=recipe["edits"][:k] + recipe["edits"][k + 1:])
    for step in recipe["steps"][:0:-1]:
        gone = recipes.needs(recipe["steps"], step["id"])
        yield dict(recipe, steps=[s for s in recipe["steps"] if s["id"] not in gone],
                   edits=[e for e in recipe["edits"] if not {e.get("set"), e.get("off"), e.get("on"), e.get("delete")} & gone])
    for k, step in enumerate(recipe["steps"]):
        def but(**new):
            steps = copy.deepcopy(recipe["steps"])
            steps[k].update(copy.deepcopy(new))
            steps[k] = {f: v for f, v in steps[k].items() if v is not None}
            return dict(recipe, steps=steps)

        for i in range(len(step.get("at", ()))):
            if len(step["at"]) > 1:
                yield but(at=step["at"][:i] + step["at"][i + 1:])
        for i in range(len(step.get("corners", ()))):
            if len(step["corners"]) > 1:
                yield but(corners=step["corners"][:i] + step["corners"][i + 1:])
        for i in range(len(step.get("open", ()))):
            if len(step["open"]) > 1:
                yield but(open=step["open"][:i] + step["open"][i + 1:])
        if step.get("head"):
            yield but(head=None, head_d=None, head_deep=None, head_angle=None)
        for field in ("tip", "taper", "and"):
            if step.get(field):
                yield but(**{field: None})
        if step["do"] == "row" and step["by"][1] > 2:
            yield but(by=[step["by"][0], 2])
        if step["do"] == "around" and step["n"] > 2:
            yield but(n=2)
        shape = step.get("shape")
        if shape and shape["kind"] in ("corners", "slot"):
            low_u, low_v, high_u, high_v = recipes.flat_box(shape)
            yield but(shape={"kind": "rect", "at": [(low_u + high_u) / 2, (low_v + high_v) / 2], "size": [high_u - low_u, high_v - low_v]})


def shrink(recipe, folder, seconds):
    """The smallest recipe found in that time that still goes wrong the same way -> (recipe, stage, faults) or None."""
    end = time.time() + seconds
    found = play(recipe, folder)
    if found is None:
        return None
    kind = found[1][0][0]
    best, again = (recipe,) + found, True
    while again and time.time() < end:
        again = False
        for less in smaller(best[0], best[1]):
            if time.time() > end:
                break
            try:
                if not recipes.in_order(less) or not all(recipes.makeable(state) for state in recipes.states(less)):
                    continue
                found = play(less, folder)
            except Exception:  # (its parts do not fit together any more)
                continue
            if found is not None and found[1][0][0] == kind:
                best, again = (less,) + found, True
                break
    return best


def main():
    with open(os.environ["NIGHT_RECIPES"], encoding="utf-8") as lines, open(
        os.environ["NIGHT_OUT"], "a", encoding="utf-8"
    ) as out, tempfile.TemporaryDirectory() as folder:

        def say(**line):
            out.write(json.dumps(line) + "\n")
            out.flush()
            os.fsync(out.fileno())

        for text in lines:
            recipe, began = json.loads(text), time.time()
            key = "%s/%s" % (recipe["seed"], recipe["number"])
            if os.environ.get("NIGHT_SHRINK"):
                small = shrink(recipe, folder, float(os.environ["NIGHT_SHRINK"]))
                say(recipe=key, stage="small", small=small and {"recipe": small[0], "stage": small[1], "faults": small[2]})
                continue
            try:
                found = play(recipe, folder, lambda what: say(recipe=key, stage="doing", what=what))
            except sums.CannotSay as why:
                say(recipe=key, stage="skipped", why=str(why))
                continue
            stage, faults = found or ("end", [])
            say(recipe=key, stage=stage, faults=faults, seconds=round(time.time() - began, 2))
        say(stage="done")
    sys.stdout.flush()
    os._exit(0)  # (FreeCAD's own way out takes long and has nothing to say here)


if __name__ == "__main__":
    main()
