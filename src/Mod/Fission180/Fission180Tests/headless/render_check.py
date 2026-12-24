# SPDX-License-Identifier: LGPL-2.1-or-later
"""Pictures of the RENDER workspace measured, not looked at (fission180/render.py with the real
renderer), without a window:

    FISSION180_RENDERER=<folder of the renderer> \\
    freecadcmd -c "from Fission180Tests.headless import render_check as c; c.main()"

  light     a matt ball of a known grey under an even light of 1 is as bright as physics says, all
            over; one stop more exposure doubles it; half the brightness halves it
  place     a ball and a turned block cover the pixels that a drawing by hand says they cover,
            orthographic and perspective; so do parts in components moved and turned
  colour    red is red, and the other colours too: solids, a mesh body, a form body, a face with its
            own appearance; a hidden body and one in a hidden component are not there
  decal     a decal's four quarters (red, green, blue, clear) lie where they were laid: on a flat
            face, round a cylinder in a moved component; half solid, half of its colour; hidden: gone
  board     a circuit board shows its pads and traces on the side they are on
  glass     a red ball is seen through a glass plate, not through a painted one
  metal     chrome shows what is around it, a painted block shows its own colour
  ground    the floor is darker where the design shades it, the transparent picture has the shadow
  sun       a post's shadow is as long as the sun's height makes it, and turns with Rotation
  mirror    the image of a ball stands as far under a mirror as the ball stands above it
  cut       what a Section Analysis cuts away is gone, the cut faces are filled
  troubles  a renderer that crashes, a full disk, folders with umlauts: what is said and left
  same      the same scene twice: the same picture, byte for byte
  stop      stopped in the middle: no file, no program, no temporary folder, and the file that was
            there before is untouched
  big       a mesh body of a million triangles
  inches    a design in inches gives the same picture
  settings  saved, opened again, undone; what is refused, and with which words

Prints "[Fission 180] render check ok|BAD <what>" and "[Fission 180] render check done <n>"; without a
renderer "[Fission 180] render check skipped: <why>"."""

import os
import sys
import tempfile
import time

import FreeCAD as App

V = App.Vector
_count = [0]
OUT = os.environ.get("FISSION180_RENDER_OUT")  # a folder: the pictures stay there to be looked at


def say(ok, what, detail=""):
    _count[0] += 1
    print(
        "[Fission 180] render check %s %s%s" % ("ok" if ok else "BAD", what, " (%s)" % (detail,) if str(detail) else ""),
        flush=True,
    )


def _folder():
    if OUT:
        os.makedirs(OUT, exist_ok=True)
        return OUT
    if not _KEPT:
        _KEPT.append(tempfile.mkdtemp(prefix="fission180-render-check-"))
    return _KEPT[0]


_KEPT = []
_longest = [0.0]  # seconds: the longest that a picture held the window's thread


# -- designs -----------------------------------------------------------------------------------------
def design(name="RenderCheck"):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    return doc


def solid(doc, kind, sizes, at=(0, 0, 0), color=None, comp=None, shine=0.0, clear=0.0, turn=None):
    """A body with one primitive in it, with a look of that colour."""
    from fission180 import appearance, components

    body = components.new_body_in(doc, comp, None)
    step = body.newObject("PartDesign::Additive" + kind, kind)
    for key, value in sizes.items():
        setattr(step, key, value)
    body.Placement.Base = V(*at)
    if turn is not None:
        body.Placement.Rotation = App.Rotation(*turn)
    doc.recompute()
    if color is not None:
        appearance.set_body(body, appearance.custom(color, shine, clear))
    return body


def block(doc, size, **how):
    return solid(doc, "Box", dict(zip(("Length", "Width", "Height"), size)), **how)


def ball(doc, radius, **how):
    return solid(doc, "Sphere", {"Radius": radius}, **how)


def picture(doc, name, scene=None, size=(240, 180), camera=None, quality="draft", transparent=False, view="iso",
            kind="orthographic", **more):
    """The picture's pixels (h x w x 3 or 4, 0..255), read back from its file."""
    from fission180 import render

    if camera is None:
        camera = render.standard_camera(*render.box_of(render.visible(doc)), view=view, kind=kind, shape=size)
    path = os.path.join(_folder(), name + ".png")
    options = {"path": path, "width": size[0], "height": size[1], "camera": camera, "quality": quality}
    options.update(transparent=transparent, scene=dict(render.scene_settings(doc), **(scene or {})), **more)
    job = render.Job(doc, options)
    gaps, last = [0.0], [time.time()]

    def tick(_job):  # (between two turns: how long the window would have stood still)
        now = time.time()
        gaps.append(now - last[0])
        last[0] = now

    state = job.wait(600.0, tick)
    _longest[0] = max(gaps)
    if state != "done":
        say(False, name, job.message)
        return None, camera
    return read(path), camera


def read(path):
    """The file as Qt reads it: another reader than the writer's own."""
    import numpy as np
    from PySide import QtGui

    image = QtGui.QImage(path)
    alpha = image.hasAlphaChannel()
    image = image.convertToFormat(QtGui.QImage.Format_RGBA8888)
    data = np.frombuffer(bytes(image.constBits()), dtype=np.uint8).reshape(image.height(), image.width(), 4)
    return data if alpha else data[..., :3]


def linear(values):
    import numpy as np

    from fission180 import render_images as images

    return images.to_linear(np.asarray(values, dtype=np.float64) / 255.0)


EVEN = {"environment": "even", "background": "environment", "ground": False}


