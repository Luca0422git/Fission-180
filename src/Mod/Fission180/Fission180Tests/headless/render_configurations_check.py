# SPDX-License-Identifier: LGPL-2.1-or-later
"""Render every configuration (track/together, part 3; spec:
docs/fission180/dev/briefs/track-together.md) with the real renderer, without a window. The pictures are
measured, not looked at: how many pixels a part covers against how long it is.

    FISSION180_RENDERER=<folder of the renderer> \\
    freecadcmd -c "from Fission180Tests.headless import render_configurations_check as c; c.main()"

  lengths     40, 60 and 100 mm long blocks: at one scale 40 : 60 : 100 pixels, all in the frame, both kinds
              of camera and from a corner; each filling its picture: all as wide; the view as it is
  afresh      each row's picture is, byte for byte, the one of a design made with that row's values
  columns     a hole switched off, a body hidden, another appearance, a lattice's cells: seen in the pictures
  broken      a row that cannot be made is named, the others are made; nothing visible is said
  untouched   the design: its active configuration, Undo, what is open and in front; also after a stop
  stopped     while reading and while rendering: what is finished stays, nothing else is left
  names       rows with the same name in a file, signs a file cannot have, files that are there
  tool        render_picture: its files, its small copy, what it refuses

Prints "render rows BAD <what>" for every failed check, "render rows done <n>" at the end; without a
renderer "render rows skipped: <why>". FISSION180_PARTS="lengths names" runs only those."""

import glob
import json
import os
import tempfile
import time
import traceback

import FreeCAD as App

from . import configurations_matrix_check as m
from .render_check import read

CASES = []
FOLDER = tempfile.mkdtemp(prefix="fission180-render-rows-")
OWN = os.path.join(FOLDER, "temporary")  # (so that what is left behind is this program's)
SIZE = (300, 160)
_count = [0]


