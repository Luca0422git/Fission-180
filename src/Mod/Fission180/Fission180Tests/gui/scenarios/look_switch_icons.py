# SPDX-License-Identifier: LGPL-2.1-or-later
"""After a switch of the look every icon on the window is drawn in the new one.

A design and Home open; Dark -> Light -> Neon Lights -> Light -> Dark. After each switch, on the
picture of the window: every button with an icon stands out from its ground (contrast 1.9 : 1 or
more), and the icon of the Home tab and of the browser's x are the ones a start in that look
gives. (Both kept the look before: nearly white on white in Light, pink after Neon Lights.)"""

import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h

LEAST = 1.9


def setup():
    from fission180 import home_ui, shell

    home_ui.new_design()
    # the icons follow the switch itself, not the ribbon's look round every 0.7 s
    shell.ribbon()._timer.stop()


def light_of(colour):
    def part(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * part(colour[0]) + 0.7152 * part(colour[1]) + 0.0722 * part(colour[2])


def contrast(a, b):
    a, b = light_of(a), light_of(b)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def weak_buttons():
    """The buttons whose icon can hardly be seen on their ground."""
    main = Gui.getMainWindow()
    picture = main.grab().toImage()
    scale = picture.width() / float(main.width())
    found, looked = [], 0
    for button in main.findChildren(QtWidgets.QAbstractButton):
        if not button.isVisible() or not button.isEnabled() or button.icon().isNull():
            continue
        if button.visibleRegion().isEmpty():
            continue  # (Home's own, behind the design)
        corner, colours = button.mapTo(main, QtCore.QPoint(0, 0)), {}
        for x in range(1, button.width() - 1):
            for y in range(1, button.height() - 1):
                at = QtCore.QPoint(int((corner.x() + x) * scale), int((corner.y() + y) * scale))
                if picture.valid(at):
                    c = picture.pixelColor(at)
                    colour = (c.red(), c.green(), c.blue())
                    colours[colour] = colours.get(colour, 0) + 1
        if not colours:
            continue
        looked += 1
        ground = max(colours, key=colours.get)
        best = max(contrast(ground, colour) for colour in colours)
        if best < LEAST:
            found.append((button.objectName() or button.toolTip()[:30], round(best, 2)))
    h.check("buttons were looked at", looked > 20, looked)
    return found


def same(icon, name):
    from fission180 import ui_icon

    size = QtCore.QSize(16, 16)
    return icon.pixmap(size).toImage() == ui_icon(name).pixmap(size).toImage()


def to(look):
    def switch():
        from fission180 import theme

        theme.set_theme(look)

    switch.__name__ = "to_" + look

    def look_at():
        from fission180 import browser_ui

        main = Gui.getMainWindow()
        weak = weak_buttons()
        h.check("%s: every icon can be seen" % look, not weak, weak)
        tabs = main.findChild(QtWidgets.QTabBar, "Fission180DocumentTabs")
        h.check("%s: the Home tab's icon" % look, tabs.tabText(0) == "Home" and same(tabs.tabIcon(0), "qa_home"))
        bar = browser_ui._state["dock"].titleBarWidget()
        close = [b for b in bar.findChildren(QtWidgets.QToolButton) if b.isVisible()]
        h.check("%s: the browser's x" % look, len(close) == 1 and same(close[0].icon(), "panel_close"), len(close))

    look_at.__name__ = "look_" + look
    return [switch, look_at]


h.run(
    "look_switch_icons",
    [setup] + to("light") + to("neon") + to("light") + to("dark"),
    paced_by="state",
)
