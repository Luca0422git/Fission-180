# SPDX-License-Identifier: LGPL-2.1-or-later
"""The actions of the FORM workspace's AI tools (catalog/form_tools.py says what each answers):
create_form, edit_form, get_form. The edits are done by fission180/form_script.py with the tools of
the workspace's own dialogs, the steps written by fission180/form.py as Finish Form writes them: a
person can open what an AI made (double-click its step) and the other way round. Each change is one
undo step; an edit that cannot be done is named with its number and nothing is changed."""

import math

from .. import bridge_core
from ..executor import UserError, _broken, broke_text, json_result, summary
from . import action

MOST_LISTED = 60


def _form():
    from ... import form

    return form


def _not_open(doc):
    from ... import form_draft

    if doc is not None and form_draft.of(doc) is not None:
        raise UserError(
            "The person has the FORM workspace open in this design: they finish (Finish Form) or "
            "cancel it first."
        )


def forms(doc):
    """The leading step of every form of the design."""
    form = _form()
    return [o for o in doc.Objects if form.is_form(o) and form.lead_of(o) is o]


def form_step(ctx, ident):
    """The form step a call names: a step, or a body with one in it; else the only one."""
    form = _form()
    doc = ctx.need_doc()
    if not ident:
        found = forms(doc)
        if len(found) == 1:
            return found[0]
        if not found:
            raise UserError("This design has no form: create_form makes one.")
        named = ", ".join("%s (id %r)" % (_body(s).Label, s.Name) for s in found[:8])
        raise UserError("This design has %d forms (%s): say which with form." % (len(found), named))
    obj = ctx.resolve(ident, "form step or body")
    if form.is_form(obj):
        return obj
    from ... import bodies

    body = obj if bodies.is_body(obj) else bodies.body_of(obj)
    for step in getattr(body, "Group", ()):
        if form.is_form(step):
            return step
    raise UserError(
        "%r has no form in it. A form is made by create_form; convert (an edit of create_form) "
        "makes one of a body's faces." % ident
    )


def _body(step):
    from ... import bodies

    return bodies.body_of(step)


def _finder(ctx, doc, component):
    """What an edit names in the design, as form_tools.Outside: a sketch's curves, planes, axes, faces
    and bodies."""
    import FreeCAD as App

    from ... import form_outside

    place = component.getGlobalPlacement() if component is not None else App.Placement()

    def read(obj, sub, kind):
        return form_outside.read(obj, sub, (kind,), place)

    def curves(value):
        rows = value if isinstance(value, (list, tuple)) else [value]
        out = []
        for one in rows:
            spec = one if isinstance(one, dict) else {"sketch": one}
            obj = ctx.resolve(spec.get("sketch") or spec.get("body"), "sketch")
            if spec.get("edges"):
                out += [
                    read(_tip(obj), sub, kind="curves")
                    for sub in _select(obj, spec["edges"], "edges")
                ]
                continue
            count = len(obj.Shape.Edges) if hasattr(obj, "Shape") else 0
            found = []
            for k in range(count):
                row = read(obj, "Edge%d" % (k + 1), "curves")
                if row is not None and row not in found:
                    found.append(row)
            if not found:
                raise UserError("%s has no curves." % getattr(obj, "Label", "That"))
            if spec.get("near") is not None:
                near = spec["near"]
                found = [min(found, key=lambda o: _far(o.points, near))]
            out += found
        return out

    def find(kind, value):
        if kind == "curves":
            return curves(value)
        if kind == "models":
            spec = value if isinstance(value, dict) else {"body": value}
            if set(spec) != {"body"}:
                return None
            found = read(ctx.resolve(spec["body"], "body"), "", "models")
        elif kind == "model faces":
            if not isinstance(value, dict) or "faces" not in value:
                return None
            body = (
                ctx.resolve(value["body"], "body") if value.get("body") else ctx.host.find_body(doc)
            )
            return [
                read(_tip(body), sub, "model faces")
                for sub in _select(body, value["faces"], "faces")
            ]
        elif isinstance(value, dict) and ("face" in value or "edge" in value):
            what = "faces" if "face" in value else "edges"
            body = (
                ctx.resolve(value["body"], "body") if value.get("body") else ctx.host.find_body(doc)
            )
            subs = _select(body, value.get("face") or value.get("edge"), what)
            found = read(_tip(body), subs[0], kind)
        else:
            found = read(ctx.resolve(value, kind), "", kind)
        if found is None:
            raise UserError("%r is no %s." % (value, {"models": "body"}.get(kind, kind)))
        return [found]

    return find


