# SPDX-License-Identifier: LGPL-2.1-or-later
"""The headless calls of the RENDER workspace's AI tools (runner.py runs session() after its own, so
every tool of the catalogue is called). A red block is rendered and the picture that was saved is
looked at: red in its middle, open where nothing is. Where there is no renderer (FISSION180_RENDERER
names its folder) the same calls must be refused with that reason. More: render_check.py.

    freecadcmd -c "from Fission180Tests.headless import render_calls as c; c.main()"

runs these calls alone."""

import json
import os


def _data(answer):
    text = answer["text"]
    return json.loads(text[text.index("{") :])


def _defaults(answer, run):
    data = _data(answer)
    ok = data["environment"] == "studio" and data["color"] == "#ffffff" and data["aspect"] == "view"
    return None if ok else "not the defaults: %s" % data


def _changed(answer, run):
    data = _data(answer)
    ok = (data["environment"], data["rotation"], data["aspect"]) == ("even", 40, "4:3")
    return None if ok else "%s" % data


def _red(answer, run):
    from Fission180Tests.headless import render_check

    data = _data(answer)
    pixels = render_check.read(data["file"])
    if pixels.shape != (120, 160, 4):
        return "the picture is %s" % (pixels.shape,)
    r, g, b, a = (int(c) for c in pixels[60, 80])
    if not (a == 255 and r > 2 * max(g, b)):
        return "the middle is %s" % ((r, g, b, a),)
    if pixels[2, 2, 3] != 0:
        return "the corner is not open"
    if not answer.get("image_png_base64"):
        return "no picture to look at"
    return None


def _two(answer, run):
    data = _data(answer)
    if len(data["files"]) != 2 or data["not_done"]:
        return "not a picture of both: %s" % data
    return next(filter(None, (_red(dict(answer, text=json.dumps(f)), run) for f in data["files"])), None)


def _lamp(**wanted):
    def check(answer, run):
        lamps = _data(answer)["lamps"]
        ok = len(lamps) == 1 and all(lamps[0][k] == v for k, v in wanted.items())
        return None if ok else "%s" % lamps

    return check


def _own_picture(answer, run):
    data = _data(answer)
    ok = (data["environment"], data["picture"]) == ("picture", "sky.png")
    return None if ok else "%s" % data


TURN = {"view": "iso", "width": 96, "height": 72, "count": 3, "quality": "draft"}


def _time(answer, run):
    data = _data(answer)
    return None if data["pictures"] == 3 and 0.1 < data["seconds"] < 200 else "%s" % data


def _turned(answer, run):
    data = _data(answer)
    names = sorted(os.listdir(data["path"]))
    ok = names == ["frame_%05d.png" % n for n in (1, 2, 3)] and answer.get("image_png_base64")
    return None if ok else "%s %s" % (data, names)


def _sky():
    """A picture of surroundings, made here: a grey sky over a dark ground."""
    import tempfile

    import numpy as np

    from fission180 import render_images as images

    path = os.path.join(tempfile.mkdtemp(prefix="fission180-render-calls-"), "sky.png")
    pixels = np.full((64, 128, 3), 180, np.uint8)
    pixels[32:] = 70
    with open(path, "wb") as handle:
        handle.write(images.png_bytes(pixels))
    return path


