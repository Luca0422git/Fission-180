"""Builds the Fission 180 workbench: toolbars, menus, and activation behaviour."""

from . import commands, config, log, registry, warn
from .i18n import english


def _import_sibling_workbench_commands():
    # Commands of other workbenches only exist after their GUI module loads.
    for module in ("PartGui", "PartDesignGui", "SketcherGui", "MeshGui", "SurfaceGui", "MatGui"):
        try:
            __import__(module)
        except Exception as exc:
            warn("could not load %s: %s" % (module, exc))


def build(wb):
    _import_sibling_workbench_commands()
    commands.register_all()

    available = registry.available_commands()
    groups = commands.resolve_groups(available)
    if config.USE_DROPDOWNS:
        commands.register_groups(groups)
        available = registry.available_commands()

    for title, items in [] if config.USE_RIBBON else config.TOOLBARS:
        names = []
        for item in items:
            if isinstance(item, str) and item in config.GROUPS:
                if config.USE_DROPDOWNS:
                    if groups.get(item):
                        names.append(item)
                else:
                    names.extend(groups.get(item, []))
                continue
            resolved = registry.resolve(item, available)
            if resolved:
                names.append(resolved)
            else:
                registry.MISSING.extend(registry.alternatives(item)[:1])
        if names:
            wb.appendToolbar(title, names)

    main_menu, _ = registry.resolve_many(config.MAIN_MENU, available)
    wb.appendMenu("Fission 180", main_menu)
    for group_id, found in groups.items():
        if found:
            # (English: FreeCAD asks Qt for the translation itself, which i18n_qt has given it, and again after every
            # change of language. A name with an umlaut or in Russian it then showed as "Ãndern".)
            wb.appendMenu(["Fission 180", english(config.GROUPS[group_id]["title"])], found)

    # Help > Check for Updates (update_ui.py; the app menu's Help shows it too)
    if "Fission180_CheckForUpdates" in available:
        wb.appendMenu("&Help", ["Fission180_CheckForUpdates"])

    log(
        "workbench built (%d missing commands, see Fission 180 > Diagnostics)"
        % len(set(registry.MISSING))
    )


def activated():
    from . import shell

    shell.on_workbench("Fission180Workbench")


def deactivated():
    # Nothing here: leaving for the Sketcher (editing a sketch) must keep the
    # Fission 180 interface. shell.py follows workbench changes and decides.
    pass
