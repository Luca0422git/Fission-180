from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import enclosure_steps as e
from Fission180Tests.gui import harness as h
b.beginner()
typed = (("100", "60"), "30", "10", "3")
w = e.Walk("enclosure", "Millimeter", typed, (100, 60, 30, 10, 3), 1.0, ("1 mm", "1.00"))
def probe():
    from fission180 import curve_pick
    h.fit()
    body = w.body(); sh = body.Shape
    def row(tag):
        for y in (w.t, w.l - w.t):
            at = h.screen_point(b.V(50, y, 31)); hh = h.gl_widget().height()
            out = h.screen_point(b.V(50, 0 if y < 30 else 60, 31))
            for dy in range(-9, 10, 1):
                i = curve_pick.info_at((at.x(), hh - at.y() - dy)) or {}
                n = i.get("Component", "")
                o = body.Document.getObject(str(i.get("Object", "")))
                try: c = o.Shape.getElement(n).CenterOfMass; c = [round(v, 1) for v in c]
                except Exception: c = None
                print("[Fission 180] PROBE", tag, y, "outer is", out.y() - at.y(), "dy", dy, i.get("Object"), n, c, flush=True)
    row("plain")
    b.ribbon("Flange"); h.settle(); row("dialog")
    w.click(50, w.t, 31); row("one picked")
    b.close_tool()
h.run("zz_probe", [w.a_new, w.a_plate, w.b_walls, probe], paced_by="state")
