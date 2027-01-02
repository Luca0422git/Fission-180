# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Design as a few JSON texts, one for each part of it that changes on its own ("sections").

A document keeps each section in a property of its own (electronics.py): moving a track then writes the tracks again
and not the whole library, and the undo step holds only that."""

import copy
import contextlib
import functools
import gc
import json

from . import model
from ..i18n import tr

# section -> the path of the lists it holds; what is in no other section is in the first one of its owner
SECTIONS = (
    ("design", ()),
    ("schematic", ("schematic",)),
    ("schematic_symbols", ("schematic", "symbols")),
    ("rules", ("rules",)),
    ("library", ("library",)),
    ("board", ("board",)),
    ("board_footprints", ("board", "footprints")),
    ("board_tracks", ("board", "tracks")),
    ("board_vias", ("board", "vias")),
    ("board_zones", ("board", "zones")),
    ("board_graphics", ("board", "graphics")),
)
NAMES = tuple(name for name, _path in SECTIONS)
LISTS = {name for name, path in SECTIONS if len(path) == 2 and path != ("schematic", "symbols")}
WORDS = {"design": tr("its settings"), "schematic": tr("the schematic"), "schematic_symbols": tr("the schematic's symbols"), "rules": tr("the rules"),
         "library": tr("its library"), "board": tr("the board"), "board_footprints": tr("the board's parts"), "board_tracks": tr("the traces"),
         "board_vias": tr("the vias"), "board_zones": tr("the copper pours"), "board_graphics": tr("the board's outline and drawing")}  # fmt: skip


class Damaged(ValueError):
    """Texts that cannot be read: `sections` names them; the text says it for the person."""

    def __init__(self, sections):
        self.sections = sections
        things = functools.reduce(lambda one, two: tr("{one} and {two}", one=one, two=two), [WORDS[one] for one in sections])
        super().__init__(tr("{things} cannot be read", things=things))


def _parsed(texts):
    """{section: its data}. A text that was cut off or is of another kind is Damaged, never an empty section."""
    data, bad = {}, []
    for name in NAMES:
        if not texts.get(name):
            continue
        try:
            data[name] = json.loads(texts[name])
        except (ValueError, RecursionError):
            bad.append(name)
            continue
        if not isinstance(data[name], list if name in LISTS else dict):
            bad.append(name)
    if bad:
        raise Damaged(bad)
    return data


def _text(data):
    return whole(json.dumps(data, ensure_ascii=False, separators=(",", ":")))


def whole(text):
    """The text without half characters (a file name with odd bytes, a text an AI cut in two): FreeCAD crashes when one is put
    into a property or a label."""
    try:
        text.encode("utf-8")
        return text
    except UnicodeEncodeError:
        return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def dump(design, only=None):
    """{section: text} of the whole design, or of the sections named."""
    out = {}
    want = set(only if only is not None else NAMES)
    unknown = want - set(NAMES)
    if unknown:
        raise ValueError("no such section: %s" % ", ".join(sorted(unknown)))  # no-tr
    for name, path in SECTIONS:
        if name not in want:
            continue
        if len(path) == 2:
            value = getattr(getattr(design, path[0]), path[1])
            data = (
                {key: one.to_dict() for key, one in value.items()}
                if isinstance(value, dict)
                else [one.to_dict() for one in value]
            )
        else:
            whole = getattr(design, path[0]) if path else design
            kept = {}
            for _other, deeper in SECTIONS:  # (what another section holds stays out of this one)
                if len(deeper) == len(path) + 1 and deeper[: len(path)] == path:
                    value = getattr(whole, deeper[-1])
                    kept[deeper[-1]] = value
                    setattr(whole, deeper[-1], type(value)())
            try:
                data = whole.to_dict()
            finally:
                for key, value in kept.items():
                    setattr(whole, key, value)
            for key in kept:
                data.pop(key, None)
        out[name] = _text(data)
    return out


@contextlib.contextmanager
def unswept():
    """While a step runs Python does not go through everything it holds in search of forgotten objects: in a design of 800 parts
    those are half a million, which took half a second in the middle of every move. What is new is looked through as always (a
    step can be long: the autorouter), and the big round comes once the step is over."""
    young, middle, old = gc.get_threshold()
    gc.set_threshold(young, middle, 1_000_000)
    try:
        yield
    finally:
        gc.set_threshold(young, middle, old)


@unswept()
def load(texts, held=None):
    """The Design of {section: text}; a section that is not there or empty is left at its default. `held`: (a Design, its texts)
    from before: only the sections whose text is another one are read, the others are taken over as they are (an undo in a big
    design changes one of eleven)."""
    if held is not None:
        return _renew(texts, *held)
    data = _parsed(texts)
    whole = data.get("design", {})
    for name, path in SECTIONS:
        if path and name in data:
            into = whole
            for key in path[:-1]:
                into = into.setdefault(key, {})
            into[path[-1]] = data[name]
    if whole.get("format", 1) > model.FORMAT:
        raise ValueError(
            tr("This electronics design was made with a newer Fission 180 (format {number}). Update Fission 180 to open it.", number=whole["format"])
        )
    try:
        return model.Design.from_dict(whole)
    except (ValueError, TypeError, KeyError, AttributeError, IndexError):
        alone = _parsed(texts)  # (above they were put into each other)
        raise Damaged([name for name in alone if not _reads(name, alone[name])] or ["design"]) from None


def _reads(name, data):
    """Whether a section can be read by itself."""
    for key in reversed(dict(SECTIONS)[name]):
        data = {key: data}
    try:
        model.Design.from_dict(data)
        return True
    except (ValueError, TypeError, KeyError, AttributeError, IndexError):
        return False


def _renew(texts, design, before):
    changed = {name for name in NAMES if texts.get(name, "") != before.get(name, "")}
    made = copy.copy(design)
    if not changed:
        return made
    fresh = load({name: texts.get(name, "") for name in changed})
    if "design" in changed:
        kept = {path[0]: getattr(design, path[0]) for _name, path in SECTIONS if path}
        made = fresh_design = copy.copy(fresh)
        for key, value in kept.items():
            setattr(fresh_design, key, value)
    for name, path in SECTIONS:  # (an owner stands before what is in it)
        if name not in changed or not path:
            continue
        new = getattr(fresh, path[0])
        if len(path) == 1:
            old, new = getattr(made, path[0]), copy.copy(new)
            for _other, deeper in SECTIONS:
                if len(deeper) == 2 and deeper[0] == path[0]:
                    setattr(new, deeper[1], getattr(old, deeper[1]))
            setattr(made, path[0], new)
        else:
            owner = copy.copy(getattr(made, path[0]))
            setattr(owner, path[1], getattr(new, path[1]))
            setattr(made, path[0], owner)
    return made
