# SPDX-License-Identifier: LGPL-2.1-or-later
"""What describe_reference can read of a mesh, said once for all the AI tools that say it
(start_rebuild, describe_reference, their catalogue pages). No imports: the catalogue loads it.
Tried on STL exports of each shape (2026-12-22): change it here when the reading learns more."""

# no-tr: begin (an AI reads what follows, always in English)
READS = (
    "plates, blocks, holes (countersinks too), pockets, bosses, domes, turned shapes, chamfers "
    "and most fillets along X, Y or Z"
)
NOT_READ = "free-form and lofted shapes, and rounds that run into each other at a corner"