def session():
    from fission180 import render

    reason = render.problem()
    if reason:
        print("[Fission 180] render calls: no picture is made here, skipped: %s" % reason)
    good = {"check": _red} if reason is None else {"expect": "error", "contains": ["Not done: "]}
    exists = {"expect": "error"}
    if reason is None:
        exists["contains"] = ["exists"]
    return [
        {"tool": "new_design", "args": {"name": "Portrait"}},
        {"tool": "render_picture", "args": {"path": "{tmp}/nothing.png"}, "expect": "error"},
        {
            "tool": "primitive",
            "save": "portrait",
            "args": {"kind": "box", "plane": "XY", "length": 30, "width": 20, "height": 10},
        },
        {"tool": "appearance", "args": {"body": "$portrait", "color": [0.9, 0.05, 0.05]}},
        {"tool": "scene_settings", "args": {}, "check": _defaults},
        {
            "tool": "scene_settings",
            "args": {"environment": "even", "rotation": 40, "aspect": "4:3", "ground": False},
            "contains": ["changed"],
            "check": _changed,
        },
        {"tool": "scene_settings", "args": {"focal_length": 3}, "expect": "error"},
        {"tool": "scene_settings", "args": {"color": "white"}, "expect": "error"},
        {"tool": "scene_settings", "args": {"environment": "picture"}, "expect": "error", "contains": ["choose one"]},
        {"tool": "scene_settings", "args": {"picture": "{tmp}/none.hdr"}, "expect": "error", "contains": ["no file"]},
        {"tool": "scene_settings", "args": {"picture": _sky()}, "check": _own_picture},
        {"tool": "scene_settings", "args": {"environment": "even"}},
        {"tool": "render_lamp", "args": {}, "contains": ['"lamps":[]']},
        {"tool": "render_lamp", "args": {"action": "change", "brightness": 5}, "expect": "error"},
        {
            "tool": "render_lamp",
            "args": {"action": "add", "kind": "spot", "at": [15, 10, 10], "brightness": 20},
            "check": _lamp(name="Spot", brightness=20, at=[15, 10, 10]),
        },
        {
            "tool": "render_lamp",
            "args": {"action": "change", "kind": "box", "rename": "Key", "color": "#ffeedd"},
            "check": _lamp(name="Key", kind="box", color="#ffeedd", brightness=20),
        },
        {"tool": "render_lamp", "args": {"action": "add", "distance": -4}, "expect": "error"},
        {"tool": "canvas_render", "args": {}, "expect": "error"},
        {"tool": "render_turntable", "args": {"view": "iso"}, "expect": "error"},
        dict({"tool": "render_turntable", "args": dict(TURN, only_time=True)}, **dict(good, **({"check": _time} if reason is None else {}))),
        dict(
            {"tool": "render_turntable", "args": dict(TURN, path="{tmp}/round")},
            **dict(good, **({"check": _turned} if reason is None else {}))
        ),
        {"tool": "scene_settings", "args": {"blur": True, "focus": [1, 2, 3], "f_number": 4}, "contains": ['"blur":true']},
        {"tool": "scene_settings", "args": {"focus": [1, 2]}, "expect": "error"},
        dict(
            {
                "tool": "render_picture",
                "args": {
                    "path": "{tmp}/portrait.png",
                    "view": "iso",
                    "width": 160,
                    "quality": "draft",
                    "transparent": True,
                },
            },
            **good
        ),
        dict(
            {
                "tool": "render_picture",
                "args": {"path": "{tmp}/portrait.png", "view": "iso", "width": 160, "quality": "draft"},
            },
            **exists
        ),
        {
            "tool": "render_picture",
            "args": {"path": os.path.join("{tmp}", "no", "such", "a.png")},
            "expect": "error",
        },
        {"tool": "scene_settings", "args": {"reset": True}, "check": _defaults},
        {"tool": "render_lamp", "args": {"action": "remove"}, "contains": ["Removed Key", '"lamps":[]']},
        # (one picture for each configuration; more: render_configurations_check.py)
        {
            "tool": "render_picture",
            "args": {"path": "{tmp}/sizes.png", "configurations": ["all"]},
            "expect": "error",
            "contains": ["Not done: "],
        },
        {
            "tool": "render_picture",
            "args": {"path": "{tmp}/sizes.png", "scale": "each"},
            "expect": "error",
            "contains": ["scale goes with configurations"],
        },
        {"tool": "scene_settings", "args": {"environment": "even", "ground": False}},  # (no shadow)
        {"tool": "edit_configurations", "args": {"action": "create"}},
        {"tool": "edit_configurations", "args": {"action": "add", "name": "Second"}},
        dict(
            {
                "tool": "render_picture",
                "args": {
                    "path": "{tmp}/sizes.png",
                    "configurations": ["all"],
                    "view": "iso",
                    "width": 160,
                    "height": 120,
                    "quality": "draft",
                    "transparent": True,
                },
            },
            **(dict(good, check=_two) if reason is None else good)
        ),
    ]


def main():
    import tempfile

    from Fission180Tests.headless import runner

    run = runner.Run(tempfile.mkdtemp(prefix="fission180-headless-"))
    runner.run_session(run, session(), "")
    for r in run.results:
        print("[Fission 180] render calls", r["status"].upper(), r["label"], r["problems"])
    print("[Fission 180] render calls done %d" % len(run.results))
