# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawing views of one configuration of the design, whichever is active (gap G-66). No Qt.

Fusion: Create Drawing picks the configuration, and a view's Switch Configuration shows
another one later (CFG-DRAWING; the summary of that page, it could not be read whole). A view
without a choice shows the design as it is: whatever configuration is active.

How: like an exploded view (drawing_exploded.py), the view draws a hidden stand-in of its
parts. This one holds the solids of its configuration. While that configuration is the active
one it follows the design at each recompute. While another one is, it keeps what it has, and
is made again from a hidden copy of the design (configurations.Variants) when something
changed that could change it too (refresh).

    view.Source                  [the copy]
    view.Fission180CutSources    the design's bodies the configuration has
    view.Fission180Exploded      the copy (the rest of the drawing code asks there)
    copy.Configuration / Bodies  the row's id; the names of the bodies whose solids the
                                 copy's Shape holds, in that order
    copy.Seen                    {active row: what the design was like then} of the states the
                                 copy is known to be right for
    copy.Wrong                   "" or why the view shows an older picture, or a part with a step
                                 that fails: written under the view (drawing.apply_caption)
"""

import hashlib
import json

import FreeCAD as App

from . import bodies
from . import configurations as conf
from . import configurations_core as core
from . import drawing, drawing_exploded, log, shape_print, warn
from .i18n import tr


class ConfigurationCopy(drawing_exploded.ExplodedCopy):
    """Saved as "fission180.drawing_configuration.ConfigurationCopy": keep the name."""

    @staticmethod
    def ensure_properties(obj):
        drawing_exploded.ExplodedCopy.ensure_properties(obj)

        def add(kind, name, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Configuration", doc, 4)

        add("App::PropertyString", "Configuration", "The configuration's row in the table")  # no-tr
        add("App::PropertyStringList", "Bodies", "The bodies whose solids this holds, in order")  # no-tr
        add("App::PropertyString", "Seen", "The states of the design this is right for")  # no-tr
        add("App::PropertyString", "Wrong", "Why it is not what the table says now")  # no-tr

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    def execute(self, obj):
        try:
            if obj.Document.Name not in conf.SWITCHING and _is_active(obj):
                _take_live(obj)
        except Exception as exc:
            warn("drawing of a configuration %s: %s" % (obj.Label, exc))


def _is_active(copy):
    table = conf.stored(copy.Document)
    return table is not None and table["active"] == copy.Configuration


def copy_of(view):
    copy = drawing_exploded.copy_of(view)
    return copy if copy is not None and is_copy(copy) else None


def is_copy(obj):
    return bool(getattr(obj, "Configuration", ""))


def configuration_of(view):
    """The row id a view is of, or "" (the design as it is)."""
    copy = copy_of(view)
    return copy.Configuration if copy is not None else ""


def wrong_words(view):
    """"" or why a view of a configuration does not show what the table says, for its caption."""
    return getattr(copy_of(view), "Wrong", "") or ""


def shape_of(view, body):
    """`body` as the view's configuration has it (design coordinates); None: not in it."""
    copy = copy_of(view)
    names = list(copy.Bodies)
    if body.Name not in names or copy.Shape.isNull():
        return None
    return copy.Shape.SubShapes[names.index(body.Name)]


# -- what the copy holds -----------------------------------------------------------------------
def _put(copy, parts):
    """parts: [(body name, shape in design coordinates)]."""
    import Part

    names = [name for name, _shape in parts]
    if list(copy.Bodies) != names:
        copy.Bodies = names
    copy.Shape = Part.makeCompound([drawing.drawing_light.light(s) for _name, s in parts]) if parts else Part.Shape()


def _take_live(copy):
    doc = copy.Document
    off = conf.hidden_by_table(doc)
    found = [
        b
        for b in drawing.design_bodies(doc)
        if b.Name not in off and not bodies.in_suppressed_component(b)
    ]
    _put(copy, [(b.Name, bodies.global_shape(b)) for b in found])


