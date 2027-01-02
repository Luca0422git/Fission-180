# SPDX-License-Identifier: LGPL-2.1-or-later
"""The browser while a design is in the GENERATIVE DESIGN workspace: each study with its Design Space (Keep, Avoid, Starting
Shape), Study Materials, load cases (the Simulation's rows for constraints, loads and gravity), Objective, Ways of Making and
its Outcomes. browser_ui.py hands it every row whose kind starts with "sim_" while the workspace shows; the rows that
Simulation has too go on to simulation_browser."""

from . import bodies, commands, log, shape_study, simulation_browser, ui_icon, warn
from . import generative as gen
from . import generative_core as core
from . import simulation_setup_core as score
from .compat import QtCore, QtWidgets
from .i18n import tfmt, tjoin, tr
from .saved_words import known_words

DOCUMENT, STUDY, OUTCOMES, OUTCOME = "sim_gen_document", "sim_gen_study", "sim_gen_outcomes", "sim_gen_outcome"
SPACE, ROLE, BODY, PANEL = "sim_gen_space", "sim_gen_role", "sim_gen_body", "sim_gen_panel"
THEIRS = ("sim_item", "sim_loadcase", "sim_gravity", "sim_folder")


def _ui():
    from . import generative_ui

    return generative_ui


def _panels():
    from . import generative_panels

    return generative_panels


def _explore():
    from . import generative_explore

    return generative_explore


def _later(fn, *args):
    def run():
        try:
            fn(*args)
        except core.GenerativeError as exc:
            commands.tell(str(exc))
        except Exception as exc:
            warn("generative browser: %s" % exc)

    QtCore.QTimer.singleShot(0, run)


def _node(*args, **more):
    from . import browser_core

    return browser_core._node(*args, **more)


# -- the tree --------------------------------------------------------------------------------------
def tree(doc):
    from . import browser_core, browser_ui

    now = _ui().active_study(doc)
    settings = _node(
        "settings", tr("Document Settings"), "tl_settings", "settings",
        children=[_node("settings:units", tr("Units: {units}", units=browser_ui.units(doc)), "units", "units",
                        tip=tr("Click to change the units of this design"))],
    )  # fmt: skip
    named = [_node("view:" + label, label.upper(), "nav_lookat", "view", command) for label, command in browser_core.NAMED_VIEWS]
    named += [_node("saved_view:" + v, v, "nav_lookat", "saved_view", v) for v in browser_ui.saved_views(doc) or ()]
    rows = []
    for study in gen.studies(doc):
        try:
            rows.append(_study(study, study is now))
        except Exception as exc:
            warn("generative browser: %s: %s" % (study.Label, exc))
    return _node(
        DOCUMENT, doc.Label, "document", DOCUMENT,
        children=[settings, _node("views", tr("Named Views"), "folder", "views", children=named)] + rows,
    )  # fmt: skip


def _role(study, role, title, icon, found, tip):
    kids = [
        _node("%s:%s:%s" % (BODY, study.Name, b.Name), b.Label, "box", BODY, b.Name, _visible(b), object_label=b.Label, study=study.Name)
        for b in found
    ]
    words = title if kids else tr("{title}: none", title=title)
    return _node("%s:%s:%s" % (ROLE, study.Name, role), words, icon, ROLE, None, None, children=kids, study=study.Name, role=role, tip=tip)


def _visible(body):
    try:
        return bool(body.ViewObject.Visibility)
    except Exception:
        return None


def objective_text(chosen, units):
    out = []
    if chosen["light"]["on"]:
        most = chosen["light"]["movement"]
        out.append(tr("light, at most {movement}", movement=score.format_quantity(most, "length", 3, units["length"])) if most else tr("light", about="an objective: a part of little weight"))
    if chosen["stiff"]["on"]:
        mass = chosen["stiff"]["mass"]
        out.append(tr("stiffest of {mass}", mass=score.format_quantity(mass, "mass", 3, units["mass"])) if mass else tr("stiffest"))
    return tr("{objectives}, safety factor {safety}", objectives=tjoin("; ", out), safety=core.fmt(chosen["light"]["safety"], 3)) if out else tr("none")