# -- the checks ----------------------------------------------------------------------------------------
def light():
    import numpy as np

    from fission180 import render_core as core

    doc = design()
    grey = 0.5  # as the screen shows it: 0.2140 of the light
    ball(doc, 20.0, color=(grey, grey, grey))
    albedo = float(linear(grey * 255.0))
    # a matt plastic: what the surface itself throws back (4 to 9 % at ior 1.5, more at the rim)
    # and, of the rest, the colour's share
    low, high = albedo, albedo + (1.0 - albedo) * 0.10
    pixels, _camera = picture(doc, "light", EVEN, view="front")
    middle = float(linear(pixels[80:100, 110:130]).mean())
    say(low < middle < high, "the matt ball's brightness", "%.4f, between %.4f and %.4f" % (middle, low, high))
    side = float(linear(pixels[80:100, 60:70]).mean())
    say(abs(side - middle) < 0.02, "as bright at its side", "%.4f and %.4f" % (side, middle))
    say(abs(float(linear(pixels[2:8, 2:8]).mean()) - 1.0) < 0.12, "the light itself is white", pixels[4, 4])
    brighter, _camera = picture(doc, "light_exposure", dict(EVEN, exposure=1.0), view="front")
    got = float(linear(brighter[80:100, 110:130]).mean()) / middle
    say(abs(got - 2.0) < 0.05, "one stop is twice the light", "%.3f times" % got)
    darker, _camera = picture(doc, "light_half", dict(EVEN, brightness=50.0), view="front")
    got = float(linear(darker[80:100, 110:130]).mean()) / middle
    say(abs(got - 0.5) < 0.02, "half the brightness is half the light", "%.3f times" % got)
    App.closeDocument(doc.Name)
    # colour strengths come out in proportion: the three channels of one ball
    doc = design()
    color = (0.8, 0.5, 0.3)
    ball(doc, 20.0, color=color)
    pixels, _camera = picture(doc, "light_channels", EVEN, view="front")
    got = linear(pixels[80:100, 110:130]).reshape(-1, 3).mean(axis=0)
    want = linear(np.array(color) * 255.0)
    extra = (got - want) / (1.0 - want)
    say(extra.max() - extra.min() < 0.015 and 0 < extra.min() and extra.max() < 0.1,
        "each channel is the colour's own", [round(float(c), 4) for c in got])
    say(core.samples("draft") < core.samples("final"), "final takes more light paths than draft")
    App.closeDocument(doc.Name)


def _inside(points, shape):
    """Which pixels' middles lie in the convex outline of these points (h x w)."""
    import numpy as np

    h, w = shape
    p = np.unique(np.asarray(points, dtype=np.float64), axis=0)
    order = p[np.lexsort((p[:, 1], p[:, 0]))]

    def chain(rows):
        out = []
        for q in rows:
            while len(out) > 1 and np.cross(out[-1] - out[-2], q - out[-2]) <= 0:
                out.pop()
            out.append(q)
        return out[:-1]

    hull = np.array(chain(order) + chain(order[::-1]))
    y, x = np.mgrid[0:h, 0:w] + 0.5
    inside = np.ones((h, w), dtype=bool)
    for a, b in zip(hull, np.roll(hull, -1, axis=0)):
        inside &= (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]) >= 0
    return inside


def _corners(body):
    from fission180 import bodies

    return [tuple(v.Point) for v in bodies.global_shape(body).Vertexes]


def _overlap(a, b):
    return float((a & b).sum()) / float((a | b).sum())


def place():
    import numpy as np

    size = (480, 360)
    for kind in ("orthographic", "perspective"):
        doc = design()
        ball(doc, 20.0, color=(0.2, 0.4, 0.8))
        pixels, camera = picture(doc, "ball_" + kind, dict(EVEN), size, transparent=True, kind=kind, view="front")
        seen = pixels[..., 3] / 255.0
        count = float(seen.sum())
        if kind == "orthographic":
            radius = 20.0 * min(size) / camera.extent
            want = np.pi * radius ** 2
        else:  # (a ball seen from close shows a little less than half of itself)
            away = float(np.linalg.norm(camera.position))
            angle = np.arcsin(20.0 / away)
            radius = np.tan(angle) / np.tan(camera.extent / 2.0) * min(size) / 2.0
            want = np.pi * radius ** 2
        say(abs(count / want - 1.0) < 0.005, "the ball's area, " + kind, "%.0f of %.0f pixels" % (count, want))
        y, x = np.mgrid[0 : size[1], 0 : size[0]] + 0.5
        middle = (float((x * seen).sum()) / count, float((y * seen).sum()) / count)
        say(abs(middle[0] - size[0] / 2) < 0.3 and abs(middle[1] - size[1] / 2) < 0.3,
            "the ball's place, " + kind, "%.2f, %.2f" % middle)
        App.closeDocument(doc.Name)
        doc = design()
        body = block(doc, (40, 25, 15), at=(7, -3, 11), color=(0.8, 0.4, 0.2), turn=(V(1, 2, 3), 40))
        pixels, camera = picture(doc, "block_" + kind, dict(EVEN), size, transparent=True, kind=kind)
        want = _inside(camera.project(_corners(body), *size), (size[1], size[0]))
        got = _overlap(pixels[..., 3] > 127, want)
        say(got > 0.99, "a turned block's outline, " + kind, "%.4f of it" % got)
        App.closeDocument(doc.Name)


