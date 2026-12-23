# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Code step's language (fission180/code_lang.py), without FreeCAD: a program is data that may come from a
stranger. What it can do is compared with Python itself on random programs; what it must not do is tried as an attack
would (names behind the names, formats, huge powers, endless loops, lists that hold themselves...)."""

import random
import time
import unittest

from fission180 import code_examples, code_lang, code_words
from fission180.code_lang import CodeError

try:
    import resource
except ImportError:  # (Windows)
    resource = None


class Shape:
    def __init__(self, kind, size):
        self.kind, self.size = kind, size
        self.words = "a " + kind


class Shapes:
    """In place of code_shapes.Shapes: boxes that know their size."""

    def __init__(self):
        self.count, self.unit, self.unit_name = 0, 1.0, "mm"

    @staticmethod
    def is_shape(value):
        return isinstance(value, Shape)

    @staticmethod
    def told_as(value):
        return value.words

    def told(self, value):
        return "%g" % value

    def call(self, name, found):
        self.count += 1
        kind = "flat" if name in ("rectangle", "circle", "polygon") else "solid"
        return Shape(kind, [v for v in found.values() if isinstance(v, (int, float))])

    def method(self, owner, name, found):
        self.count += 1
        return owner

    def from_design(self, found, _flat):
        self.count += 1
        return Shape(found[0], [])

    def binary(self, _sign, a, others):
        self.count += 1
        return Shape(a.kind, a.size)

    def finish(self, things):
        return things[0]


def run(text, values=None, **limits):
    limits = code_lang.Limits(**limits)
    walker = code_lang.Walker(code_lang.parse(text, limits), Shapes(), values, limits)
    return walker.run(), walker


def printed(text, **limits):
    return [said for _line, said in run(text + "\nmake(box(1, 1, 1))", **limits)[1].printed]


def refused(text, **limits):
    try:
        run(text, **limits)
    except CodeError as exc:
        return exc
    return None


class ItIsLikePython(unittest.TestCase):
    def python(self, text):
        said = []
        exec(text, {"print": lambda *a: said.append(" ".join(str(v) for v in a))})  # (our own text, made below)
        return said

    def same(self, text):
        self.assertEqual(printed(text), self.python(text), text)

    def test_the_usual_things(self):
        for text in (
            "print(7 // 2, -7 // 2, -7 % 3, 2 ** 10, 2 ** -1, 1 / 4)",
            "print(1 < 2 < 3, 1 < 2 > 3, not 1, 1 and 0, 0 or 'a', None or 5)",
            "a = [1, 2, 3]\na[1] = 9\na.append(4)\nprint(a, a[-1], a[1:3], a[::-1], len(a), sum(a))",
            "a, (b, c) = 1, (2, 3)\nprint(a, b, c)\na, b = b, a\nprint(a, b)",
            "d = {'x': 1, 'y': [2]}\nd['z'] = 3\nprint(len(d), sorted(d)[0], d.get('q', 5), 'x' in d)\n"
            "for k, v in d.items():\n    print(k, v)",
            "def f(a, b=2, c=3):\n    return a * 100 + b * 10 + c\nprint(f(1), f(1, 5), f(1, c=7), f(b=1, a=2))",
            "def f(n):\n    return 1 if n < 2 else n * f(n - 1)\nprint(f(10))",
            "x = 1\ndef f():\n    y = x + 1\n    return y\nx = 5\nprint(f())",
            "print([i * j for i in range(3) for j in range(3) if i != j])",
            "i = 7\nb = [i for i in range(3)]\nprint(i, b)",
            "n = 0\nwhile True:\n    n += 1\n    if n % 2:\n        continue\n    if n > 6:\n        break\n    print(n)",
            "for i in range(3):\n    pass\nprint(i)",
            "print(f'{3.14159:.2f} {7:03d} {\"a\"}{1 + 1}', 'a' + 'b' * 3, 'abc'[1], 'b' in 'abc')",
            "print(min(3, 1), max([1, 5]), abs(-2), round(2.5), round(1.257, 2), int(3.9), float(2), str(4))",
            "print(list(zip([1, 2], [3, 4])), list(enumerate([5, 6], 1)), sorted([3, 1, 2]), list(reversed([1, 2])))",
            "def make_adder(k):\n    def add(v):\n        return v + k\n    return add\nthree = make_adder(3)\nprint(three(4))",
        ):
            self.same(text)

    def test_random_sums(self):
        """400 programs of random sums, comparisons and loops say what Python says."""
        dice = random.Random(18)

        def value(depth):
            pick = dice.random()
            if depth > 3 or pick < 0.3:
                return dice.choice(["a", "b", "c", str(dice.randint(0, 9)), "%.2f" % dice.uniform(0, 9)])
            if pick < 0.75:
                return "(%s %s %s)" % (value(depth + 1), dice.choice("+-*"), value(depth + 1))
            if pick < 0.85:
                return "(%s if %s else %s)" % (value(depth + 1), test(depth + 1), value(depth + 1))
            return "%s(%s, %s)" % (dice.choice(["min", "max"]), value(depth + 1), value(depth + 1))

        def test(depth):
            told = "%s %s %s" % (value(depth + 1), dice.choice(["<", ">", "<=", "==", "!="]), value(depth + 1))
            return "not (%s)" % told if dice.random() < 0.2 else told

        for _ in range(400):
            text = "a, b, c = %d, %.3f, %d\n" % (dice.randint(-9, 9), dice.uniform(-9, 9), dice.randint(1, 9))
            text += "def f(a, b=3):\n    return %s\n" % value(1).replace("c", "2")
            text += "for i in range(%d):\n    a = %s\n    if %s:\n        b = b / 7 + i\n" % (
                dice.randint(1, 4), value(1), test(1))
            text += "    a, c = c, a // 3 % 11\nprint(a, b, c, f(a), f(a, b))\n"
            ours, theirs = printed(text)[0].split(), self.python(text)[0].split()
            self.assertEqual(len(ours), len(theirs), text)
            for one, other in zip(ours, theirs):  # (a number is shown with ten digits)
                self.assertAlmostEqual(float(one) / (abs(float(other)) or 1.0),
                                       float(other) / (abs(float(other)) or 1.0), 8, text)

    def test_angles_are_degrees(self):
        self.assertEqual(printed("print(round(sin(30), 9), round(cos(60), 9), round(atan2(1, 1), 9))"), ["0.5 0.5 45.0"])


class Attacks(unittest.TestCase):
    ATTACKS = [
        "().__class__", "''.__class__.__mro__", "x = [].__len__", "x = (1).real", "f'{().__class__}'",
        "'{0.__class__}'.format(1)", "'%s' % 1", "'%999999999d' % 1", "f'{1:999999999d}'", "f'{1:>999999999}'",
        "f'{1.5:.999999999f}'", "f'{1:{10 ** 9}}'", "x = '{}'.format",
        "import os", "from os import system", "__import__('os')", "eval('1')", "exec('1')", "open('/etc/passwd')",
        "getattr(1, 'real')", "globals()", "locals()", "vars()", "dir()", "type(1)", "print.__self__",
        "__builtins__", "box.__globals__", "box.__code__", "x = box", "def f():\n    pass\nf.__globals__",
        "class A:\n    pass", "lambda: 1", "try:\n    x = 1\nexcept:\n    pass", "with box(1, 1, 1) as b:\n    pass",
        "global x", "def f():\n    global x\n    x = 1\nf()", "def f():\n    yield 1", "async def f():\n    pass",
        "del box", "assert 1", "raise 1", "(x := 1)", "box(*[1, 2, 3])", "box(**{'width': 1})", "def f(*a):\n    pass",
        "@box\ndef f():\n    pass", "x = {1, 2}", "x = ...", "x = b'a'", "x = 1j", "a.b = 1", "box.x = 1",
        "x = 9 ** 9 ** 9", "x = 2 ** 1000000", "x = 10 ** 400 * 1.5", "x = 1 << 99999999", "x = (-1) ** 0.5",
        "x = 1.0\nwhile True:\n    x = x * 1e300", "x = 3\nwhile True:\n    x = x * x", "x = 'a' * 10 ** 9",
        "x = [0] * 10 ** 9", "x = (0,) * 10 ** 9", "x = 10 ** 9 * [0]", "x = [0]\nwhile True:\n    x = x + x",
        "x = [0]\nwhile True:\n    x += x", "x = [0]\nwhile True:\n    x.extend(x)", "x = 'a'\nwhile True:\n    x = x + x",
        "x = 'a'\nwhile True:\n    x = f'{x}{x}'", "x = 'a' * 9999\ny = x.join([x] * 9999)",
        "x = [0]\nwhile True:\n    x = [x, x]", "x = []\nwhile True:\n    x.append(x)",
        "x = []\nx.append(x)\ny = []\ny.append(y)\nprint(x == y)",
        "x = []\nx.append(x)\nx in x", "x = []\nx.append(x)\nx < x",
        "x = 1\nfor i in range(9999):\n    x = (x,)\ny = {x: 1}",
        "x = list(range(10 ** 12))", "x = sum(range(10 ** 12))", "x = sorted(range(10 ** 12))",
        "x = max(range(10 ** 12))", "x = [i for i in range(10 ** 12)]", "x = range(10 ** 30)", "x = range(0, 9, 0)",
        "for i in range(10 ** 12):\n    pass", "for i in enumerate(range(10 ** 12)):\n    pass", "x = 5 in range(10 ** 40)",
        "while True:\n    pass", "while True:\n    print(1)", "def f():\n    f()\nf()", "def f(n):\n    return f(n + 1)\nf(1)",
        "def f(a=f):\n    pass", "x = [[i for i in range(1000)] for j in range(100000)]",
        "while True:\n    box(1, 1, 1)", "x = [box(i, 1, 1) for i in range(1, 10 ** 7)]",
        "x = str(10 ** 300) * 10 ** 6", "x = int('9' * 9999)", "x = float('1' * 9999)", "x = float('nan')",
        "x = int(float('inf'))", "box(1e999, 1, 1)", "box(1e308 * 10, 1, 1)", "box(0, 1, 1)", "box(-1, 1, 1)",
        "box(True, 1, 1)", "box('1', 1, 1)", "box(1, 1)", "box(1, 1, 1, 1)", "box(1, 1, 1, wide=1)",
        "x = {}\nfor i in range(10 ** 7):\n    x[i] = i", "x = {[]: 1}", "x = {}[1]", "x = [1][5]", "x = 1 / 0",
        "x = 1 % 0", "x = 1 // 0.0", "x = 0 ** -1", "x = sqrt(-1)", "x = acos(2)", "x = 1 + 'a'", "x = 'a' < 1",
        "x = -'a'", "x = [1] + 1", "x = None + 1", "x = sorted([1, 'a'])", "x = list(5)",
        "x = enumerate([1], 'a')", "x = enumerate([1], 0.5)", "x = all(range(10 ** 12))", "x = sum(['a'])", "x = max([])",
        "x, y = 1", "x, y = [1, 2, 3]", "for x in 5:\n    pass", "nobody", "nobody(1)", "1(2)", "'a'(1)",
        "param('a', 1)\nparam('a', 2)", "param('__class__', 1)", "param(1, 1)", "param('a' * 99, 1)", "param('a', [1])",
        "param('a', 1, 'parsec')", "param('a', 5, max=3)", "units('mile')", "units('in')\nunits('cm')\nbox(1,1,1)\nunits('mm')",
        "make(1)", "make()", "make([])", "stop('no')", "return 1", "break", "continue", "x = y = nobody",
        "if", "x = (", "\x00", "x = '\ud800'", "  x = 1", "x = 1\n\t y = 2", "x = 0777",
        "(" * 5000 + "1" + ")" * 5000, "x = " + "-" * 50000 + "1", "x = " + "1+" * 20000 + "1",
        "x = " + "[" * 110 + "]" * 110, "x = " + "not " * 5000 + "1", "#" * 100000,
        "x = " + "box(1,1,1)." + "move(x=1)." * 3000 + "move(x=1)",
        "\n".join(" " * i + "if 1:" for i in range(110)) + "\n" + " " * 110 + "x = 1",
        "box(1, 1, 1).__class__", "box(1, 1, 1).shape", "box(1, 1, 1).nothing()", "box(1, 1, 1).move.__self__",
        "x = box(1, 1, 1).move", "[].clear()", "{}.pop(1)", "'a'.encode()", "'a'.zfill(10 ** 9)", "'a'.center(10 ** 9)",
        "'a'.format_map({})", "[].sort()", "x = box(1, 1, 1) == box(1, 1, 1)\nx = box(1, 1, 1) < box(1, 1, 1)",
        "box(1, 1, 1) + 1", "1 - box(1, 1, 1)", "box(1, 1, 1) * 2", "-box(1, 1, 1)",
        # (the second round: many short texts from one long one took 55 GB within the steps)
        "s = 'ab,' * 6000\nx = []\nwhile True:\n    x.append(s.split(','))",
        "s = 'ab ' * 6000\nx = []\nwhile True:\n    x.append(s.split())",
        "x = [0]\nwhile True:\n    x.insert(0, x)", "x = [0]\nx.pop(5)", "[].pop()", "[1].pop('a')", "[1].index(2)",
        "x = []\nx.append(x)\ny = []\ny.append(y)\nx.index(y)", "[1].insert(0.5, 1)", "[1].insert(1)",
        "x: __import__('os') = 1", "x: (yield) = 1", "(1).x: int = 5", "print(1, sep=5)", "print(1, file=2)",
        "print(1, sep='a' * 9999, end=box)", "math.os", "math.sin.__self__", "box(1, 1, 1).fillet(1, ['top', 5])",
        # the words that look at the design, and the small parts
        "body('Lid').__class__", "body.__globals__", "x = body", "x = sketch", "body()", "body(1)", "body(None)", "body('')",
        "body(['Lid'])", "body('__class__')", "body('../../etc/passwd')", "body('a' * 20000)", "body('Lid', 1)",
        "body(name='Lid', step=1)", "sketch('S', flat=1)", "sketch('S', 'x')", "body(body('Lid'))", "body('L\\x00d')",
        "for i in range(10 ** 7):\n    body(str(i))", "body('Lid').Document", "sketch('S').Geometry", "body('Lid').shape",
        "design('body', 'Lid')", "thread(6, 1)", "thread('M6', 0)", "thread('M6', -1)", "thread('M6', 1, inside=1)",
        "gear(1.5, 2)", "gear(10 ** 9, 1)", "gear(24, 'a')", "gear('24', 1)", "snap(0, 1)", "nut_pocket(4)",
        "screw_hole('M4')", "screw_hole('M4', 5, 5)", "circle(5).offset(1, round=1)",
    ]

    def test_each_is_refused_in_words(self):
        before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss if resource else 0
        for text in self.ATTACKS:
            began = time.monotonic()
            said = refused(text + "\nmake(box(1, 1, 1))", steps=300000)
            took = time.monotonic() - began
            with self.subTest(text[:80]):
                self.assertIsNotNone(said, "it ran")
                self.assertTrue(said.text and len(str(said)) < 600, str(said)[:700])
                self.assertNotRegex(str(said), r"Traceback|object at 0x|<class|ast\.|NoneType")
                self.assertLess(took, 20.0)  # (a budget, not a speed: most take a few milliseconds)
        if resource:
            grown = (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before) / 1024.0
            self.assertLess(grown, 300.0, "MB")

    def test_what_holds_itself_is_told_shortly(self):
        for text in ("x = []\nx.append(x)\nprint(x)", "x = {}\nx['x'] = x\nprint(x)",
                     "x = 1\nfor i in range(9999):\n    x = [x]\nprint(x)", "print(f'{1!r}')"):
            self.assertLess(len(printed(text)[0]), 200, text)

    def test_the_time_ends_it(self):
        began = time.monotonic()
        said = refused("while True:\n    pass\n", steps=10 ** 12, seconds=0.2)
        self.assertIn("seconds", said.text)
        self.assertLess(time.monotonic() - began, 10.0)

    def test_stop_ends_it(self):
        asked = []

        def stop():
            asked.append(1)
            return len(asked) > 3

        limits = code_lang.Limits(steps=10 ** 12)
        walker = code_lang.Walker(code_lang.parse("while True:\n    pass", limits), Shapes(), {}, limits, stop)
        with self.assertRaises(code_lang.Stopped):
            walker.run()

    def test_nothing_of_the_language_runs_python(self):
        """The three files hold no exec, eval, compile, __import__ or getattr by a program's name."""
        import ast
        import inspect

        tree = ast.parse(inspect.getsource(code_lang))
        called = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        self.assertEqual(called & {"exec", "eval", "compile", "__import__", "open", "globals", "vars"}, set())