def _build(copy):
    """The copy's solids made for its configuration, active or not. Raises conf.Error."""
    doc = copy.Document
    if _is_active(copy):
        _take_live(copy)
    else:
        with conf.Variants(doc=doc) as variants:
            parts = variants.parts(copy.Configuration)
        _put(copy, [(p["name"], p["shape"]) for p in parts])
    copy.Seen = json.dumps({conf.stored(doc)["active"]: _state(copy)})
    # (the active one is drawn as it stands in the design, with a step that fails too)
    _set_wrong(copy, _unbuilt(copy) if _is_active(copy) and conf.problems(doc) else "")


def _set_wrong(copy, words):
    if getattr(copy, "Wrong", "") != words:
        copy.Proxy.ensure_properties(copy)  # (a drawing from before 2026-12-23 has none)
        copy.Wrong = words


def _unbuilt(copy):
    return "%s cannot be built" % dict(choices(copy.Document)).get(copy.Configuration, "it")  # no-tr


def _state(copy):
    """What the design is like now, as far as the copy's configuration depends on it: the
    configuration's own values and the active configuration's solids (a change of a step that
    both have shows there)."""
    doc = copy.Document
    table = conf.load(doc)
    solids = []
    for body in drawing.design_bodies(doc):
        shape = body.Shape
        place = body.getGlobalPlacement()
        solids.append(
            [body.Name, "%.6g %.6g" % (shape.Volume, shape.Area), shape_print.marks(shape)]
            + [round(v, 6) for v in tuple(place.Base) + tuple(place.Rotation.Q)]
        )
    values = core.resolve(table, copy.Configuration)
    text = json.dumps([values, sorted(solids)], sort_keys=True)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


# -- choosing ----------------------------------------------------------------------------------
def set_configuration(view, row_id):
    """A base view (with the views projected from it) shows configuration `row_id`, or, "" or
    None, the design as it is. True when it changed. Raises DrawingError with the reason."""
    if not row_id:
        if copy_of(view) is None:
            return False
        drawing_exploded.remove_exploded(view)
        _write_captions(view)
        return True
    if configuration_of(view) == row_id:
        return False
    if view.TypeId not in (drawing.PART_VIEW, drawing.ITEM):
        raise drawing.DrawingError(tr("Choose the configuration on the base view."))
    if drawing.has_breakout(view):
        raise drawing.DrawingError(
            tr("This view has a breakout: remove it first (double-click inside it), then choose "
            "the configuration.")
        )
    doc = view.Document
    copy = copy_of(view)
    old, made = copy.Configuration if copy is not None else "", copy is None
    try:
        table = conf.need(doc)
        core.row(table, row_id)
        wrong = conf.problems(doc) if table["active"] == row_id else ""  # (_build says the others')
        if wrong:
            raise conf.Error(wrong)
        if made:
            copy = doc.addObject("Part::FeaturePython", "ConfigurationCopy")
            ConfigurationCopy(copy)
            drawing._mark(copy, "DrawingDepth")
            drawing._set_shown(copy, False)
        copy.Configuration = row_id
        _build(copy)
    except core.ConfigurationError as exc:  # (one that cannot be built: the view stays as it was)
        if made and copy is not None:
            doc.removeObject(copy.Name)
        elif copy is not None and copy.Configuration != old:
            copy.Configuration = old
        raise drawing.DrawingError(str(exc))
    if made and drawing_exploded.is_exploded(view):
        drawing_exploded.remove_exploded(view)  # (a storyboard's view: one or the other)
    copy.Label = "%s Configuration" % view.Label
    _follow(view, copy)
    copy.purgeTouched()
    _write_captions(view)
    log("%s shows the configuration %s" % (view.Label, core.row(conf.load(doc), row_id)["name"]))
    return True


def _write_captions(view):
    for target in drawing._family(view):
        drawing.apply_caption(target)


