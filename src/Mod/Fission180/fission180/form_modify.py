# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form > MODIFY: all its tools under one name (no Qt, no FreeCAD: numpy only).

Each is `tool(cage, picks, numbers) -> (Cage, {"points": [...], "edges": [...], "faces": [...]})`:
the new cage and what is picked after it; the cage it got stays as it was. What cannot be done
raises FormError with a sentence for the person. How Fusion does each:
docs/fission180/parity/form-modify.md."""

from .form_modify_edges import (  # noqa: F401
    bevel_edge, crease, freeze, slide_edge, thicken, uncrease, unfreeze)  # fmt: skip
from .form_modify_join import (  # noqa: F401
    bridge, delete, erase_and_fill, fill_hole, merge_edge, unweld_edges, weld_vertices)  # fmt: skip
from .form_modify_lines import insert_edge, insert_point, subdivide  # noqa: F401
from .form_modify_shape import (  # noqa: F401
    Triangles, cylindrify, flatten, interpolate, match, pull, smooth, straighten)  # fmt: skip