def _far(points, near):
    import numpy as np

    return float(np.linalg.norm(np.asarray(points) - np.asarray(near, dtype=float), axis=1).min())


def _tip(obj):
    from ... import bodies

    return obj.Tip if bodies.is_body(obj) and obj.Tip is not None else obj


def _select(obj, selector, kind):
    from ..ops import core, selectors

    try:
        return selectors.select(_tip(obj).Shape, selector, kind)
    except core.BuildError as exc:
        raise UserError(str(exc)) from exc


def _stands(home):
    """In whose coordinates the places of a form are, where that is not the design's: a component that was
    moved ("" otherwise)."""
    place = home.getGlobalPlacement() if home is not None else None
    if place is None or place.isIdentity(1e-9):
        return ""
    turn = place.Rotation
    said = "at %s" % (_spot(place.Base),)
    if abs(turn.Angle) > 1e-9:
        said += ", turned %s degrees about %s," % (_num(math.degrees(turn.Angle)), _spot(turn.Axis))
    return "%s's own coordinates; the component stands %s in the design" % (home.Label, said)


def _spot(vector):
    from ... import form_script

    return form_script.spot([round(float(v), 4) + 0.0 for v in vector])


def _run(cage, edits, find, home=None):
    from ... import form_script
    from ...form_cage import FormError

    from ..executor import _length_reader

    try:
        return form_script.run(cage, form_script.lengths_read(edits, _length_reader), find)
    except FormError as exc:
        where = _stands(home)
        raise UserError("Not done: %s Nothing was changed.%s" % (
            exc, " Places are in %s." % where if where else "")) from exc  # fmt: skip


def _checked(made):
    """After the recompute: a step that could not make its body takes the change back."""
    for step in made:
        if not step.isValid() or step.Shape.isNull():
            raise UserError(
                "Not done: no body could be made of this form (%s). get_form about a tool says what it "
                "takes; fewer folds and no crossing faces help."
                % (step.getStatusString() or "it is empty")
            )


def _told(made):
    """A line on each body of a form."""
    from ... import form_script

    form, out = _form(), []
    for step in made:
        facts = form_script.facts(form.cage_of(step))
        text = "%s (body %r, step %r): %d faces, %s x %s x %s mm, from %s to %s" % (
            _body(step).Label, _body(step).Name, step.Name, facts["faces"], *map(_num, facts["size"]),
            form_script.spot(facts["from"]), form_script.spot(facts["to"]))  # fmt: skip
        if not facts["closed"]:
            text += "; open (a surface body): %d rim%s" % (
                len(facts["open rims"]), "" if len(facts["open rims"]) == 1 else "s")  # fmt: skip
        where = _stands(_body(step).getParentGeoFeatureGroup())
        text += " (in %s)" % where if where else ""
        wrong = form.problem(step)
        out.append(text + ("; WARNING: %s" % wrong.rstrip(".") if wrong else ""))
    return ". ".join(out) + "."


def _num(value):
    return "%g" % round(float(value), 2)


def _home(ctx, doc):
    """The component a new form goes into (None: the top level). Without a window nobody but the host knows
    which body is the active one: a form went into the design itself, beside the new component."""
    import FreeCAD as App

    from ... import components

    home = components.active_component(doc)
    if home is None and not App.GuiUp:
        last = doc.getObject(getattr(ctx.host, "_active", {}).get(doc.Name) or "")  # (a surface body too)
        body = last if last is not None else ctx.host.find_body(doc)
        home = components.container_of(body) if body is not None else None
    return home


