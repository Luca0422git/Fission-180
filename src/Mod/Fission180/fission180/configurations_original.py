# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the original configuration (the first row) says about the others, so that a row is the same part
whatever row was shown before it. No Qt. Kept in the table beside the rows:

"signs"  which way each size of a sketch was drawn there. A width of -20 mm turns the sketch inside
         out: a row with one has a step that fails, as Change Parameters refuses it. (An offset may
         change sides: parameters._problems.)
"home"   where the jointed parts stand there. In a row that switches off what a part is jointed to
         nothing holds that part: it stands where the original has it (or where the person put it in that
         very row: "own"). It stayed where the row before had it (2026-12-23).
"frames" the frames as wide as the words of their text there, and the size each has now: the frame a text
         gets by itself. It follows the words of every row: "XL" in the frame of an "S" was broken between
         its letters over two lines. A frame drawn wider, or held by a dimension, stays (2026-12-23).
"held"   where such a part stood before it was let go, for the row that holds it again: an angle it
         was turned to is not lost. "put": where it was put in the row shown now.
"""

import math

from . import joints, parameters, text, text_core

NEAR = 1e-7


# -- which way the sizes were drawn --------------------------------------------------------------
def note(doc, table):
    """Called before a change of the table: what the original has now, when it is the one shown."""
    if table["active"] != table["rows"][0]["id"]:
        return
    signs = {}
    for (name, index), sign in parameters.signs_of(doc).items():
        sketch = doc.getObject(name)
        if parameters.expressions_of(sketch).get(".Constraints[%d]" % index):
            signs["%s:%d" % (name, index)] = [sign, parameters._constraint_print(sketch, index)]
    table["signs"] = signs
    table["home"] = {p.Name: joints._plc_list(p.Placement) for p in _jointed(doc)}
    table.pop("frames", None)
    frames = {}
    for obj in (o for o in doc.Objects if text.is_text(o)):
        size = _frame(obj)
        # (before 2026-12-23 a frame was made as wide as the formula: its quotes counted)
        if size and any(n and _same_size(size[2:], n) for n in (_needed(doc, obj), _needed(doc, obj, True))):
            frames[obj.Name] = list(size[2:])
    if frames:
        table["frames"] = frames


def signs(doc, table):
    """{(sketch, index now): sign} for parameters.broken_problems."""
    found = {}
    for key, (sign, print_) in (table.get("signs") or {}).items():
        name, index = key.rsplit(":", 1)
        now = parameters._find_print(doc, (name, int(index)), print_)
        if now is not None:
            found[(name, int(now.split("[", 1)[1].rstrip("]")))] = sign
    return found


# -- a frame as wide as its words ----------------------------------------------------------------
def _frame(obj):
    """(corner, angle, width, height) of the frame lines of a text that wraps, or None."""
    if obj is None or obj.TextType != "Text" or not getattr(obj, "WrapLines", False):
        return None
    return text.read_frame(obj.Sketch, list(obj.FrameIds)) if obj.Sketch is not None else None


def _needed(doc, obj, typed=False):
    """[width, height] of the frame the words of a text fill (typed: its formula), or None when they
    cannot be read."""
    try:
        words = obj.Text if typed else text_core.evaluate(obj.Text, text.parameter_lookup(doc))
        font = text.resolve_font(obj.Font, obj.Bold, obj.Italic)[0]
        size = text_core.text_extent(words, font, obj.TextHeight.Value, obj.CharacterSpacing)
    except (ValueError, KeyError):
        return None
    return list(size) if size[0] > NEAR else None


def _same_size(a, b):
    return all(abs(x - y) <= 1e-5 for x, y in zip(a, b))


def fit_frames(doc, table):
    """The frames that follow their words, for the words and sizes the design has now. The side the
    words are aligned to stays where it is. True when one changed (the caller recomputes)."""
    done = False
    for name, size in list((table.get("frames") or {}).items()):
        obj = doc.getObject(name)
        now, needed = _frame(obj), _needed(doc, obj) if obj is not None else None
        if not now or not needed or _same_size(now[2:], needed):
            continue
        corner, angle, width, height = now
        x = (width - needed[0]) * {"Left": 0.0, "Center": 0.5}.get(obj.HorizontalAlignment, 1.0)
        y = (height - needed[1]) * {"Bottom": 0.0, "Middle": 0.5}.get(obj.VerticalAlignment, 1.0)
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        there = (corner[0] + c * x - s * y, corner[1] + s * x + c * y)
        ids = list(obj.FrameIds)
        if text.set_frame(obj.Sketch, ids, there, angle, *needed):
            table["frames"][name] = needed
            obj.FrameWidth, obj.FrameHeight = needed
            obj.Corner = obj.Corner.__class__(there[0], there[1], 0)
        else:  # a dimension holds it: the frame stays, and the words wrap in it
            text.set_frame(obj.Sketch, ids, corner, angle, width, height)
        obj.touch()
        done = True
    return done


def _frames_changed_by_hand(doc, table):
    """A frame the person gave another size while a row was shown is theirs in every row."""
    frames = table.get("frames") or {}
    for name, size in list(frames.items()):
        now = _frame(doc.getObject(name))
        if not now or not _same_size(now[2:], size):
            del frames[name]


# -- parts that nothing holds --------------------------------------------------------------------
def _jointed(doc):
    if joints.assembly(doc) is None:
        return []
    found = {}
    for joint in joints.joints(doc):
        for part in (joints.part1(joint), joints.part2(joint)):
            if part is not None:
                found[part.Name] = part
    return list(found.values())


def is_off(part):
    """The part is switched off, or everything it is made of is."""
    from . import bodies, components, timeline_ops

    around = [part] if components.is_component(part) else []
    if any(timeline_ops.is_suppressed(p) for p in around + list(components.ancestors(part))):
        return True
    if bodies.is_body(part):
        return not bodies.has_solid(part)
    inside = components.bodies_in(part.Document, part, recursive=True)
    return bool(inside) and not any(bodies.has_solid(b) for b in inside)


def loose(doc):
    """The parts a joint would hold if its other part, or the joint itself, were not switched off, and
    which no other joint ties to a grounded part."""
    from . import timeline_ops

    parts = _jointed(doc)
    if not parts:
        return []
    off = {p.Name for p in parts if is_off(p)}
    group = {p.Name: p.Name for p in parts}

    def root(name):
        while group[name] != name:
            name = group[name]
        return name

    resting = []
    for joint in joints.joints(doc):
        one, two = joints.part1(joint), joints.part2(joint)
        if one is None or two is None:
            continue
        if timeline_ops.is_suppressed(joint) or off & {one.Name, two.Name}:
            resting.append((one.Name, two.Name))
        else:
            group[root(one.Name)] = root(two.Name)
    held = {root(p.Name) for p in parts if joints.is_grounded(p) and p.Name not in off}
    free = {root(n) for pair in resting for n in pair if n not in off} - held
    return [p for p in parts if p.Name not in off and root(p.Name) in free]


def _is_at(part, values):
    return joints.same_place(part.Placement, joints._plc_from_list(values), NEAR)


def before(doc, table):
    """Before the design changes: where the parts stand, for settle(). A loose part that is not where it
    was put was moved by the person, in this row: it keeps that place there."""
    _frames_changed_by_hand(doc, table)
    parts = _jointed(doc)
    if not parts:
        return {}
    put = table.get("put") or {}
    row = table["active"]
    for part in loose(doc):
        if part.Name not in put or not _is_at(part, put[part.Name]):
            own = table.setdefault("own", {}).setdefault(row, {})
            own[part.Name] = joints._plc_list(part.Placement)
    return {p.Name: joints._plc_list(p.Placement) for p in parts}


def settle(doc, table, row, stood):
    """The design has the values of configuration `row`: its jointed parts go where they belong, and what stands on
    them goes along (the Mirror of a part that a joint moved was left at the place of the row before, 2026-12-29)."""
    from . import edit_marker, timeline_ops

    _put_parts(doc, table, row, stood)
    for _round in range(3):  # (a joint on a copy of such a part moves the next one)
        if not edit_marker._to_compute(doc):
            break
        timeline_ops.recompute_kept(doc)
        joints.after_rebuild(doc, now=True)


def _put_parts(doc, table, row, stood):
    if not stood:
        joints.after_rebuild(doc, now=True)
        return
    free = {p.Name: p for p in loose(doc)}
    held = table.get("held") or {}
    for name in [n for n in held if n not in free]:
        part, place = doc.getObject(name), held.pop(name)
        if part is not None and not _is_at(part, place):
            part.Placement = joints._plc_from_list(place)
    joints.after_rebuild(doc, now=True)
    rows = {r["id"] for r in table["rows"]}
    every = {k: v for k, v in (table.get("own") or {}).items() if k in rows}
    own, home = every.get(row, {}), table.get("home") or {}
    put, moved = {}, []
    for name, part in free.items():
        if name in stood:
            held.setdefault(name, stood[name])
        place = own.get(name) or home.get(name)
        if place is None:
            continue
        put[name] = place
        if not _is_at(part, place):
            part.Placement = joints._plc_from_list(place)
            moved.append(part)
    if moved:
        joints.accept_places(doc, moved)  # (no drag that waits to be captured)
        joints.after_rebuild(doc, now=True)
    for key, value in (("held", held), ("put", put), ("own", every)):
        table.pop(key, None)
        if value:
            table[key] = value
