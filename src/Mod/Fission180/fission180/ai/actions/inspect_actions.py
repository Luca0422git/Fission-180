# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI actions that read the design (never change it): get_design, measure, physical
properties, centre of mass, interference, section analysis, the material libraries, help
and the tool list. Built on Fission 180's own INSPECT code (measure.py, analysis.py,
section.py, material.py)."""

from .. import bridge_core, catalog, executor, geometry_facts, person_units, progress, reply
from .. import step_words
from ..executor import UserError, json_result, state
from . import action


def _round(value, digits=6):
    try:
        return round(float(value), digits)
    except Exception:
        return value


def _made_by(body):
    """What a body made by a step of another body starts from (its first step is hidden, its
    Tip reads "BaseFeature": the AI took a split-off piece for a static solid, AI report
    2026-12-20 issue 7). None for a body of its own."""
    try:
        from ... import bodies, move, split

        base = body.BaseFeature
        if base is None:
            return None
        if split.is_piece(base) and base.Split is not None:
            source = bodies.body_of(base.Split)
            return "%s (a piece of %s: it follows edits to %s's steps before the split)" % (
                base.Split.Name,
                source.Label if source is not None else "a body",
                source.Label if source is not None else "that body",
            )
        if move.is_copy(base) and base.Source is not None:
            source = bodies.body_of(base.Source)
            name = source.Label if source is not None else "a body"
            return (
                "%s (a copy of %s as it stands at the Move: it follows edits to %s's steps "
                "before the Move, not steps added after it)" % (base.Name, name, name)
            )
    except Exception:
        return None
    return None


def _bbox(box):
    return [_round(v) for v in (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)]


def _design_units(doc):
    try:
        from ... import design_units

        return design_units.length_unit(doc)
    except Exception:
        return "mm"


@action("get_design")
def get_design(ctx, args):
    from ... import bodies, parameters

    doc = ctx.doc
    if doc is None:
        return bridge_core.result("No design is open. create_sketch starts a new one.")
    active = ctx.host.find_body(doc)
    if active is not None and bodies.is_placeholder(active):
        active = None  # (the empty body that holds the design's Origin is no body yet)
    info = {
        "design": doc.Label,
        "id": doc.Name,
        "file": doc.FileName or None,
        "units": "mm",  # (every number here and in every tool)
        # (units hunt) what the person works in: their numbers in the answer, in these units
        "design_units": _design_units(doc),
        "active_body": active.Name if active is not None else None,
        "bodies": [],
    }
    from .approach_actions import shown_workspace  # (wave 8, ai-behaviour: what the window shows)

    info["workspace"] = shown_workspace(ctx.host, doc)  # (None: no window)
    from ... import timeline_ops

    # (listed once: the other bodies below are the rest; without the copies of a pattern,
    # mirror or paste the history marker stands before: they are not there at the marker)
    present = timeline_ops.bodies_at_marker(doc, bodies.present_bodies(doc))
    solid = [b for b in present if bodies.has_solid(b)]
    for k, body in enumerate(solid):
        progress.step("measuring the bodies", k, len(solid))
        measure_ahead(body, "measuring the bodies", k, len(solid))
        shape = body.Shape
        counts = geometry_facts.counts(shape)  # (wave 8: the numbers kept per shape)
        row = {
            "id": body.Name,
            "label": body.Label,
            "volume_mm3": round(geometry_facts.volume(shape), 6),
            "area_mm2": round(geometry_facts.area(shape), 6),
            # (where it stands in the design, as inspect_design: also in a moved component)
            "bbox_mm": _bbox(geometry_facts.placed_box(shape, executor._place_of(body))),
            "solids": counts["solids"],
            "faces": counts["faces"],
            "tip": body.Tip.Name if body.Tip is not None else None,
        }
        made = _made_by(body)
        if made:
            row["made_by"] = made
        try:
            from ... import material

            label, rho = material.effective(body)
            row["material"] = label
            if rho:
                row["mass_g"] = round(geometry_facts.volume(shape) * rho * 1000.0, 6)
        except Exception:
            pass
        info["bodies"].append(row)
    shown, left = reply.page(info["bodies"], reply.BODIES)
    if left:  # (reply.py: long lists give their first rows and how to get the others)
        info["more_bodies"] = reply.more(
            left,
            "inspect_design with bodies tells about them. "
            + reply.names(info["bodies"][len(shown) :]),
        )
        info["bodies"] = shown
    solid_names = {b.Name for b in solid}
    # (a body a Combine used up is not in the design: solid_bodies and this leave it out)
    others = [b for b in present if b.Name not in solid_names]
    if others:
        info["empty_or_surface_bodies"] = [{"id": b.Name, "label": b.Label} for b in others]
    try:
        tl = timeline_ops.timeline(doc)
        items = tl.items
        info["history_marker"] = tl.marker
    except Exception:
        items = None
    info["timeline"] = []
    if items is not None:
        shown, left = reply.page(items, reply.STEPS)
        if left:
            info["more_steps"] = reply.more(left, "get_timeline with start: %d" % len(shown))
        for item in shown:
            obj = doc.getObject(item.name)
            row = {
                "id": item.name,
                "label": obj.Label if obj is not None else item.label,
                "type": (obj.TypeId if obj is not None else item.type_id).split("::")[-1],
            }
            if item.display != row["label"]:
                row["name"] = item.display
                if row["label"] == row["id"]:
                    del row["label"]  # (FreeCAD's own: the name is what the person sees)
            if item.state != "done":
                row["state"] = item.state
            what = step_words.row(obj) if obj is not None else ""
            if what:
                row["what"] = what
            body = bodies.body_of(obj) if obj is not None and len(info["bodies"]) > 1 else None
            if body is not None and body is not obj:
                row["body"] = body.Label
            if item.suppressed:
                row["suppressed"] = True
            if item.status != "ok":
                row["status"] = item.status
                row["message"] = item.message
            info["timeline"].append(row)
    else:
        for obj in doc.Objects:
            info["timeline"].append({"id": obj.Name, "label": obj.Label, "type": obj.TypeId})
    info["parameters"] = []
    try:
        for row in parameters.user_parameters(doc):
            info["parameters"].append(
                {
                    "name": row["name"],
                    "value": _round(row["value"]),
                    "unit": row["unit"],
                    "expression": row["expression"],
                }
            )
            if row.get("shown"):  # (in inches: what the person reads)
                info["parameters"][-1]["shown"] = person_units.shown(row["shown"])
    except Exception:
        pass
    info["sketches"] = []
    for obj in doc.Objects:
        if obj.TypeId == "Sketcher::SketchObject":
            try:
                from .verify_actions import closed_areas  # (wave 8: without changing it)

                areas = closed_areas(obj)
            except Exception:
                areas = None
            info["sketches"].append({"id": obj.Name, "label": obj.Label, "closed_areas": areas})
    shown, left = reply.page(info["sketches"], reply.STEPS)
    if left:
        info["more_sketches"] = reply.more(left, reply.names(info["sketches"][len(shown) :]))
        info["sketches"] = shown
    from .verify_actions import _components_and_joints

    _components_and_joints(doc, info)
    datums = [
        o
        for o in doc.Objects
        if o.TypeId in ("PartDesign::Plane", "PartDesign::Line", "PartDesign::Point")
    ]
    if datums:
        info["construction"] = [
            {"id": o.Name, "label": o.Label, "type": o.TypeId.split("::")[1]} for o in datums
        ]
    pages = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawPage"]
    if pages:
        info["drawings"] = [{"id": p.Name, "label": p.Label} for p in pages]
    return json_result(info)


@action("measure")
def measure(ctx, args):
    from ... import measure as measuring
    from ..ops import inspect_ops

    builder = ctx.builder()

    def entity(spec, what):
        if "body" not in spec:
            return measuring.entity(*inspect_ops._ref(builder, spec, what))
        body = ctx.body_of(spec["body"])
        rest = {key: value for key, value in spec.items() if key != "body"}
        if not rest:
            return measuring.entity(body, "", whole_body=True)
        return measuring.entity(*inspect_ops._ref(builder, rest, what, tip=body.Tip))

    args = _two_of_one(ctx, args)
    first = entity(args["a"], "measure a")
    details = {"a": _entity_info(measuring, first)}
    if "b" not in args:
        rows = details["a"]["properties"]
        words = ", ".join(
            "%s %.6g %s%s"
            % (
                k.rsplit("_", 1)[0].replace("_", " "),
                v,
                k.rsplit("_", 1)[-1],
                reply.person_reads(ctx.doc, v, k.rsplit("_", 1)[-1]),
            )
            for k, v in rows.items()
        )
        return json_result(
            details, "Measured a (%s): %s." % (details["a"]["kind"], words), compact=True
        )
    second = entity(args["b"], "measure b")
    found = measuring.relation(first, second)
    words = [
        "distance %.6g mm%s"
        % (found["distance"], reply.person_reads(ctx.doc, found["distance"], "mm"))
    ]
    if found.get("angle") is not None:
        words.append("angle %.6g degrees" % found["angle"])
    details["b"] = _entity_info(measuring, second)
    details.update(
        distance_mm=_round(found["distance"]),
        angle_deg=_round(found["angle"]) if found.get("angle") is not None else None,
        delta_mm=[_round(found["dx"]), _round(found["dy"]), _round(found["dz"])],
        nearest_points_mm=[[_round(c) for c in p] for p in found["points"]],
    )
    return json_result(details, "Measured: " + ", ".join(words) + ".", compact=True)


def _two_of_one(ctx, args):
    """a alone that picks two faces or edges (count 2): from the one to the other (both sides of a
    slot stopped a run of steps: blind round 3)."""
    from .. import geometry_facts
    from ..ops import selectors

    kind = next((k for k in ("face", "edge") if k in args["a"]), None)
    if "b" in args or kind is None or (args["a"][kind] or {}).get("count") != 2:
        return args
    owner = args["a"].get("body")
    body = ctx.body_of(owner) if owner else ctx.host.find_body(ctx.need_doc())
    try:
        shape = body.Tip.Shape
        names = selectors.select(shape, args["a"][kind], kind + "s")
        refs = geometry_facts.stable_refs(shape, kind + "s", wanted=set(names))
        if len(names) != 2 or not all(refs.get(n) for n in names):
            return args
    except Exception:
        return args  # (the pick says itself what is wrong with it)
    a, b = (dict(args["a"], **{kind: refs[name]}) for name in names)
    return dict(args, a=a, b=b)


_UNITS = {"length": "mm", "area": "mm2", "volume": "mm3", "angle": "deg", "coordinate": "mm"}


def _entity_info(measuring, entity):
    """What one pick is, as Fusion's Measure shows it: {kind, properties {name_unit: value}}."""
    rows = {}
    for name, value, quantity in measuring.properties(entity):
        rows["%s_%s" % (name.lower().replace(" ", "_"), _UNITS.get(quantity, ""))] = _round(value)
    return {"kind": entity.kind, "properties": rows}


