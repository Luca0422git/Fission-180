# SPDX-License-Identifier: LGPL-2.1-or-later
"""Only what depends on a changed parameter is computed again.

FreeCAD keeps every user parameter in one object, and knows of an object only that it changed: one
parameter changed, a comment or a star too, computed every step that uses ANY parameter again, and
every step after those. Before each recompute the parameters are worked out first here, and the
values their users hold now are compared with what their formulas give: a step whose values are the
same is left alone. When in doubt a step is computed, as FreeCAD would. No GUI code.
"""

import re

import FreeCAD as App

from . import parameters_core as core

NAMED = r"(?<![A-Za-z0-9_.])(?:<<%s>>|%s)\."
_INDEX = re.compile(r"^\.?Constraints\[(\d+)\]$")
_NAMED_CONSTRAINT = re.compile(r"^\.?Constraints\.(.+)$")
_watch = {"observer": None}
stats = {"left alone": 0, "computed": 0}  # (tests)


def _held(obj, path):
    """The value `path` of `obj` holds now. Raises when it is not a plain one."""
    found = _INDEX.match(path)
    if found:
        return obj.getDatum(int(found.group(1)))
    found = _NAMED_CONSTRAINT.match(path)
    if found:
        return obj.getDatum(found.group(1))
    value = obj
    for part in path.lstrip(".").split("."):
        value = getattr(value, part)
    return value


def _same(a, b):
    a, b = getattr(a, "Value", a), getattr(b, "Value", b)
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    a, b = float(a), float(b)
    return abs(a - b) <= 1e-12 * max(1.0, abs(a), abs(b))


def _right(obj, container):
    """True when everything `obj` takes from the parameters is what it holds already."""
    if "Invalid" in obj.State or "Error" in obj.State:
        return False
    uses, named = False, re.compile(NAMED % (re.escape(container.Label), container.Name))
    for path, expr in obj.ExpressionEngine:
        if named.search(expr):
            uses = True
            if not _same(_held(obj, path), obj.evalExpression(expr)):
                return False
    if getattr(obj, "Fission180Type", "") == "SketchText":  # (its Text names them, by a link)
        from . import parameters_text, text_core

        return obj.ResolvedText == text_core.evaluate(obj.Text, parameters_text.lookup(obj.Document, holder=container))
    return uses


def settle(doc):
    """Before a recompute of `doc`: the parameters worked out, and touched only the steps that hold
    another value than their formula gives now."""
    for container in doc.findObjects("App::VarSet"):  # (an inserted design brings its own)
        if container.Name.startswith(core.CONTAINER) and "Touched" in container.State:
            _settle(container)


def _settle(container):
    # (a parameter that uses a size of the design waits for that step: FreeCAD's own order)
    if container.OutList:
        return
    container.recompute()
    if not container.isValid():
        return
    users = {user.Name: user for user in container.InList}
    wrong = []
    for user in users.values():
        try:
            right = _right(user, container)
        except Exception:
            right = False
        if not right:
            wrong.append(user)
    container.purgeTouched()
    for user in wrong:
        user.touch()
        if "RulesJson" in user.PropertiesList:  # (a sheet as thick as a parameter says)
            from . import sheetmetal_formulas

            sheetmetal_formulas.parameter_changed(user)
    stats["computed"] += len(wrong)
    stats["left alone"] += len(users) - len(wrong)


class Watcher:
    def slotBeforeRecomputeDocument(self, doc):
        try:
            settle(doc)
        except Exception as exc:
            from . import _remember

            _remember("info", "parameters: every step that uses one is computed: %s" % exc)  # no-tr


def install():
    """Watch every document (once)."""
    if _watch["observer"] is None:
        _watch["observer"] = Watcher()
        App.addDocumentObserver(_watch["observer"])
