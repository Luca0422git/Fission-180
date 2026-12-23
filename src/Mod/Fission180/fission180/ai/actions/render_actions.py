# SPDX-License-Identifier: LGPL-2.1-or-later
"""The actions of the RENDER workspace's AI tools (track F; the catalogue is
fission180/ai/catalog/render_tools.py): scene_settings and render_picture, with the same code as
the workspace's dialogs (fission180/render.py)."""

import base64
import os

from .. import bridge_core
from ..executor import UserError
from . import action

LOOK_AT = 768  # pixels: the longer side of the small copy the answer carries


def _render():
    from ... import render

    return render


def _said(settings):
    """The settings in the tool's own words (aspect, color as #rrggbb)."""
    out = {}
    for key, value in settings.items():
        if key == "shape":
            key = "aspect"
        elif key == "color":
            value = "#" + "".join("%02x" % int(round(c * 255)) for c in value)
        elif isinstance(value, float):
            value = round(value, 4)
        out[key] = value
    return out


@action("scene_settings")
def scene_settings(ctx, args):
    render = _render()
    doc = ctx.need_doc()
    changes = {k: v for k, v in args.items() if k != "reset"}
    if "aspect" in changes:
        changes["shape"] = changes.pop("aspect")
    if args.get("reset"):
        changes = render.core.settings()
    before = render.scene_settings(doc)
    try:
        after = render.change_scene(doc, changes, ctx.title) if changes else before
    except render.RenderError as exc:
        raise UserError("Not done: %s" % exc)
    changed = [k for k in _said(after) if _said(after)[k] != _said(before)[k]]
    text = (
        "Done: %s changed." % ", ".join(changed)
        if changed
        else ("Nothing changed." if changes else "The design's scene settings.")
    )
    reason = render.problem()
    if reason:
        text += " (No picture can be rendered here: %s)" % reason
    return bridge_core.result("%s\n%s" % (text, bridge_core.compact_json(_said(after))))


def _camera(ctx, doc, args, found, size):
    """(camera, fit): fit is how many times closer than what fills the picture, None for the
    window's own view (it stays as the person turned it)."""
    render = _render()
    import FreeCAD as App

    view = ctx.host.view(doc) if ctx.host.gui else None
    asked = args.get("view")
    zoom = float(args.get("zoom", 1.0))
    if asked == "window" and view is None:
        raise UserError("Not done: view window needs the design's 3D view; give iso, front, ...")
    if asked == "window" or (asked is None and "direction" not in args and view is not None):
        camera = render.camera_of_view(view)
        if zoom != 1.0:
            middle = App.Vector(*[(a + b) / 2.0 for a, b in zip(*render.box_of(found))])
            camera = camera.zoomed(zoom, tuple(middle))
        return camera, None
    where = asked or "iso"
    if "direction" in args:
        up = args.get("up") or ([0, 1, 0] if _upright(args["direction"]) else [0, 0, 1])
        where = (args["direction"], up)
    elif "up" in args:
        from .. import render_core as views

        where = (views.VIEWS[where][0], args["up"])
    return render.standard_camera(*render.box_of(found), view=where, shape=size), zoom


def _upright(direction):
    x, y, z = (abs(float(c)) for c in direction)
    return z > 1e-9 and max(x, y) < 1e-6 * z


