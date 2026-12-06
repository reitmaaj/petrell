import unittest
from collections import Counter
from pathlib import Path
from petrell import Atom, Game, ParseError, parse, format_document, infer, apply


class PMRTests(unittest.TestCase):
    def test_roundtrip(self):
        doc = parse('p("a\\n"). p("a\\n"). p(+002). p("2"). p(X), p(X) -> q(X). -> z(). z() -> .')
        text = format_document(doc)
        self.assertEqual(format_document(parse(text)), text)
        self.assertEqual(len(doc.facts), 4)

    def test_bad_input(self):
        for source in ['p(X).', 'p() -> q(X).', 'p(). garbage', 'p("\\ud800").', 'p(), q().']:
            with self.subTest(source=source), self.assertRaises(ParseError):
                parse(source)

    def test_matching(self):
        doc = parse('p(1). p(1). p(2). pair(1,2). pair(2,2). p(X), p(X) -> q(X). pair(X,X) -> same(X).')
        s = Counter(doc.facts)
        options = list(infer(s, doc.rules))
        self.assertEqual(len(options), 2)
        self.assertEqual(apply(s, options[0])[Atom('q', (1,))], 1)
        self.assertEqual(apply(s, options[1])[Atom('same', (2,))], 1)
        with self.assertRaises(ValueError):
            apply(s, options[0], options[0])
        self.assertEqual(s[Atom('p', (1,))], 2)

    def test_empty_sides(self):
        d = parse('-> p(). p() -> . -> .')
        s = Counter()
        self.assertEqual(len(list(infer(s, d.rules))), 2)
        s = apply(s, next(infer(s, d.rules)))
        self.assertEqual(s, Counter({Atom('p'): 1}))


class GameTests(unittest.TestCase):
    def test_competition_and_isolation(self):
        root = Path(__file__).resolve().parents[1] / 'examples'
        brain = parse((root / 'brain.pmr').read_text())
        g = Game(parse((root / 'world.pmr').read_text()), {'alice': brain, 'bob': brain})
        self.assertFalse(g.options('alice'))
        g.world_phase(10)
        self.assertEqual(len(g.options('alice')), 2)
        g.round(lambda p, s, opts: opts[0])
        self.assertEqual(sum(n for a, n in g.state('world').items() if a.name == 'owns'), 1)
        g.round(lambda p, s, opts: opts[0])
        self.assertEqual(g.state('alice')[Atom('owns', ('cave',))], 1)
        self.assertEqual(g.state('bob')[Atom('missed', ('cave',))], 1)
        self.assertNotIn(Atom('owns', ('cave',)), g.state('bob'))
        copy = g.state('alice')
        copy.clear()
        self.assertTrue(g.state('alice'))

    def test_route_rollback(self):
        g = Game(parse(''), {'a': parse('p(). p() -> send("b","x").'), 'b': parse('')})
        before = g.state('a')
        with self.assertRaises(ValueError):
            g.step('a', g.options('a')[0])
        self.assertEqual(g.state('a'), before)
        self.assertFalse(g.state('b'))

    def test_budget(self):
        g = Game(parse('-> p().'), {})
        self.assertEqual(g.world_phase(3), 3)
        self.assertEqual(g.state('world')[Atom('p')], 3)


if __name__ == '__main__':
    unittest.main()