def _chosen_bodies(ctx, args):
    from ... import bodies, timeline_ops

    doc = ctx.need_doc()
    if args.get("bodies"):
        return [ctx.body_of(ident) for ident in args["bodies"]]
    return timeline_ops.bodies_at_marker(doc, bodies.solid_bodies(doc))


def measure_ahead(body, what, k=None, count=None):
    """Reads what the exact volume, area and centre of `body` need, face by face, with a safe point after each: the
    window lives and Stop works within one big body too (seconds in one go). They only add up then, to the same
    numbers. Once for each shape of the body. `what`, k, count: as progress.step says it."""
    from ... import mass_exact

    facts = geometry_facts.shape_facts(body.Shape)
    if not facts.get("read ahead"):
        for _piece in mass_exact.read_ahead(body.Shape):
            progress.step(what, k, count)
        facts["read ahead"] = True


@action("physical_properties")
def physical_properties(ctx, args):
    from ... import bodies, material
    from .. import progress

    rows = []
    chosen = _chosen_bodies(ctx, args)
    for k, body in enumerate(chosen):
        progress.step("measuring the bodies", k, len(chosen))
        row = {"id": body.Name, "label": body.Label}
        if not bodies.has_solid(body):
            row["solid"] = False
            rows.append(row)
            continue
        # (wave 8, ai-speed) the body's own solid and its component's placement: its numbers
        # are kept between calls (geometry_facts), a moved copy would be new every time
        from .verify_actions import _placed

        shape, place = _placed(body)
        label, rho = material.effective(body)
        measure_ahead(body, "measuring the bodies", k, len(chosen))
        volume = geometry_facts.volume(shape)
        counts = geometry_facts.counts(shape)
        centre = geometry_facts.centre_of_mass(shape)
        if centre is not None and place is not None:
            centre = place.multVec(centre)
        progress.step("measuring the bodies", k, len(chosen))
        row.update(
            volume_mm3=_round(volume),
            area_mm2=_round(geometry_facts.area(shape)),
            material=label,
            density_kg_m3=_round(rho * 1e9, 3) if rho else None,
            mass_g=_round(volume * rho * 1000.0) if rho else None,
            center_of_mass_mm=[_round(v) for v in centre] if centre is not None else None,
            bbox_mm=_bbox(geometry_facts.placed_box(shape, place)),
            faces=counts["faces"],
            edges=counts["edges"],
            solids=counts["solids"],
            valid=geometry_facts.is_valid(shape),
        )
        rows.append(row)
    if not rows:
        raise UserError("The design has no body.")
    out = {}
    if args.get("bodies"):
        out["bodies"] = rows
    else:
        shown, left = reply.page(rows, reply.BODIES)
        out["bodies"] = shown
        if left:
            out["more_bodies"] = reply.more(
                left, "give their ids in bodies. " + reply.names(rows[len(shown) :])
            )
            out["total"] = {
                key: _round(sum(r.get(key) or 0.0 for r in rows))
                for key in ("volume_mm3", "mass_g")
            }
    default = next((r["material"] for r in rows if str(r.get("material")).endswith(" (default)")), "")
    if default:  # ("Steel (default)", 544 g for something to print: blind round 2)
        return json_result(
            out,
            "Nobody chose a material: the mass is for %s, only the default. physical_material "
            "gives a body its own (pla, petg, abs, aluminium_6061...)." % default[:-10],
        )
    return json_result(out)