def _study(study, active):
    name, chosen = study.Name, gen.settings(study)
    units = simulation_browser._units(study.Document)
    row = simulation_browser._study_row(study, units)
    cases = [score._case_node(row, name, c, k == 0, len(row["cases"])) for k, c in enumerate(row["cases"])]
    start = gen.starting(study)
    space = _node(
        "%s:%s" % (SPACE, name), tr("Design Space"), "gen_space", SPACE, None, None, study=name,
        tip=tr("What the part must have, and where it may be"),
        children=[
            _role(study, "keep", tr("Keep"), "gen_keep", gen.kept(study), tr("The bodies the part must have")),
            _role(study, "avoid", tr("Avoid"), "gen_avoid", gen.avoided(study), tr("The bodies the part must stay out of")),
            _role(study, "start", tr("Starting Shape"), "gen_start", [start] if start is not None else [], tr("What the part is made out of")),
        ],
    )  # fmt: skip
    ways = tjoin(", ", dict.fromkeys(core.WAY_TITLES[m["way"]] for m in core.makings(chosen))) or tr("none")
    materials = tjoin(", ", [known_words(m["name"]) for m in gen.materials(study)]) or tr("none")

    def panel(key, title, value, icon):
        return _node("%s:%s:%s" % (PANEL, name, key), tfmt("{title}: {value}", title=title, value=value), icon, PANEL, None, None, study=name, panel=key,
                     tip=tr("Double-click to change it"))  # fmt: skip

    kids = [space, panel("open_materials", tr("Study Materials"), materials, "sim_materials")] + cases
    kids += [
        panel("open_objective", tr("Objective"), objective_text(chosen, units), "gen_objective"),
        panel("open_ways", tr("Ways of Making"), ways, "gen_ways"),
        _outcomes(study),
    ]
    node = _node("%s:%s" % (STUDY, name), study.Label, "gen_study", STUDY, name, None, children=kids, object_label=study.Label, study=name)
    node["active"] = active
    node["tip"] = tr("The commands work on this study") if active else tr("Double-click to make it the active study")
    return node


def _outcomes(study):
    rows = gen.rows(study)
    best, _why = core.reasons(rows)
    units = simulation_browser._units(study.Document)
    kids = []
    for r in rows:
        node = _node(
            "%s:%s" % (OUTCOME, r["name"]),
            tfmt("{outcome}: {way}, {mass}", outcome=r["title"], way=core.way_text(r["making"]), mass=score.format_quantity(r["mass"], "mass", 3, units["mass"])),
            "gen_outcome", OUTCOME, r["name"], None, study=study.Name, object_label=r["title"],
        )  # fmt: skip
        tips = [known_words(r["material"]), core.status(r), core.form_head(r)]
        if best is not None and best["name"] == r["name"]:
            node["active"] = True
            tips.insert(0, tr("Recommended"))
        if r["state"] != core.MEETS:
            node["status"] = "warning"
            tips.append(shape_study.spoken(study.Document)(r["why"]))
        if r["stale"]:
            node["status"] = "warning"
            tips.append(shape_study.spoken(study.Document)(r["stale_why"]))
        node["tip"] = tjoin(". ", [t.rstrip(".") for t in tips if t])
        kids.append(node)
    return _node("%s:%s" % (OUTCOMES, study.Name), tr("Outcomes") if kids else tr("Outcomes: none yet"), "gen_explore", OUTCOMES, None, None,
                 children=kids, study=study.Name, tip=tr("Double-click: Explore"))  # fmt: skip


def starts_open(key):
    if key == DOCUMENT or key.startswith((SPACE, ROLE, OUTCOMES)):
        return True
    if key.startswith(STUDY + ":"):
        study = _ui().active_study()
        return study is not None and key == "%s:%s" % (STUDY, study.Name)
    return simulation_browser.starts_open(key)


# -- clicks ----------------------------------------------------------------------------------------
def _study_of(doc, node):
    obj = doc.getObject(node.get("study") or "") if doc is not None and node.get("study") else None
    return obj if obj is not None and gen.is_study(obj) else None


def _object(doc, node):
    return doc.getObject(node["object"]) if doc is not None and node.get("object") else None


def selection(doc, node):
    if node.get("kind") in THEIRS:
        return simulation_browser.selection(doc, node)
    obj = _object(doc, node) if node.get("kind") == BODY else None
    return [(obj, [])] if obj is not None else []


def hover(doc, node):
    if node.get("kind") in THEIRS:
        return simulation_browser.hover(doc, node)
    return (_object(doc, node), "") if node.get("kind") == BODY and node.get("visible") else None


def keep_selected(doc, rows):
    return simulation_browser.keep_selected(doc, rows)


def double_clicked(widget, node):
    kind, doc = node.get("kind"), widget._doc
    study = _study_of(doc, node)
    if kind in THEIRS:
        if kind == "sim_loadcase" and node.get("only_case"):
            return
        simulation_browser.double_clicked(widget, node)
        _later(_ui().refresh)
    elif kind == STUDY:
        _later(_ui().set_active_study, study)
    elif kind in (SPACE, ROLE):
        _later(_panels().open_space, study, node.get("role") or "keep")
    elif kind == PANEL:
        _later(getattr(_panels(), node["panel"]), study)
    elif kind == OUTCOMES:
        _later(_explore().open_explore, study)
    elif kind == OUTCOME:
        _later(_explore().show_outcome, _object(doc, node))


def rename(widget, node, text):
    if node.get("kind") in THEIRS:
        simulation_browser.rename(widget, node, text)
        _later(_ui().refresh)
        return
    doc = widget._doc
    if node.get("kind") == DOCUMENT and doc is not None:
        doc.Label = text
        return
    obj = _object(doc, node)
    if obj is not None and node.get("kind") in (STUDY, OUTCOME) and text != obj.Label:
        simulation_browser._transaction(doc, tr("Rename"), lambda: setattr(obj, "Label", text))
        _later(_ui().refresh)


