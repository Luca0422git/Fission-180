# SPDX-License-Identifier: LGPL-2.1-or-later
"""Texture Map Controls' handles in the 3D view, patterns drawn in their colours, and a wood
grain without seams (known issue "Appearances are drawn, not rendered: patterns show light and
dark only, wood grain can show seams on a free-form face, and Texture Map Controls has no
handles in the 3D view"). Only real input: clicks, drags and typing.

Body = box 0..40 x 0..30 x 10.

  A  Appearance, "Oak" dropped on the body, OK. The grain meets itself at every edge (the
     same spot of the wood on both faces of an edge: one solid block). On the screen its dark
     lines are a deeper, warmer brown than the oak (more red than blue), not the oak only
     darkened.
  B  Double-click Oak under In This Design: the look editor; Pattern colour #1E50FF: the
     grain on the screen turns blue (pixels bluer than red, which oak never has). OK, OK.
  C  MODIFY > Texture Map Controls, a click on the body: four handles in the 3D view (the U
     and V arrows, the turn ring, the scale arrow), each with a value box. Drag the U arrow:
     the pattern follows while it is dragged (several changes during the drag), Offset U
     shows the distance, the pattern moved exactly that much along the arrow, and the arrows
     stand where the pattern went. Drag the V arrow likewise. Turn the ring: Rotation
     follows. Drag the scale arrow out: Scale grows. Type 15 in the U arrow's value box and
     Enter: Offset U 15, and (as in Fusion, Enter in a value box) the dialog is done.
  D  Ctrl+Z: no map; Ctrl+Y: the map again.
  E  Save, close, reopen: the map is in the file, the pattern drawn where it was.
"""

import os

import FreeCAD as App
from PySide import QtCore

from Fission180Tests.gui import arrow_input as ai
from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import looks_steps as k
from Fission180Tests.gui import widget_input as w

V = App.Vector
OAK = (0.72, 0.56, 0.36)
OAK_TILE = 90.0  # mm one repeat of Oak's pattern covers (appearance_textures.TILE)
TOP = V(20, 15, 10)
state = {}


def body():
    return s.bodies()[0]


def stored_map():
    from fission180 import appearance

    return appearance.get_map(body())


def panel():
    p = s.panel()
    return p if p is not None and p.title == "Texture Map Controls" else None


def worst_seam():
    """The largest jump of the pattern (in repeats; whole repeats apart look alike) between
    two faces at the same point of the body."""
    from fission180 import appearance_draw

    seen = {}
    worst = 0.0
    for point, uv, _layer, _alpha in appearance_draw.drawn_points(body().Tip):
        key = tuple(round(c, 4) for c in point)
        for other in seen.get(key, ()):
            for a, b in zip(uv, other):
                gap = abs(a - b) % 1.0
                worst = max(worst, min(gap, 1.0 - gap))
        seen.setdefault(key, []).append(uv)
    return worst, len(seen)


def uv_at(point):
    """The pattern's (u, v) drawn at a corner of the body."""
    from fission180 import appearance_draw

    for where, uv, _layer, _alpha in appearance_draw.drawn_points(body().Tip):
        if (V(*where) - point).Length < 1e-4:
            return uv
    return None


