# SPDX-License-Identifier: LGPL-2.1-or-later
"""Cross-probe: what is chosen in the schematic is lit on the board, and the other way round.

Both editors speak of the same three things, in words that are the same on both sides:

    parts   the paths of ecad.model.BoardFootprint.path: "/<sheet box uid>/.../<symbol uid>"
    pins    (path, pin or pad number)
    nets    names

    say(obj, "schematic", parts=[...], pins=[...], nets=[...])    an editor chose something
    hear(callback)              callback(obj, source, Chosen): the others light it (never answer with say())
    now(obj)                    the last Chosen of an electronics design

`source` is "schematic", "board", "3d" or "ai": who hears its own call leaves it. No Qt and no FreeCAD here."""

from dataclasses import dataclass, field

from . import warn


@dataclass(frozen=True)
class Chosen:
    parts: tuple = ()
    pins: tuple = ()
    nets: tuple = ()
    zoom: bool = field(default=False, compare=False)  # the others also go there

    def __bool__(self):
        return bool(self.parts or self.pins or self.nets)


_LISTENERS = []
_NOW = {}  # (document name, object name) -> Chosen


def _key(obj):
    return obj.Document.Name, obj.Name


def say(obj, source, parts=(), pins=(), nets=(), zoom=False):
    """`source` has chosen this. The same as before is not told again (unless `zoom`)."""
    chosen = Chosen(tuple(sorted(set(parts))), tuple(sorted(set(pins))), tuple(sorted(set(nets))), zoom)
    key = _key(obj)
    if _NOW.get(key, Chosen()) == chosen and not zoom:
        return chosen
    _NOW[key] = chosen
    for callback in list(_LISTENERS):
        try:
            callback(obj, source, chosen)
        except Exception as exc:
            warn("cross-probe: %s" % exc)
    return chosen


def now(obj):
    return _NOW.get(_key(obj), Chosen())


def hear(callback):
    if callback not in _LISTENERS:
        _LISTENERS.append(callback)


def deaf(callback):
    if callback in _LISTENERS:
        _LISTENERS.remove(callback)


def forget(document_name=None):
    """A closed document's choice (None: every one's)."""
    for key in list(_NOW):
        if document_name in (None, key[0]):
            del _NOW[key]