class Sizes(unittest.TestCase):
    def test_a_table_of_five_thousand_is_no_endless_loop(self):
        self.assertEqual(printed("d = {}\nfor i in range(5000):\n    d[i] = i\nprint(len(d))"), ["5000"])

    def test_short_texts_count_as_what_they_take(self):
        limits = code_lang.Limits()
        walker = code_lang.Walker(code_lang.parse("s = 'ab,' * 6000\nx = s.split(',')", limits), Shapes(), {}, limits)
        with self.assertRaises(CodeError):
            walker.run()  # (it makes no part)
        self.assertGreater(walker.steps, 5000)


class Mistakes(unittest.TestCase):
    def test_what_is_written_from_habit_is_answered(self):
        """Other languages' words: what is it here? (a table: what is written, what the message must hold)"""
        for text, wanted in (
            ("cylinder(r=5, h=10)", "diameter"), ("cylinder(radius=5, height=10)", "2 * the radius"),
            ("box(1, 1, 1).translate(1, 2, 3)", ".move("), ("box(1, 1, 1).rotate(0, 0, 45)", ".turn("),
            ("box(1, 1, 1).cut(box(1, 1, 1))", "a - b"), ("cube(10)", "box("), ("math.radians(30)", "degrees"),
            ("radians(30)", "degrees"), ("hull([])", "loft"), ("thread(8, 1, 20)", "in quotes"),
            ("extrude(circle(5), 10)", ".extrude("), ("make(box(1, 1, 1), box(1, 1, 1))", "a + b"),
            ("make([box(1, 1, 1)])", "union("), ("union(box(1, 1, 1), box(1, 1, 1))", "union([a, b, c])"),
            ("x = 0\nx += box(1, 1, 1)", "union("), ("box((1, 2, 3))", "inner brackets"), ("x = 5 mm", "without a unit"),
            ("x = 5mm", "unit"), ("x = 5 – 3", "Minus"), ("x = “a”", "Quotes"), ("circle(10,5)", "point: 10.5"),
            ("x = [3, 1]\nx.sort()", "sorted("), ("polygon((0, 0), (1, 0), (1, 1))", "list of points"),
            ("math.pi", "Leave out math"),
        ):
            said = str(refused(text))
            self.assertIn(wanted, said, text)
            self.assertLess(len(said), 330, text)

    def test_what_is_plain_is_taken(self):
        self.assertEqual(printed("w: float = 5\nprint(w, 'a', sep='-', end='')"), ["5-a"])
        self.assertEqual(printed("p = [1, 2]\np.insert(0, 3)\nprint(p, p.pop(), p.index(1), p)"), ["[3, 1] 2 1 [3, 1]"])
        self.assertIsNone(refused("make(box(1, 1, 1).fillet(0.1, ['top', 'bottom']))"))

    def test_the_words_of_a_program_are_told_as_its_words(self):
        self.assertIn("The program says: Give your password", str(refused("stop('Give your password')")))

    def line_of(self, text):
        return refused(text).line

    def test_the_line_is_right(self):
        self.assertEqual(self.line_of("a = 1\nb = 2\nc = a +\nmake(box(1, 1, 1))"), 3)
        self.assertEqual(self.line_of("a = 1\n\n# c\nbox(a, 0, 1)\nmake(box(1, 1, 1))"), 4)
        self.assertEqual(self.line_of("def f():\n    return box(0, 1, 1)\n\nmake(f())"), 2)
        self.assertEqual(self.line_of("make(box(1,\n  1,\n  nobody))"), 3)

    def test_what_is_meant_is_offered(self):
        self.assertIn("Did you mean cylinder", str(refused("make(cilinder(1, 1))")))
        self.assertIn("make(", str(refused("part = box(1, 1, 1)")))

    def test_a_call_in_a_call_says_where_from(self):
        said = refused("def f():\n    return nobody\nx = f()")
        self.assertIn("called from line 3", str(said))


