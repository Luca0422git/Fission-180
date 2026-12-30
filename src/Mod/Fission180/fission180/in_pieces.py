# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design that is computed a few steps at a time (ai/compute.py), and what looks at the whole design after each
recompute: FreeCAD tells the end of every piece as the end of a recompute, but only after the last one is the design
as it will be. What mends or judges it asks unfinished(doc) first, and does its work then."""

import contextlib

_now = set()  # designs with a piece being computed that is not the last


@contextlib.contextmanager
def piece(doc):
    name = doc.Name
    _now.add(name)
    try:
        yield
    finally:
        _now.discard(name)


def unfinished(doc):
    """True in a recompute that is only a piece: another one of the whole design follows (or all is taken back)."""
    return doc.Name in _now
