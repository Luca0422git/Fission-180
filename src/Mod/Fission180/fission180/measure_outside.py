# SPDX-License-Identifier: LGPL-2.1-or-later
"""How far two picked things are apart, worked out in a FreeCAD beside this one (own_process.py), for the
selection read-out: OpenCASCADE's distance between two free-form faces takes seconds and between two such bodies
a minute, one call that lets nothing else run, and selecting two things must not stop the window.

    asked = measure_outside.Asked(entities)   # (two measure.Entity)
    asked.done, asked.answer                  # {"distance", "angle"}, or None when there is none
    asked.drop()                              # (something else is selected: the other program ends)

light(entities) says when it is not worth another program: told here, in some milliseconds."""

import threading

from . import warn

LIGHT_FACES = 12  # (a simple part)
LIGHT_EDGES = 60


class _Dropped(Exception):
    pass


def light(entities):
    """Both things are quickly measured: few faces and edges, all of them straight, flat or round."""
    from . import mass_exact

    for entity in entities:
        shape = entity.shape
        if shape is None:
            continue
        if shape.countElement("Face") > LIGHT_FACES or shape.countElement("Edge") > LIGHT_EDGES:
            return False
        if shape.countElement("Face") and mass_exact.free_form(shape):
            return False
    return True


def possible():
    """There is another FreeCAD to ask (not on the Quest)."""
    from . import own_process

    return own_process._command() is not None


def relation(things, progress=None):
    """measure.relation in the other program. things: [(kind, the shape as BREP text)]"""
    import Part

    from . import measure

    pair = []
    for kind, text in things:
        shape = Part.Shape()
        shape.importBrepFromString(text)
        pair.append(measure.Entity(kind, shape=_itself(shape)))
    found = measure.relation(*pair)
    return {"distance": found["distance"], "angle": found["angle"]}


def _itself(shape):
    """The face, edge, corner or solid (FreeCAD gives back a shape that does not know which it is)."""
    kinds = {"Face": "Faces", "Edge": "Edges", "Vertex": "Vertexes", "Solid": "Solids"}
    name = kinds.get(shape.ShapeType)
    return getattr(shape, name)[0] if name is not None else shape


class Asked:
    def __init__(self, entities):
        self.done = self.dropped = False
        self.answer = None
        things = [(e.kind, e.shape.exportBrepToString()) for e in entities]
        threading.Thread(target=self._work, args=(things,), name="Fission180Distance", daemon=True).start()

    def _work(self, things):
        from . import own_process

        try:
            self.answer = own_process.run(relation, things, progress=self._go_on, stopped=_Dropped)
        except _Dropped:
            pass
        except Exception as exc:
            if not self.dropped:
                warn("selection read-out: %s" % exc)
        self.done = True

    def _go_on(self, *_told):
        return not self.dropped

    def drop(self):
        self.dropped = True