def _color_at(pixels, camera, point, size):
    x, y = camera.project([point], *size)[0]
    here = pixels[int(y) - 2 : int(y) + 3, int(x) - 2 : int(x) + 3]
    return here.reshape(-1, here.shape[-1]).mean(axis=0)


def _is(got, want):
    """The colour's kind: its strong channels are strong, its weak ones weak."""
    strong = [float(g) for g, w in zip(got, want) if w > 0.5]
    weak = [float(g) for g, w in zip(got, want) if w <= 0.5]
    return min(strong) > 1.6 * max(weak + [1.0]) if weak else min(strong) > 150


RED, GREEN, BLUE, YELLOW, CYAN = (0.85, 0.1, 0.1), (0.1, 0.7, 0.15), (0.1, 0.2, 0.85), (0.9, 0.8, 0.1), (0.1, 0.8, 0.8)


def colour():
    import Mesh

    from fission180 import appearance, bodies, components, form, form_cage

    doc = design()
    size = (480, 360)
    red = block(doc, (10, 10, 10), color=RED)
    outer = components.new_component(doc, "Outer")
    outer.Placement = App.Placement(V(40, 0, 0), App.Rotation(V(0, 0, 1), 90))
    inner = components.new_component(doc, "Inner", outer)
    inner.Placement = App.Placement(V(0, 20, 0), App.Rotation(V(1, 0, 0), 90))
    moved = block(doc, (10, 10, 10), at=(3, 0, 0), color=GREEN, comp=inner)
    gone = block(doc, (10, 10, 10), at=(20, 40, 0), color=YELLOW)
    bodies.set_shown(gone, False)
    dark = components.new_component(doc, "Hidden")
    in_dark = block(doc, (10, 10, 10), at=(-20, 40, 0), color=YELLOW, comp=dark)
    bodies.set_shown(dark, False)
    mesh = doc.addObject("Mesh::Feature", "MeshBody")
    mesh.Mesh = Mesh.createBox(10, 10, 10)
    mesh.Placement.Base = V(60, 30, 5)
    if mesh.ViewObject is not None:
        mesh.ViewObject.ShapeColor = CYAN
    two = block(doc, (10, 10, 10), at=(0, 40, 0), color=BLUE)
    step = two.Tip
    top = [n for n in range(1, 7) if step.Shape.Faces[n - 1].CenterOfMass.z > 9.9][0]
    appearance.set_faces(two, step, ["Face%d" % top], appearance.custom(RED, 0.0))
    form.make(doc, [("Form", None, form_cage.box(12, 12, 12, (2, 2, 2)))])
    doc.recompute()
    lump = [b for b in bodies.present_bodies(doc) if any("Cage" in o.PropertiesList for o in b.Group)][0]
    lump.Placement.Base = V(60, 0, 0)
    appearance.set_body(lump, appearance.custom(YELLOW, 0.0))
    doc.recompute()
    pixels, camera = picture(doc, "colours", dict(EVEN), size, transparent=True)

    def top_of(body):
        box = bodies.global_box(body)
        return (box.Center.x, box.Center.y, box.ZMax)

    for what, body, want in (
        ("a red block", red, RED),
        ("a green block in a component in a component, both moved and turned", moved, GREEN),
        ("the red top of a blue block", two, RED),
        ("a form body", lump, YELLOW),
    ):
        got = _color_at(pixels, camera, top_of(body), size)
        say(got[3] > 250 and _is(got[:3], want), "%s is that colour" % what, [int(c) for c in got])
    box = bodies.global_box(two)
    got = _color_at(pixels, camera, (box.Center.x, box.YMin, box.Center.z), size)
    say(_is(got[:3], BLUE), "the blue block's side is blue", [int(c) for c in got])
    got = _color_at(pixels, camera, (60, 30, 10), size)
    say(got[3] > 250, "the mesh body is there", [int(c) for c in got])
    for what, body in (("a hidden body", gone), ("a body in a hidden component", in_dark)):
        got = _color_at(pixels, camera, top_of(body), size)
        say(got[3] < 5, "%s is not there" % what, [int(c) for c in got])
    App.closeDocument(doc.Name)