def _centre(shape):
    from ... import analysis

    try:
        centre, _volume = analysis.center_of_mass([shape])
        return [_round(v) for v in centre]
    except Exception:
        return None


@action("center_of_mass")
def center_of_mass(ctx, args):
    from ... import analysis, bodies

    found = [b for b in _chosen_bodies(ctx, args) if bodies.has_solid(b)]
    if not found:
        raise UserError("There is no solid body to find the centre of mass of.")
    from .. import progress

    shapes = []
    for k, body in enumerate(found):
        progress.step("measuring the bodies", k, len(found))
        shapes.append(bodies.placed_shape(body))
        measure_ahead(body, "measuring the bodies", k, len(found))
        analysis.center_of_mass(shapes[-1:])  # (one at a time: what they come to is kept)
    densities = [analysis.density_of(b) for b in found]
    try:
        centre, volume = analysis.center_of_mass(shapes, densities)
    except analysis.AnalysisError as exc:
        raise UserError(str(exc))
    return json_result(
        {
            "center_of_mass_mm": [_round(v) for v in centre],
            "volume_mm3": _round(volume),
            "bodies": [b.Name for b in found],
            "weighted_by_material": None not in densities,
        },
        "Centre of mass at (%.6g, %.6g, %.6g) mm." % (centre.x, centre.y, centre.z),
    )


