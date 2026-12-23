# SPDX-License-Identifier: LGPL-2.1-or-later
"""The SIMULATION workspace shows a body with a lattice in it as the solid body it was made of: its
faces are what is held and loaded (a lattice is triangles, without faces). Only on the view, as the
results do: the switch of the two views, never their Visibility, so nothing lands in the undo
history or in the file. Spec: docs/fission180/dev/briefs/track-together.md, part 4."""

from . import animation_view, bodies, simulation_lattice, warn

_SHOWN = {}  # {design: {solid body: (its lattice step, [(object, its switch's child before)])}}
_KNOWN = {}  # {design: {solid body: its lattice step}} at the last sync, seen or not


def sync(doc, on):
    """Put the view in step: `on`: the SIMULATION workspace shows this design (and not results: they
    hide the whole design themselves)."""
    try:
        known = {}
        if on and doc is not None:
            known = {
                body.Name: step.Name
                for body, step in simulation_lattice.of_design(doc)
                if not simulation_lattice.problem(step)
            }
        _KNOWN.clear()
        if known:
            _KNOWN[doc.Name] = known
        wanted = {body: step for body, step in known.items() if _eye(doc.getObject(step))}
        for name in list(_SHOWN):
            if doc is None or name != doc.Name or not wanted:
                _back(name)
        if not wanted:
            return
        shown = _SHOWN.setdefault(doc.Name, {})
        for name in [n for n in shown if n not in wanted]:
            _switch_back(doc, shown.pop(name)[1])
        for name, step in wanted.items():
            shown[name] = (step, shown.get(name, (step, []))[1])
        _draw(doc)
    except Exception as exc:
        warn("simulation, lattices: %s" % exc)


def keep(doc):
    """What `sync` did, done again where something else switched it back (results that were left, an
    eye): quick, for the workspace's timer."""
    if doc is None or doc.Name not in _KNOWN:
        return
    try:
        shown = _SHOWN.get(doc.Name, {})
        if any(_eye(doc.getObject(step)) != (body in shown) for body, step in _KNOWN[doc.Name].items()):
            sync(doc, True)
        elif shown:
            _draw(doc)
    except Exception as exc:
        warn("simulation, lattices: %s" % exc)


def _eye(step):
    return step is not None and step.ViewObject is not None and bool(step.ViewObject.Visibility)


def _draw(doc):
    for name, (step, rows) in _SHOWN[doc.Name].items():
        body = doc.getObject(name)
        _turn(rows, doc.getObject(step), False)
        _turn(rows, body, True)
        if body.Tip is not None:
            _turn(rows, body.Tip, True)


def _turn(rows, obj, on):
    """The view's switch on or off, once; what it was is kept."""
    view = obj.ViewObject
    if view is None:
        return
    switch = view.SwitchNode
    now = int(switch.whichChild.getValue())
    if (now >= 0) == on:
        return
    if all(row[0] != obj.Name for row in rows):
        rows.append((obj.Name, now))
    switch.whichChild = animation_view._shown_child(view) if on else -1


def _back(doc_name):
    import FreeCAD as App

    shown = _SHOWN.pop(doc_name, {})
    if doc_name in App.listDocuments():
        for _step, rows in shown.values():
            _switch_back(App.getDocument(doc_name), rows)


def _switch_back(doc, rows):
    """What was switched off is drawn again, and the other way round, where its eye still says so."""
    for name, was in rows:
        obj = doc.getObject(name)
        if obj is None or not bodies.alive(obj) or obj.ViewObject is None:
            continue
        view = obj.ViewObject
        now = int(view.SwitchNode.whichChild.getValue())
        if was < 0 <= now and not (view.Visibility and bodies.is_shown(obj)):
            view.SwitchNode.whichChild = -1
        elif now < 0 <= was and view.Visibility:
            view.SwitchNode.whichChild = was


def shown(doc):
    """{the names of the solid bodies drawn in place of their lattices} (tests)."""
    return set(_SHOWN.get(doc.Name, {})) if doc is not None else set()
