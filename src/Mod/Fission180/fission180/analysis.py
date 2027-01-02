# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Center of Mass and Interference, the document side (no Qt): the maths and the
analysis objects the browser lists in its Analysis folder (Fission180Type ...Analysis, left out
of the timeline). Both follow the model: every recompute measures the picked bodies again.

  CenterOfMassAnalysis  Bodies (picked; none = every visible body), Position (worked out),
                        Volume. Each body weighs with the density of its Physical Material
                        (material.effective: Steel while on FreeCAD's Default).
  InterferenceAnalysis  Bodies (two or more), IncludeCoincident (also report bodies that
                        only touch), Results ("label 1|label 2|volume" per pair) and Overlap
                        (the overlapping solids, drawn red by the view provider).

Saved documents store "fission180.analysis.CenterOfMassAnalysis" / "...InterferenceAnalysis":
keep the names stable.
"""

import contextlib

from .i18n import known_text, tr

try:
    import FreeCAD as App

    V = App.Vector
except ImportError:
    App = V = None

from . import change_log, in_pieces, labels, log, mass_exact  # noqa: E402

COM_KIND = "CenterOfMassAnalysis"
INTERFERENCE_KIND = "InterferenceAnalysis"
COMPARING = tr("Comparing the bodies: %d of %d pairs done")
VOLUME_EPS = 1e-6  # mm^3: less than this does not count as an overlap


class AnalysisError(ValueError):
    pass


def is_kind(obj, kind):
    try:
        return getattr(obj, "Fission180Type", "") == kind and obj.isAttachedToDocument()
    except Exception:
        return False


def of_kind(doc, kind):
    # Both analyses are made as App::FeaturePython (make_com, make_interference). The list is kept: this
    # is asked at each move of a component, and after every recompute once a Center of Mass was shown.
    return [o for o in change_log.of_kind(doc, kind) if is_kind(o, kind)]


def bodies(doc):
    """What can be measured: bodies and loose solids (not analyses, sketches, datums)."""
    from . import section

    return section.clipped_objects(doc)


def solid_of(obj, copy=True):
    """The solid shape of a body or loose solid in global coordinates (a body in a moved
    component where it shows: its Shape alone leaves the component's placement out). copy False: for a
    caller that only measures it (what is known of its faces counts for it then, nothing is copied)."""
    try:
        from . import bodies

        shape = bodies.global_shape(obj) if copy else bodies.placed_shape(obj)
    except Exception:
        shape = None
    if shape is None or shape.isNull() or not shape.Solids:
        raise AnalysisError(tr("{body} has no solid.", body=getattr(obj, "Label", "?")))
    return shape


def placed_solid(obj):
    """solid_of for interference: the body as overlap_look knows it, and its place."""
    from . import overlap_look

    try:
        found = overlap_look.of_body(obj)
        solid = bool(found[0].shape.Solids)
    except Exception:
        solid = False
    if not solid:
        raise AnalysisError(tr("{body} has no solid.", body=getattr(obj, "Label", "?")))
    return found


def body_of(obj):
    """The body (or loose solid) a pick belongs to, or None."""
    if obj is None:
        return None
    if obj.TypeId == "PartDesign::Body":
        return obj
    try:
        parent = obj.getParentGeoFeatureGroup()
    except Exception:
        parent = None
    if parent is not None and parent.TypeId == "PartDesign::Body":
        return parent
    if parent is None:
        try:
            if obj.isDerivedFrom("Part::Feature") and obj.Shape.Solids:
                if not getattr(obj, "Fission180Type", ""):
                    return obj
        except Exception:
            return None
    return None


# -- Center of Mass ----------------------------------------------------------------------------
def density_of(obj):
    """kg/mm^3 a body weighs with in the Center of Mass: its Physical Material (Steel while it
    is still on FreeCAD's Default, as Fusion designs start in Steel), or None if unknown."""
    try:
        from . import material

        _label, rho = material.effective(obj)
        return float(rho) if rho is not None and rho > 0 else None
    except Exception:
        return None


def center_of_mass(shapes, densities=None):
    """(centre, volume) of solids: the centre of their mass, each solid weighing its volume
    times the density of its body (`densities`, one per shape). Without densities, or when
    one is unknown, every solid weighs its volume (one material: the volume centroid)."""
    shapes = list(shapes)
    if densities is None or len(densities) != len(shapes) or None in densities:
        densities = [1.0] * len(shapes)
    return _sum_parts([_parts(shape) for shape in shapes], densities)


def _parts(shape):
    """[(volume, centre)] of the solids of a shape that have a volume, in order. Free-form ones
    exactly, as Properties gives them (up to 2 s for a big one, once per change of that body:
    measure_com keeps what it measured)."""
    parts = []
    for solid in shape.Solids:
        found = mass_exact.solid_properties(solid)
        if found["volume"] <= 0:
            continue
        parts.append((found["volume"], V(*found["center"])))
    return parts


def _sum_parts(parts_of_shapes, densities):
    """center_of_mass's sum over the solids' (volume, centre), one list per shape."""
    total = 0.0
    weight = 0.0
    moment = V(0, 0, 0)
    for parts, rho in zip(parts_of_shapes, densities):
        for volume, centre in parts:
            total += volume
            weight += volume * rho
            moment = moment + centre * (volume * rho)
    if total <= 0 or weight <= 0:
        raise AnalysisError(tr("There is no solid to find the centre of mass of."))
    return moment * (1.0 / weight), total


def all_bodies(obj):
    """True for a Center of Mass of every visible body (none picked)."""
    return bool(getattr(obj, "AllBodies", not [o for o in obj.Bodies if o is not None]))


def problem(obj):
    """Why an analysis shows its last result instead of a new one, or ''."""
    return known_text(getattr(obj, "Problem", "") or "")


def _set(obj, prop, value):
    if getattr(obj, prop) != value:
        setattr(obj, prop, value)


def _targets(obj):
    if not all_bodies(obj):
        return [o for o in obj.Bodies if o is not None]
    return visible_bodies(obj.Document)


def visible_bodies(doc):
    """What a Center of Mass of every visible body measures."""
    from . import bodies as body_tools

    found = []
    for o in bodies(doc):
        try:
            if o.ViewObject is not None and not body_tools.on_screen(o):
                continue  # (its own eye or its component's: a body kept on for its sketch too)
            if body_tools.is_body(o) and not body_tools.has_solid(o):
                # (no solid to weigh: the empty body that holds the design's Origin, an
                # occurrence's copy of a part suppressed away, a body rolled back; every
                # visible body's Center of Mass stopped at it: "... has no solid")
                continue
        except Exception:
            pass
        found.append(o)
    return found


class CenterOfMassAnalysis:
    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)
        watch_components()

    @staticmethod
    def ensure_properties(obj):
        props = obj.PropertiesList
        add = [  # no-tr: begin
            ("App::PropertyString", "Fission180Type", "Fission180", "Kind of Fission 180 object"),
            ("App::PropertyLinkListGlobal", "Bodies", "Center of Mass", "Bodies (none: all)"),
            ("App::PropertyVector", "Position", "Center of Mass", "The centre (worked out)"),
            ("App::PropertyFloat", "Volume", "Center of Mass", "Volume measured (mm^3)"),
            ("App::PropertyBool", "AllBodies", "Center of Mass", "Every visible body"),
            ("App::PropertyString", "Problem", "Center of Mass", "Why it shows nothing"),
        ]  # no-tr: end
        for kind, name, group, doc in add:
            if name not in props:
                obj.addProperty(kind, name, group, doc)
                if name == "AllBodies":  # documents from before: none picked meant all
                    obj.AllBodies = not [o for o in obj.Bodies if o is not None]
        obj.Fission180Type = COM_KIND
        for name in ("AllBodies", "Problem"):
            try:
                obj.setEditorMode(name, 2)
            except Exception:
                pass
        for name in ("Position", "Volume", "Problem"):
            try:
                obj.setEditorMode(name, 1)
                # worked-out values: writing them (follow) must not mark the analysis touched
                obj.setPropertyStatus(name, "Output")
            except Exception:
                pass

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)
        watch_components()

    def execute(self, obj):
        """Measure again. Nothing to measure (the picked bodies were deleted, every body is
        hidden) keeps the last values and says why in Problem (the marker is hidden): it
        never fails, a failed analysis printed errors after every later change."""
        try:
            centre, volume = measure_com(obj)
        except Exception as exc:
            _set(obj, "Problem", str(exc) or tr("There is nothing to measure."))
            return
        _set(obj, "Problem", "")
        obj.Position = centre
        obj.Volume = volume

    def allowDuplicateLabel(self, obj):
        """Yes only while Fission 180 sets the label it worked out (see labels.py)."""
        return labels.allow_duplicate()

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


GONE = tr("The bodies it measured are gone. Edit it and pick bodies.")


def measure_com(obj):
    """(centre, volume) of what a Center of Mass analysis measures; raises AnalysisError.

    The same as center_of_mass([solid_of(o) ...], [density_of(o) ...]), but a body whose
    solid is the one measured last time (the same shape under the same placement) gives the
    volumes and centres worked out then: after a recompute only the bodies that changed are
    copied and measured again. Same steps in the same order: the same numbers and errors."""
    targets = _targets(obj)
    if not targets and not all_bodies(obj):
        raise AnalysisError(GONE)
    proxy = getattr(obj, "Proxy", None)
    kept = getattr(proxy, "_measured", None) or {}
    keys = [_measure_key(o) for o in targets]
    parts = [_kept_parts(kept, key) for key in keys]
    solids = [solid_of(o, copy=False) if p is None else None for o, p in zip(targets, parts)]
    densities = [density_of(o) for o in targets]
    for i, solid in enumerate(solids):
        if solid is not None:
            parts[i] = _parts(solid)
    try:  # what this measure saw, for the next one (only the bodies measured now)
        proxy._measured = {
            key[0]: (key[1], key[2], p) for key, p in zip(keys, parts) if key is not None
        }
    except Exception:
        pass
    if None in densities:
        densities = [1.0] * len(targets)
    return _sum_parts(parts, densities)


def measure_ahead(targets, obj=None):
    """Measures the bodies a Center of Mass (`obj`, once it is made) is about to, in short pieces: a generator of
    how many are done, so that the window can live in between (a big design's take seconds, its largest body
    alone up to eight). What it finds is kept (mass_exact): measure_com then only adds up."""
    kept = getattr(getattr(obj, "Proxy", None), "_measured", None) or {}
    for done, target in enumerate(targets):
        try:
            if _kept_parts(kept, _measure_key(target)) is None:
                solid = solid_of(target, copy=False)
                for _piece in mass_exact.read_ahead(solid):
                    yield done
                _parts(solid)
        except Exception:
            pass  # (measure_com says what is wrong with it)
        yield done + 1


def _measure_key(obj):
    """((document, name), shape, placement matrix): what bodies.global_shape reads to place
    the solid of `obj` (its Shape and its parent's global placement), or None. The shape is
    kept with the numbers, so its OpenCASCADE shape is never freed and taken for another."""
    try:
        shape = obj.Shape
        if shape.isNull():
            return None
        try:
            parent = obj.getParentGeoFeatureGroup()
        except Exception:
            parent = None
        place = parent.getGlobalPlacement() if parent is not None else None
        matrix = tuple(place.toMatrix().A) if place is not None else None
        return (obj.Document.Name, obj.Name), shape, matrix
    except Exception:
        return None


def _kept_parts(kept, key):
    """The (volume, centre) list measured last time for this very solid, or None."""
    if key is None:
        return None
    entry = kept.get(key[0])
    if entry is None:
        return None
    shape, matrix, parts = entry
    try:  # isEqual: the same OpenCASCADE shape, place and orientation
        same = matrix == key[2] and shape.isEqual(key[1])
    except Exception:
        same = False
    return parts if same else None


def follow(doc):
    """A Center of Mass of every visible body links to none, so a recompute never reaches
    it: work its values out again (called after a recompute, a body shown or hidden, undo /
    redo). Returns the analyses that moved."""
    moved = []
    for obj in of_kind(doc, COM_KIND):
        if not all_bodies(obj):
            continue
        try:
            centre, volume = measure_com(obj)
        except Exception as exc:
            text = str(exc) or tr("There is nothing to measure.")
            if problem(obj) != text:
                obj.Problem = text
                moved.append(obj)
            continue  # nothing to measure: the analysis keeps its last values
        if problem(obj):
            obj.Problem = ""
            moved.append(obj)
        if (obj.Position - centre).Length > 1e-9 or abs(obj.Volume - volume) > 1e-9:
            obj.Position = centre
            obj.Volume = volume
            moved.append(obj)
    return moved


# -- components that move ------------------------------------------------------------------------
# An analysis links the bodies it measures, not the components holding them: a component moved
# (Move, a joint driven or solved, Undo of either) changes no body, so FreeCAD never computed
# the analysis again and Interference kept showing an overlap that was gone ("Up-to-date").
# This watch marks the analyses measuring a body inside the moved component as touched, so
# the recompute that follows the move measures them again.
_MOVES = ("Placement", "LinkPlacement")


def _holders(obj):
    """The components (and other groups) that place `obj`, innermost first."""
    found = []
    try:
        parent = obj.getParentGeoFeatureGroup()
    except Exception:
        return found
    while parent is not None and len(found) < 64:
        found.append(parent)
        try:
            parent = parent.getParentGeoFeatureGroup()
        except Exception:
            break
    return found


def placed_by(analysis_obj, moved):
    """True when `moved` places one of the bodies the analysis measures."""
    try:
        targets = _targets(analysis_obj)
    except Exception:
        return False
    for target in targets:
        if target is None:
            continue
        if target is moved and moved.TypeId != "PartDesign::Body":
            return True  # a loose solid or a copy (App::Link) moved itself
        if any(h is moved for h in _holders(target)):
            return True
    return False


def touch_placed_by(moved):
    """Mark the analyses of `moved`'s document that measure a body it places. Returns them."""
    touched = []
    doc = getattr(moved, "Document", None)
    if doc is None:
        return touched
    for kind in (INTERFERENCE_KIND, COM_KIND):
        for obj in of_kind(doc, kind):
            if obj is moved or "Touched" in obj.State:
                continue
            if placed_by(obj, moved):
                obj.touch()
                touched.append(obj)
    return touched


class _MoveWatch:

    slotChangedObjectProperties = _MOVES

    def slotChangedObject(self, obj, prop):
        try:
            if prop not in _MOVES or obj.TypeId == "PartDesign::Body":
                return  # a body's own Placement changes its Shape: FreeCAD follows that
            doc = obj.Document
            if getattr(doc, "Restoring", False):
                return
            if not (of_kind(doc, INTERFERENCE_KIND) or of_kind(doc, COM_KIND)):
                return
            touch_placed_by(obj)
        except Exception:
            pass  # never out of FreeCAD's callback

    def slotRecomputedDocument(self, doc):
        try:
            if not in_pieces.unfinished(doc):  # (its turn is still to come)
                catch_up(doc)
        except Exception:
            pass  # never out of FreeCAD's callback


def catch_up(doc):
    """FreeCAD leaves out of a recompute what builds on a step in error, and says nothing: with one red step in
    one of its bodies an Interference compared nothing, and its dialog said that nothing overlaps (2026-12-29).
    The bodies have a shape all the same (without that step): the analysis is worked out from those."""
    for kind in (INTERFERENCE_KIND, COM_KIND):
        for obj in of_kind(doc, kind):
            if left_out(obj):
                obj.recompute()
                obj.purgeTouched()


def left_out(obj):
    """Was the analysis not worked out by the last recompute?"""
    return "Touched" in obj.State


def with_red_steps(obj):
    """The names of the compared bodies that have a step in error (the timeline's red ones)."""
    return [_pair_name(b) for b in obj.Bodies if b is not None and _red(b)]


def _red(body):
    return any("Invalid" in o.State for o in [body] + list(getattr(body, "Group", None) or ()))


_WATCH = {"observer": None}


def watch_components():
    """Start the watch (once; an analysis made or opened starts it)."""
    if _WATCH["observer"] is not None or App is None:
        return
    try:
        observer = _MoveWatch()
        App.addDocumentObserver(observer)
        _WATCH["observer"] = observer
    except Exception as exc:
        try:
            App.Console.PrintWarning("[Fission 180] analyses cannot follow components: %s\n" % exc)
        except Exception:
            pass


# -- Interference --------------------------------------------------------------------------------
def _touching(a, b):
    """Faces two solids (body_gap.Measured) share (they touch without overlapping), or None."""
    from . import body_gap

    try:
        if body_gap.gap(a, b, 1e-7) is None:
            return None
    except Exception:
        return None
    a, b = a.shape, b.shape
    try:
        import Part

        shared = Part.Shell(a.Faces).common(Part.Shell(b.Faces))
    except Exception:
        return None
    faces = [f for f in shared.Faces if f.Area > 1e-9]
    return Part.Compound(faces) if faces else None


SHIFTS = (1e-4, 1e-3)  # mm
WAYS = ((0.36, 0.48, 0.8), (-0.8, 0.36, -0.48), (0.48, -0.8, 0.36))


def _common(a, b, known=None):
    """The volume two solids share, checked. OpenCASCADE answers "nothing" (or a part of it) when
    two bodies lie almost exactly on each other: the same block twice, one of them a millionth
    of a millimetre aside as a move or a joint leaves it, "did not overlap" (2026-12-22).
    boolean_guard judges the answer by points inside the bodies and tries again; when no way
    helps, one body is moved a hair aside so that no face lies on another. `known`: what is known of
    the two (overlap_look._Both): most answers are seen to be good by that, in a tenth of the time."""
    from . import body_gap
    from . import boolean_guard as guard

    plain = None
    if known is not None:
        try:
            plain = a.common(b)
            if known.good(plain):
                return plain
        except Exception:
            plain = None
    facts = guard._Facts(a, [b])

    def good(found):
        if guard.judge(found, facts, "intersect")[0]:
            return False
        if abs(found.Volume) > VOLUME_EPS:
            return True
        # (nothing shared, or an empty shell that "holds" every point: no point of one body may
        # then lie well inside the other)
        budget = guard._Budget()
        return not any(
            guard._deep_in(other, p, budget)
            for points, other in zip(facts.points(), (b, a))
            for p in points
        )

    first = None
    for fuzzy in (0.0,) + tuple(guard.FUZZY):
        body_gap.safe_point()
        try:
            if plain is not None and not fuzzy:
                found = plain
            else:
                found = a.common(b, fuzzy) if fuzzy else a.common(b)
        except Exception:
            if first is None and fuzzy == guard.FUZZY[-1]:
                raise
            continue
        if good(found):
            return found
        if first is None:
            first = found
    for step in SHIFTS:
        for way in WAYS:
            for side in (step, -step):
                aside = b.translated(V(*way) * side)
                for how in (lambda: a.common(aside), lambda: a.cut(a.cut(aside))):
                    body_gap.safe_point()
                    try:
                        found = how()
                        if good(found):
                            return found
                    except Exception:
                        continue
    return first


def _threads_common(a, b, so_far=None):
    """(volume, shape) that two bodies with threads share (a screw in its nut): counted along
    rays, because OpenCASCADE's answer for flanks that nearly coincide is often wrong (it said
    "nothing" for 490 mm3) and takes minutes to be checked and tried again. Its shape is taken
    when it agrees."""
    from . import overlap_rays

    volume, columns = overlap_rays.overlap(a, b)
    if columns is None:
        return 0.0, None
    if so_far is not None:
        so_far(volume, columns)
    try:
        exact = a.common(b)
        if abs(exact.Volume - volume) < 0.01 * volume + 0.5 and exact.isValid():
            return exact.Volume, exact
    except Exception:
        pass
    return volume, columns


def _overlap(a, b, threads=None, known=None, so_far=None):
    """(volume, shape) two solids share; (0.0, None) when nothing. known, so_far: see _common and
    overlap_look.pair. `threads`: whether their threads
    overlap where they stand, when that is known (thread_mate.py): the kernel's answer is taken
    when it says the same, without the slower count along rays."""
    from . import overlap_rays

    if threads is not None:
        try:
            exact = a.common(b)
            if (exact.Volume > VOLUME_EPS and exact.isValid()) or (
                not threads and abs(exact.Volume) <= VOLUME_EPS
            ):
                return max(0.0, exact.Volume), exact
        except Exception as exc:
            log("interference: the kernel could not compare two threads (%s)" % exc)
    try:
        if (known is None or known.threads) and overlap_rays.two_threads(a, b):
            return _threads_common(a, b, so_far)
    except Exception as exc:  # (an open mesh: the kernel's own answer, checked)
        log("interference: the threads were not compared by rays (%s)" % exc)
    common = _common(a, b, known)
    return mass_exact.volume(common), common  # (exact, as Measure gives it)


def interference(named_shapes, include_coincident=False, threads=None, wanted=None):
    """[(label 1, label 2, volume, shape)] for every pair of the shapes that overlap (and,
    with include_coincident, that only touch: volume 0, shape = the shared faces). A shape is a
    solid in design coordinates, or a body as overlap_look.of_body gives it (then what is found is
    remembered: the next check compares only the pairs that stand differently to each other).
    `threads`: {(i, j): whether the threads of these two shapes overlap where they stand}, when
    known; `wanted`: fn(i, j), only these pairs. The work itself: overlap_check.py."""
    from . import overlap_check

    return overlap_check.run(named_shapes, bool(include_coincident), threads or {}, wanted)


TOO_FEW = tr("Pick at least two bodies to compare.")
STOPPED = tr("Stopped before every body was compared. Press Compute to compare them.")


class InterferenceAnalysis:
    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)
        watch_components()

    @staticmethod
    def ensure_properties(obj):
        props = obj.PropertiesList
        add = [  # no-tr: begin
            ("App::PropertyString", "Fission180Type", "Fission180", "Kind of Fission 180 object"),
            ("App::PropertyLinkListGlobal", "Bodies", "Interference", "Bodies to compare"),
            ("App::PropertyBool", "IncludeCoincident", "Interference", "Report touching too"),
            ("App::PropertyStringList", "Results", "Interference", "label|label|volume"),
            ("Part::PropertyPartShape", "Overlap", "Interference", "Where they overlap"),
            ("App::PropertyString", "Problem", "Interference", "Why nothing was compared"),
        ]  # no-tr: end
        for kind, name, group, doc in add:
            if name not in props:
                obj.addProperty(kind, name, group, doc)
        obj.Fission180Type = INTERFERENCE_KIND
        for name in ("Results", "Overlap"):
            try:
                obj.setEditorMode(name, 1)
            except Exception:
                pass
        try:
            obj.setEditorMode("Problem", 2)
        except Exception:
            pass

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)
        watch_components()

    def execute(self, obj):
        """Compare the bodies again. Fewer than two left (one was deleted) or one without a
        solid: no result, Problem says why. It never fails: a failed analysis printed
        errors after every later change."""
        import Part

        from . import body_gap

        picked = [o for o in obj.Bodies if o is not None]
        try:
            if len(picked) < 2:
                raise AnalysisError(TOO_FEW)
            named = [(_pair_name(o), placed_solid(o)) for o in picked]
            with _watched():
                found = interference(named, obj.IncludeCoincident)
        except (Exception, body_gap.Stopped) as exc:
            stopped = isinstance(exc, body_gap.Stopped)
            _set(obj, "Problem", STOPPED if stopped else str(exc) or TOO_FEW)
            if obj.Results:
                obj.Results = []
            if not obj.Overlap.isNull():
                obj.Overlap = Part.Shape()
            return
        _set(obj, "Problem", "")
        obj.Results = ["%s|%s|%.9g" % (_kept(a), _kept(b), v) for a, b, v, _s in found]
        shapes = [s for _a, _b, _v, s in found]
        obj.Overlap = Part.Compound(shapes) if shapes else Part.Shape()

    def allowDuplicateLabel(self, obj):
        """Yes only while Fission 180 sets the label it worked out (see labels.py)."""
        return labels.allow_duplicate()

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _watched():
    """The window with Cancel, for an Interference kept in the design that a change works out again (its dialog
    has one already, and an AI call says itself how far it is)."""
    from .ai import progress

    if not App.GuiUp or progress.working():
        return contextlib.nullcontext()
    from . import contact_progress

    return contact_progress.window(COMPARING)


