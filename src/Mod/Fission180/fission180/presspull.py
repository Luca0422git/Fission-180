# SPDX-License-Identifier: LGPL-2.1-or-later
"""The parametric Press/Pull feature that lives in a body's timeline.

It is a PartDesign::FeaturePython, so it behaves like any PartDesign feature:
it takes the previous feature's shape (BaseFeature), later features build on
it, editing earlier steps recomputes it, and it shows in the timeline.
This module has no GUI code, so golden models can create it headless.
Saved documents store the class path "fission180.presspull.PressPullFeature";
keep the name and properties stable.
"""
import FreeCAD as App

from . import curves
from . import presspull_core as core
from .i18n import known_text, tjoin, tr

TYPE = "PartDesign::FeaturePython"


class PressPullFeature:
    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        if "Faces" not in obj.PropertiesList:
            obj.addProperty(
                "App::PropertyLinkSub", "Faces", "Press Pull", "The faces that are pushed or pulled"
            )
        if "Distance" not in obj.PropertiesList:
            obj.addProperty(
                "App::PropertyDistance",
                "Distance",
                "Press Pull",
                "How far the faces move along their outward normal "
                "(positive adds material, negative removes it)",
            )
        if "Refine" not in obj.PropertiesList:
            obj.addProperty(
                "App::PropertyBool",
                "Refine",
                "Press Pull",
                "Merge faces that end up coplanar, like Fusion",
            )
            obj.Refine = True
        if "Fission180Type" not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", "Fission180Type", "Base", "", 4)  # hidden
            obj.Fission180Type = "PressPull"

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        self.tool = None  # the material taken away, for the dialog's red preview
        base_obj = obj.BaseFeature
        if base_obj is None or base_obj.Shape.isNull():
            raise core.PressPullError(tr("Press Pull needs a solid before it in the timeline."))
        # A face FreeCAD lost (reopened design, an earlier Extrude edited, a sweep or loft in
        # between: "?Face3") is found again where it was (sweep / loft QA).
        curves.refind(obj, ("Faces",))
        link = obj.Faces
        if not link or not link[1]:
            raise core.PressPullError(tr("Select one or more faces to push or pull."))
        source, names = link[0], link[1]
        faces = []
        for name in names:
            try:
                faces.append(source.Shape.getElement(name))
            except Exception:
                raise core.PressPullError(
                    tr("The face {name} no longer exists (an earlier step changed the model). "
                    "Edit this Press Pull and select the face again.", name=name)
                )
        notes = []
        pieces = []
        within = getattr(obj, "Within", None)
        if within and within[0] is not None:
            from . import presspull_within

            curves.refind(obj, ("Within",))
            obj.Shape = presspull_within.offset_within(
                base_obj.Shape, faces, obj.Distance.Value, presspull_within.prism(obj), obj.Refine, pieces
            )
            curves.remember(obj, ("Within",))
        else:
            obj.Shape = _press_pull(
                base_obj.Shape, faces, obj.Distance.Value, obj.Refine, notes, pieces
            )
        if pieces and obj.Distance.Value < 0:
            self.tool = pieces[0]  # body coordinates; not saved (dumps() keeps nothing)
        curves.remember(obj, ("Faces",))
        # Shown by the dialog: e.g. neighbours that could not be extended.
        self.note = tjoin(" ", notes)

    # FreeCAD saves the proxy with the document; nothing extra to store.
    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


_LAST = {}  # the last job that ran outside: the preview's result is the step's, too


