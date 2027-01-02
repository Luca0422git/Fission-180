# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: the rows of the browser for the bodies of the open form (they are no objects of the document
until Finish Form): in the Bodies folder of the form's component, each with its eye, its name to
change, Delete and Find in Window. browser_ui asks here for rows of the kind "form_body"."""

from . import browser_core as core
from . import form_draft, warn
from . import form_tools as ft
from .i18n import tr

KIND = "form_body"


def _session(doc=None):
    from . import form_ui

    session = form_ui.current()
    return session if session is None or doc is None or session.doc is doc else None


def adds(doc):
    """Is a form open, whose bodies with_form shows?"""
    try:
        return _session(doc) is not None
    except Exception:
        return True


def with_form(doc, tree):
    """The browser's tree with the open form's bodies in it, and without the finished bodies that
    are being edited (they are the same ones)."""
    try:
        session = _session(doc)
        if session is None or session.draft is None:
            return tree
        visit = session.shown if session.panel is not None else session.visit
        from . import bodies

        was = {bodies.body_of(doc.getObject(b.step)).Name for b in session.visit.bodies
               if b.step and doc.getObject(b.step) is not None}  # fmt: skip
        home = session.draft.Component
        holder = next((n for n in core.walk(tree) if n["kind"] == "component" and n["object"] == home),
                      tree)  # fmt: skip
        key = "bodies" + (":" + home if home else "")
        folder = next((n for n in holder["children"] if n["key"] == key), None)
        kept = [n for n in folder["children"] if n["object"] not in was] if folder is not None else []
        rows = [core._node("%s:%s" % (KIND, b.name), b.name, "form_box", KIND, visible=b.shown,
                           tip=tr("A form body: Finish Form makes it an ordinary body"))
                for b in visit.bodies]  # fmt: skip
        new = core._folder(key, tr("Bodies"), kept + rows)
        if folder is not None:
            holder["children"][holder["children"].index(folder)] = new
            if not new["children"]:
                holder["children"].remove(new)
        elif rows:
            fixed = ("settings", "views", "selection_sets", "motion_studies", "analysis")
            at = sum(1 for n in holder["children"] if n["key"] in fixed or n["key"].startswith("origin"))
            holder["children"].insert(at, new)
    except Exception as exc:
        warn("browser, form bodies: %s" % exc)
    return tree


def _body(node):
    session = _session()
    if session is None or node["kind"] != KIND:
        return None, None
    name = node["key"].split(":", 1)[1]
    return session, next((b for b in session.visit.bodies if b.name == name), None)


def eye(node, visible):
    """Show or hide the form bodies among a row and those under it."""
    changed = None
    for one in core.walk(node):
        session, body = _body(one)
        if body is not None and body.shown != visible:
            body.shown = changed = visible
    if changed is not None:
        session = _session()
        form_draft.write(session.draft, session.visit)
        session.text = session.draft.Visit
        hidden = session.visit.hidden_faces()
        session.picks["faces"] = [f for f in session.picks["faces"] if f not in hidden]
        session.show()


def pick(nodes):
    """The rows picked in the browser are picked in the 3D view: whole bodies."""
    found = [body for _s, body in map(_body, nodes) if body is not None]
    if not found:
        return
    session = _session()
    if session.panel is not None and "bodies" in session.panel.kinds():
        session.panel.picked({"bodies": [list(b.faces) for b in found]}, "add", whole=True)
    elif session.panel is None:
        session.set_picks({"faces": sorted({f for b in found for f in b.faces})})


def rename(node, text):
    from . import transactions

    session, body = _body(node)
    if body is None or text == body.name:
        return
    if any(b.name == text for b in session.visit.bodies):
        from . import commands

        commands.tell(tr("Another body of this form is called {name} already.", name=text))
        return
    with transactions.undo_step(session.doc, "Rename"):
        body.name = text
        form_draft.write(session.draft, session.visit)
        session.text = session.draft.Visit


def delete(nodes):
    gone = {f for _s, body in map(_body, nodes) if body is not None for f in body.faces}
    if not gone:
        return
    session = _session()
    left = [f for f in range(len(session.cage.faces)) if f not in gone]
    session.edit("Delete", ft.part(session.cage, left)[0])


def look_at(node):
    """Find in Window: the body fills the view."""
    session, body = _body(node)
    if body is not None:
        session.fit(body.faces)