def decal():
    import numpy as np

    from fission180 import bodies, components
    from fission180 import decal as decals
    from fission180 import render_images as images

    four = np.zeros((64, 64, 4), dtype=np.uint8)
    four[:32, :32], four[:32, 32:], four[32:, :32] = (220, 25, 25, 255), (25, 180, 40, 255), (25, 50, 220, 255)
    path = os.path.join(_folder(), "decal_source.png")
    with open(path, "wb") as handle:
        handle.write(images.png_bytes(four))
    doc = design()
    size = (480, 360)
    plate = block(doc, (40, 40, 5), color=(0.8, 0.8, 0.8))
    comp = components.new_component(doc, "Can")
    comp.Placement = App.Placement(V(70, 10, 0), App.Rotation(V(0, 0, 1), 25))
    can = solid(doc, "Cylinder", {"Radius": 12.0, "Height": 30.0}, color=(0.8, 0.8, 0.8), comp=comp)
    doc.recompute()

    def face(body, test):
        return [n for n, f in enumerate(body.Shape.Faces, 1) if test(f)][0]

    top = "Face%d" % face(plate, lambda f: f.CenterOfMass.z > 4.99)
    side = "Face%d" % face(can, lambda f: "Cylinder" in f.Surface.TypeId)
    flat = decals.make(plate, top, V(20, 20, 5), path, (64, 64))
    turned = App.Rotation(V(0, 0, 1), -25).multVec(V(0, -12, 0))  # (the front, as the design sees it)
    round_ = decals.make(can, side, turned + V(0, 0, 15), path, (64, 64))
    decals.set_options(flat, scale_x=16.0 / flat.BaseWidth, scale_y=16.0 / flat.BaseHeight)
    decals.set_options(round_, scale_x=16.0 / round_.BaseWidth, scale_y=16.0 / round_.BaseHeight)
    doc.recompute()

    def quarters(pixels, camera, obj, what, want=((1, 0, 0), (0, 1, 0), (0, 0, 1), None)):
        middle, x, y, z = decals.centre(obj)
        place = decals.global_place(obj)
        for (a, b), color in zip(((-1, 1), (1, 1), (-1, -1), (1, -1)), want):
            point = middle + x * (a * 4.0) + y * (b * 4.0)
            if obj.Surface == "Cylinder":  # (back onto the round face)
                off = V(point.x, point.y, 0)
                point = V(off.x * 12.0 / off.Length, off.y * 12.0 / off.Length, point.z)
            got = _color_at(pixels, camera, tuple(place.multVec(point)), size)[:3]
            if color is None:
                good = max(got) - min(got) < 12
            else:  # (its own colour, and the few per cent every smooth surface mirrors)
                own = [int(c) for c in four[16 if b > 0 else 48, 16 if a < 0 else 48][:3]]
                extra = linear(np.array(got)) - linear(np.array(own))
                good = _is(got, color) and -0.01 < extra.min() and extra.max() < 0.08
            say(good, "%s, the quarter %+d %+d" % (what, a, b), [int(c) for c in got])

    pixels, camera = picture(doc, "decal_top", dict(EVEN), size, view="top")
    if pixels is not None:
        quarters(pixels, camera, flat, "a decal on a flat face")
        # (2026-12-23: the picture began again at its border: a blue hairline from its other side)
        middle, x, y, _z = decals.centre(flat)
        edge = decals.global_place(flat).multVec(middle + x * 8.0 - y * 4.0)
        column, row = [int(v) for v in camera.project([tuple(edge)], *size)[0]]
        near = pixels[row - 4 : row + 5, column - 4 : column + 5, :3].astype(int)
        spread = int((near.max(axis=(0, 1)) - near.min(axis=(0, 1))).max())
        say(spread < 6, "a decal ends at its border", "%d of 255 apart along its clear edge" % spread)
    pixels, camera = picture(doc, "decal_front", dict(EVEN), size, view="front")
    if pixels is not None:
        quarters(pixels, camera, round_, "a decal round a cylinder in a turned component")
    decals.set_options(flat, opacity=50)
    bodies.set_shown(round_, False)
    pixels, camera = picture(doc, "decal_half", dict(EVEN), size, view="iso")
    if pixels is not None:
        middle, x, y, _z = decals.centre(flat)
        red = _color_at(pixels, camera, tuple(middle - x * 4 + y * 4), size)[:3]
        bare = _color_at(pixels, camera, tuple(middle + x * 4 - y * 4), size)[:3]
        say(bare[1] * 0.4 < red[1] < bare[1] * 0.85 and red[0] > 1.15 * red[1], "half solid: half of the colour",
            ([int(c) for c in red], [int(c) for c in bare]))
        box = bodies.global_box(can)
        here = pixels[..., :3].astype(int)
        x0, _y0 = camera.project([(box.XMin, box.YMax, 0)], *size)[0]
        strong = (here.max(axis=2) - here.min(axis=2) > 60)[:, int(x0) + 10 :]
        say(not strong.any(), "a hidden decal is not there", int(strong.sum()))
    App.closeDocument(doc.Name)


def glass():
    from fission180 import appearance

    seen = {}
    for what in ("glass", "paint"):
        doc = design()
        ball(doc, 8.0, color=RED, at=(0, 20, 0))
        plate = block(doc, (40, 3, 40), at=(-20, -10, -20), color=(0.8, 0.8, 0.8))
        if what == "glass":
            appearance.set_body(plate, appearance.find("glass_clear") or _clear_glass())
        pixels, _camera = picture(doc, "through_" + what, dict(EVEN), view="front", quality="standard")
        seen[what] = [float(c) for c in pixels[85:95, 115:125].reshape(-1, 3).mean(axis=0)]
        App.closeDocument(doc.Name)
    say(seen["glass"][0] > 2.0 * seen["glass"][1], "red is seen through glass", [int(c) for c in seen["glass"]])
    say(seen["paint"][0] < 1.1 * seen["paint"][1], "and not through paint", [int(c) for c in seen["paint"]])


def _clear_glass():
    from fission180 import appearance

    for look in appearance.library():
        if look.get("group") == "Glass":
            return look
    return None


def metal():
    import numpy as np

    from fission180 import appearance

    looks = {look["key"]: look for look in appearance.library()}
    chrome = looks.get("chrome") or [l for l in looks.values() if "hrome" in l.get("label", l["key"])][0]
    spread = {}
    for what in ("chrome", "paint"):
        doc = design()
        body = ball(doc, 20.0, color=(0.75, 0.75, 0.75))
        if what == "chrome":
            appearance.set_body(body, chrome)
        pixels, _camera = picture(doc, "metal_" + what, {"environment": "studio", "ground": False}, transparent=True)
        inside = pixels[60:120, 90:150, :3].astype(float).mean(axis=2)
        spread[what] = float(np.percentile(inside, 95) - np.percentile(inside, 5))
        App.closeDocument(doc.Name)
    say(spread["chrome"] > 1.5 * spread["paint"], "chrome mirrors the lamps",
        "light and dark differ by %.0f, on paint by %.0f" % (spread["chrome"], spread["paint"]))


