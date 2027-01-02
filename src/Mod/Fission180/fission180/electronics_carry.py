# SPDX-License-Identifier: LGPL-2.1-or-later
"""A copy of a component with a circuit's 3D board in it (Insert, Paste New, Break Link, Save Copy As) brings the circuit: an
electronics design of its own, whose board is the copied component. The first one is only read.

    carry([(component, its copy), ...], names, had)     inside the caller's undo step; `names`: {parameter there: here}, None: the
                                                        same; `had`: the parameters that were here before the copying
    with together() as words: ...                       several copyings that belong together (Paste New of a board and of its box):
                                                        done at the end; `words`: sentences for the person, which the caller says

An enclosure that was copied along follows the copied board. Its sizes are parameters of its own: where the names are taken
(Paste New, a second Insert) they get the next free ones ("Case2_Wall") with the same values and formulas, and the copy's
formulas name those. A box that was copied without its board follows nothing, and the person is told. The outline that followed
a sketch is drawn in the copy."""

import json
import re
from contextlib import contextmanager
from dataclasses import dataclass, field

from . import components, electronics, log, parameters, parameters_core, warn
from .i18n import tjoin, tr


@dataclass
class _Copying:
    twins: list  # [(object there, its copy here)]
    names: dict
    had: set  # (lower case)
    used: set = field(default_factory=set)  # the names of the copied boxes that follow a board


_OPEN = []  # [(copyings, words)] while together() runs


@contextmanager
def together():
    if _OPEN:
        yield _OPEN[0][1]
        return
    _OPEN.append(([], []))
    try:
        yield _OPEN[0][1]
        _carry(*_OPEN[0])
    finally:
        _OPEN.clear()


def carry(pairs, names=None, had=None):
    from . import electronics_board3d, joints_carry

    pairs = [(one, other) for one, other in pairs if hasattr(other, "Group")]
    if not pairs:
        return
    doc = pairs[0][1].Document
    had = parameters.user_names(doc) if had is None else had
    one = _Copying([], {} if names is None else names, {name.lower() for name in had})
    for source, copied in pairs:
        one.twins += joints_carry.twins(source, copied)
    if _OPEN:
        _OPEN[0][0].append(one)
        return
    words = []
    _carry([one], words)
    if words:
        electronics_board3d._say(tjoin(" ", words))


def _carry(copyings, words):
    from . import electronics_board3d as board3d
    from . import electronics_enclosure as enclosure

    for copying in copyings:
        for one, other in copying.twins:
            obj = board3d.owner_of(one) if getattr(one, board3d.OWNER, "") else None
            if obj is None:
                continue
            try:
                _design(obj, other, copying, copyings, words)
            except Exception as exc:  # (the copy of the 3D things is good without it)
                warn("the electronics of %s did not come along: %s" % (one.Label, exc))
                words.append(tr("{name} is a copy without its circuit: {reason}.", name=other.Label, reason=str(exc).rstrip(".")))
    for copying in copyings:
        for one, other in copying.twins:
            if other.Name in copying.used or not getattr(one, enclosure.CASE, "") or enclosure.board_of(one) is None:
                continue
            words.append(tr("{name} does not follow a circuit board: its board was not copied with it.", name=other.Label))


def free_name(doc, base):
    """`base` as the name of one more electronics design, or "Lamp 2" (FreeCAD's own way is "Lamp001")."""
    have = {one.Label for one in doc.Objects}
    return next(one for one in [base] + ["%s %d" % (base, n) for n in range(2, 9999)] if one not in have)


def _design(obj, board, copying, copyings, words):
    from . import electronics_board3d, electronics_enclosure, electronics_library, electronics_sketch

    doc = board.Document
    design = electronics.read(obj).copy()
    electronics_sketch.own(design)
    design.link.component = board.Name
    design.link.options.pop(electronics_enclosure.OPTION, None)
    boxes = _boxes(obj, copying, copyings, words)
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
    electronics_board3d._text(board, electronics_board3d.OWNER, new.Name)
    there = electronics_board3d.parts_in(board)
    for fp in design.board.footprints:
        if fp.uid in there:
            electronics_board3d._call(there[fp.uid], fp.reference or fp.name or "Part", design, {})


# -------------------------------------------------------------------------------------------------- enclosures
def _boxes(obj, copying, copyings, words):
    """[(copied box, its facts with the names here)] of the boxes that came along."""
    from . import electronics_enclosure as enclosure

    found = []
    for box in enclosure.enclosures(obj):
        for one in [copying] + [one for one in copyings if one is not copying]:
            copied = next((b for a, b in one.twins if a is box and b.Name not in one.used), None)
            if copied is None:
                continue
            one.used.add(copied.Name)
            try:
                data = _steps(obj.Document, enclosure._load(box), one.twins)
                data["prefix"] = _parameters(obj.Document, copied, data["prefix"], one)
                found.append((copied, data))
            except Exception as exc:
                warn("the enclosure %s does not follow its board: %s" % (copied.Label, exc))
                words.append(tr("{name} does not follow its circuit board: {reason}.", name=copied.Label, reason=str(exc).rstrip(".")))
            break
    return found