@action("interference")
def interference(ctx, args):
    from ... import analysis, bodies

    found = [b for b in _chosen_bodies(ctx, args) if bodies.has_solid(b)]
    note = ""
    if not args.get("bodies"):
        # (beta 3 QA) the original of a rebuild going on lies under its rebuild on purpose
        from .verify_actions import _being_rebuilt

        rebuilt = _being_rebuilt(ctx.need_doc())
        left = [b for b in found if b.Name in rebuilt]
        if left:
            found = [b for b in found if b.Name not in rebuilt]
            note = " (Left out: %s.)" % "; ".join(
                "%s, %s" % (b.Label, rebuilt[b.Name]) for b in left
            )
    if len(found) < 2:
        raise UserError(analysis.TOO_FEW + note)
    from ... import overlap_look
    from .. import assembly_facts, overlap_facts, thread_facts

    shapes = [overlap_look.of_body(b) for b in found]

    # (two threads made for each other: whether they mesh, and at which angle, is worked out)
    mates = thread_facts.pairs(found, bool(args.get("bodies")) or len(found) == 2)
    known = {
        (i, j): not mate.meshes
        for i, j, mate in mates
        if not mate.why and mate.turn is not None and mate.engaged
    }
    try:
        progress.step("comparing %d bodies" % len(found))
        pairs, touch, near = assembly_facts.clashes(
            found, shapes, bool(args.get("include_coincident")), known
        )
    except analysis.AnalysisError as exc:
        raise UserError(str(exc))
    rows = overlap_facts.add(pairs, found, shapes)
    threads = []
    for i, j, mate in mates:
        rest = None
        if known.get((i, j)):
            progress.step("turning %s to where its thread meshes" % found[j].Label)
            left, _touch = assembly_facts.split_pairs(
                thread_facts.overlap_when_meshed(shapes[i], shapes[j], mate)
            )
            rest = sum(pair[2] for pair in left)
        threads.append(thread_facts.row(found[i], found[j], mate, rest))
        note += thread_facts.words(found[i], found[j], mate, rest)
    text = (
        "No bodies overlap."
        if not rows
        else "%d pair(s) overlap, %.6g mm3 in all."
        % (len(rows), sum(r["volume_mm3"] for r in rows))
    )
    if touch:
        note += " (Only touching, less than %g mm deep: %s.)" % (
            assembly_facts.THIN,
            "; ".join("%s and %s" % (a, b) for a, b, _v, _s in touch),
        )
    for row in rows[:3]:
        where = overlap_facts.words(row)
        if where:
            text += " %s and %s%s." % (row["body1"], row["body2"], where)
    note += overlap_facts.not_looked(rows)
    text += assembly_facts.gaps_text(near)
    out = {"pairs": rows}
    if threads:
        out["threads"] = threads
    return json_result(out, text + note, compact=True)


