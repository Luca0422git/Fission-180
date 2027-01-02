# SPDX-License-Identifier: LGPL-2.1-or-later
"""The program's side of the journal (journal.py says why): writes down each call an AI makes,
saves copies of the designs when doing the calls again would take long, and, in a fresh program,
brings the designs back. Needs FreeCAD; used by the worker (worker.py) and by the window
(bridge.py)."""

import os
import time

import FreeCAD as App

from .. import design_save, log, warn
from . import catalog, journal
from ..i18n import tr

COPY_COST = 5.0  # a copy is saved when the calls since the last took this many times as long
_state = {"journal": None, "since": 0.0, "copy_s": 0.0, "copies": 0, "quiet": False}


def folder():
    return _state["journal"].folder if _state["journal"] is not None else None


def begin(into, front=0, kind="headless"):
    """Write into the folder `into` from now on."""
    _base, calls, _all = journal.plan(journal.rows(into))
    _state.update(journal=journal.Journal(into), copies=0, quiet=False)
    _state["since"] = sum(c["s"] for c in calls)  # (what a third program would do again)
    _state["journal"].start(os.getpid(), front, kind)


def stop():
    """Nothing to bring back any more (closed by the person, or AI control switched off)."""
    where = folder()
    _state["journal"] = None
    if where:
        journal.drop(where)


def run(tool, args, host, call_id=None):
    """executor.run, written down."""
    from . import executor

    book = _state["journal"]
    name = catalog.registry.bare(tool)
    entry = catalog.tool(name)
    if book is None or _state["quiet"] or entry is None or not journal.matters(name, entry):
        return executor.run(tool, args, host, call_id)
    n = None
    try:
        n = book.begin(name, args or {})
        if name in ("save", "save_as"):
            _keep_the_file(book, args or {}, host)
    except Exception as exc:
        warn("AI: this call is not written down: %s" % exc)
    began = time.monotonic()
    answer = executor.run(tool, args, host, call_id)
    took = time.monotonic() - began
    if n is not None:
        try:
            more = {}
            doc = App.ActiveDocument
            if name in ("save", "save_as") and doc is not None:
                more = {"path": doc.FileName, "label": doc.Label}
            book.end(n, not answer.get("is_error"), took, **more)
            _state["since"] += took
        except Exception as exc:
            warn("AI: the end of this call is not written down: %s" % exc)
    return answer


def _keep_the_file(book, args, host):
    doc = App.ActiveDocument
    path = args.get("path") or (doc.FileName if doc is not None else "")
    if path:
        base = getattr(host, "relative_base", None) or ""
        book.keep(os.path.join(base, os.path.expanduser(path)))


def _designs():
    return [
        d
        for d in App.listDocuments().values()
        if not d.Name.startswith("Fission180") and not getattr(d, "Temporary", False)
    ]


def copy_wanted():
    """Whether copies should be saved now: doing it all again would take too long."""
    if _state["journal"] is None or _state["quiet"]:
        return False
    return _state["since"] > max(journal.REPLAY, COPY_COST * _state["copy_s"])


def gap():
    """Something changed that is neither written down nor saved: nothing before it is of use."""
    if _state["journal"] is not None:
        _state["journal"].write({"k": "gap", "n": _state["journal"].n})


def save_copies(must=False, write=None):
    """The open designs saved in the journal's folder: a new program starts from there. must:
    the person changed something, so no earlier start will do. write(doc, file) -> more for the
    copy's row: how to save one. True when they are saved."""
    book = _state["journal"]
    if book is None:
        return False
    began = time.monotonic()
    _state["copies"] += 1
    inside = os.path.join(book.folder, "copy-%d-%d-%d" % (book.n, os.getpid(), _state["copies"]))
    try:
        os.makedirs(inside)
        made = []
        for doc in _designs():
            copy = os.path.join(inside, doc.Name + ".FCStd")
            row = {"name": doc.Name, "copy": copy, "path": doc.FileName or "", "label": doc.Label}
            if write is not None:
                row.update(write(doc, copy))
            else:
                design_save.save_copy(doc, copy)
            made.append(row)
        active = App.ActiveDocument.Name if App.ActiveDocument is not None else ""
        row = {"k": "base", "n": book.n, "copies": made, "active": active}
        if must:
            row["must"] = True
        book.write(row)
    except Exception as exc:
        warn("AI: a copy of the open designs could not be saved: %s" % exc)
        journal.drop(inside)
        return False
    _state.update(since=0.0, copy_s=time.monotonic() - began)
    return True


def restore(into, host, tell=None, opened=None):
    """The designs of a journal another program wrote, in this one: {"designs": [names],
    "calls": how many were done again, "all": all of them, "stopped_at": the call that no longer
    works or ""}. tell(done, total): how far; opened(doc, row): after a copy is open."""
    from . import executor

    base, calls, everything = journal.plan(journal.rows(into))
    out = {"designs": [], "calls": 0, "all": everything, "stopped_at": ""}
    if base is None and not everything:
        # (a big design is not copied before every step: "the designs are as before it" was said
        # with none open, and Fission 180's recovery copies of them were thrown away)
        out["stopped_at"] = journal.NO_COPIES
    _state["quiet"] = True
    try:
        for copy in (base or {}).get("copies") or []:
            doc = App.openDocument(copy["copy"])
            _called(doc, copy["path"], copy["label"])
            if opened is not None:
                opened(doc, copy)
        if base and base.get("active") in App.listDocuments():
            App.setActiveDocument(base["active"])
        for k, call in enumerate(calls):
            if tell is not None:
                tell(k, len(calls))
            if not _again(call, host, executor):
                out["stopped_at"] = tr("{tool} (step {n} of {count})", tool=call["tool"], n=k + 1, count=len(calls))
                break
            out["calls"] += 1
    finally:
        _state["quiet"] = False
    left = journal.unfinished(journal.rows(into))
    if left is not None:  # (it is over: the next program that reads this must not name it)
        journal.Journal(into).write({"k": "dropped", "n": left["n"]})
    out["designs"] = [d.Label for d in _designs()]
    log("AI: brought back %s: %s" % (", ".join(out["designs"]) or "nothing", out))
    return out


def _called(doc, path, label):
    """The design's file and name as they were (nothing is written)."""
    doc.FileName = path or ""
    if doc.Label != label:
        doc.Label = label


def _again(call, host, executor):
    """One call done again. A save writes no file: it only gives the design its name."""
    if call["tool"] in ("save", "save_as"):
        if App.ActiveDocument is not None and call.get("path"):
            _called(App.ActiveDocument, call["path"], call.get("label") or "")
            executor.MODIFIED.discard(App.ActiveDocument.Name)
        return True
    answer = executor.run(call["tool"], call["args"], host)
    if call["tool"] == "open_design" and call["args"] != call.get("asked"):
        _called(App.ActiveDocument, call["asked"].get("path", ""), App.ActiveDocument.Label)
    return bool(call.get("ok")) == (not answer.get("is_error"))