def _steps(other, data, twins):
    """The box's facts with the copies' names."""
    from . import electronics_enclosure as enclosure

    here = {one.Name: copied for one, copied in twins}
    for one, copied in twins:
        if components.is_body(one) and [o.TypeId for o in one.Group] == [o.TypeId for o in copied.Group]:
            here.update({a.Name: b for a, b in zip(one.Group, copied.Group)})
    ids = {}

    def there(name):
        ours = enclosure._ours(other, data, name)
        if ours is None:  # (deleted there, or somebody else's by now)
            return ""
        if name not in here:
            raise ValueError(tr("its step {step} was not copied", step=ours.Label))
        ids[here[name].Name] = here[name].ID
        return here[name].Name

    steps = {key: [there(name) for name in pair] for key, pair in data["steps"].items()}
    return {**data, "base": there(data["base"]), "lid": there(data["lid"]), "steps": steps, "ids": ids}


def _parameters(other, box, prefix, copying):
    """The box's sizes as parameters of its own here. -> their prefix"""
    from . import design_paste
    from . import electronics_enclosure as enclosure

    doc, names = box.Document, copying.names
    rows = {one["name"]: one for one in parameters.derived_rows(other) + parameters.user_rows(other)}
    mine = enclosure._names(prefix)
    gone = [name for name in mine.values() if name not in rows]
    if gone:
        raise ValueError(tr("the parameter {name} is gone", name=gone[0]))
    taken = {enclosure._load(one)["prefix"] for one in doc.Objects if one is not box and getattr(one, enclosure.CASE, "")}
    if prefix not in taken and not any(one.lower() in copying.had or names.get(one, one) != one for one in mine.values()):
        have = set(parameters.user_names(doc))  # (only those that a formula names came along)
        if all(one in have or design_paste._bring(doc, one, rows, names) == one for one in mine.values()):
            return prefix
    new = enclosure.free_prefix(doc)
    own = {one: enclosure._names(new)[name] for name, one in mine.items()}
    known = parameters.dimension_entries(doc)
    for one in mine.values():
        row = rows[one]
        parameters.add_user(doc, own[one], row["unit"], design_paste._value_text(row), row["comment"], row["favorite"], taken=known)
    was = {one: names.get(one, one) for one in mine.values()}
    names.update(own)  # (the joints' formulas, which are copied after this, and what is brought now)
    for one in mine.values():
        text = rows[one]["expression"]
        if not text:
            continue
        try:
            if other is not doc:
                for word in sorted(set(re.findall(r"\w+", text)) & set(rows)):
                    design_paste._bring(doc, word, rows, names)
            parameters.set_user(doc, own[one], re.sub(r"\w+", lambda got: names.get(got[0], got[0]), text))
        except Exception as exc:
            log("parameter %s comes in as its value (%s)" % (own[one], exc))
    _rename(copying.twins, {was[one]: own[one] for one in mine.values()})
    if other is not doc:
        _clear(doc, [one for one in was.values() if one.lower() not in copying.had])
    return new


def _rename(twins, names):
    """The formulas of everything that was copied name the new parameters."""
    from . import design_paste
    from . import text as sketch_text

    pattern = design_paste._reference(parameters_core.CONTAINER)

    def here(match):
        name = names.get(parameters_core.display_name(match.group(1)))
        return "%s.%s" % (parameters_core.CONTAINER, parameters_core.prop_name(name)) if name else match.group(0)

    done = set()
    for one in [o for _there, copied in twins for o in [copied] + list(getattr(copied, "Group", []) or [])]:
        if one.Name in done:
            continue
        done.add(one.Name)
        for path, formula in list(getattr(one, "ExpressionEngine", None) or []):
            text = pattern.sub(here, formula)
            if text != formula:
                parameters.set_expression(one, path, text)
        if sketch_text.is_text(one):
            text = design_paste._renamed_text(one.Text, names)
            if text != one.Text:
                one.Text = text
                sketch_text._link_parameters(one, text)


def _clear(doc, names):
    """Parameters that this copying brought and nothing uses now."""
    for name in names:
        try:
            if name in parameters.own_names(doc) and not parameters.users_of(doc, name):
                parameters.remove_user(doc, name)
        except parameters_core.ParameterError as exc:
            log("the parameter %s stays: %s" % (name, exc))
