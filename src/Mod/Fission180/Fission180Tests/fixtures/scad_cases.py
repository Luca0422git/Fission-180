# SPDX-License-Identifier: LGPL-2.1-or-later
"""Small OpenSCAD files written for Fission 180, each about one thing the two languages do differently, and what the
real OpenSCAD makes of them (tools: Fission180Tests/headless/code_scad_check.py, REFERENCE below was written by its
record(), with circles of very many corners). (name, text)"""

CASES = [
    ("corner", "cube([10, 20, 30]);"),
    ("cube centred", "cube(10, center=true); translate([20, 0, 0]) cube([1, 2, 3], true);"),
    ("cylinder by place", "cylinder(10, 5, 3); translate([20, 0, 0]) cylinder(h=4, d=6, center=true);"),
    ("cylinder half said", "cylinder(h=10, r1=5); translate([30, 0, 0]) cylinder(h=6, d2=8, r=2);"),
    ("cone to a point", "cylinder(h=9, r1=6, r2=0);"),
    ("hexagon", "cylinder(h=5, r=10, $fn=6);"),
    ("pyramid", "cylinder(h=10, r1=10, r2=4, $fn=4);"),
    ("triangle by scope", "$fn = 3; linear_extrude(4) circle(d=10);"),
    ("rotate order", "rotate([30, 40, 50]) translate([10, 0, 0]) cube([10, 5, 2]);"),
    ("rotate about", "rotate(a=70, v=[1, 1, 0]) translate([5, 0, 0]) cube([10, 5, 2]);"),
    ("rotate one number", "rotate(30) translate([10, 0, 0]) cube([10, 5, 2]);"),
    ("mirror", "mirror([1, 1, 0]) translate([10, 0, 0]) cube([10, 5, 2]); mirror([0, 0, 1]) cube(3);"),
    ("scale", "scale([2, 1, 0.5]) sphere(5); translate([30, 0, 0]) scale(2) cube(1);"),
    ("twist", "linear_extrude(height=10, twist=60, slices=200) translate([10, 0]) square([6, 3]);"),
    ("extrude scale", "linear_extrude(height=10, scale=0.5) square(10, center=true);"),
    ("extrude scale two", "linear_extrude(height=10, scale=[2, 0.5]) square(10, center=true);"),
    ("extrude centred", "linear_extrude(10, center=true) translate([3, 4]) square([5, 6]);"),
    ("rotate extrude", "rotate_extrude() translate([10, 2]) circle(3);"),
    ("rotate extrude part", "rotate_extrude(angle=100) translate([10, 2]) square([3, 5]);"),
    ("polygon", "linear_extrude(2) polygon([[0, 0], [10, 0], [10, 10], [5, 3], [0, 10]]);"),
    ("polygon with a hole", "linear_extrude(2) polygon(points=[[0,0],[100,0],[0,100],[10,10],[80,10],[10,80]], "
                            "paths=[[0,1,2],[3,4,5]], convexity=10);"),
    ("polygon path", "linear_extrude(2) polygon([[0,0],[10,10],[10,0],[0,10]], [[0,2,1,3]]);"),
    ("offset round", "linear_extrude(2) offset(r=3) square([10, 20]);"),
    ("offset sharp", "linear_extrude(2) offset(delta=3) square([10, 20]);"),
    ("offset in and out", "linear_extrude(2) offset(r=-3) offset(delta=3) difference() { square(20); square(8); }"),
    ("offset fillet", "linear_extrude(2) offset(r=-2) offset(delta=2) union() { square([20, 5]); square([5, 20]); }"),
    ("last value wins", "a = 5; module part() cube(a); part(); a = 7;"),
    ("value of its scope", "a = 5; module part() { a = 3; cube(a); } part(); translate([10, 0, 0]) cube(a);"),
    ("a loop's own value", "w = 4; for (i = [0:2]) { w = i + 1; translate([i * 10, 0, 0]) cube(w); } translate([0, 20, 0]) cube(w);"),
    ("range takes its end in", "for (i = [0:3]) translate([i * 5, 0, 0]) cube(2);"),
    ("range with steps", "for (x = [0:2.5:10]) translate([x, 0, 0]) cube(2);"),
    ("range down", "for (x = [10:-3:0]) translate([x * 3, 0, 0]) cube(x);"),
    ("range of a value", "n = 4.5; k = 1; for (i = [k:n]) translate([i * 5, 0, 0]) cube(i);"),
    ("empty range", "cube(3); for (i = [1:0.5]) translate([9, 0, 0]) cube(3);"),
    ("two at once", "for (x = [0, 10], y = [0:10:20]) translate([x, y, 0]) cube(x + y / 10 + 1);"),
    ("loop over points", "p = [[0, 0, 0], [10, 0, 0], [0, 10, 5]]; for (one = p) translate(one) cube(2);"),
    ("cut in a loop", "difference() { cube([50, 10, 5]); for (i = [0:4]) translate([5 + 10 * i, 5, -1]) cylinder(h=7, d=4); }"),
    ("cut out of a loop", "difference() { for (i = [0:2]) translate([i * 20, 0, 0]) cube(10); translate([0, 5, 5]) "
                          "rotate([0, 90, 0]) cylinder(h=70, r=2); }"),
    ("intersection", "intersection() { cube(10, center=true); sphere(6); rotate([0, 90, 0]) cylinder(h=20, r=5, center=true); }"),
    ("intersection of a loop", "intersection_for (a = [0:60:120]) rotate([0, 0, a]) cube([20, 10, 5], center=true);"),
    ("nothing in it", "union() {} difference() { cube(5); if (false) cube(9); } if (1 > 2) cube(50);"),
    ("if and else", "big = false; if (big) cube(20); else { cube(4); translate([8, 0, 0]) cube(3); }"),
    ("module with values", "module bar(l, w=2, h) { cube([l, w, h]); } bar(10, h=3); translate([0, 10, 0]) bar(5, 4, 3);"),
    ("start from another value", "t = 3; module bar(l, w=t * 2) cube([l, w, t]); bar(10); t = 2;"),
    ("children", "module row(n, d) for (i = [0:n - 1]) translate([i * d, 0, 0]) children(); row(3, 10) { cube(2); "
                 "translate([0, 5, 0]) cube(3); }"),
    ("children one by one", "module stack() for (i = [0:$children - 1]) translate([0, 0, i * 10]) children(i); "
                            "stack() { cube(2); sphere(3); cylinder(h=4, r=2); }"),
    ("children cut", "module holed(d) difference() { children(); cylinder(h=100, d=d, center=true); } "
                     "holed(4) cube([20, 20, 5], center=true);"),
    ("module in a module", "module a() { module b(s) cube(s); b(3); translate([9, 0, 0]) b(4); } a();"),
    ("recursion", "module tree(n) { cube([2, 2, 10]); if (n > 0) translate([5, 0, 10]) tree(n - 1); } tree(3);"),
    ("function", "function f(x) = x > 2 ? x * x : 1; cube([f(1), f(3), f(2.5)]);"),
    ("function recursion", "function sum(n) = n <= 0 ? 0 : n + sum(n - 1); cube([sum(4), 1, 1]);"),
    ("vectors", "a = [1, 2, 3]; b = [10, 20, 30]; cube(a + b); translate([-50, 0, 0]) cube(2 * a); translate(-b) cube(b / 10); "
                "translate([50, 0, 0]) cube([a * b, 1, 1]);"),
    ("vectors by way of a module", "module at(p, q) translate(p + q) cube(3); at([10, 0, 0], [0, 20, 0]); at([1, 1, 1], [2, 2, 2]);"),
    ("list for", "pts = [for (a = [0:30:330]) [10 * cos(a), 10 * sin(a)]]; linear_extrude(3) polygon(pts);"),
    ("list for if", "s = [for (i = [1:10]) if (i % 3 == 0) i]; cube([s[0], s[1], s[2]]); translate([20, 0, 0]) cube(len(s));"),
    ("list let", "s = [for (i = [1:3]) let (j = i * i) j + 1]; cube(s);"),
    ("concat", "v = concat([1, 2], [3]); cube(v);"),
    ("remainder below 0", "cube([5 + (-7) % 3, 7 % 4, 5.5 % 2]);"),
    ("power", "cube([2 ^ 3, pow(2, 0.5), -2 ^ 2 + 9]);"),
    ("rounding", "cube([round(2.5), round(-2.5) + 9, floor(-1.5) + 9]); translate([30, 0, 0]) cube([ceil(1.2), sign(-3) + 2, abs(-4)]);"),
    ("dots", "p = [4, 5, 6]; cube([p.x, p.y, p.z]);"),
    ("names of ours", "box = 4; module text2(size) cube(size); module cylinder2() cylinder(h=1, r=1); def = 3; text2(box + def); "
                      "translate([20, 0, 0]) cylinder2();"),
    ("module and value of one name", "wheel = 3; module wheel(r) cylinder(h=wheel, r=r); wheel(5);"),
    ("off and shown", "cube(3); *cube(30); %translate([9, 0, 0]) cube(30); #translate([5, 0, 0]) cube(2);"),
    ("let", "let (a = 3, b = a + 1) cube([a, b, 1]);"),
    ("comments", "/* cube(9); */ cube(2); // cube(8);\n// \"\ntranslate([5, 0, 0]) cube(1); /* \" */"),
    ("no height", "linear_extrude(convexity=4) square(3);"),
    ("colour", "color(\"red\") cube(3); color([1, 0, 0, 0.5]) translate([5, 0, 0]) cube(2);"),
    ("in a flat row", "linear_extrude(3) for (i = [0:3]) translate([i * 4, 0]) circle(1.5);"),
    ("flat cut in a loop", "linear_extrude(3) difference() { square(30); for (i = [0:2], j = [0:2]) translate([5 + i * 10, 5 + j * 10]) "
                           "circle(3); }"),
    ("nested scopes", "x = 1; module m() { x = 2; for (i = [0:1]) { x = x + 5; translate([i * 20, 0, 0]) cube(x); } translate([0, 30, 0]) "
                      "cube(x); } m(); translate([0, 60, 0]) cube(x);"),
    ("undef", "module m(h) { t = h == undef ? 4 : h; cube(t); } m(); translate([10, 0, 0]) m(2);"),
    ("true and numbers", "a = true; b = !a || 3 > 2; if (a && b) cube(3);"),
    # (written by a random writer in the second check; the first came out damaged: merging its faces broke it)
    ("random 1288", ("$fn = 90;\n"
        "a = ((8.5 + 3.8) > 4 ? 5.2 : f((1.1 * 0.5 + 1)));\n"
        "b = abs(sin(((8 + 6) + a) * 30)) * 2 + 1;\n"
        "c = 7;\n"
        "function f(x, y = 2) = x / y + 1;\n"
        "module m(b = 3, q = 2) { t = b + q; cube([b, q, t]); }\n"
        "scale([2,1,1]) sphere(5.0);\n"
        "difference() { difference() { translate([abs(sin(abs(sin(max(7.2, 4.1) * 30)) * 2 + 1 * 30)) * 2 + 1"
        ", -1, c]) linear_extrude((7.7 * 0.5 + 1)) polygon([[0,0],[8,0],[(7.0 + f((2.1 + 4.2))),(b * 0.5 + 1)"
        "],[0,abs(sin(max((4.3 + 7.3), 3.9) * 30)) * 2 + 1]]); translate([6.4, -b, b]) sphere(5.4); } rotate("
        "[0, 15, 0]) scale([2,1,1]) cylinder(d=abs(sin(b * 30)) * 2 + 1, h=(f(a) + abs(sin(4.7 * 30)) * 2 + 1"
        "), $fn=6); }\n"
        "rotate(45) m(b = 4.6);\n"
    )),
    ("random 1010", ("$fn = 90;\n"
        "a = ((4.3 > 4 ? 7 : 6.1) + f((5.8 + 5.2)));\n"
        "b = (f(3) + 7);\n"
        "c = abs(sin(a * 30)) * 2 + 1;\n"
        "function f(x, y = 2) = x / y + 1;\n"
        "module m(b = 3, q = 2) { t = b + q; cube([b, q, t]); }\n"
        "cube([2.8, a, max((6 * 0.5 + 1), (7 + 6.8))], center=true);\n"
        "cylinder(b, c, 4);\n"
        "rotate([30, 90, 60]) cylinder(abs(sin(max(1.8, 7) * 30)) * 2 + 1, (a + 9), a);\n"
    )),
    ("random 1063", ("$fn = 90;\n"
        "a = 8.3;\n"
        "b = (max(a, a) * 0.5 + 1);\n"
        "c = 7;\n"
        "function f(x, y = 2) = x / y + 1;\n"
        "module m(b = 3, q = 2) { t = b + q; cube([b, q, t]); }\n"
        "if (3.4 > 3) rotate(30) scale([2,1,1]) cube(1.6); else for (i3 = [0.5:0.5:2]) translate([i3 * 3, 0, "
        "0]) translate([4, -b, 2.6]) cube(1.3, center=true);\n"
    )),
    ("random 1116", ("$fn = 90;\n"
        "a = max(9, ((9 > 4 ? 5 : 8.9) + 9));\n"
        "b = (6.5 > 4 ? 3.1 : 6.4);\n"
        "c = 5;\n"
        "function f(x, y = 2) = x / y + 1;\n"
        "module m(b = 3, q = 2) { t = b + q; translate([0, 0, t]) cylinder(r = q, h = b); }\n"
        "cube(4);\n"
        "for (i3 = [3:-1:1]) translate([i3 * 3, 0, 0]) rotate([30, 15, 60]) difference() { cylinder(h=4, r=[3"
        ", 2, 5][1], center=true); linear_extrude(i3) polygon([[0,0],[1.1,0],[4.3,6],[0,(8.6 + i3)]]); }\n"
        "a = 7;\n"
    )),
    ("random 1169", ("$fn = 90;\n"
        "a = ((7.8 + (3.3 + 5)) > 4 ? (9 + 3) : max((2 + 3), (5.5 * 0.5 + 1)));\n"
        "b = a;\n"
        "c = 6.0;\n"
        "function f(x, y = 2) = x / y + 1;\n"
        "module m(b = 3, q = 2) { t = b + q; translate([0, 0, t]) cylinder(r = q, h = b); }\n"
        "rotate([90, 15, 60]) translate([b, -a, 3.2]) rotate(45) cube([(max([3, 7, 5][1], (5 + 5)) + ((5 * 0."
        "5 + 1) % 4 + 1)), f((1.9 * 0.5 + 1)), 1]);\n"
    )),
    ("random 1222", ("$fn = 90;\n"
        "a = (3.5 + ((4 + 8.2) + (8.8 + 4)));\n"
        "b = 2;\n"
        "c = 4.6;\n"
        "function f(x, y = 2) = x / y + 1;\n"
        "module m(b = 3, q = 2) { t = b + q; cube([b, q, t]); }\n"
        "rotate([45, 0, -90]) if (8.3 > 3) if (4 > 3) sphere(2); else linear_extrude(6.6) polygon([[0,0],[4,0"
        "],[7,4],[0,f(9)]]); else for (i3 = [3:-1:1]) translate([i3 * 3, 0, 0]) cylinder(8, (5.8 + (b + a)), "
        "max(b, 2));\n"
        "translate([4, -(c * 0.5 + 1), 3.6]) if (a > 3) rotate([90, 0, 0]) sphere(2.1); else rotate([45, 90, "
        "-90]) linear_extrude(f(5)) polygon([[0,0],[a,0],[2.6,(3 > 4 ? 8.0 : [3, (5 % 4 + 1), 5][1])],[0,(5 +"
        " 5.0)]]);\n"
    )),
    ("random 1275", ("$fn = 90;\n"
        "a = ([3, (6 + 8), 5][1] + abs(sin((5 + 6.6) * 30)) * 2 + 1);\n"
        "b = 2;\n"
        "c = 3.1;\n"
        "function f(x, y = 2) = x / y + 1;\n"
        "module m(b = 3, q = 2) { t = b + q; cube([b, q, t]); }\n"
        "sphere(b);\n"
    )),
]
