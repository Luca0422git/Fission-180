# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every body and sketch an AI makes gets a name (Luca, 2026-11-09: "no matter what AI, they
dont automatically name the bodies they make. Can we have a rule that makes it MANDATORY to name
the bodies and sketches it creates?").

A rule in the instructions alone is a wish; this makes it a rule for every AI, whichever app
it talks through (the chat panel, an AI app over MCP, the command line): executor.run notes
the bodies and sketches a call made (their names as FreeCAD gave them, "Body2", "Sketch003"),
tells the AI in the answer to rename them, and refuses its next change to the design until it
has ("rename", "undo" and reading tools still work). A body or sketch counts as named once its
name is no longer the one it was made with.
"""

import contextlib
import os

from .. import log

FREE_TOOLS = ("rename", "undo", "redo")  # what an AI may still call while names are owed
_OWED = {}  # design name -> {object name: the label it was made with}
_LATER = {}  # the same, of empty bodies: owed once they hold a solid (wait_for_solid)
FROM_FILE = ("import_file", "import_partdown")  # (a file's parts have names: name_by_file)
ASKED_BODY = ("new_body",)  # (made because the AI asked for one: named at once)
from .catalog import NAMEABLE, SKETCH_TOOLS  # noqa: E402  (the tools that take a "name")
FORCE = None  # a test of the rule itself: True turns it on whatever the environment says


_HELD = {"depth": 0}


@contextlib.contextmanager
def held():
    """Names are asked for once the whole run of steps is over (run_steps), not between two."""
    _HELD["depth"] += 1
    try:
        yield
    finally:
        _HELD["depth"] -= 1


def enforced():
    """The rule is on for every AI; Fission 180's own test runs (run_tests.sh) drive the tools
    like scripts and turn it off with FISSION180_AI_NAMES=off, except the tests of the rule."""
    if _HELD["depth"]:
        return False
    if FORCE is not None:
        return bool(FORCE)
    return os.environ.get("FISSION180_AI_NAMES", "").strip().lower() != "off"


def _kind(obj):
    try:
        if obj.TypeId == "PartDesign::Body":
            return "body"
        if obj.isDerivedFrom("Sketcher::SketchObject"):
            return "sketch"
    except Exception:
        pass
    return ""


def _of_type(doc, type_id):
    """The objects of `type_id` or a type derived from it (FreeCAD's own filter); none while
    FreeCAD has not loaded that type (no object can have it then, and findObjects would load
    its module just to answer)."""
    import FreeCAD as App

    if App.Base.TypeId.fromName(type_id).isBad():
        return []
    return doc.findObjects(type_id)


def _named_kinds(doc):
    """The bodies and sketches of a design (what _kind tells), from FreeCAD's own type filter:
    reading every object's type twice per AI call took tens of ms on a design of 6,000
    objects (sweep S02-09). findObjects also gives types derived from a body: _kind takes
    only PartDesign::Body itself."""
    try:
        found = [o for o in _of_type(doc, "PartDesign::Body") if o.TypeId == "PartDesign::Body"]
        return found + _of_type(doc, "Sketcher::SketchObject")
    except Exception:
        return [o for o in doc.Objects if _kind(o)]  # (no such filter here: every object read)


def snapshot(doc):
    """{object name} of the bodies and sketches of a design (None without a design)."""
    if doc is None:
        return None
    try:
        return {o.Name for o in _named_kinds(doc)}
    except Exception:
        return None


def _alive(doc, name):
    try:
        return doc.getObject(name) is not None
    except Exception:
        return False


def owed(doc):
    """[(object, kind)] still to be named in this design, oldest first."""
    if doc is None:
        return []
    table = _OWED.get(doc.Name, {})
    found = []
    for name in list(table):
        obj = doc.getObject(name) if _alive(doc, name) else None
        if obj is None or obj.Label != table[name]:
            table.pop(name, None)  # undone, deleted, or named: nothing owed
            continue
        found.append((obj, _kind(obj)))
    return sorted(found, key=lambda item: item[0].ID)


def _list(items):
    return ", ".join("%s (a %s, id %s)" % (obj.Label, kind, obj.Name) for obj, kind in items)


def refusal(items):
    return (
        "Not done: name what you made first. In Fission 180 every body and sketch an AI makes "
        "must have a name that says what it is (mandatory). Call rename for %s (target: its "
        "id, name: for example \"Base plate\", \"Mounting bracket\", \"Hole pattern sketch\"), "
        "then try this again." % _list(items)
    )


def made_since(doc, before):
    """The bodies and sketches made since `before` (snapshot), oldest first."""
    if doc is None or before is None:
        return []
    try:
        return sorted((o for o in _named_kinds(doc) if o.Name not in before), key=lambda o: o.ID)
    except Exception:
        return []


def _filled(obj):
    try:
        return bool(obj.Shape.Solids)
    except Exception:
        return False


def wait_for_solid(doc, tool, made):
    """`made` without the empty bodies a call only needed to work in (a new design or
    component, a sketch in an empty design), and with the ones of earlier calls that hold a solid now: their name is owed,
    or given by the step's own "name", when they become something. (Hunt of 2026-12-21: extrude
    with a name into that body dropped the name without a word: it "made" no body.)"""
    if doc is None:
        return made
    table = _LATER.setdefault(doc.Name, {})
    out = []
    for obj in made:
        table.pop(obj.Name, None)  # (left by a closed design of the same name)
        if _kind(obj) == "body" and tool not in ASKED_BODY and not _filled(obj):
            table[obj.Name] = obj.Label
        else:
            out.append(obj)
    for name in list(table):
        obj = doc.getObject(name) if _alive(doc, name) else None
        if obj is None or obj.Label != table[name]:
            table.pop(name)  # undone, or named already
        elif _filled(obj):
            table.pop(name)
            out.append(obj)
    return sorted(out, key=lambda o: o.ID)


def fresh(doc, before):
    """Whether the design has a body or sketch it had not (`before`: snapshot), or an empty
    body of the AI's that has just got its solid: the call's "name" is that one's."""
    try:
        later = _LATER.get(doc.Name) or {}
        return any(
            o.Name not in before
            or (o.Name in later and _kind(o) == "body" and not o.Shape.isNull())
            for o in _named_kinds(doc)
        )
    except Exception:
        return True


