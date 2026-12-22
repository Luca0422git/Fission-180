# SPDX-License-Identifier: LGPL-2.1-or-later
"""What misled the readers of the blind rounds (docs/fission180/dev/hunt-reports/
ai-blind-round-1.md), each as they met it: the AI's tools in real FreeCAD without a window. Run by
Fission180Tests/unit/test_ai_blind_freecad.py. Prints "ai blind check BAD <what>" for every failed
check and "ai blind check done <n>" at the end."""

import json
import os
import traceback

import FreeCAD as App

from fission180.ai import executor, headless

_COUNT = [0]
_HOST = []


def _print(ok, what, got=""):
    _COUNT[0] += 1
    print(
        "ai blind check %s %s%s" % ("ok" if ok else "BAD", what, "" if ok else " | got: %s" % (got,)),
        flush=True,
    )


def call(tool, **args):
    """(ok, text) of a tool call."""
    answer = executor.run(tool, args, _HOST[0])
    return not answer.get("is_error"), answer["text"]


def data(text):
    """The JSON of an answer."""
    return json.loads(text[text.index("{") :])


def do(tool, **args):
    ok, text = call(tool, **args)
    if not ok:
        raise RuntimeError("%s %s: %s" % (tool, args, text))
    return text


def new():
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    do("new_design")


def plate(width=60, depth=15, radius=10):
    """A plate whose width is a parameter, its four corners rounded, and a second plate."""
    do("set_parameter", name="Width", value=width)
    do("create_sketch", plane="XY", name="Outline",
       geometry=[{"rect": [0, 0, 80, "Width"], "name": "plate"}])  # fmt: skip
    do("extrude", profile="Sketch1", distance=depth)
    do("fillet", edges={"parallel": "Z", "count": 4}, radius=radius)


# -- the cases --------------------------------------------------------------------------------
def out_of_date():
    """A red step: every tool that looks at the body says it is an old shape, and since when."""
    new()
    plate(radius=22)  # (four rounds of 22 fit in 60, not in 40)
    fillet = App.ActiveDocument.findObjects("PartDesign::Fillet")[0].Name
    body = App.ActiveDocument.findObjects("PartDesign::Body")[0].Name
    for tool, args in (("inspect_design", {}), ("physical_properties", {})):
        _print("OUT OF DATE" not in call(tool, **args)[1], "%s: nothing old in a good design" % tool)
    call("set_parameter", name="Width", value=40)
    text = call("inspect_design")[1]
    size = data(text)["bodies"][0]["bbox_mm"]["size"]
    _print(size == [80, 40, 15] and "without that step" in text, "shown without its rounds", size)
    for tool, args in (
        ("inspect_design", {}),
        ("check_design", {}),
        ("physical_properties", {}),
        ("measure", {"a": {"body": body}}),
        ("query_geometry", {"faces": {"normal": [0, 0, 1]}}),
        ("render", {}),
        ("export", {"path": App.getTempPath() + "old.step", "format": "step"}),
    ):
        text = call(tool, **args)[1]
        first = text.split("\n")[0]
        _print("OUT OF DATE" in first and fillet in first, "%s says the shape is old" % tool, first)
    for tool in ("inspect_design", "check_design"):
        rows = data(call(tool)[1]).get("out_of_date")
        _print(rows == [{"body": body, "since": fillet}], "%s: which body, since which step" % tool, rows)
    plan = call("plan_approach", request="make it 5 mm longer")[1]
    _print("1 step is red" in plan and fillet in plan, "plan_approach names the red step", plan[:300])
    do("edit_step", step=fillet, set={"radius": 10})
    text = call("inspect_design")[1]
    _print("OUT OF DATE" not in text and "out_of_date" not in text, "repaired: nothing is old")
    # the reader's own design: the red step keeps the solid of before, 60 wide instead of 40
    here = os.path.dirname(os.path.realpath(__file__))
    path = os.path.normpath(os.path.join(here, *([".."] * 5), "tools/fission180/ai_tasks/data/Cover plate.FCStd"))
    if os.path.exists(path):  # (not in an installed Fission 180)
        do("open_design", path=path)
        text = call("inspect_design")[1]
        size = data(text)["bodies"][0]["bbox_mm"]["size"]
        _print(size == [80, 60, 15] and "the last good shape" in text, "the shape of before", text[:300])


CASES = (out_of_date,)


def main():
    _HOST.append(headless.HeadlessHost())
    for case in CASES:
        try:
            case()
        except Exception:
            _print(False, "%s raised" % case.__name__, traceback.format_exc().replace("\n", " / "))
    print("ai blind check done %d" % _COUNT[0], flush=True)