@action("create_form")
def create_form(ctx, args):
    from ... import components, form_cage, form_visit

    form = _form()
    doc = ctx.need_doc(create=True)
    _not_open(doc)
    home = _home(ctx, doc)
    cage, said = _run(form_cage.Cage([], []), args["edits"], _finder(ctx, doc, home), home)
    if not cage.faces:
        raise UserError("Not done: the edits make no shape. Begin with one, like box or cylinder.")
    first = (args.get("name") or "").strip()
    spare = form.spare_body(doc, home)

    def name(taken):
        word, n = first or (spare.Label if spare else components.body_label_in(doc, home)), 2
        if word not in taken:
            return word
        while "%s %d" % (word, n) in taken:
            n += 1
        return "%s %d" % (word, n)

    visit = form_visit.Visit().with_cage(cage, name)

    def work():
        made = form.make(doc, [(b.name, None, part) for b, part in visit.parts()], home)
        doc.recompute()
        _checked(made)
        for step in made:
            if first:
                _body(step).Label = next(b.name for b, s in zip(visit.bodies, made) if s is step)
        return made

    made = ctx.change(work)
    ctx.host.set_active_body(_body(made[0]))
    text = "Done: %s. %s %s" % (ctx.title, " ".join(said), _told(made))
    return bridge_core.result(text + " " + summary(doc))


@action("edit_form")
def edit_form(ctx, args):
    from ... import form_visit

    form = _form()
    doc = ctx.need_doc()
    _not_open(doc)
    lead = form.lead_of(form_step(ctx, args.get("form")))
    members = form.together(lead)
    visit = form_visit.Visit.of([(_body(m).Label, m.Name, form.cage_of(m)) for m in members])
    home = _body(lead).getParentGeoFeatureGroup()
    cage, said = _run(visit.cage, args["edits"], _finder(ctx, doc, home), home)
    if not cage.faces:
        raise UserError("Not done: nothing would be left of the form. delete_step takes it out.")
    now = visit.with_cage(cage, _body(lead).Label + " ")
    before = _broken(doc)
    kept = {b.step for b in now.bodies}

    def work():
        parts = [
            (b.name, doc.getObject(b.step) if b.step else None, part) for b, part in now.parts()
        ]
        made = form.make(doc, parts, home, [m for m in members if m.Name not in kept])
        doc.recompute()
        _checked(made)
        return made

    made = ctx.change(work)
    text = "Done: %s. %s %s%s" % (ctx.title, " ".join(said), _told(made), broke_text(doc, before))
    return bridge_core.result(text + " " + summary(doc))


@action("get_form")
def get_form(ctx, args):
    from ... import form_script, form_tools, form_utilities
    from ...form_cage import FormError

    if args.get("about"):
        name = form_script.snake(args["about"])
        there = form_script.names()
        if name in form_script.OWN:
            from ..catalog.form_tools import EDITS_HELP

            return bridge_core.result("%s. %s" % (name, EDITS_HELP))
        if name not in there:
            raise UserError("There is no edit %r. There are: %s."
                            % (name, ", ".join([*form_script.OWN, *there])))  # fmt: skip
        return bridge_core.result(
            "%s: %s." % (name, form_script.told(form_tools.TOOLS[there[name]]))
        )
    form = _form()
    step = form_step(ctx, args.get("form"))
    out = []
    for one in form.together(step):
        cage = form.cage_of(one)
        facts = dict({"body": _body(one).Name, "name": _body(one).Label, "step": one.Name},
                     **form_script.facts(cage))  # fmt: skip
        where = _stands(_body(one).getParentGeoFeatureGroup())
        if where:
            facts["places in"] = where
        found = form_utilities.look(cage)
        for key, word in (("stars", "star points"), ("error stars", "points where parts only touch"),
                          ("error tees", "T points off their edge"), ("crossings", "faces that cross")):  # fmt: skip
            if found[key]:
                facts[word] = len(found[key])
        if form.problem(one):
            facts["warning"] = form.problem(one)
        if args.get("list") and (one is step or len(form.together(step)) == 1):
            try:
                rows, count = form_script.listed(cage, args["list"], args.get("where"), MOST_LISTED)
            except FormError as exc:
                raise UserError(str(exc)) from exc
            facts[args["list"] + " (number, place, looks to)"] = rows
            if count > len(rows):
                facts["not listed"] = "%d more: narrow it with where" % (count - len(rows))
        out.append(facts)
    return json_result(out[0] if len(out) == 1 else out)
