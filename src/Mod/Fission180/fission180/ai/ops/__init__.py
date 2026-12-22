# SPDX-License-Identifier: LGPL-2.1-or-later
"""Design steps: JSON objects such as {"op": "extrude", "profile": "s1", "distance": 10},
built in a real FreeCAD document with the code the Fission 180 dialogs use.

  core.py        Builder (runs one step at a time) and BuildError (a plain sentence that
                 says which step failed and why), the basic steps (sketch, extrude,
                 revolve, fillet, chamfer, shell, hole, patterns, parameters, edits,
                 timeline moves). Importing it registers every *_ops.py step on Builder.
  selectors.py   picks edges and faces by geometry ("the 4 top edges"), never by name
  *_ops.py       the steps of one area each (holes, patterns, sweeps, surfaces ...)

The golden models (Fission180Tests/golden/) build with this code and add their checks on
top, so 434 reference parts prove what an AI tool builds. Code here never imports from
Fission180Tests. Needs FreeCAD: import core only inside FreeCAD.
"""


def __getattr__(name):
    """`from ..ops import bodies_ops` before core: core first, which registers every step. A
    steps module that starts the imports itself is half made when another one needs it, so the
    registering stopped there: with an existing design opened, an edit_step as the first change
    failed, and every later step after shell in core's list "was not implemented" until Fission
    180 was started again (2026-12-22)."""
    if name.endswith("_ops"):
        import importlib

        importlib.import_module(__name__ + ".core")
        return importlib.import_module("%s.%s" % (__name__, name))
    raise AttributeError("module %r has no attribute %r" % (__name__, name))