def check(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        print("render rows BAD %s %s" % (what, detail), flush=True)
    return ok


def case(run):
    CASES.append(run)
    return run


def near(what, wanted, got, pixels):
    print("| %s | %.4g | %.4g | %+.2g px |" % (what, wanted, got, got - wanted), flush=True)
    return check(abs(got - wanted) <= pixels, what, "%r, not %r within %s px" % (got, wanted, pixels))


# ------------------------------------------------------------------ designs and pictures
def bar(name="Bar", lengths=(("Mid", 60), ("Long", 100)), first=40, deep=20):
    """A block `first` x 20 x deep mm, its length a column, a row more for each of `lengths`."""
    m.new(name)
    m.call("set_parameter", name="long", value="%g mm" % first)
    outline = m.sketch([{"rect": [0, 0, "long", 20]}])
    m.call("extrude", profile=outline, distance=deep, name="Bar")
    m.edit("create")
    m.edit("add_columns", columns=[{"kind": "parameter", "target": "long"}])
    for row, long in lengths:
        m.edit("add", name=row, values={"long": long})
    return App.ActiveDocument


def ids(doc, *names):
    from fission180 import configurations as conf

    rows = conf.load(doc)["rows"]
    return [r["id"] for n in names for r in rows if r["name"] == n] if names else [r["id"] for r in rows]


def options(doc, name, view="front", kind="orthographic", size=SIZE, scene=None, **more):
    from fission180 import render

    camera = render.standard_camera(*render.box_of(render.visible(doc)), view=view, kind=kind, shape=size)
    plain = {"environment": "even", "ground": False, "background": "color", "camera": "view"}
    out = {
        "path": os.path.join(FOLDER, name + ".png"),
        "width": size[0],
        "height": size[1],
        "quality": "draft",
        "transparent": True,
        "camera": camera,
        "scene": dict(render.scene_settings(doc), **dict(plain, **(scene or {}))),
    }
    return dict(out, **more)


def rendered(doc, name, scale="same", rows=None, **more):
    """(the finished run, {row name: pixels})."""
    from fission180 import render_configurations as each

    run = each.Run(doc, options(doc, name, **more), rows or ids(doc), scale)
    run.wait(900.0)
    check(run.state == "done", "%s: done" % name, run.message)
    return run, {n: read(p) for n, p in run.files}


def outline(pixels):
    """(left, top, right, bottom) of what is covered: the edges in pixels, from the alpha, which is a
    part of 1 where an edge goes through a pixel."""
    alpha = pixels[..., 3] / 255.0
    solid = alpha > 0.5
    rows, columns = solid.any(axis=1).nonzero()[0], solid.any(axis=0).nonzero()[0]
    middle_row = alpha[(rows[0] + rows[-1]) // 2]
    middle_column = alpha[:, (columns[0] + columns[-1]) // 2]
    wide, tall = middle_row.sum(), middle_column.sum()
    return columns[0], rows[0], columns[-1] + 1, rows[-1] + 1, wide, tall


# ------------------------------------------------------------------ the cases
@case
def lengths():
    from fission180 import render_core as core

    doc = bar()
    wanted = {"Bar": 40, "Mid": 60, "Long": 100}
    run, made = rendered(doc, "same")
    check(sorted(made) == sorted(wanted), "a picture for every row", sorted(made))
    check([os.path.basename(p) for _n, p in run.files] == ["same-Bar.png", "same-Mid.png", "same-Long.png"],
          "named after the rows, in their order", run.files)  # fmt: skip
    scale = min(SIZE) / run.camera.extent  # pixels in a millimetre
    check(abs(scale - SIZE[0] / core.FIT / 100.0) < 1e-6, "the longest one fills the width", scale)
    for name, long in wanted.items():
        _l, _t, _r, _b, wide, tall = outline(made[name])
        near("same scale, %s: %d mm long" % (name, long), long * scale, wide, 0.6)
        near("same scale, %s: 20 mm high" % name, 20 * scale, tall, 0.6)
    run, made = rendered(doc, "each", "each")
    for name, long in wanted.items():
        _l, _t, _r, _b, wide, tall = outline(made[name])
        fill = min(SIZE[0] / float(long), SIZE[1] / 20.0) / core.FIT
        near("each its own, %s: %d mm long" % (name, long), long * fill, wide, 0.6)
        near("each its own, %s: 20 mm high" % name, 20 * fill, tall, 0.6)
    # the view as it is: made for the 40 mm bar, so the others are cut off
    run, made = rendered(doc, "view", "view")
    scale = min(SIZE) / run.camera.extent
    for name, long in wanted.items():
        wide = outline(made[name])[4]
        room = SIZE[0] / 2.0 + 20 * scale  # (from the bar's end to the picture's edge)
        near("the view as it is, %s" % name, min(long * scale, room), wide, 0.6)
    # from a corner, both kinds of camera: where the corners of the block are, by hand
    for kind in ("orthographic", "perspective"):
        run, made = rendered(doc, "corner_" + kind, view="iso", scene={"camera": kind, "focal_length": 50})
        check(run.camera.kind == kind, "%s: the scene's camera" % kind)
        for name, long in wanted.items():
            corners = [(x, y, z) for x in (0, long) for y in (0, 20) for z in (0, 20)]
            at = run.camera.project(corners, *SIZE)
            left, top, right, bottom = outline(made[name])[:4]
            hand = (at[:, 0].min(), at[:, 1].min(), at[:, 0].max(), at[:, 1].max())
            off = max(abs(a - b) for a, b in zip(hand, (left, top, right, bottom)))
            check(off <= 1.5, "%s, %s: its outline is where a drawing by hand has it" % (kind, name), off)
            check(min(left, top, SIZE[0] - right, SIZE[1] - bottom) >= 3, "%s, %s: in the frame" % (kind, name))
    # half as close: half as long
    run, half = rendered(doc, "half", fit=0.5)
    near("half as close, Long", 100 * SIZE[0] / core.FIT / 200.0, outline(half["Long"])[4], 0.6)


@case
def afresh():
    """Byte for byte the picture of a design made with that row's values, from the same camera."""
    import numpy as np

    from fission180 import render

    look = {"environment": "studio", "ground": True}
    doc = bar("Afresh")
    run, made = rendered(doc, "rows", view="iso", scene=look, transparent=False)
    for name, long in (("Afresh", 40), ("Mid", 60), ("Long", 100)):
        other = bar("One", (), first=long)
        job = render.Job(other, options(other, "one_" + name, scene=look, transparent=False, camera=run.camera))
        job.wait(300.0)
        one = read(job.path)
        worst = int(np.abs(one.astype(int) - made[name].astype(int)).max())
        check(worst == 0, "%s: the picture of a design made afresh" % name, "off by %d of 255" % worst)
        App.closeDocument(other.Name)
    check(np.abs(made["Afresh"].astype(int) - made["Long"].astype(int)).max() > 60, "and the rows differ")


@case
def columns():
    """What a row changes besides a size is in its picture."""
    doc = bar("Columns", ())
    m.call("design_units", units="mm")
    top = {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}
    m.call("hole", face=top, at=[20, 10, 20], diameter=10, through_all=True)
    outline_ = m.sketch([{"rect": [50, 0, 70, 20]}], name="Second")
    m.call("extrude", profile=outline_, distance=20, operation="new_body", name="Second")
    labels = [b.Label for b in m.bodies.list_bodies(doc)]
    first, second = m.body(labels[0]).Name, m.body(labels[-1]).Name
    m.call("appearance", body=first, look="plastic_red")
    m.edit("add_columns", columns=[
        {"kind": "suppress", "target": m.last("PartDesign::Hole")},
        {"kind": "visibility", "target": second},
        {"kind": "appearance", "target": first},
    ])  # fmt: skip
    by = {c["kind"]: c["id"] for c in m.table()["columns"]}
    from fission180 import appearance

    blue = [e["key"] for e in appearance.library() if "blue" in e["key"] and "plastic" in e["key"]][0]
    m.edit("add", name="Whole", values={by["suppress"]: True})
    m.edit("add", name="Alone", values={by["visibility"]: False})
    m.edit("add", name="Blue", values={by["appearance"]: blue})
    _run, made = rendered(doc, "columns", view="top")
    rows = {n: outline(p) for n, p in made.items()}
    scale = (rows["Columns"][2] - rows["Columns"][0]) / 70.0

    def at(name, x, y):
        left, _top, _right, bottom = rows["Columns"][:4]
        return made[name][int(bottom - y * scale), int(left + x * scale)]

    check(at("Columns", 20, 10)[3] == 0 and at("Whole", 20, 10)[3] == 255, "the hole, and none", (at("Columns", 20, 10), at("Whole", 20, 10)))
    check(at("Columns", 60, 10)[3] == 255 and at("Alone", 60, 10)[3] == 0, "the second body, and none", at("Alone", 60, 10))
    red, other = at("Columns", 5, 5), at("Blue", 5, 5)
    check(int(red[0]) > int(red[2]) + 40 and int(other[2]) > int(other[0]) + 40, "red, and blue", (red, other))
    # a lattice without a skin: what is filled differs, the outside does not
    m.new("Lattice")
    outline_ = m.sketch([{"rect": [0, 0, 20, 20]}])
    m.call("extrude", profile=outline_, distance=6, name="Block")
    m.call("lattice", refinement="low", name="Light", cell_shape="x_cell_2_5d", cell_size=6, solidity=15, skin=0)
    from fission180 import lattice, mesh

    doc = App.ActiveDocument
    step = [o for o in doc.Objects if mesh.kind(o) == lattice.KIND][0].Name
    m.edit("create")
    m.edit("add_columns", columns=[{"kind": "size", "target": step, "size": "Solidity"}])
    (column,) = m.table()["columns"]
    m.edit("add", name="Dense", values={column["id"]: 45})
    m.edit("add", name="None", values={column["id"]: 0})
    run, made = rendered(doc, "lattice", view="top")
    area = {n: float((p[..., 3] / 255.0).sum()) for n, p in made.items()}
    scale = min(SIZE) / run.camera.extent
    # (standing walls: seen from above they cover their part of the square)
    for name, part in (("Lattice", 0.15), ("Dense", 0.45)):
        whole = (20 * scale) ** 2
        near("a lattice of %g %%, seen from above" % (100 * part), part * whole, area[name], 0.08 * part * whole)
    check([n for n, _why in run.failed] == ["None"] and "solidity" in run.failed[0][1], "a lattice of 0 %: named", run.failed)


@case
def broken():
    from fission180 import render_configurations as each

    doc = bar("Broken", (("Gone", 0), ("Long", 100)))
    run, made = rendered(doc, "broken")
    check(sorted(made) == ["Broken", "Long"], "the rows that can be made", sorted(made))
    check([n for n, _w in run.failed] == ["Gone"] and "fails" in run.failed[0][1], "the other, and why", run.failed)
    check("Gone" in run.message and "Saved 2 pictures" in run.message, "said", run.message)
    check(not os.path.exists(os.path.join(FOLDER, "broken-Gone.png")), "no picture of it")
    run = each.Run(doc, options(doc, "only"), ids(doc, "Gone"))
    run.wait(300.0)
    check(run.state == "failed" and "Gone" in run.message, "nothing can be made: said", (run.state, run.message))
    m.edit("add_columns", columns=[{"kind": "visibility", "target": m.body("Bar").Name}])
    eye = [c["id"] for c in m.table()["columns"] if c["kind"] == "visibility"][0]
    m.edit("set", configuration="Long", values={eye: False})
    run, made = rendered(doc, "nothing", rows=ids(doc, "Broken", "Long"))
    check(run.failed and "nothing to render" in run.failed[0][1], "nothing visible in it: said", run.failed)


def _state(doc):
    from fission180 import configurations as conf

    return (
        conf.load(doc)["active"], doc.UndoCount, doc.RedoCount, sorted(App.listDocuments()),
        App.ActiveDocument.Name, round(sum(b.Shape.Volume for b in m.bodies.list_bodies(doc)), 6),
        [(o.Name, o.Visibility) for o in doc.Objects if hasattr(o, "Visibility")],
    )  # fmt: skip


def _left():
    """Temporary folders of pictures, copies of the design, jobs that are still listed."""
    from fission180 import render

    return (
        sorted(glob.glob(os.path.join(OWN, "fission180-render-*")))
        + sorted(glob.glob(os.path.join(FOLDER, "**", ".fission180-*"), recursive=True))
        + sorted(glob.glob(os.path.join(FOLDER, "*.part")))
        + [repr(j) for j in render._LIVE]
    )


@case
def untouched():
    doc = bar("Untouched")
    m.edit("activate", configuration="Mid")
    m.call("undo")
    path = os.path.join(FOLDER, "Untouched.FCStd")
    m.call("save", path=path, overwrite=True)
    m.edit("activate", configuration="Mid")
    before, left = _state(doc), _left()
    rendered(doc, "untouched")
    check(_state(doc) == before, "the design is as it was", (_state(doc), before))
    check(_left() == left, "nothing is left behind", _left())
    m.call("undo")
    from fission180 import configurations as conf

    check(conf.load(doc)["active"] == ids(doc)[0], "Undo takes back what the person did last")
    # the design is closed while its pictures are made
    from fission180 import render_configurations as each

    for stage in ("model", "render"):
        run = each.Run(doc, options(doc, "closed"), ids(doc))
        while run.stage != stage or run._read < 1:
            run.poll()
        App.closeDocument(doc.Name)
        run.wait(120.0)
        check(run.state in ("cancelled", "failed") and "closed" in run.message, "closed while %s: said" % stage, run.message)
        check(_left() == left and not App.listDocuments(), "closed: nothing is left", (_left(), list(App.listDocuments())))
        doc = App.openDocument(path)
        App.setActiveDocument(doc.Name)


@case
def stopped():
    from fission180 import render_configurations as each

    doc = bar("Stopped")
    before, left = _state(doc), _left()
    # while the rows are read
    run = each.Run(doc, options(doc, "reading"), ids(doc))
    last = []
    while run._read < 1:
        run.poll()
        last.append(run.progress)
    run.cancel()
    asked = time.time()
    run.wait(30.0)
    check(run.state == "cancelled" and "no picture" in run.message, "stopped while reading", run.message)
    check(time.time() - asked < 2.0, "at once", time.time() - asked)
    check(_state(doc) == before and _left() == left, "reading: nothing is left", (_state(doc), _left()))
    # in the middle of the second picture
    run = each.Run(doc, dict(options(doc, "middle"), quality="final", width=900, height=500), ids(doc))
    while not run.poll() and not (len(run.files) == 1 and run._now and run._now.job.done > 0.0):
        last.append(run.progress) if len(last) < 5 else None
        time.sleep(0.02)
    check(not run.finished, "the second picture is being made", run.message)
    run.cancel()
    asked = time.time()
    run.wait(30.0)
    check(run.state == "cancelled" and "1 of 3 pictures was saved" in run.message, "stopped in the second", run.message)
    check(time.time() - asked < 2.0, "at once, the program too", time.time() - asked)
    names = sorted(os.path.basename(p) for p in glob.glob(os.path.join(FOLDER, "middle*")))
    check(names == ["middle-Stopped.png"], "the first picture stays, no other is there", names)
    check(_state(doc) == before and _left() == left, "rendering: nothing is left", (_state(doc), _left()))
    # the progress never goes back
    run = each.Run(doc, options(doc, "going"), ids(doc))
    seen = []
    while not run.poll():
        seen.append(run.progress)
        time.sleep(0.005)
    check(seen == sorted(seen) and 0.0 <= seen[0] and seen[-1] <= 1.0, "the progress only grows", seen[-5:])


@case
def names():
    from fission180 import render, render_configurations as each

    doc = bar("Names", (("A/B", 60), ("A?B", 70), ("CON", 50), ("Groß", 45)))
    path = os.path.join(FOLDER, "names", "my picture.png")
    os.makedirs(os.path.dirname(path))
    files = [os.path.basename(p) for _i, _n, p in each.plan(doc, ids(doc), path)]
    check(len({f.lower() for f in files}) == 5 and not any(c in "".join(files) for c in '/?'), "a file for each", files)
    run = each.Run(doc, dict(options(doc, "x", size=(64, 48)), path=path), ids(doc))
    run.wait(300.0)
    check(sorted(os.listdir(os.path.dirname(path))) == sorted(files), "those files are made", os.listdir(os.path.dirname(path)))
    check(len(each.replaced(doc, ids(doc), path)) == 5 and len(each.replaced(doc, ids(doc, "CON"), path)) == 1,
          "files that are there are found")  # fmt: skip
    for bad, words in (
        (dict(row_ids=[]), "at least one"),
        (dict(row_ids=ids(doc), scale="huge"), "no scale"),
        (dict(row_ids=ids(doc), path=os.path.join(FOLDER, "no", "x.png")), "does not exist"),
        (dict(row_ids=ids(doc), width=9), "pixels"),
    ):
        given = options(doc, "bad")
        given.update({k: v for k, v in bad.items() if k in ("path", "width")})
        try:
            each.Run(doc, given, bad["row_ids"], bad.get("scale", "same"))
            check(False, "refused: %s" % words)
        except render.RenderError as exc:
            check(words in str(exc), "refused: %s" % words, exc)
    check(not render._LIVE, "what was refused is not listed", render._LIVE)


@case
def tool():
    import base64

    doc = bar("Tool")
    path = os.path.join(FOLDER, "tool.png")
    given = {"path": path, "view": "front", "width": 240, "height": 120, "quality": "draft", "transparent": True}
    before = _state(doc)
    answer = m.headless.call("render_picture", dict(given, configurations=["all"]), m.HOST)
    check(not answer["is_error"], "the tool makes them", answer["text"][:300])
    told = json.loads(answer["text"].split("\n", 1)[1])
    check([f["configuration"] for f in told["files"]] == ["Tool", "Mid", "Long"] and told["scale"] == "same", "told", told)
    wide = [outline(read(f["file"]))[4] for f in told["files"]]
    check(abs(wide[2] / wide[0] - 2.5) < 0.04, "at one scale: 100 is 2.5 times 40", wide)
    small = os.path.join(FOLDER, "small.png")
    open(small, "wb").write(base64.b64decode(answer["image_png_base64"]))
    height, width = read(small).shape[:2]
    check(width <= 768 and height <= 768 and width >= 2 * 240, "one small copy with all of them", (width, height))
    check(_state(doc) == before, "the design is as it was", _state(doc))
    m.refused("exist", "files that are there", "render_picture", **dict(given, configurations=["Mid"]))
    told = json.loads(m.call("render_picture", **dict(given, configurations=["Mid", "long"], overwrite=True, scale="each")).split("\n", 1)[1])
    wide = [outline(read(f["file"]))[4] for f in told["files"]]
    check(abs(wide[0] - wide[1]) < 1.5, "each filling its picture: as wide", wide)
    m.refused("Nobody", "a row that is not there", "render_picture", **dict(given, configurations=["Nobody"]))
    m.refused("scale goes with", "scale alone", "render_picture", **dict(given, scale="each"))
    m.new("Plain")
    outline_ = m.sketch([{"rect": [0, 0, 20, 20]}])
    m.call("extrude", profile=outline_, distance=6, name="Block")
    m.refused("no configurations", "a design without a table", "render_picture", **dict(given, configurations=["all"]))


def main():
    import shutil

    from fission180 import render

    reason = render.problem()
    if reason:
        print("render rows skipped: %s" % reason, flush=True)
        return
    os.makedirs(OWN, exist_ok=True)
    tempfile.tempdir = OWN
    wanted = os.environ.get("FISSION180_PARTS", "").split()
    for run in CASES:
        if wanted and run.__name__ not in wanted:
            continue
        print("render rows start %s" % run.__name__, flush=True)
        try:
            run()
        except Exception as exc:
            traceback.print_exc()
            check(False, run.__name__, exc)
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    tempfile.tempdir = None
    shutil.rmtree(FOLDER, ignore_errors=True)
    print("render rows done %d" % (_count[0] + m._count[0]), flush=True)