PLANES_KEPT = 8  # of each body, the ones asked for last


def _cut(body, place, k, count):
    """(volume kept, area of the cut faces) of a body cut at `place`. Kept with the body's own shape, for where its
    component stands and for this plane, to the last digit: asked again, only what changed since is cut."""
    from ... import bodies, section
    from .. import geometry_facts, progress

    parent, own = body.getParentGeoFeatureGroup(), body.Shape
    stands = tuple(parent.getGlobalPlacement().toMatrix().A) if parent is not None else ()
    key = stands + tuple(place.toMatrix().A)
    known = geometry_facts.shape_facts(own).setdefault("cuts", {})
    if key in known:
        known[key] = known.pop(key)
        return known[key]
    shape = bodies.placed_shape(body)
    if section.misses(shape.BoundBox, place):  # (most parts of a big design: nothing to cut)
        kept, cap = 0.0, 0.0
        if (shape.BoundBox.Center - place.Base).dot(section.normal_of(place)) < 0:
            measure_ahead(body, "cutting the bodies", k, count)
            kept = geometry_facts.volume(own)
    else:
        kept = section.kept_volume(shape, place)
        progress.step("cutting the bodies", k, count)
        cap = sum(f.Area for f in section.cap_faces(shape, place))
    known[key] = kept, cap
    while len(known) > PLANES_KEPT:
        known.pop(next(iter(known)))
    return kept, cap