def fitted():
    """What the picture shows fills it and stands in its middle: a knob on a board, whose box has empty
    corners on top, with both kinds of camera; twice as close is twice as big."""
    from fission180 import render

    doc = design()
    block(doc, (120, 90, 8), color=(0.6, 0.4, 0.2))
    block(doc, (20, 20, 50), color=(0.7, 0.7, 0.7), at=(50, 35, 8))
    size, scene = (320, 200), {"environment": "studio", "ground": False}
    box = render.box_of(render.visible(doc))
    for kind in ("orthographic", "perspective"):
        camera = render.standard_camera(*box, view="iso", shape=size)
        big = []
        for zoom in (1.0, 0.5):
            pixels, _c = picture(doc, "fitted_%s_%g" % (kind, zoom), dict(scene, camera=kind, focal_length=50),
                                 size, camera=camera, transparent=True, fit=zoom)  # fmt: skip
            solid = pixels[..., 3] > 127
            rows, columns = solid.any(axis=1).nonzero()[0], solid.any(axis=0).nonzero()[0]
            room = (rows[0], size[1] - 1 - rows[-1], columns[0], size[0] - 1 - columns[-1])
            big.append(rows[-1] - rows[0] + 1)
            if zoom == 1.0:
                say(abs(room[0] - room[1]) <= 2 and abs(room[2] - room[3]) <= 2 and 6 <= min(room) <= 14,
                    "%s: in the middle, filled" % kind, "room above, below, left, right: %s px" % (room,))
        say(1.8 < big[0] / float(big[1]) < 2.3, "%s: half as close is half as big" % kind, "%d and %d px" % tuple(big))
    App.closeDocument(doc.Name)


def ground():
    doc = design()
    block(doc, (20, 20, 20), color=(0.7, 0.7, 0.7))
    size = (320, 240)
    scene = {"environment": "day", "ground": True, "background": "color", "color": [1.0, 1.0, 1.0]}
    lit, camera = picture(doc, "ground", scene, size)
    far = lit[4:10, 4:10].astype(float).mean()
    darkest = lit[200:].astype(float).min(), lit[:, :40].astype(float).min(), lit[:, -40:].astype(float).min()
    say(far > 250 and min(darkest) < 200, "the shadow on the floor", "white %.0f, shadow %.0f" % (far, min(darkest)))
    clear, _camera = picture(doc, "ground_transparent", scene, size, camera=camera, transparent=True)
    alpha = clear[..., 3]
    half = ((alpha > 25) & (alpha < 230)).mean()
    say(alpha[4, 4] < 5 and half > 0.01, "a transparent picture keeps the shadow", "%.1f %% half open" % (100 * half))
    none, _camera = picture(doc, "ground_none", dict(scene, ground=False), size, camera=camera, transparent=True)
    say(((none[..., 3] > 25) & (none[..., 3] < 230)).mean() < 0.01, "no floor, no shadow")
    App.closeDocument(doc.Name)


def sun():
    """Sunny Day's sun stands 48 degrees high, front left (40 degrees left of the front): a post of 20 mm
    throws a shadow of 20 / tan 48 = 18.0 mm and its own radius to the back right; turned by Rotation 90 (counter-
    clockwise from above) the shadow turns with it. Seen from above."""
    import math

    import numpy as np

    from fission180 import render

    doc = design()
    solid(doc, "Cylinder", {"Radius": 1.0, "Height": 20.0}, color=(0.8, 0.1, 0.1))
    camera = render.core.Camera("orthographic", (0, 0, 100), (0, 0, -1), (0, 1, 0), 60.0)
    for turn in (0.0, 90.0):
        seen, _camera = picture(doc, "sun_%d" % turn, {"environment": "day", "rotation": turn}, (240, 240),
                                camera=camera, transparent=True)
        dark = seen[..., 3].astype(float)
        away = math.radians(50.0 + turn)  # (the sun is at -130 degrees from +X)
        along = np.arange(3.0, 26.0, 0.25)
        row = []
        for d in along:
            x, y = camera.project([(d * math.cos(away), d * math.sin(away), 0.0)], 240, 240)[0]
            row.append(dark[int(y), int(x)])
        row = np.array(row)
        length = along[row > row[:20].mean() / 2.0].max() if row[:20].mean() > 40 else 0.0
        want = 20.0 / math.tan(math.radians(48.0)) + 1.0
        say(abs(length - want) < 0.5, "the sun's shadow, Rotation %d" % turn, "%.1f mm, by hand %.1f" % (length, want))
    App.closeDocument(doc.Name)


def mirror():
    """A ball above a mirror: its image stands as far under the mirror's surface as it stands above."""
    import numpy as np

    from fission180 import appearance, render

    doc = design()
    plate = block(doc, (60, 60, 2), at=(-30, -30, -2))
    appearance.set_body(plate, dict(appearance.custom((0.9, 0.9, 0.9), 1.0, 0.0), key="mirror", group="Metal"))
    ball(doc, 4.0, at=(0, 0, 10), color=(0.9, 0.05, 0.05))
    camera = render.standard_camera((-30, -30, -10), (30, 30, 16))
    seen, _camera = picture(doc, "mirror", EVEN, (320, 240), camera=camera)
    data = seen.astype(int)
    red = (data[..., 0] > 100) & (data[..., 1] < 90)
    for what, z in (("the ball", 10.0), ("its mirror image", -10.0)):
        x, y = camera.project([(0, 0, z)], 320, 240)[0]
        rows, columns = np.nonzero(red)
        near = np.hypot(columns + 0.5 - x, rows + 0.5 - y) < 4.6 * 240 / camera.extent
        off = np.hypot(columns[near].mean() + 0.5 - x, rows[near].mean() + 0.5 - y) if near.any() else 99.0
        # (its outermost ring of pixels is half white: not counted as red)
        size = near.sum() / (3.14159 * (4.0 * 240 / camera.extent) ** 2)
        say(off < 1.0 and 0.82 < size < 1.05, what, "%.2f pixels off, %.0f %% of its size" % (off, 100 * size))
    App.closeDocument(doc.Name)