def body_called(doc, name):
    """Whether the body this call began has this name already (new_body "Lid", extrude "Lid")."""
    try:
        wanted = name.strip()
        return any(
            o.Label == wanted and o.Tip is not None and getattr(o.Tip, "BaseFeature", 1) is None
            for o in _named_kinds(doc)
            if _kind(o) == "body"
        )
    except Exception:
        return False


def unused_note(tool, name, made):
    """The sentence for a "name" that named nothing (the step went into a body there was)."""
    name = name.strip() if isinstance(name, str) else ""
    if not name or tool not in NAMEABLE or made:
        return ""
    return " (No new body to call %r: something there has that name already.)" % name


def name_by_file(tool, made):
    """The bodies of an imported file take the name of the component they are alone in ("Leaf
    A" of a STEP file; the file named the part, its solid is only "Body1"): an AI does not have
    to name every solid of a bought assembly first."""
    if tool not in FROM_FILE:
        return
    from .. import components

    held = {}
    for obj in made:
        if _kind(obj) == "body":
            holder = components.container_of(obj)
            if holder is not None and not _default_label(holder):
                held.setdefault(holder.Name, []).append((obj, holder.Label))
    for rows in held.values():
        for i, (obj, label) in enumerate(rows):
            if _default_label(obj):
                obj.Label = label if i == 0 else "%s %d" % (label, i + 1)


def with_names(text, made):
    """The answer with the name beside the id: "Its id is 'Sketch1' (shown as 'Outline')"."""
    for obj in made:
        said = "Its id is %r" % obj.Name
        if obj.Label != obj.Name and said in text and said + " (shown as" not in text:
            text = text.replace(said, "%s (shown as %r)" % (said, obj.Label), 1)
    return text


def apply_name(tool, name, made):
    """The call's own "name" on what it made: the sketch for a sketch tool, the body (bodies,
    numbered) for the others; a sketch a body tool made gets "<name> sketch"."""
    name = (name or "").strip() if isinstance(name, str) else ""
    if not name or tool not in NAMEABLE:
        return
    first = "sketch" if tool in SKETCH_TOOLS else "body"
    mine = [o for o in made if _kind(o) == first]
    for i, obj in enumerate(mine):
        obj.Label = name if i == 0 else "%s %d" % (name, i + 1)
    if first == "body":
        for i, obj in enumerate(o for o in made if _kind(o) == "sketch"):
            obj.Label = "%s sketch" % name if i == 0 else "%s sketch %d" % (name, i + 1)


def note_made(doc, before, made=None):
    """After a change went through: remember the bodies and sketches it made that still have
    the name FreeCAD gave them. Returns the sentence for the answer ("" when none)."""
    if doc is None or before is None:
        return ""
    if made is None:
        made = made_since(doc, before)
    made = [o for o in made if _default_label(o)]
    if not made:
        return ""
    table = _OWED.setdefault(doc.Name, {})
    for obj in made:
        table[obj.Name] = obj.Label
    items = sorted(((o, _kind(o)) for o in made), key=lambda item: item[0].ID)
    log("AI: owes names for %s" % ", ".join(o.Name for o, _ in items))
    return (
        "\nRequired next: name what this made, with rename: %s. Every body and sketch an AI "
        "makes must have a descriptive name; your next change is refused until they have."
        % ", ".join("%s (a %s, id %s)" % (o.Label, k, o.Name) for o, k in items)
    )


def _default_label(obj):
    """True while the label is the one FreeCAD makes up ("Body", "Body2", "Sketch003")."""
    import re

    label = obj.Label or ""
    if re.fullmatch(r"(Body|Sketch) ?\d*", label):
        return True
    # (a sketch a step drew for itself is called what it is, "Boss1_points": 2026-12-21)
    return label == obj.Name and _kind(obj) != "sketch"


def forget(doc_name):
    _OWED.pop(doc_name, None)
    _LATER.pop(doc_name, None)
