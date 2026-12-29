# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where two bodies overlap, for interference and check_design: the box of each place, how deep
it is, and the faces of either body that bound it (an overlap's volume alone does not say what to
move: a lid's round bend over a box's sharp corner took five guesses). Needs FreeCAD."""

from . import geometry_facts as gf
from . import progress

MOST_PLACES = 4  # of a pair: the biggest ones (the answer says how many there are)
MOST_FACES = 2  # of each body, at each place
MOST_LOOKED = 40  # pairs whose places are worked out: the ones that share the most


def _r(value, digits=4):
    return round(float(value), digits) + 0.0


def places_of(common):
    """The overlap's solids, biggest first."""
    return sorted(common.Solids, key=lambda s: -s.Volume)


def _owners(piece, shape):
    """The names of the faces of `shape` that bound the piece, the biggest share first."""
    box = piece.BoundBox
    box.enlarge(1e-3)
    near = [(i, f) for i, f in enumerate(shape.Faces, 1) if f.BoundBox.intersect(box)]
    share = {}
    for face in piece.Faces:
        progress.step()
        point = _on(face)
        for i, own in near:
            try:
                if own.distToShape(point)[0] < 1e-5:
                    name = "Face%d" % i
                    share[name] = share.get(name, 0.0) + face.Area
                    break
            except Exception:
                continue
    return sorted(share, key=lambda name: -share[name])


def _on(face):
    import Part

    from .. import sheetmetal_unfold

    try:
        point = sheetmetal_unfold.inner_point(face)
    except Exception:
        point = face.CenterOfMass
    return Part.Vertex(point)


def rows(pair_shapes, common, bodies):
    """[{"box_mm", "depth_mm", "faces": {label: [...]}}] of one overlapping pair. pair_shapes:
    the two bodies' solids in design coordinates; bodies: the two bodies."""
    from .. import kernel_limit

    out = []
    pieces = places_of(common)
    named = [{}, {}]
    kept = []
    for piece in pieces[:MOST_PLACES]:
        owners = [_owners(piece, shape)[:MOST_FACES] for shape in pair_shapes]
        for i in (0, 1):  # (a thread's faces wind round: nothing is picked or moved by one, and
            # measuring them all to name one took most of the answer's time)
            owners[i] = [n for n in owners[i] if not kernel_limit.winds(pair_shapes[i].getElement(n))]
        for i in (0, 1):
            named[i].update(dict.fromkeys(owners[i]))
        kept.append((piece, owners))
    refs = []
    for i in (0, 1):
        found = {}
        if named[i]:
            try:
                found = gf.stable_refs(bodies[i].Tip.Shape, "faces", wanted=set(named[i]))
                gf.tie_to_body(found, bodies[i].Name)
            except Exception:
                found = {}
        refs.append(found)
    for piece, owners in kept:
        row = _place(piece, piece.Volume)
        row["faces"] = {}
        for i in (0, 1):
            faces = []
            for name in owners[i]:
                facts = gf.face_facts(pair_shapes[i].getElement(name))
                faces.append(
                    {
                        k: v
                        for k, v in (
                            ("name", name),
                            ("type", facts.get("type")),
                            ("normal", facts.get("normal")),
                            ("radius_mm", facts.get("radius_mm")),
                            ("ref", refs[i].get(name)),
                        )
                        if v is not None
                    }
                )
            row["faces"][bodies[i].Name] = faces
        out.append(row)
    return out


def _place(piece, volume):
    low, high = _box(piece)
    size = [h - l for l, h in zip(low, high)]
    return {
        "volume_mm3": _r(volume),
        "box_mm": {"min": [_r(v) for v in low], "max": [_r(v) for v in high]},
        "thinnest_mm": _r(min(size)),
        "thinnest_along": "xyz"[size.index(min(size))],
    }


def _box(piece):
    box = gf.tight_box(piece)
    return (box.XMin, box.YMin, box.ZMin), (box.XMax, box.YMax, box.ZMax)


def among(a, b, pairs):
    """Is the pair of labels in `pairs`, in either order?"""
    return (a, b) in pairs or (b, a) in pairs


def add(pairs, chosen, shapes, fine=()):
    """The rows of `pairs` (analysis.interference's: label, label, volume, shape) with their
    places. chosen: the bodies compared, shapes: overlap_look.of_body of each, in the same order. fine:
    pairs of labels that overlap as they should (a screw's thread): there is nothing to move, so
    their places are not worked out."""
    from .. import log, overlap_look, overlap_rays

    found = []
    clashing = sorted((-p[2], n) for n, p in enumerate(pairs) if p[2] > 0 and not among(p[0], p[1], fine))
    looked = {n for _volume, n in clashing[:MOST_LOOKED]}
    for n, (a, b, volume, common) in enumerate(pairs):
        progress.step("finding where the bodies overlap", n, len(pairs))
        row = {"body1": a, "body2": b, "volume_mm3": round(float(volume), 6)}
        # (labels are what analysis works with; two bodies may share one: matched by touching)
        ones = [i for i, body in enumerate(chosen) if body.Label == a]
        others = [i for i, body in enumerate(chosen) if body.Label == b]
        if n in looked and common is not None and common.Solids and ones and others:
            row["ids"] = [chosen[ones[0]].Name, chosen[others[-1]].Name]
            if len(ones) == 1 and len(others) == 1:
                try:
                    i, j = ones[0], others[0]
                    # (two threads: one place; their faces took as long as the check itself, and
                    # a fit was looked for twelve times in 7 minutes: blind round 3)
                    winds = shapes[i][0].free_form_faces and shapes[j][0].free_form_faces
                    if winds or overlap_rays.is_columns(common):
                        row["count"], row["places"] = 1, [_place(common, volume)]
                    else:
                        both = [overlap_look.measured(*shapes[k]).shape for k in (i, j)]
                        row["count"] = len(common.Solids)
                        row["places"] = rows(both, common, (chosen[i], chosen[j]))
                except Exception as exc:
                    log("AI: where %s and %s overlap was not found (%s)" % (a, b, exc))
            else:
                row.pop("ids")
        found.append(row)
    return found


def not_looked(rows):
    """" (Where ...)" when there were too many pairs to say it of each, or ""."""
    if sum(1 for row in rows if row["volume_mm3"] > 0 and not row.get("thread")) <= MOST_LOOKED:
        return ""
    return (" (Where they overlap is worked out for the %d biggest overlaps; ask interference with "
            "two bodies for another pair.)" % MOST_LOOKED)  # fmt: skip


def words(row):
    """" at x 0 to 1, y 0 to 1, z 39 to 40 (0.7 thin along x) and 3 more places", or ""."""
    places = row.get("places") or []
    if not places:
        return ""
    first = places[0]
    box = first["box_mm"]
    text = ", ".join(
        "%s %.4g to %.4g" % (axis, lo, hi) for axis, lo, hi in zip("xyz", box["min"], box["max"])
    )
    text = " at %s (%.3g mm along %s)" % (text, first["thinnest_mm"], first["thinnest_along"])
    more = row["count"] - 1
    if more:
        text += " and %d more place%s" % (more, "" if more == 1 else "s")
    return text
