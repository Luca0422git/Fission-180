# SPDX-License-Identifier: LGPL-2.1-or-later
"""The two kinds of a joint's origin marker, Fission's (fission180/origin_marker.py) and FreeCAD's own, put in
each other's place in a design: joint_origins.py and vr_joint_origins.py compare what they draw."""

NAMES = "switch_JCS1", "switch_JCS2", "switch_JCS_preview"


def kinds():
    from fission180 import origin_marker
    from SoSwitchMarker import SoSwitchMarker

    return origin_marker._STATE["class"], SoSwitchMarker


def change_to(joints, kind):
    """Every marker of these joints in that kind (a class), where the old one was, showing what it showed."""
    for joint in joints:
        proxy = joint.ViewObject.Proxy
        for name in NAMES:
            old, new = getattr(proxy, name), kind(joint.ViewObject)
            for field in ("translation", "rotation"):
                getattr(new.transform, field).setValue(getattr(old.transform, field).getValue())
            new.whichChild = old.whichChild.getValue()
            new.colours = getattr(old, "colours", None) or [tuple(node.rgb[0].getValue()) for node in (
                old.x_axis_so_color, old.y_axis_so_color, old.z_axis_so_color)]
            if hasattr(new, "_paint"):
                new._paint()
            else:
                for node, colour in zip((new.x_axis_so_color, new.y_axis_so_color, new.z_axis_so_color), new.colours):
                    node.rgb.setValue(*colour)
            proxy.display_mode.replaceChild(proxy.display_mode.findChild(old), new)
            setattr(proxy, name, new)


def _pixels(image):
    import numpy
    from PySide6 import QtGui

    plain = image.convertToFormat(QtGui.QImage.Format_ARGB32)  # (held: the bits below are its memory)
    return numpy.frombuffer(plain.constBits(), numpy.uint32).copy()


def far_off(one, other):
    """How many pixels of two pictures (QImage) are not the same; -1: they are not of one size."""
    if one.size() != other.size():
        return -1
    return int((_pixels(one) != _pixels(other)).sum())