def cut():
    """What a Section Analysis cuts away is not in the picture, and the cut face is filled. (Without
    a window no analysis shows: the cut is handed to the job.)"""
    from fission180 import render

    doc = design()
    box = block(doc, (40, 40, 20), color=(0.1, 0.1, 0.9))
    inside = box.newObject("PartDesign::SubtractiveBox", "Hollow")
    inside.Length, inside.Width, inside.Height = 20, 20, 10
    inside.AttachmentOffset.Base = inside.Placement.Base = V(10, 10, 5)
    doc.recompute()
    place = App.Placement(V(0, 20, 0), App.Rotation(V(0, 0, 1), V(0, -1, 0)))
    kept = render.shown_cuts
    render.shown_cuts = lambda _doc: [((0, 20, 0), (0, -1, 0), None, place), ((30, 0, 0), (1, 0, 0), None,
        App.Placement(V(30, 0, 0), App.Rotation(V(0, 0, 1), V(1, 0, 0))))]
    camera = render.core.Camera("orthographic", (20, -200, 10), (0, 1, 0), (0, 0, 1), 30.0)
    try:
        seen, camera = picture(doc, "cut", EVEN, (240, 160), camera=camera, transparent=True)
    finally:
        render.shown_cuts = kept
    x0, _y = camera.project([(0, 20, 10)], 240, 160)[0]
    x1, _y = camera.project([(30, 20, 10)], 240, 160)[0]
    area = float((seen[..., 3] / 255.0).sum()) / (160 / 30.0) ** 2
    say(abs(area - 600.0) < 8.0, "half a box, 30 mm of it left by a second cut", "%.1f mm2, by hand 600" % area)
    rim = _color_at(seen[..., :3], camera, (5, 20, 10), (240, 160))
    deep = _color_at(seen[..., :3], camera, (20, 20, 10), (240, 160))
    say(rim[2] > 2 * rim[0] and rim[2] > 1.1 * deep[2], "the cut face is filled, the hollow is behind it", (rim, deep))
    App.closeDocument(doc.Name)


def troubles():
    """A renderer that crashes or cannot start, a place that cannot be written, a full disk: what is said,
    and what is left. Folders with spaces, umlauts and quotes."""
    import errno

    from fission180 import render

    doc = design()
    block(doc, (10, 10, 10), color=(0.9, 0.1, 0.1))
    folder = tempfile.mkdtemp(prefix="Müller's Bilder & Größe ")
    camera = render.standard_camera(*render.box_of(render.visible(doc)))
    options = {"path": os.path.join(folder, "Würfel 100 %.png"), "width": 64, "height": 48, "quality": "draft",
               "camera": camera}
    known, there = render.program, tempfile.tempdir
    tempfile.tempdir = folder  # (the temporary files too: a Windows user called Müller)
    try:
        job = render.Job(doc, options)
        job.wait(120)
        say(job.state == "done" and read(job.path).shape == (48, 64, 3), "a folder with an umlaut and spaces", job.message)
        real = render.program()
        for what, script, words in (
            ("crashes", "kill -SEGV $$", "without a picture"),
            ("says what is wrong", "echo 'Error: out of memory'; exit 3", "out of memory"),
            ("makes no picture and says nothing", "exit 0", "without a picture"),
        ):
            fake = os.path.join(folder, "fake")
            with open(fake, "w") as handle:
                handle.write("#!/bin/sh\n%s\n" % script)
            os.chmod(fake, 0o755)
            render.program = lambda: fake
            job = render.Job(doc, dict(options, path=os.path.join(folder, "none.png")))
            job.wait(60)
            say(job.state == "failed" and words in job.message and not os.path.exists(job.path) and not os.path.exists(job.folder),
                "a renderer that %s" % what, job.message)
        with open(fake, "w") as handle:
            handle.write("no program")
        job = render.Job(doc, dict(options, path=os.path.join(folder, "none.png")))
        job.wait(60)
        say(job.state == "failed" and not os.path.exists(job.folder), "a renderer that is no program", job.message)
        render.program = lambda: real
        save, tried = render.Job._save, []

        def full(self, data, path):
            tried.append(path)
            if len(tried) == 1:
                raise OSError(errno.ENOSPC, "No space left on device", path)
            return save(self, data, path)

        render.Job._save = full
        home = os.environ.get("HOME")
        os.environ["HOME"] = os.path.join(folder, "home")
        os.mkdir(os.environ["HOME"])
        try:
            job = render.Job(doc, dict(options, path=os.path.join(folder, "full.png")))
            job.wait(60)
        finally:
            render.Job._save = save
            os.environ["HOME"] = home or ""
        say(job.state == "done" and os.path.isfile(job.path) and "no space" in job.message and job.path in job.message
            and job.path != os.path.join(folder, "full.png"), "a full disk: the picture is kept elsewhere", job.message)
        usage, render.shutil = render.shutil, type("Full", (), {"disk_usage": staticmethod(
            lambda _folder: type("Usage", (), {"free": 90000000}))})  # fmt: skip
        try:
            render.Job(doc, dict(options, path=os.path.join(folder, "big.png"), width=8000, height=5000))
            say(False, "no room for the renderer's files is told before the work")
        except render.RenderError as exc:
            say("90 MB free, about 451 MB" in str(exc), "no room for the renderer's files is told before the work", exc)
        finally:
            render.shutil = usage
        try:
            render.Job(doc, dict(options, path="/proc/none.png"))
            say(False, "a folder that cannot be written is refused before the work")
        except render.RenderError as exc:
            say("/proc" in str(exc), "a folder that cannot be written is refused before the work", exc)
        left = [n for n in os.listdir(folder) if n.startswith("fission180-render-") or n.endswith(".part")]
        say(left == [], "nothing is left", left)
    finally:
        render.program, tempfile.tempdir = known, there
        import shutil

        shutil.rmtree(folder, ignore_errors=True)
    App.closeDocument(doc.Name)