def grain_pixels(half=60):
    """The darkest twentieth of the screen round the top face's middle (the grain lines)."""
    patch = k.screen_patch(TOP, half=half, step=3)
    patch.sort(key=sum)
    return patch[: max(1, len(patch) // 20)]


# -- A ---------------------------------------------------------------------------------------------
def a_open():
    h.fit()
    h.click_empty()
    k.open_appearance()


def a_drop():
    k.drop_look("Oak", TOP)


def a_ok():
    h.task_button("OK")


def a_no_seam():
    groups, triangles = k.pattern_drawn(body().Tip)
    h.check("the grain is drawn", groups == 1 and triangles == 12, (groups, triangles))
    worst, points = worst_seam()
    h.check(
        "the wood meets itself at every edge (no seam)", worst < 1e-4 and points >= 8, (worst, points)
    )


def a_warm():
    h.click_empty()
    dark = grain_pixels()
    warm = sorted(px[2] / max(1.0, px[0]) for px in dark)[len(dark) // 2]
    # oak only darkened keeps oak's blue : red (0.5) at every brightness; its grain is a
    # deeper, warmer brown
    h.check(
        "the grain is a warmer brown than oak darkened",
        warm < OAK[2] / OAK[0] - 0.04,  # (measured: 0.42 now, 0.495 before)
        (round(warm, 3), dark[:4]),
    )
    h.shot("A-oak")


# -- B ---------------------------------------------------------------------------------------------
def b_open():
    k.open_appearance()


def b_edit():
    k.double_click_design("Oak")


def b_colour():
    e = k.editor()
    if h.check("the look editor is open", e is not None):
        h.check("it has a Pattern colour field", hasattr(e, "ink") and e.ink.isEnabled())
        k.type_field(e.ink, "#1E50FF")


def b_blue():
    blue = [px for px in k.screen_patch(TOP, half=60, step=3) if px[2] > px[0] + 30]
    h.check("the grain is drawn blue on the screen", len(blue) >= 20, len(blue))
    h.shot("B-blue-grain")
    e = k.editor()
    if e is not None:
        w.click(e.ok_button)


def b_ok():
    h.check("the editor closed", k.editor() is None)
    h.task_button("OK")


def b_kept():
    from fission180 import appearance

    look = appearance.get(body())["body"]
    want = [round(0x1E / 255.0, 4), round(0x50 / 255.0, 4), round(0xFF / 255.0, 4)]
    h.check("the look keeps its pattern colour", look.get("pattern_color") == want, look)


# -- C ---------------------------------------------------------------------------------------------
def c_open():
    h.click_empty()
    s.menu("MODIFY", "Texture Map Controls")


def c_click():
    h.click(TOP)


def c_handles():
    p = panel()
    if not h.check("Texture Map Controls has the body", p is not None and p.body is body()):
        return
    h.check("four handles in the 3D view", len(p.handles) == 4, len(p.handles))
    keys = sorted(p.value_boxes.boxes) if p.value_boxes is not None else []
    h.check("each with a value box", keys == ["scale", "turn", "u", "v"], keys)
    h.shot("C-handles")


def _watch_writes():
    """Count the map written while a handle is dragged (the pattern follows the drag)."""
    from fission180 import appearance

    state["writes"] = []
    if "set_map" not in state:
        state["set_map"] = appearance.set_map

    def counted(target, options):
        state["writes"].append(dict(options or {}))
        return state["set_map"](target, options)

    appearance.set_map = counted


def _unwatch():
    from fission180 import appearance

    if "set_map" in state:
        appearance.set_map = state["set_map"]


def c_drag_u():
    p = panel()
    if p is None or len(p.handles) != 4:
        return
    arrow = p.handle_by["u"]
    state["u_dir"] = V(arrow.direction)
    state["u_origin"] = V(arrow.origin)
    state["corner_uv"] = uv_at(V(0, 0, 10))
    _watch_writes()
    start = ai.arrow_point(arrow, 0.6)
    h.drag(h.screen_point(start), h.screen_point(start + arrow.direction * 8.0), steps=16)


def c_dragged_u():
    _unwatch()
    p = panel()
    offset = stored_map().get("offset_u", 0.0)
    h.check("Offset U follows the arrow", 4.0 < offset < 12.0, stored_map())
    h.check(
        "the dialog shows it",
        p is not None and abs(p.offset_u.value() - offset) < 0.01,
        p and p.offset_u.value(),
    )
    steps = [w_.get("offset_u", 0.0) for w_ in state["writes"]]
    h.check(
        "the pattern followed while it was dragged",
        len(set(steps)) >= 3 and steps == sorted(steps),
        steps,
    )
    now = uv_at(V(0, 0, 10))
    # Oak is a solid wood block whose grain runs along X (the body's longest side): the
    # pattern moved `offset` mm along the arrow, so the corner shows the wood that was
    # offset mm before it
    h.check(
        "the pattern moved exactly as far as the arrow",
        now is not None
        and state["corner_uv"] is not None
        and abs((now[0] - state["corner_uv"][0]) + offset / OAK_TILE) < 1e-4
        and abs(now[1] - state["corner_uv"][1]) < 1e-4,
        (state["corner_uv"], now, offset),
    )
    h.check("along X, the grain", abs(state["u_dir"].x) > 0.99, state["u_dir"])
    if p is not None and len(p.handles) == 4:
        moved = p.handle_by["u"].origin - state["u_origin"]
        h.check(
            "the arrows stand where the pattern went",
            abs(moved.dot(state["u_dir"]) - offset) < 0.05,
            (moved, offset),
        )


def c_drag_v():
    p = panel()
    if p is None or len(p.handles) != 4:
        return
    arrow = p.handle_by["v"]
    start = ai.arrow_point(arrow, 0.6)
    h.drag(h.screen_point(start), h.screen_point(start + arrow.direction * 5.0), steps=12)


def c_dragged_v():
    offset = stored_map().get("offset_v", 0.0)
    h.check("Offset V follows its arrow", 2.0 < offset < 8.0, stored_map())


def c_turn():
    p = panel()
    if p is None or len(p.handles) != 4:
        return
    ring = p.handle_by["turn"]
    now, target = ring.screen_points(30.0)
    h.drag(h.screen_point(now), h.screen_point(target), steps=16)


def c_turned():
    p = panel()
    turned = stored_map().get("rotation", 0.0)
    h.check("Rotation follows the ring", 10.0 < abs(turned) < 50.0, stored_map())
    h.check("the dialog shows it", p is not None and abs(p.rotation.value() - turned) < 0.01)


def c_grow():
    p = panel()
    if p is None or len(p.handles) != 4:
        return
    arrow = p.handle_by["scale"]
    start = ai.arrow_point(arrow, 0.6)
    h.drag(h.screen_point(start), h.screen_point(start + arrow.direction * 5.0), steps=12)


def c_grown():
    p = panel()
    grown = stored_map().get("scale", 100.0)
    h.check("Scale grows with its arrow", 110.0 < grown < 300.0, stored_map())
    h.check("the dialog shows it", p is not None and abs(p.scale.value() - grown) < 0.01)


def c_type_box():
    p = panel()
    box = p.value_boxes.boxes.get("u") if p is not None else None
    if not h.check("the U arrow's value box", box is not None and box.isVisible()):
        return
    state["before_typed"] = dict(stored_map())
    k.type_field(box, "15", end=QtCore.Qt.Key_Return)


def c_typed():
    want = dict(state.get("before_typed", {}), offset_u=15.0)
    h.check("Offset U 15 typed over the view", stored_map() == want, (stored_map(), want))
    h.check("Enter in the value box finished the dialog", panel() is None)
    state["kept"] = dict(stored_map())
    state["uvs"] = k.pattern_uvs(body().Tip)
    h.click_empty()
    h.shot("C-moved")


# -- D ---------------------------------------------------------------------------------------------
def d_undo():
    s.undo()


def d_undone():
    h.check("Undo: no map", stored_map() == {}, stored_map())


def d_redo():
    s.redo()


def d_redone():
    h.check("Redo: the map again", stored_map() == state["kept"], stored_map())


# -- E ---------------------------------------------------------------------------------------------
def e_save():
    path = os.path.join(h.OUT_DIR, "appearance_texture_handles.FCStd")
    state["path"] = path
    App.ActiveDocument.saveAs(path)
    App.closeDocument(App.ActiveDocument.Name)


def e_reopen():
    App.openDocument(state["path"])
    h.fit()


def e_back():
    h.check("the map is in the file", stored_map() == state["kept"], stored_map())
    now = k.pattern_uvs(body().Tip)
    same = len(now) == len(state["uvs"]) and all(
        abs(a[0] - b[0]) < 1e-5 and abs(a[1] - b[1]) < 1e-5 for a, b in zip(now, state["uvs"])
    )
    h.check("the pattern is drawn where it was", same, (now[:2], state["uvs"][:2]))


h.run(
    "appearance_texture_handles",
    [s.new_design("TextureHandles")]
    + s.box_steps("box", (0, 0, 40, 30), 10, V(6, -6, 0))
    + [
        a_open,
        a_drop,
        a_ok,
        a_no_seam,
        a_warm,
        b_open,
        b_edit,
        b_colour,
        b_blue,
        b_ok,
        b_kept,
        c_open,
        c_click,
        c_handles,
        c_drag_u,
        c_dragged_u,
        c_drag_v,
        c_dragged_v,
        c_turn,
        c_turned,
        c_grow,
        c_grown,
        c_type_box,
        c_typed,
        d_undo,
        d_undone,
        d_redo,
        d_redone,
        e_save,
        e_reopen,
        e_back,
    ],
    paced_by="state",
)
