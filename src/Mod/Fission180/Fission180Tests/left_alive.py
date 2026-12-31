# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a closed design leaves alive (real FreeCAD, with or without a window). By the living objects, not by megabytes: one
face kept in a list holds the names of its body, and those the names of the whole design (2026-12-30).

    before = left_alive.shapes()
    ... a design made or opened, worked with ...
    parts = left_alive.Proxies(doc)
    App.closeDocument(doc.Name)
    left_alive.left(before)    # {"fission180.refind._POOLS": 22}: who still keeps how many of its shapes
    parts.left()               # {"ExtrudeFeature": 3}: our Python parts of its objects that are not gone
"""

import collections
import gc
import sys
import types
import weakref

_LEAVES = (str, bytes, bytearray, int, float, complex, bool, type(None), types.ModuleType, types.FrameType, types.CodeType,
           types.BuiltinFunctionType)  # fmt: skip


def _starts():
    """(where, value): what each of our modules has under a name, then what everybody else has, then all the rest that
    Python knows of (an observer that only FreeCAD holds)."""
    modules = sorted(sys.modules.items(), key=lambda one: (not one[0].startswith("fission180"), one[0]))
    for name, module in modules:
        if isinstance(module, types.ModuleType) and not name.startswith(("Fission180Tests", "__main__")):
            for key, value in list(vars(module).items()):
                yield "%s.%s" % (name, key), value
    for one in gc.get_objects():
        yield "a %s" % type(one).__name__, one


def shapes():
    """{where: {the ids of the Part shapes it keeps}}. (Python's own list of objects names no shape, nor a tuple that has
    only shapes and numbers in it: they are looked for from their holders.)"""
    import Part

    gc.collect()
    found, seen = collections.defaultdict(set), {id(vars(m)) for m in list(sys.modules.values()) if isinstance(m, types.ModuleType)}
    seen.add(id(found))
    for where, start in _starts():
        todo = [start]
        while todo:
            one = todo.pop()
            kind = type(one)  # (not isinstance: that asks the object, and one of a closed design raises)
            if id(one) in seen or issubclass(kind, _LEAVES):
                continue
            seen.add(id(one))
            if issubclass(kind, Part.Shape):
                found[where].add(id(one))
            else:
                todo.extend(gc.get_referents(one))
    return dict(found)


def left(before):
    """{where: how many} shapes kept now that were not in `before` (what shapes() said)."""
    known = set().union(*before.values()) if before else set()
    more = {where: len(ids - known) for where, ids in shapes().items()}
    return {where: count for where, count in more.items() if count}


class Proxies:
    """Our Python parts of a design's objects and of their looks."""

    def __init__(self, doc):
        self.refs = []
        for obj in doc.Objects:
            for one in (obj, getattr(obj, "ViewObject", None)):
                proxy = getattr(one, "Proxy", None)
                if type(proxy).__module__.startswith("fission180"):
                    self.refs.append((type(proxy).__name__, weakref.ref(proxy)))

    def left(self):
        gc.collect()
        return dict(collections.Counter(name for name, ref in self.refs if ref() is not None))