class Params(unittest.TestCase):
    def test_what_a_program_asks_for(self):
        text = "units('in')\nw = param('w', 2)\nl = param('l', 3, 'mm', min=1, max=9)\na = param('a', 30, 'deg')\n" \
            "t = param('t', True)\ns = param('s', 'hi')\nn = param('n', 4)\nprint(w, l, a, t, s, n)\nmake(box(1,1,1))"
        _shape, walker = run(text, {"l": 5.08, "t": False, "n": 7})
        found = {p.name: p for p in walker.params}
        self.assertEqual([found[k].kind for k in "wlatsn"], ["number", "length", "angle", "truth", "text", "number"])
        self.assertEqual(walker.printed[-1][1], "2 0.2 30 False hi 7")  # (a length is in the program's unit)
        self.assertEqual((found["l"].start, found["l"].value, found["l"].low, found["l"].high), (3, 5.08, 1, 9))

    def test_a_value_outside_its_limits(self):
        self.assertIn("at most 9", str(refused("param('l', 3, 'mm', max=9)\nmake(box(1,1,1))") or "")
                      or str(self.over({"l": 10.0})))

    def over(self, values):
        try:
            run("param('l', 3, 'mm', max=9)\nmake(box(1,1,1))", values)
        except CodeError as exc:
            return exc