def _pair_name(obj):
    """The name an interference result shows for a body: with its component when another
    body of the design has the same label ("Body1 (Phone)" and "Body1 (Case)": each
    component's first body is called Body1, and the result read "Body1 / Body1")."""
    try:
        from . import bodies

        if bodies.is_body(obj):
            return bodies.shown_name(obj)
    except Exception:
        pass
    return obj.Label


def overlaps(obj):
    """[(label 1, label 2, volume, common solid shape)] of the pairs of an interference
    analysis that overlap (worked out again from its bodies, in the order of its results)."""
    picked = [o for o in obj.Bodies if o is not None]
    if len(picked) < 2:
        raise AnalysisError(TOO_FEW)
    named = [(_pair_name(o), placed_solid(o)) for o in picked]
    return [entry for entry in interference(named, False) if entry[2] > VOLUME_EPS]


def create_bodies(obj, rows=None):
    """Fusion's Create Bodies of an interference: each overlap (all, or the `rows`: indices
    of the overlapping pairs in the results table) becomes a new body holding the shared
    volume (a body without history: one Base Feature step, as Fusion's interference bodies
    are not parametric). Part of the caller's undo step. Returns the new bodies."""
    from . import bodies, direct

    doc = obj.Document
    made = []
    for index, (a, b, _volume, common) in enumerate(overlaps(obj)):
        if rows is not None and index not in rows:
            continue
        for solid in common.Solids:
            if solid.Volume <= VOLUME_EPS:
                continue
            body = bodies.new_body(doc)
            holder = doc.addObject("Part::Feature", "InterferenceShape")
            holder.Label = "%s (base)" % body.Label
            holder.Shape = bodies.baked(solid)  # (a base drops where its solid stands)
            bodies.add_prop(holder, "App::PropertyString", direct.ROLE, "Base")
            setattr(holder, direct.ROLE, direct.SHAPE_ROLE)
            bodies.hide_from_timeline(holder)
            direct._hide(holder)
            body.BaseFeature = holder
            doc.recompute()
            direct._mark_base(direct.base_of(body))
            bodies.add_prop(body, "App::PropertyString", "Fission180Interference", "Base")
            body.Fission180Interference = "%s|%s" % (a, b)
            bodies.show_tip(body)
            made.append(body)
    return made