@action("render_picture")
def render_picture(ctx, args):
    render = _render()
    from .document_actions import _check_overwrite

    doc = ctx.need_doc()
    reason = render.problem()
    if reason:
        raise UserError("Not done: %s" % reason)
    path = ctx.full_path(args["path"])
    if os.path.splitext(path)[1].lower() != ".png":
        path += ".png"
    if not os.path.isdir(os.path.dirname(path)):
        raise UserError(
            "The folder %s does not exist: make it first, or give another path." % os.path.dirname(path)
        )
    rows = _rows(doc, args) if "configurations" in args else None
    if rows:
        from ... import render_configurations

        old = render_configurations.replaced(doc, rows, path)
        if old:
            _check_overwrite(ctx, old)
    else:
        _check_overwrite(ctx, path)
    found = render.visible(doc)
    if not found or render.box_of(found) is None:
        raise UserError("Not done: there is nothing to render: no body of the design is visible.")
    settings = render.scene_settings(doc)
    width = int(args.get("width", 1280))
    view = ctx.host.view(doc) if ctx.host.gui else None
    seen = (16, 9)
    if view is not None:
        try:
            seen = view.getSize()
        except Exception:
            pass
    height = int(args.get("height") or render.core.height_for(width, settings["shape"], seen))
    camera, fit = _camera(ctx, doc, args, found, (width, height))
    options = {
        "path": path,
        "width": width,
        "height": height,
        "quality": args.get("quality", "standard"),
        "transparent": args.get("transparent", False),
        "camera": camera,
        "fit": fit,
    }
    if rows:
        return _each_configuration(doc, args, rows, options, settings)
    try:
        job = render.Job(doc, options)
    except render.RenderError as exc:
        raise UserError("Not done: %s" % exc)
    state = _wait(job, float(args.get("timeout", 900)))
    if state != "done":
        raise UserError("Not done (after %d s): %s" % (job.elapsed, job.message))
    data = {
        "file": job.path,
        "width": job.size[0],
        "height": job.size[1],
        "quality": job.quality,
        "seconds": round(job.elapsed, 1),
        "bodies": [b.Label for b in found][:40],
        "triangles": job.triangles,
        "scene": _said(settings),
    }
    return bridge_core.result(
        "Rendered %s: %d x %d pixels in %.1f s.\n%s"
        % (job.path, job.size[0], job.size[1], job.elapsed, bridge_core.compact_json(data)),
        _small_copy(job.pixels),
    )


def _rows(doc, args):
    """The ids of the configurations asked for, by name or id; all of them for ["all"]."""
    from ... import configurations as conf
    from .configuration_actions import _row

    try:
        table = conf.need(doc)
    except conf.Error as exc:
        raise UserError("Not done: %s" % exc)
    names = args["configurations"]
    if [str(n).lower() for n in names] == ["all"] and "all" not in [r["name"].lower() for r in table["rows"]]:
        return [r["id"] for r in table["rows"]]
    found = [_row(doc, name) for name in names]
    return list(dict.fromkeys(found))  # (one named twice: one picture)


def _each_configuration(doc, args, rows, options, settings):
    render = _render()
    from ... import render_configurations as each

    scale = args.get("scale", each.SAME)
    if scale != each.VIEW:  # (the window's view is moved too: its zoom would be lost)
        options["fit"] = float(args.get("zoom", 1.0))
    try:
        run = each.Run(doc, options, rows, scale)
    except (render.RenderError, ValueError) as exc:
        raise UserError("Not done: %s" % exc)
    state = _wait(run, float(args.get("timeout", 900)))
    if state != "done":
        raise UserError("Not done (after %d s): %s" % (run.elapsed, run.message))
    data = {
        "files": [{"configuration": name, "file": path} for name, path in run.files],
        "not_done": [{"configuration": name, "reason": why} for name, why in run.failed],
        "width": run.size[0],
        "height": run.size[1],
        "quality": run.quality,
        "scale": scale,
        "seconds": round(run.elapsed, 1),
        "scene": _said(settings),
    }
    small = render.images.side_by_side([picture for _name, picture in run.pictures], LOOK_AT)
    return bridge_core.result(
        "Rendered %d of %d configurations, %d x %d pixels each, in %.1f s. The small copy shows "
        "them side by side, in the order of files.\n%s"
        % (len(run.files), run.count, run.size[0], run.size[1], run.elapsed, bridge_core.compact_json(data)),
        _small_copy(small),
    )


def _small_copy(pixels):
    """The picture no bigger than LOOK_AT, as base64 PNG, for the AI to look at."""
    images = _render().images
    return base64.b64encode(images.png_bytes(images.shrunk(pixels, LOOK_AT))).decode("ascii")


def _wait(job, timeout):
    """The job to its end. Between its turns the call's safe point: the working line says how
    far it is, and Stop ends the job (its program and its files go with it)."""
    from .. import workspaces_core as wc

    def tick(job):
        wc.safe_point("rendering (%s)" % job.message.lower(), int(job.progress * 100), 100)

    try:
        return job.wait(timeout, tick=tick)
    except BaseException:  # (Stopped by the person)
        job.cancel()
        job.wait(10.0)
        raise