def delete(widget, nodes):
    doc = widget._doc
    theirs = [n for n in nodes if n.get("kind") == "sim_item"]
    if theirs:
        simulation_browser.delete(widget, theirs)
    mine = [_object(doc, n) for n in nodes if n.get("kind") in (STUDY, OUTCOME)]
    mine = [o for o in mine if o is not None]
    if mine:
        delete_objects(doc, mine)
    elif not theirs:
        commands.tell(tr("Nothing of the design is deleted from the Generative Design workspace: go back to Design for that."))
    _later(_ui().refresh)


def delete_objects(doc, found):
    """Studies (with their outcomes) and outcomes, in one undo step."""
    if not commands.finish_open_dialog():
        return
    from . import generative_view

    names = ", ".join(o.Label for o in found)
    generative_view.show_outcomes(doc, [])

    def change():
        for obj in found:
            if not bodies.alive(obj):
                continue
            if gen.is_study(obj):
                gen.delete_study(obj)
            else:
                gen.delete_outcome(obj)

    simulation_browser._transaction(doc, tr("Delete {names}", names=names) if len(found) == 1 else tr("Delete"), change)
    log("deleted %s" % names)


def clone(doc, study):
    if study is None or not commands.finish_open_dialog():
        return
    made = {}
    simulation_browser._transaction(doc, tr("Clone Study"), lambda: made.update(study=gen.clone_study(study)))
    _ui().set_active_study(made["study"])


def toggle_eye(widget, node):
    if node.get("kind") == BODY:
        widget._set_visible(node, not node["visible"])


# -- the right-click menu ----------------------------------------------------------------------------
def build_menu(widget, item, node):
    kind, doc = node.get("kind"), widget._doc
    study = _study_of(doc, node)
    if kind in THEIRS:
        menu = simulation_browser.build_menu(widget, item, node)
        for action in list(menu.actions()) if menu is not None else ():
            if action.text() in ("Thermal Loads", "Load Case Attributes"):  # (not of a generative study)
                menu.removeAction(action)
        return menu
    obj = _object(doc, node)
    menu = QtWidgets.QMenu(widget)
    menu.setObjectName("Fission180BrowserMenu")
    widget._handlers = {}

    def add(text, fn, icon=None, bold=False):
        action = menu.addAction(ui_icon(icon), text) if icon else menu.addAction(text)
        if bold:
            font = action.font()
            font.setBold(True)
            action.setFont(font)
        widget._handlers[action] = fn
        return action

    def run(name):
        from . import generative_ui

        return lambda: generative_ui.COMMANDS[name]().Activated()

    if kind == STUDY and study is not None:
        if not node.get("active"):
            add(tr("Activate"), lambda: _ui().set_active_study(study), bold=True)
        add(tr("Study Settings"), lambda: _panels().open_settings(study))
        add(tr("Clone Study"), lambda: clone(doc, study))
        menu.addSeparator()
        add(tr("Generate"), lambda: _explore().open_generate(study), "gen_generate")
        add(tr("Explore"), lambda: _explore().open_explore(study), "gen_explore")
        menu.addSeparator()
        add(tr("Rename"), lambda key=node["key"]: widget._rename_key(key))
        add(tr("Delete"), lambda: delete(widget, [node]), "delete")
    elif kind in (SPACE, ROLE):
        add(tr("Edit Design Space"), lambda: _panels().open_space(study, node.get("role") or "keep"), bold=True)
        add(tr("Preview Space"), run("Fission180_GenPreviewSpace"))
    elif kind == BODY and obj is not None:
        add(tr("Hide") if node.get("visible") else tr("Show"), lambda: toggle_eye(widget, node))
    elif kind == PANEL:
        add(tr("Edit"), lambda: getattr(_panels(), node["panel"])(study), bold=True)
    elif kind == OUTCOMES:
        add(tr("Explore"), lambda: _explore().open_explore(study), "gen_explore", True)
        add(tr("Generate"), lambda: _explore().open_generate(study), "gen_generate")
    elif kind == OUTCOME and obj is not None:
        add(tr("Show in the 3D View"), lambda: _explore().show_outcome(obj), bold=True)
        add(tr("Explore"), lambda: _explore().open_explore(study, obj.Name), "gen_explore")
        menu.addSeparator()
        makes = [(tr("Make a Body of It"), "solid", "gen_make"), (tr("Make an Editable Form of It"), "form", None)]
        row = gen.row_of(obj)
        if row and (core.taken(row) or {}).get("take") == core.FORM:  # (the one that keeps the limits first)
            makes.reverse()
        made = {kind: add(words, lambda kind=kind: _explore().make(obj, kind), *([icon] if icon else [])) for words, kind, icon in makes}
        form = made["form"]
        form.setEnabled(not gen.no_form(obj))
        form.setToolTip(gen.no_form(obj) or _explore().FORM_TIP)
        menu.addSeparator()
        add(tr("Rename"), lambda key=node["key"]: widget._rename_key(key))
        add(tr("Delete"), lambda: delete(widget, [node]), "delete")
    elif kind == DOCUMENT:
        add(tr("New Study"), run("Fission180_GenNewStudy"), "gen_new_study")
        add(tr("Rename"), lambda key=node["key"]: widget._rename_key(key))
    else:
        return None
    return menu