@action("section_analysis")
def section_analysis(ctx, args):
    from ... import bodies, section
    from ..ops import inspect_ops

    builder = ctx.builder()
    ref = inspect_ops._ref(builder, args["plane"], "section_analysis plane")
    try:
        place = section.cut_frame(
            ref,
            args.get("distance", 0.0),
            args.get("x_angle", 0.0),
            args.get("y_angle", 0.0),
            bool(args.get("flip", False)),
        )
    except section.SectionError as exc:
        raise UserError(str(exc))
    from .. import progress

    rows = []
    total_kept = total_cap = 0.0
    solids, way = bodies.solid_bodies(ctx.doc), section.normal_of(place)
    for k, body in enumerate(solids):
        progress.step("cutting the bodies", k, len(solids))
        kept, cap = _cut(body, place, k, len(solids))
        total_kept += kept
        total_cap += cap
        rows.append(
            {"body": body.Name, "kept_volume_mm3": _round(kept), "cut_area_mm2": _round(cap)}
        )
    return json_result(
        {
            "plane_point_mm": [_round(v) for v in place.Base],
            "plane_normal": [_round(v) for v in way],
            "bodies": rows,
        },
        "Section: %.6g mm3 kept, %.6g mm2 of cut faces." % (total_kept, total_cap),
    )


@action("list_materials")
def list_materials(ctx, args):
    from ... import appearance, material

    mats = []
    for row in material.entries():
        rho = None
        try:
            rho = material.density_of(row["key"])
        except Exception:
            pass
        mats.append(
            {
                "key": row["key"],
                "name": row["label"],
                "group": row["group"],
                "density_kg_m3": _round(rho * 1e9, 3) if rho else None,
            }
        )
    try:
        for row in material.user_entries():
            mats.append({"key": row["key"], "name": row.get("label", row["key"]), "group": "User"})
    except Exception:
        pass
    looks = [
        {"key": look["key"], "name": look["label"], "group": look["group"], "color": look["color"]}
        for look in appearance.library()
    ]
    return json_result({"materials": mats, "appearances": looks})


@action("get_help")
def get_help(ctx, args):
    topic = args.get("tool") or args.get("topic") or "overview"
    if topic != "tools" and topic not in catalog.HELP and catalog.tool(topic) is None:
        from ..catalog import history_tools, kit

        names = {n: None for n in list(history_tools.HELP_TOPICS) + list(catalog.TOOL_NAMES)}
        raise UserError(
            "There is no help topic or tool called %r%s. Topics: %s; or the name of a tool "
            "(list_tools)."
            % (topic, kit.close_name(topic, names, ()), ", ".join(history_tools.HELP_TOPICS))
        )
    return bridge_core.result(catalog.help_text(topic))


@action("list_tools")
def list_tools(ctx, args):
    rows = catalog.tool_list(  # (wave 8, ai-behaviour: by workspace and by goal too)
        state(ctx.host), args.get("category"), args.get("workspace"), args.get("goal")
    )
    if not (args.get("category") or args.get("workspace") or args.get("goal")):
        groups = {}  # (their names: a row for each of 200 tools was 12,000 tokens)
        for row in rows:
            groups.setdefault(row["category"], []).append(row["name"])
        tools = {category: ", ".join(names) for category, names in groups.items()}
        cannot = {r["name"]: r["why_not"] for r in rows if r.get("why_not")}
        reasons = {}
        for name, why in cannot.items():
            reasons.setdefault(why, []).append(name)
        out = {"count": len(rows), "tools": tools}
        if reasons:
            out["not_now"] = {
                why: ", ".join(names) if len(names) <= 12 else "%d tools" % len(names)
                for why, names in reasons.items()
            }
        return json_result(out, catalog.tool_list_words(args, rows))
    rows = [reply.usual(row, available=True, read_only=False) for row in rows]
    return json_result({"tools": rows, "count": len(rows)}, catalog.tool_list_words(args, rows))