def rim():
    """A body before the environment has no dark line round it (2026-12-23: Cycles' own mixing of
    the floor's shadow and the environment made the pixels along the edge 16 darker than both)."""
    doc = design()
    block(doc, (20, 20, 20), color=(0.62, 0.63, 0.65))
    scene = {"environment": "studio", "ground": True, "background": "environment"}
    seen, _camera = picture(doc, "rim", scene, (240, 180))
    light = seen.astype(float).mean(axis=2)
    dips = []
    for x in range(80, 160, 4):
        column = light[:, x]
        steps = [y for y in range(8, 172) if abs(column[y] - column[4]) > 3]
        if steps:
            y = steps[0]
            dips.append(min(column[y - 4], column[y + 5]) - column[y - 4 : y + 6].min())
    say(len(dips) > 10 and max(dips) < 8, "no dark line round a body before the environment",
        "%d places, %.0f darker at most" % (len(dips), max(dips or [255])))
    App.closeDocument(doc.Name)


def same():
    doc = design()
    block(doc, (20, 30, 10), color=(0.3, 0.5, 0.8), shine=0.7)
    ball(doc, 9.0, color=(0.9, 0.9, 0.9), at=(20, 0, 9), shine=0.9)
    made = [picture(doc, "same_%d" % n, {"environment": "studio"}, quality="draft")[0] for n in (1, 2)]
    worst = int(abs(made[0].astype(int) - made[1].astype(int)).max())
    say(worst == 0, "the same scene twice", "the largest difference is %d of 255" % worst)
    App.closeDocument(doc.Name)


def _runs(pid):
    try:
        os.kill(pid, 0)
        with open("/proc/%d/stat" % pid) as handle:
            return handle.read().split(")")[-1].split()[0] != "Z"
    except OSError:
        return False


def stop():
    from fission180 import render

    doc = design()
    ball(doc, 20.0, color=(0.6, 0.6, 0.6), shine=0.8)
    folder = tempfile.mkdtemp(prefix="fission180-render-stop-")
    path = os.path.join(folder, "stopped.png")
    camera = render.standard_camera(*render.box_of(render.visible(doc)))
    options = {"path": path, "width": 1600, "height": 1200, "quality": "final", "camera": camera}
    job = render.Job(doc, options)
    while not job.poll() and job.done <= 0.0 and job.elapsed < 120:
        time.sleep(0.02)
    process, inside = job._process, job.folder
    pid = process.pid if process is not None else None
    say(pid is not None and _runs(pid) and 0.0 < job.done < 1.0, "it was in the middle", "%.0f %%" % (100 * job.done))
    asked = time.time()
    job.cancel()
    job.wait(20.0)
    say(job.state == "cancelled", "it says it was stopped", job.message)
    say(time.time() - asked < 2.0, "at once", "%.2f s" % (time.time() - asked))
    say(os.listdir(folder) == [] and not os.path.exists(inside), "no file is left", os.listdir(folder))
    say(pid is not None and not _runs(pid), "no program is left")
    with open(path, "w") as handle:
        handle.write("mine")
    job = render.Job(doc, dict(options, quality="draft"))
    while not job.poll() and job.stage != "render" and job.elapsed < 120:
        time.sleep(0.02)
    job.cancel()
    job.wait(20.0)
    with open(path) as handle:
        say(handle.read() == "mine", "the file from before is untouched")
    render._LIVE.clear() if not render._LIVE else say(False, "a job is still listed", len(render._LIVE))
    os.remove(path)
    os.rmdir(folder)
    App.closeDocument(doc.Name)


def big():
    import Mesh

    doc = design()
    mesh = doc.addObject("Mesh::Feature", "Big")
    mesh.Mesh = Mesh.createSphere(50.0, 710)
    count = mesh.Mesh.CountFacets
    began = time.time()
    pixels, camera = picture(doc, "big", dict(EVEN), (480, 360), transparent=True, view="front")
    took = time.time() - began
    if pixels is not None:
        want = 3.14159265 * (50.0 * 360 / camera.extent) ** 2
        got = float((pixels[..., 3] / 255.0).sum())
        say(count > 900000 and abs(got / want - 1) < 0.01, "a big mesh body",
            "%d triangles in %.0f s, %.0f of %.0f pixels" % (count, took, got, want))
        say(_longest[0] < 4.0, "the window never stood still for long", "%.1f s at most" % _longest[0])
    App.closeDocument(doc.Name)


