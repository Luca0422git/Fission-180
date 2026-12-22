# SPDX-License-Identifier: LGPL-2.1-or-later
"""Lock and Unlock a joint (Fusion: right-click a joint in the browser > Lock; the joint keeps
the position it has: neither a drag, nor Drive Joints, nor another joint moves it, until Unlock).

A locked joint has both its limits where it stands (FreeCAD's solver, the drags and Drive Joints
all keep to a joint's limits). The limits it had, with the formulas they follow, are kept on the
joint in the file and come back with Unlock; limits changed meanwhile in Edit Joint Limits stay as
changed. For the joints whose every motion has limits here: Revolute, Slider and Cylindrical."""

import json

from . import commands, joints, joints_core, log, transactions, warn

PROP = "Fission180LockedLimits"  # JSON on the joint while it is locked: the limits it had
CAN = {"revolute", "slider", "cylindrical"}


def is_locked(joint):
    try:
        return bool(getattr(joint, PROP, ""))
    except Exception:
        return False


def why_not(joint):
    """Why this joint cannot be locked ("" when it can)."""
    if not joints.is_joint(joint):
        return "Select a joint first."
    kind = joints.fusion_type(joint)
    if kind == "rigid":
        return "%s is rigid: it does not move, so there is nothing to lock." % joint.Label
    if kind not in CAN:
        names = ", ".join(sorted(k.capitalize() for k in CAN))
        return "Only %s joints can be locked. Ground the component instead." % names
    return ""


def _fixed_at(joint):
    """The limits of the joint held where it stands: {"angle": ..., "slide": ...}."""
    angle, slide = joints.value(joint)
    kind = joints.fusion_type(joint)
    out = {}
    if kind in joints_core.ANGLE_LIMITS:
        out["angle"] = {"min": angle, "max": angle, "rest": None}
    if kind in joints_core.LENGTH_LIMITS:
        out["slide"] = {"min": slide, "max": slide, "rest": None}
    return out


def lock(joint):
    """Hold the joint where it stands. No undo step of its own; joints.JointError when it cannot
    be locked."""
    why = why_not(joint)
    if why:
        raise joints.JointError(why)
    if is_locked(joint):
        return
    held = _fixed_at(joint)
    kept = {
        "limits": {k: v for k, v in joints.limits(joint).items() if k in held},
        "formulas": {k: v for k, v in joints.limit_formulas(joint).items() if k in held},
        "held": held,
    }
    joints.set_limit_formulas(joint, **{k: {} for k in held})
    joints.set_limits(joint, **held)
    if PROP not in joint.PropertiesList:
        joint.addProperty(
            "App::PropertyString", PROP, "Fission180", "The limits it had before it was locked"
        )
        joint.setEditorMode(PROP, 2)
    setattr(joint, PROP, json.dumps(kept))


def unlock(joint):
    """Let the joint move again, within the limits it had. No undo step of its own."""
    if not is_locked(joint):
        return
    try:
        kept = json.loads(getattr(joint, PROP))
    except Exception:
        kept = {}
    setattr(joint, PROP, "")
    now = joints.limits(joint)
    for kind, was in (kept.get("limits") or {}).items():
        if _same(now[kind], (kept.get("held") or {}).get(kind)):
            joints.set_limits(joint, **{kind: was})
            joints.set_limit_formulas(joint, **{kind: (kept.get("formulas") or {}).get(kind, {})})


def _same(limits, held):
    if not held:
        return False
    return all(
        limits[k] is not None and held.get(k) is not None and abs(limits[k] - held[k]) < 1e-6
        for k in ("min", "max")
    )


def toggle(joint):
    """Browser right-click > Lock / Unlock: one undo step. True when it was done."""
    if not commands.finish_open_dialog():
        return False
    locked = is_locked(joint)
    why = "" if locked else why_not(joint)
    if why:
        commands.tell(why)
        return False
    doc = joint.Document
    doc.openTransaction("%s %s" % ("Unlock" if locked else "Lock", joint.Label))
    try:
        (unlock if locked else lock)(joint)
        doc.recompute()
    except Exception as exc:
        transactions.close(doc, abort=True)
        warn("Lock: %s" % exc)
        commands.tell(str(exc))
        return False
    transactions.close(doc)
    log("%s is %s" % (joint.Label, "free to move again" if locked else "locked where it stands"))
    return True
