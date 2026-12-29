# SPDX-License-Identifier: LGPL-2.1-or-later
"""Painting a VR picture again only in the places that changed (vr_panels.Panel.paint(fn, only=...)): VR's
frames wait while a picture is painted, and a whole palette takes longer than a frame. Needs Qt only."""

from .compat import QtCore, QtGui


def region_of(places, width, height):
    """The whole pixels that `places` (QRectF or QRegion) touch in a picture of width x height, as a QRegion."""
    region = QtGui.QRegion()
    for place in places:
        region = region.united(place if isinstance(place, QtGui.QRegion) else QtGui.QRegion(place.toAlignedRect()))
    return region.intersected(QtGui.QRegion(0, 0, int(width), int(height)))


def clear(painter, w, h):
    """See-through again (within the painter's clip)."""
    painter.save()
    painter.setCompositionMode(QtGui.QPainter.CompositionMode_Source)
    painter.fillRect(QtCore.QRectF(0, 0, w, h), QtCore.Qt.transparent)
    painter.restore()


def in_clip(painter):
    """A function(QRectF or QRegion) -> True when the painter's clip lets something of it through (always without
    one): what a picture painted again in places need not draw."""
    if not painter.hasClipping():
        return lambda _box: True
    clip = painter.clipRegion()
    return lambda box: clip.intersects(box if isinstance(box, QtGui.QRegion) else box.toAlignedRect())
