# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE: what the toolpaths do to the part and the stock, in sentences. Every operation is
played in the setup's stock after the ones before it (manufacture_sim) and what is left compared
with the part. One place for the AI's answers, the window's Post Process and NC Program, and the
words Simulate uses: a program that cuts into the part is said everywhere."""

import math

from . import manufacture as cam
from . import manufacture_core as core
from . import warn
from .i18n import tfmt, tjoin, tr

MOST_MOVES = 60000  # (a longer program is not simulated unasked: Simulate, cam_simulate)
_TOPS = {}  # the part's heights of the last setup asked about (model_heights)
_PLAYED = {}  # {which operations, as they were: (the stock's heights after them, the part's)}


def cut_words(area, deepest, at):
    """How much of the part a cut took."""
    return tr(
        "up to {deepest} mm deep over {area} mm2, the deepest at ({point})",
        deepest=core.fmt(deepest, 2),
        area=core.fmt(area, 1),
        point=", ".join(core.fmt(c, 1) for c in at),
    )


def on_purpose(op):
    """May the operation cut below the model as it is drawn: a chamfer, an engraving, a mark?"""
    data = cam.op_data(op)
    spot = (data["options"].get("tool") or {}).get("type") == "spot"
    return data["kind"] in cam.INTENDED_CUTS or spot


def model_heights(setup, stock):
    """The part's top over the simulation's stock grid (setup coordinates; None when the part
    cannot be read), kept while the setup, its bodies and the grid are the same."""
    try:
        key = (setup.Document.Uid, setup.Name, cam.setup_signature(setup), cam.shape_mark(setup))
        key += (tuple(stock.box), stock.cell)
        if _TOPS.get("key") != key:
            _TOPS.update(key=key, heights=cam.part_heights(setup, stock))
        return _TOPS["heights"]
    except Exception as exc:
        warn("manufacture: the part's heights could not be worked out: %s" % exc)
        return None


def play(setup, playing, model, only=None, tick=None):
    """Play a setup's operations one after the other: [{"name", "id", "removed_mm3", and with
    `model` (the part's heights) "new_gouge_mm2", "deepest_gouge_mm", "gouge_at" of what
    the operation itself cut into the part}]. `only`: the ids to compare with the part;
    `tick(what, at, of)`: called before each operation."""
    rows = []
    stock = playing.stock
    last = stock.start_volume() - stock.volume()  # (what was cut before these)
    for at, item in enumerate(playing.operations):
        if tick is not None:
            tick(tr("simulating {operation}", operation=item["label"]), at, len(playing.operations))
        look = model is not None and (only is None or item["name"] in only)
        before = stock.heights.copy() if look else None
        while not playing.done() and playing.steps[playing.at][0] <= at:
            playing.step_moves(1)
        removed = stock.start_volume() - stock.volume()
        row = {"name": item["label"], "id": item["name"], "removed_mm3": round(removed - last, 1)}
        last = removed
        if look:
            found = cam.compare_with_part(stock, model, before)["gouges"]
            if found["cells"]:
                row["new_gouge_mm2"] = found["area_mm2"]
                row["deepest_gouge_mm"] = found["deepest_mm"]
                row["gouge_at"] = found["at"]
        rows.append(row)
    return rows


def _mark(setup, ops):
    """Which toolpaths these are: the design, the setup and every operation's fingerprint (of
    its geometry, options, tool and setup)."""
    return (
        setup.Document.Uid,
        setup.Name,
        tuple((o.Name, cam.result(o).get("fingerprint")) for o in ops),
    )


def against_part(setup, ops, tick=None):
    """What the toolpaths of `ops` do to the part, played after the setup's operations
    before them: {operation id: {"said": [sentences], "wrong": [those that are a mistake
    whatever was meant], "numbers"}} of the ones with something to say; None when that
    could not be worked out (the answers then say so)."""
    names = [o.Name for o in ops]
    every = [o for o in cam.operations(setup) if cam.state(o, setup) == "valid"]
    asked = [i for i, o in enumerate(every) if o.Name in names]
    if not asked:
        return {}
    every = every[: asked[-1] + 1]
    try:
        # (from the stock the operations before it left the last time, when they are the same)
        whole = _mark(setup, every)
        done = [_mark(setup, every[:n]) for n in range(asked[0] + 1)]
        n = next((n for n in range(asked[0], 0, -1) if done[n] in _PLAYED), 0)
        playing = cam.playback(setup, every[n:], before=every[n - 1] if n else None)
        if len(playing.steps) > MOST_MOVES:
            return None
        every = every[n:]
        model = None
        if n:
            heights, model = _PLAYED[done[n]]
            playing.stock.heights[:, :] = heights
        if model is None:
            model = model_heights(setup, playing.stock)
        rows = play(setup, playing, model, names, tick)
        while len(_PLAYED) > 5:
            _PLAYED.pop(next(iter(_PLAYED)))
        _PLAYED[whole] = (playing.stock.heights.copy(), model)
    except Exception as exc:
        warn("manufacture: the toolpaths were not checked against the part: %s" % exc)
        return None
    bottom = cam.frame(setup).stock_box[2]
    out = {}
    for index, (op, row) in enumerate(zip(every, rows)):
        if op.Name not in names:
            continue
        crashes = [c for c in playing.collisions if c["operation"] == index]
        hits = [c for c in playing.hits if c["operation"] == index]
        seen = _sentences(op, row, crashes, hits, bottom, playing.loads.get(index))
        if seen["said"] or seen["wrong"]:
            out[op.Name] = seen
    return out


def _hit(part, operation, depth, point):
    """`part`: which part of the tool is in the stock (manufacture_sim)."""
    where = {"operation": operation, "depth": depth, "point": point}
    if part == "shoulder":
        return tr(
            "{operation}: the tool's shoulder runs into the stock, {depth} mm deep at {point} (only "
            "the flutes cut): use a longer tool, or clear the stock above first.",
            **where
        )
    if part == "shaft":
        return tr(
            "{operation}: the tool's shaft runs into the stock, {depth} mm deep at {point} (only the "
            "flutes cut): use a longer tool, or clear the stock above first.",
            **where
        )
    return tr(
        "{operation}: the tool's holder runs into the stock, {depth} mm deep at {point} (only the "
        "flutes cut): use a longer tool, or clear the stock above first.",
        **where
    )


def _sentences(op, row, crashes, hits, bottom, load):
    said, wrong, numbers = [], [], {}
    data = cam.op_data(op)
    tool = data["options"].get("tool") or {}
    if row.get("new_gouge_mm2"):
        area, deepest, at = row["new_gouge_mm2"], row["deepest_gouge_mm"], row["gouge_at"]
        numbers = {"gouge_mm2": area, "deepest_gouge_mm": deepest, "gouge_at": at}
        text = tr(
            "{operation} cuts into the part: {how}.",
            operation=op.Label,
            how=cut_words(area, deepest, at),
        )
        if on_purpose(op):
            more = tr(
                "Right only if that mark is meant and is not drawn in the model; else raise its "
                "Bottom Height or pick a smaller tool."
            )
            said.append(tjoin(" ", [text, more]))
        else:
            more = tr("Check its picks, heights, tool and stock to leave.")
            wrong.append(tjoin(" ", [text, more]))
    if crashes:
        worst = max(crashes, key=lambda c: c["depth"])
        numbers["rapids_into_stock"] = len(crashes)
        wrong.append(
            tr(
                "{operation} moves into the stock at rapid speed ({depth} mm deep at {point}): raise its Retract / Feed "
                "Height or change the order.",
                operation=op.Label,
                depth=core.fmt(worst["depth"]),
                point=worst["point"],
            )
        )
    if hits:
        worst = max(hits, key=lambda c: c["depth"])
        numbers["holder_hits"] = len(hits)
        wrong.append(_hit(worst["part"], op.Label, core.fmt(worst["depth"]), worst["point"]))
    if tool.get("type") == "tap" and row["removed_mm3"] > 0:
        radius = float(tool["diameter"]) / 2.0
        # (more than a turn's depth of solid metal a hole: a tap cannot drill)
        holes = max(1, len(cam.op_picks(op)))
        turn = math.pi * radius * radius * float(tool.get("pitch") or 1.0)
        if row["removed_mm3"] > holes * turn:
            numbers["tap_into_solid_mm3"] = row["removed_mm3"]
            wrong.append(
                tr(
                    "{operation} runs into solid material: its hole is not drilled as wide or as deep before "
                    "it (a tap breaks). Drill it first, deeper than the tap goes.",
                    operation=op.Label,
                )
            )
    if data["kind"] == "drill":
        lowest = ((cam.result(op).get("stats") or {}).get("min_cut_z")) or 0.0
        if bottom - lowest > 0.01:
            said.append(
                tr(
                    "{operation} goes {depth} mm below the stock: keep that clear (a board under it, no vise "
                    "parallels there).",
                    operation=op.Label,
                    depth=core.fmt(bottom - lowest),
                )
            )
    deep = _deep_pass(op, row["removed_mm3"]) or _heavy_pass(op, load)
    if deep:
        said.append(deep)
    if load is not None and load.down is not None and load.down[0] > 2.0 * load.d + 0.05:
        said.append(
            tr(
                "{operation} goes straight down {depth} mm into solid material, and its tool is {diameter} mm wide: an end "
                "mill cuts badly downwards and breaks. Take the stock above away first (Face), use "
                "Multiple Depths, or a Helix ramp.",
                operation=op.Label,
                depth=core.fmt(load.down[0], 1),
                diameter=core.fmt(load.d),
            )
        )
    return {"said": said, "wrong": wrong, "numbers": numbers}


def _deep_pass(op, removed):
    """A sentence when an operation takes more than its tool's stepdown in one pass, of
    material: `removed` mm3 (a finishing pass along walls roughed before takes a sliver)."""
    data = cam.op_data(op)
    options = data["options"]
    if data["kind"] not in ("face", "contour2d", "pocket2d", "pocket3d", "slot"):
        return ""
    if options["passes"].get("multiple_depths") or not options.get("tool"):
        return ""
    stats = cam.result(op).get("stats") or {}
    heights = stats.get("heights") or cam.op_heights(op)
    depth, step = heights["top"] - heights["bottom"], core.stepdown(options)
    if depth <= 1.5 * step + 1e-6:  # (a little over it is no harm)
        return ""
    if removed < 0.1 * float(options["tool"]["diameter"]) * depth * float(
        stats.get("cut_length") or 0.0
    ):
        return ""
    return tr(
        "{operation} cuts {depth} mm deep in one pass and its tool's stepdown is {step} mm: Multiple Depths "
        "(Passes tab) takes it in steps.",
        operation=op.Label,
        depth=core.fmt(depth),
        step=core.fmt(step),
    )


def _heavy_pass(op, load):
    """A sentence when a pass takes more material at once than an end mill stands, whatever the
    options say (a Bore under 16 mm of stock, a Parallel with nothing cleared before)."""
    if load is None or load.pass_ is None:
        return ""
    deep, wide, at = load.pass_
    return tr(
        "{operation} cuts {depth} mm deep and {width} mm wide in one pass at ({point}), and its tool is {diameter} mm wide: it may "
        "break. Take the material away first (Face, 2D or 3D Adaptive Clearing) or cut in steps.",
        operation=op.Label,
        depth=core.fmt(deep, 1),
        width=core.fmt(wide, 1),
        point=", ".join(core.fmt(c, 1) for c in at),
        diameter=core.fmt(load.d),
    )


def not_played(ops):
    """What is wrong with the operations of a program that was not played (too long): the
    heights inside the stock are known without."""
    found = [(op.Label, cam.heights_inside(op)) for op in ops]
    return [
        tfmt("{operation}: {text}", operation=label, text=text) for label, text in found if text
    ]


def before_posting(groups):
    """(what is wrong, what is only worth knowing): the sentences of against_part for the
    [(setup, operations)] of a program; a note when a setup could not be compared."""
    wrong, said = [], []
    for setup, ops in groups:
        found = against_part(setup, ops)
        if found is None:
            wrong += not_played(ops)
            said.append(
                tr("{setup} was not compared with the part: Simulate does that.", setup=setup.Label)
            )
            continue
        for seen in found.values():
            wrong += seen["wrong"]
            said += seen["said"]
    return wrong, said