def _follow(view, copy):
    """The view and its projections draw the copy; their parts are the bodies it holds."""
    doc = view.Document
    sources = [doc.getObject(n) for n in copy.Bodies]
    sources = [s for s in sources if s is not None]
    if [p.Name for p in copy.Parts] != [s.Name for s in sources]:
        copy.Parts = sources
    for target in drawing._family(view):
        if target.TypeId not in (drawing.PART_VIEW, drawing.ITEM):
            continue
        drawing._add(target, "App::PropertyLinkListGlobal", "Fission180CutSources", sources)
        drawing._add(target, "App::PropertyLink", "Fission180Exploded", copy)
        if [s.Name for s in target.Source] != [copy.Name]:
            target.Source = [copy]


def set_for_drawing(page, row_id):
    """Every base view of the drawing, on all its sheets, shows configuration `row_id` ("": the
    design as it is): Fusion's Switch Configuration with the scope Drawing. A view of a storyboard
    stays one. A view placed later starts with it too. Returns how many views changed."""
    from . import drawing_sheets

    count = 0
    for sheet in drawing_sheets.sheets(page):
        for view in drawing.base_views(sheet):
            if drawing_exploded.storyboard_of(view):
                continue
            count += bool(set_configuration(view, row_id))
        drawing._add(sheet, "App::PropertyString", "Fission180Configuration", row_id or "")
    return count


def choices(doc):
    """[(row id, name)] for a dialog's list, [] when the design has no configurations."""
    table = conf.stored(doc)
    return [(r["id"], r["name"]) for r in table["rows"]] if table is not None else []


# -- following the design ----------------------------------------------------------------------
_QUIET = set()  # designs whose copies are being made now


def _can_build(doc):
    """Not while a dialog holds an undo step or a sketch is open: the next look does it."""
    if doc.Name in _QUIET or doc.Name in conf.SWITCHING or conf.in_a_copy(doc):
        return False
    if App.GuiUp:
        import FreeCADGui as Gui

        return not Gui.Control.activeDialog()
    return True


def refresh(page):
    """The page's configuration copies made again where the design changed under them. Returns
    the names of the views to be drawn again."""
    doc = page.Document
    if not conf.is_configured(doc) or not _can_build(doc):
        return []
    again, seen = [], {}
    for view in drawing.all_views(page):
        copy = copy_of(view)
        if copy is None:
            continue
        if copy.Name not in seen:
            seen[copy.Name] = _refresh_copy(copy, view)
        if seen[copy.Name]:
            again.append(view)
        drawing.apply_caption(view)
    return again


def _refresh_copy(copy, view):
    doc = copy.Document
    active = conf.stored(doc)["active"]
    if copy.Configuration not in [row_id for row_id, _name in choices(doc)]:
        _set_wrong(copy, "its configuration was deleted")  # (the view keeps what it shows)  # no-tr
        if copy.Seen:
            copy.Seen = ""  # (Undo may bring it back)
        return False
    try:
        known = json.loads(copy.Seen or "{}")
    except ValueError:
        known = {}
    state = _state(copy)
    if known.get(active) == state:
        return False
    before = _signature(copy)
    _QUIET.add(doc.Name)
    try:
        _build(copy)
        _follow(view, copy)
        copy.purgeTouched()
    except Exception as exc:
        warn("the view %s keeps its last state: %s" % (view.Label, exc))
        _set_wrong(copy, _unbuilt(copy))
        if isinstance(exc, conf.Error):  # (its configuration fails: again once that changes)
            copy.Seen = json.dumps({active: state})
        return False
    finally:
        _QUIET.discard(doc.Name)
    same = before == _signature(copy)
    if same:  # (only another configuration became active: right for both)
        copy.Seen = json.dumps(dict(known, **{active: state}))
    return not same


def _signature(copy):
    if copy.Shape.isNull():
        return None
    box = copy.Shape.BoundBox
    size = (round(copy.Shape.Volume, 6), round(copy.Shape.Area, 6), str(box))
    return (list(copy.Bodies), size, shape_print.marks(copy.Shape))