BAR = "\ue07c"  # what stands for a "|" inside a body's name in Results (a private character)


def _kept(name):
    """A body's name as a line of Results holds it: a "|" of its own split the line in too
    many parts, and the overlap of "Left|Right" was left out ("the bodies do not overlap")."""
    return name.replace("|", BAR)


def results(obj):
    """[(label 1, label 2, volume)] stored on an interference analysis."""
    out = []
    for line in obj.Results:
        parts = line.split("|")
        if len(parts) == 3:
            try:
                names = [name.replace(BAR, "|") for name in parts[:2]]
                out.append((names[0], names[1], float(parts[2])))
            except ValueError:
                continue
    return out


# -- making them -------------------------------------------------------------------------------
def next_label(doc, base):
    import re

    used = 0
    for obj in doc.Objects:
        match = re.match(r"^%s\s*(\d+)$" % re.escape(base), obj.Label or "")
        if match:
            used = max(used, int(match.group(1)))
    return "%s%d" % (base, used + 1)


def make_com(doc, picked=()):
    obj = doc.addObject("App::FeaturePython", "CenterOfMass")
    CenterOfMassAnalysis(obj)
    labels.set_exact(obj, next_label(doc, "Center of Mass"))  # no-tr
    set_bodies(obj, picked)
    return obj


def make_interference(doc, picked=(), include_coincident=False):
    obj = doc.addObject("App::FeaturePython", "Interference")
    InterferenceAnalysis(obj)
    labels.set_exact(obj, next_label(doc, "Interference"))
    set_bodies(obj, picked)
    if bool(obj.IncludeCoincident) != bool(include_coincident):
        obj.IncludeCoincident = bool(include_coincident)
    return obj


def set_bodies(obj, picked):
    once = []  # (a body listed twice was compared with itself: all of it "interferes")
    for body in picked:
        if body is not None and not any(body is o for o in once):
            once.append(body)
    picked = once
    if [o.Name for o in obj.Bodies] != [o.Name for o in picked]:
        obj.Bodies = picked
    if "AllBodies" in obj.PropertiesList and bool(obj.AllBodies) != (not picked):
        obj.AllBodies = not picked
    obj.touch()
