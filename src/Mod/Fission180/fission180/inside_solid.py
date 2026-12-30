# SPDX-License-Identifier: LGPL-2.1-or-later
"""Whether points lie in a solid, or places on a face, for more than one of them.

`solid.isInside(point, tol, on)` reads the whole solid again for every point, which on a part of some hundred faces is most
of the time it takes. Inside(solid) reads it once, with the same OpenCASCADE classifier (through pythonocc, which every
FreeCAD has), and answers as isInside does. Without pythonocc it asks isInside. Domain(face) does the same for
`face.isPartOfDomain(u, v)`, which walks all the face's edges anew for each place. No GUI code."""

from time import perf_counter as _clock

_OCC = {}
FEW = [60]  # faces: below this isInside is quick, and pythonocc is not read in for it ...
READ_IN_S = 0.25  # ... which takes so long, once: until isInside took as long for all solids of few faces together
_SPENT = [0.0]  # so long did it take until now (seconds)


def _occ():
    """(the classifier's class, gp_Pnt, TopAbs_IN), or None."""
    if "found" not in _OCC:
        try:
            from OCC.Core.BRepClass3d import BRepClass3d_SolidClassifier
            from OCC.Core.gp import gp_Pnt
            from OCC.Core.TopAbs import TopAbs_IN

            _OCC["found"] = BRepClass3d_SolidClassifier, gp_Pnt, TopAbs_IN
        except Exception:
            _OCC["found"] = None
    return _OCC["found"]


class Inside:
    """`many`: hundreds of points will be asked, so the solid is read in however few faces it has."""

    def __init__(self, solid, many=False):
        self.solid, self.many = solid, many
        self._asked = None  # (the classifier, gp_Pnt, TopAbs_IN), False: isInside is asked
        self._few = False  # it is asked because the solid has few faces

    def holds(self, point, tol, on):
        """solid.isInside(point, tol, on): within `tol` of its surface is `on`."""
        if self._asked is None or (self._few and _SPENT[0] >= READ_IN_S):
            self._asked = self._made()
        if self._few:
            begun = _clock()
            try:
                return self.solid.isInside(point, tol, on)
            finally:
                _SPENT[0] += _clock() - begun
        if self._asked is False:
            return self.solid.isInside(point, tol, on)
        classifier, pnt, within = self._asked
        try:
            classifier.Perform(pnt(point.x, point.y, point.z), tol)
            return classifier.State() == within or (on and bool(classifier.IsOnAFace()))
        except Exception:
            self._asked = False
            return self.solid.isInside(point, tol, on)

    def _made(self):
        self._few = False
        try:
            if not self.many and "found" not in _OCC and _SPENT[0] < READ_IN_S:
                self._few = self.solid.countElement("Face") < FEW[0]
                if self._few:
                    return False
            occ = _occ()
            if occ is None:
                return False
            import Part

            return (occ[0](Part.__toPythonOCC__(self.solid)),) + occ[1:]
        except Exception:
            return False


SOME = 3  # places asked one by one before a face is read in for the rest
EDGES = [12]  # edges: below this isPartOfDomain is quick


class Domain:
    def __init__(self, face):
        self.face, self.asked, self._reader = face, 0, None

    def holds(self, u, v):
        """face.isPartOfDomain(u, v)"""
        self.asked += 1
        if self.asked > SOME and self._reader is None:
            self._reader = self._made()
        if not self._reader:
            return self.face.isPartOfDomain(u, v)
        classifier, pnt, on_it = self._reader
        return classifier.Perform(pnt(u, v)) in on_it

    def _made(self):
        try:
            if self.face.countElement("Edge") < EDGES[0]:
                return False
            import Part
            from OCC.Core.BRepTopAdaptor import BRepTopAdaptor_FClass2d
            from OCC.Core.gp import gp_Pnt2d
            from OCC.Core.TopAbs import TopAbs_IN, TopAbs_ON
            from OCC.Core.TopoDS import topods

            # (what isPartOfDomain makes for each place, with its tolerance)
            reader = BRepTopAdaptor_FClass2d(topods.Face(Part.__toPythonOCC__(self.face)), 1e-7)
            return reader, gp_Pnt2d, (TopAbs_ON, TopAbs_IN)
        except Exception:
            return False