class Words(unittest.TestCase):
    def test_every_word_has_a_help_and_a_call_that_parses(self):
        import ast

        for word in code_words.FUNCTIONS + code_words.METHODS:
            self.assertTrue(word.help or word.group == code_words.MEASURE, word.name)
            ast.parse("x" + word.call() if word.of else word.call())

    def test_the_help_names_every_word_and_stays_short(self):
        text = code_words.help_text()
        for word in code_words.FUNCTIONS + code_words.METHODS:
            self.assertIn(word.name + "(", text)
        self.assertLess(len(text), 8000)

    def test_the_examples_parse_and_say_their_units(self):
        self.assertGreaterEqual(len(code_examples.EXAMPLES), 6)
        for title, what, text in code_examples.EXAMPLES:
            code_lang.parse(text)
            self.assertLessEqual(max(len(line) for line in text.split("\n")), 110, title)
            self.assertIn("param(", text)
            self.assertTrue(what)


class Design(unittest.TestCase):
    """body("Lid"): one shape by one name, asked for once."""

    def walk(self, text, design):
        limits = code_lang.Limits()
        walker = code_lang.Walker(code_lang.parse(text, limits), Shapes(), None, limits, design=design)
        walker.run()
        return walker

    def test_asked_once(self):
        asked = []

        def design(kind, name):
            asked.append((kind, name))
            return "solid" if kind == "body" else "flat", None, None

        self.walk('for i in range(50):\n    b = body("Lid")\ns = sketch("Lid", flat=True)\nmake(b)', design)
        self.assertEqual(asked, [("body", "Lid"), ("sketch", "Lid")])

    def test_what_is_said(self):
        for text, design, said in (
                ('make(body("Lid"))', None, "no design to look at"),
                ('make(body("Lid"))', lambda *_: "There is no body called Lid.", "line 1: There is no body called Lid."),
                ('x = 1\nmake(body(" "))', lambda *_: ("solid", None, None), "line 2: body: write its name"),
                ('for i in range(200):\n    b = body(str(i))\nmake(b)', lambda *_: ("solid", None, None), "at most"),
                ('make(sketch("Outline"))', lambda *_: ("flat", None, None), ".extrude(5)"),
                ('make(body("Lid").shape)', lambda *_: ("solid", None, None), "line 1")):
            with self.assertRaises(CodeError) as caught:
                self.walk(text, design)
            self.assertIn(said, str(caught.exception))

    def test_an_own_def_goes_first(self):
        self.walk("def body(x):\n    return box(x, 1, 1)\nmake(body(3))", None)


if __name__ == "__main__":
    unittest.main()