def inches():
    from fission180 import design_units

    made = []
    for schema in (0, 3):  # mm, inches
        doc = design()
        design_units.set_units(doc, schema)
        block(doc, (25.4, 50.8, 12.7), color=(0.3, 0.5, 0.8))
        made.append(picture(doc, "units_%d" % schema, {"environment": "studio"})[0])
        App.closeDocument(doc.Name)
    App.Units.setSchema(0)
    say((made[0] == made[1]).all(), "a design in inches gives the same picture")


def settings():
    from fission180 import render

    doc = design()
    say(render.store(doc) is None, "a design without settings has no object for them")
    say(render.scene_settings(doc) == render.core.settings(), "it has the defaults")
    render.change_scene(doc, {"environment": "day", "focal_length": 85, "color": "#102030"})
    say(doc.UndoNames[:1] == ["Scene Settings"], "one undo step", doc.UndoNames)
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-render-save-"), "scene.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    got = render.scene_settings(doc)
    say(got["environment"] == "day" and got["focal_length"] == 85 and abs(got["color"][2] - 0x30 / 255.0) < 1e-6,
        "saved and opened again", got["environment"])
    doc.UndoMode = 1
    render.change_scene(doc, {"environment": "dark"})
    doc.undo()
    say(render.scene_settings(doc)["environment"] == "day", "undone")
    doc.redo()
    say(render.scene_settings(doc)["environment"] == "dark", "and redone")
    steps = len(doc.UndoNames)
    for changes, words in (
        ({"focal_length": 5}, "Focal Length is between 10 and 500"),
        ({"environment": "moon"}, "Environment is one of"),
        ({"color": "white"}, "#rrggbb"),
        ({"sun": 1}, "no scene setting called sun"),
    ):
        try:
            render.change_scene(doc, changes)
            said = "nothing"
        except render.RenderError as exc:
            said = str(exc)
        say(words in said, "%s is refused" % changes, said)
    say(len(doc.UndoNames) == steps, "and nothing was changed")
    for options, words in (
        ({"width": 9000, "height": 100}, "16 to 8000"),
        ({}, "nothing to render"),
        ({"path": os.path.join(_folder(), "no such folder", "never.png")}, "does not exist"),
    ):
        if "path" in options:
            block(doc, (1, 1, 1))
        whole = {"path": os.path.join(_folder(), "never.png"), "width": 100, "height": 100}
        whole["camera"] = render.standard_camera((0, 0, 0), (1, 1, 1))
        whole.update(options)
        try:
            render.Job(doc, whole)
            said = "nothing"
        except render.RenderError as exc:
            said = str(exc)
        what = "a folder that is not there" if "path" in options else options or "an empty design"
        say(words in said, "%s is refused" % what, said)
    App.closeDocument(doc.Name)
    os.remove(path)
    os.rmdir(os.path.dirname(path))


def board():
    """What is printed on a circuit board is on it: a pad is gold, the mask beside it green, on both sides."""
    from fission180 import electronics
    from fission180 import electronics_board3d as b3d
    from fission180.ecad import board_ops, model

    mm, size = 1_000_000, (480, 360)
    doc = design("Printed")
    drawn = model.new_design("Printed")
    board_ops.set_outline(drawn, board_ops.rectangle(0, 0, 30 * mm, 20 * mm))
    drawn.board.tracks.append(model.Track(5 * mm, 5 * mm, 15 * mm, 5 * mm, 2 * mm, "B.Cu", uid="t"))
    board_ops.add_mounting_hole(drawn, 20 * mm, 12 * mm, 2 * mm, 6 * mm)
    b3d.update(electronics.create(doc, "Printed", design=drawn))
    for view, z in (("top", 1.6), ("bottom", 0.0)):
        pixels, camera = picture(doc, "board_" + view, dict(EVEN), size, view=view)
        if pixels is None:
            continue
        pad, mask, trace = (_color_at(pixels, camera, (x, 20 - y, z), size)[:3] for x, y in ((22, 12), (8, 12), (10, 5)))
        words = [[int(c) for c in one] for one in (pad, mask, trace)]
        say(pad[0] > 1.3 * pad[2] and pad[0] > pad[1] and pad[0] > 1.5 * mask[0], "a board from the %s: its pad is bare copper" % view, words)
        say(mask[1] > 1.2 * mask[0], "a board from the %s: green beside it" % view, words)
        lighter = float(trace[1]) - float(mask[1])
        say(lighter > 8 if view == "bottom" else abs(lighter) < 4, "a board from the %s: the trace is on the back only" % view, words)


CHECKS = (light, place, fitted, colour, decal, board, glass, metal, ground, sun, mirror, cut, rim, same, stop,
          troubles, big, inches, settings)


def main(names=None):
    import shutil
    import traceback

    from fission180 import render

    reason = render.problem()
    if reason:
        print("[Fission 180] render check skipped: %s" % reason, flush=True)
        return
    names = names or os.environ.get("FISSION180_RENDER_CHECKS", "").split()
    for check in CHECKS:
        if names and check.__name__ not in names:
            continue
        began = time.time()
        try:
            check()
        except Exception:
            say(False, check.__name__, traceback.format_exc())
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        print("[Fission 180] render check %s took %.1f s" % (check.__name__, time.time() - began), flush=True)
    if _KEPT:
        shutil.rmtree(_KEPT[0], ignore_errors=True)
    print("[Fission 180] render check done %d" % _count[0], flush=True)
    sys.stdout.flush()
