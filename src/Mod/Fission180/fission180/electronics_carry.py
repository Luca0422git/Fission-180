# SPDX-License-Identifier: LGPL-2.1-or-later
"""A copy of a component with a circuit's 3D board in it (Insert, Paste New, Break Link, Save Copy As) brings the circuit: an
electronics design of its own, whose board is the copied component. The first one is only read.

    carry([(component, its copy), ...], names)     inside the caller's undo step; `names`: {parameter there: here},
                                                    None: they all came along

An enclosure that was copied along, with parameters of its own there, follows the copied board. One that shares its parameters
with the first box (Paste New) keeps its shape and follows nothing. The outline that followed a sketch is drawn in the copy."""

import json

from . import components, electronics, warn


def carry(pairs, names=None, opened=None, doc=None):
    """-> the new electronics designs. `opened`: a component whose content became the design `doc` itself: when it is a board, its
    circuit comes too, without a 3D board that follows it."""
    from . import electronics_board3d as board3d
    from . import joints_carry

    made, twins = [], []
    for source, copied in pairs:
        if hasattr(copied, "Group"):
            twins += joints_carry.twins(source, copied)
    boards = [(one, other, other.Document) for one, other in twins if getattr(one, board3d.OWNER, "")]
    if opened is not None and getattr(opened, board3d.OWNER, ""):
        boards.append((opened, None, doc))
    for one, other, target in boards:
        obj = board3d.owner_of(one)
        if obj is None:
            continue
        try:
            made.append(_design(obj, other, target, twins, names))
        except Exception as exc:  # (the copy of the 3D things is good without it)
            warn("the electronics of %s did not come along: %s" % (one.Label, exc))
    return made


def free_name(doc, base):
    """`base` as the name of one more electronics design, or "Lamp 2" (FreeCAD's own way is "Lamp001")."""
    have = {one.Label for one in doc.Objects}
    return next(one for one in [base] + ["%s %d" % (base, n) for n in range(2, 9999)] if one not in have)


def _design(obj, board, doc, twins, names):
    from . import electronics_board3d, electronics_enclosure, electronics_library, electronics_sketch

    design = electronics.read(obj).copy()
    electronics_sketch.own(design)
    design.link.component = board.Name if board is not None else ""
    design.link.options.pop(electronics_enclosure.OPTION, None)
    boxes = _boxes(obj, doc, twins, names) if board is not None else []
    if boxes:
        design.link.options[electronics_enclosure.OPTION] = [box.Name for box, _data in boxes]
    new = electronics.create(doc, free_name(doc, design.name or obj.Label), design=design)
    for name in obj.PropertiesList:
        if name.startswith((electronics_library.SHAPE, electronics_library.INFO)):  # (3D models that only this design has)
            new.addProperty(obj.getTypeIdOfProperty(name), name, "Fission180", "", 4 | 8)
            setattr(new, name, getattr(obj, name))
    new.purgeTouched()
    for box, data in boxes:
        electronics_board3d._text(box, electronics_enclosure.CASE, json.dumps({**data, "of": new.Name}, sort_keys=True))
    if board is not None:
        electronics_board3d._text(board, electronics_board3d.OWNER, new.Name)
        there = electronics_board3d.parts_in(board)
        for fp in design.board.footprints:
            if fp.uid in there:
                electronics_board3d._call(there[fp.uid], fp.reference or fp.name or "Part", design, {})
    return new


def _bring(other, doc, mine, names):
    """A box's parameters stand in `doc` under their own names: only those that a formula names came along."""
    from . import design_paste, parameters

    have = set(parameters.user_names(doc))
    if names is not None and any(names.get(one, one) != one or (one in have and one not in names) for one in mine):
        return False  # (this design has others of that name)
    rows = {one["name"]: one for one in parameters.derived_rows(other) + parameters.user_rows(other)}
    names = {} if names is None else names
    for one in mine:
        if one not in have and (one not in rows or design_paste._bring(doc, one, rows, names) != one):
            return False
    return True


def _boxes(obj, doc, twins, names):
    """[(copied box, its facts with the names here)] of the boxes that came along and can follow the copied board."""
    from . import electronics_enclosure as enclosure

    here = {one.Name: other for one, other in twins}
    for one, other in twins:
        if components.is_body(one) and [o.TypeId for o in one.Group] == [o.TypeId for o in other.Group]:
            here.update({a.Name: b for a, b in zip(one.Group, other.Group)})
    held = {enclosure._load(one)["prefix"] for one in doc.Objects if getattr(one, enclosure.CASE, "") and enclosure.board_of(one) is not None}
    found = []
    for box in enclosure.enclosures(obj):
        data = enclosure._load(box)
        mine = enclosure._names(data["prefix"]).values()
        if box.Name not in here or data["prefix"] in held or not _bring(obj.Document, doc, mine, names):
            continue
        ids = {}

        def there(name):
            ours, copied = enclosure._ours(obj.Document, data, name), here.get(name)
            if ours is None or copied is None:  # (deleted there, or somebody else's by now)
                return ""
            ids[copied.Name] = copied.ID
            return copied.Name

        moved = {**data, "base": there(data["base"]), "lid": there(data["lid"]), "ids": ids}
        moved["steps"] = {key: [there(name) for name in pair] for key, pair in data["steps"].items()}
        found.append((here[box.Name], moved))
    return found