def _press_pull(base, faces, distance, refine, notes, pieces):
    """core.press_pull, with a time limit where the kernel may not come back
    (kernel_limit.py). Raises PressPullError in plain words."""
    from . import kernel_limit

    if abs(distance) < core.TOL or not kernel_limit.heavy(faces):
        return core.press_pull(base, faces, distance, refine, notes, pieces)
    last = _LAST.get("job")
    if not (
        last is not None
        and last["base"].isSame(base)
        and last["how"] == (distance, bool(refine))
        and len(last["faces"]) == len(faces)
        and all(a.isSame(b) for a, b in zip(last["faces"], faces))
    ):
        last = {"base": base, "faces": list(faces), "how": (distance, bool(refine))}
        last.update({"error": "", "shapes": None, "notes": []})
        try:
            got = kernel_limit.run(
                "press_pull",
                [base] + list(faces),
                {"distance": distance, "refine": bool(refine)},
                tr("Moving the faces. This shape takes the geometry kernel a while."),
            )
        except kernel_limit.Cancelled:
            raise core.PressPullError(
                tr("Cancelled: the faces were not moved. Change the distance or the faces, or "
                "press OK to work it out again.")
            )
        except kernel_limit.TooLong:
            last["error"] = tr(
                "The geometry kernel did not get these faces moved within {seconds} seconds, so nothing was "
                "changed. Change the step that made these faces instead. If they are a thread: a thread made with "
                "the Thread tool (Modeled) can be offset; for a tapped hole, drill it plain at the tap "
                "drill size and put a modeled Thread on it.",
                seconds="%.0f" % kernel_limit.LIMIT_S[0],
            )
        except kernel_limit.Refused as exc:
            last["error"] = known_text(str(exc)) or _GAVE_UP
        else:
            if got is None:  # no other program: here, as it always was
                return core.press_pull(base, faces, distance, refine, notes, pieces)
            last["notes"], last["shapes"] = [known_text(n) for n in got[0].get("notes") or []], got[1]
        _LAST["job"] = last
    if last["error"]:
        raise core.PressPullError(last["error"])
    notes.extend(last["notes"])
    pieces.extend(last["shapes"][1:])
    return last["shapes"][0].copy()


_GAVE_UP = tr(
    "The geometry kernel could not move these faces, so nothing was changed. "
    "Change the step that made these faces instead. If they are a thread: a thread made with "
    "the Thread tool (Modeled) can be offset; for a tapped hole, drill it plain at the tap "
    "drill size and put a modeled Thread on it."
)


KINDS = ("PressPull", "OffsetFace")  # Offset Face (Modify menu) is the same step


def kind_of(obj):
    return getattr(obj, "Fission180Type", "") if obj is not None else ""


def is_press_pull(obj):
    return kind_of(obj) in KINDS


def removed_material(obj):
    """The material a push into the part takes away (body coordinates), or None: what the
    dialog shows in red. execute() keeps it; a design opened from a file has not run
    execute() yet (nothing of it is saved), so it is made again from the pushed faces."""
    proxy = getattr(obj, "Proxy", None)
    tool = getattr(proxy, "tool", None)
    if tool is not None or proxy is None:
        return tool
    try:
        distance = obj.Distance.Value
        link = obj.Faces
        if distance >= 0 or not link or not link[1]:
            return None
        source = link[0]
        faces = [source.Shape.getElement(name) for name in link[1]]
        within = getattr(obj, "Within", None)
        if within and within[0] is not None:
            from . import presspull_within

            tool = presspull_within.material(source.Shape, faces, distance, presspull_within.prism(obj))
        else:
            slabs = [core.slab(face, distance) for face in faces]
            tool = slabs[0] if len(slabs) == 1 else slabs[0].multiFuse(slabs[1:])
    except Exception:
        return None
    proxy.tool = tool  # until the next execute() makes it again
    return tool


def stay_within(obj, sketch, areas, side=0):
    """The faces move only where the sketch's areas (names of its regions) reach: to both sides of it, or to the one it
    looks (1) or the other (-1). presspull_within."""
    if "Within" not in obj.PropertiesList:
        obj.addProperty(
            "App::PropertyLinkSub", "Within", "Press Pull", "The faces move only inside these areas of a sketch"
        )
        obj.addProperty(
            "App::PropertyInteger", "WithinSide", "Press Pull", "The side of the sketch it reaches to (0: both)", 4
        )
    obj.Within = (sketch, list(areas))
    obj.WithinSide = side


def make(body, base, face_names, distance, name="PressPull", kind="PressPull"):
    """Add a Press Pull (or, ``kind`` "OffsetFace", an Offset Face) to `body` after `base`
    (normally body.Tip). Returns the feature."""
    obj = body.newObject(TYPE, name if kind == "PressPull" else kind)
    PressPullFeature(obj)
    if kind != "PressPull":
        obj.Fission180Type = kind
    obj.BaseFeature = base
    obj.Faces = (base, list(face_names))
    obj.Distance = distance
    body.Tip = obj  # newObject() does not always move the Tip for Python features
    try:
        if App.GuiUp and obj.ViewObject is not None:
            from .presspull_ui import ViewProviderPressPull

            ViewProviderPressPull(obj.ViewObject)
    except Exception:
        pass
    return obj
