# SPDX-License-Identifier: LGPL-2.1-or-later
"""Whether points lie in a solid, for more than one point.

`solid.isInside(point, tol, on)` reads the whole solid again for every point, which on a part of some hundred faces is most
of the time it takes. Inside(solid) reads it once, with the same OpenCASCADE classifier (through pythonocc, which every
FreeCAD has), and answers as isInside does. Without pythonocc it asks isInside. No GUI code."""

_OCC = {}
FEW = [60]  # faces: below this isInside is quick, and pythonocc is not read in for it (a quarter of a second, once)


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
    def __init__(self, solid):
        self.solid = solid
        self._asked = None  # (the classifier, gp_Pnt, TopAbs_IN), False: isInside is asked

    def holds(self, point, tol, on):
        """solid.isInside(point, tol, on): within `tol` of its surface is `on`."""
        if self._asked is None:
            self._asked = self._made()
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
        try:
            if "found" not in _OCC and self.solid.countElement("Face") < FEW[0]:
                return False
            occ = _occ()
            if occ is None:
                return False
            import Part

            return (occ[0](Part.__toPythonOCC__(self.solid)),) + occ[1:]
        except Exception:
            return False
