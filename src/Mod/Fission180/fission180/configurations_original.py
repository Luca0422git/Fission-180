# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the original configuration (the first row) says about the others, so that a row is the same part
whatever row was shown before it. No Qt. Kept in the table beside the rows:

"signs"  which way each size of a sketch was drawn there. A width of -20 mm turns the sketch inside
         out: a row with one has a step that fails, as Change Parameters refuses it. (An offset may
         change sides: parameters._problems.)
"home"   where the jointed parts stand there. In a row that switches off what a part is jointed to
         nothing holds that part: it stands where the original has it (or where the person put it in that
         very row: "own"). It stayed where the row before had it (2026-12-23).
"held"   where such a part stood before it was let go, for the row that holds it again: an angle it
         was turned to is not lost. "put": where it was put in the row shown now.
"""

from . import joints, parameters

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


def signs(doc, table):
    """{(sketch, index now): sign} for parameters.broken_problems."""
    found = {}
    for key, (sign, print_) in (table.get("signs") or {}).items():
        name, index = key.rsplit(":", 1)
        now = parameters._find_print(doc, (name, int(index)), print_)
        if now is not None:
            found[(name, int(now.split("[", 1)[1].rstrip("]")))] = sign
    return found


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


def _off(part):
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
    off = {p.Name for p in parts if _off(p)}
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
    """The design has the values of configuration `row`: its jointed parts go where they belong."""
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
