import unittest
from collections import Counter
from petrell import Atom, Game, ParseError, apply, closure, format_document, infer, maximal_batch, parse
from petrell.repl import run_repl


class HornTests(unittest.TestCase):
    def test_recursive_closure_and_retraction(self):
        d = parse('edge(1,2). edge(2,3). edge(2,3). at(1). '
                  'reachable(X,Y) :- edge(X,Y). '
                  'reachable(X,Z) :- reachable(X,Y), edge(Y,Z). '
                  'at(X), reachable(X,Y) -> at(Y). edge(2,3) -> .')
        s = Counter(d.facts)
        goal = Atom('reachable', (1, 3))
        self.assertIn(goal, closure(s, d.clauses))
        options = list(infer(s, d.rules, d.clauses))
        move = next(t for t in options if t.rhs == (Atom('at', (3,)),))
        cut = next(t for t in options if t.rule_index == 1)
        s = apply(s, cut, clauses=d.clauses)
        self.assertIn(goal, closure(s, d.clauses))
        s = apply(s, cut, clauses=d.clauses)
        self.assertNotIn(goal, closure(s, d.clauses))
        self.assertNotIn(move, list(infer(s, d.rules, d.clauses)))
        with self.assertRaises(ValueError):
            apply(s, move, clauses=d.clauses)
        self.assertFalse(any(a.name == 'reachable' for a in s))

    def test_shared_guards_and_snapshot(self):
        d = parse('running(). job(1). job(2). enabled() :- running(). '
                  'job(X), enabled(), enabled() -> done(X). running() -> .')
        s = Counter(d.facts)
        options = tuple(infer(s, d.rules, d.clauses))
        batch = maximal_batch(s, options)
        self.assertEqual(len(batch), 3)
        s = apply(s, *batch, clauses=d.clauses)
        self.assertEqual(s, Counter({Atom('done', (1,)): 1, Atom('done', (2,)): 1}))
        self.assertFalse(closure(s, d.clauses))

    def test_set_semantics_and_safety(self):
        d = parse('coin("a"). enough(X) :- coin(X), coin(X). '
                  'enough(X), enough(X) -> happy(X). coin(X), coin(X) -> rich(X).')
        s = Counter(d.facts)
        options = tuple(infer(s, d.rules, d.clauses))
        self.assertEqual(len(options), 1)
        self.assertEqual(options[0].lhs, ())
        with self.assertRaises(ValueError):
            apply(s, *options)  # guards cannot silently be ignored
        self.assertEqual(apply(s, *options, clauses=d.clauses)[Atom('coin', ('a',))], 1)
        canonical = format_document(d)
        self.assertEqual(format_document(parse(canonical)), canonical)
        for source in ('p(X) :- q(Y).', 'p() :- .', 'p(),q() :- r().',
                       'p(). p() :- q().', 'q() -> p(). p() :- q().'):
            with self.subTest(source=source), self.assertRaises(ParseError):
                parse(source)
        # Predicate identity includes arity.
        self.assertEqual(len(parse('p(). p(X) :- q(X).').facts), 1)

    def test_cyclic_and_multiple_proofs(self):
        d = parse('a(1). b(1). p(X) :- a(X). p(X) :- b(X). '
                  'q(X) :- p(X). p(X) :- q(X). orphan(X) :- orphan(X).')
        s = Counter(d.facts)
        self.assertEqual(closure(s, d.clauses), {Atom('p', (1,)), Atom('q', (1,))})
        del s[Atom('a', (1,))]
        self.assertEqual(len(closure(s, d.clauses)), 2)
        del s[Atom('b', (1,))]
        self.assertFalse(closure(s, d.clauses))


class ParallelTests(unittest.TestCase):
    def test_barrier_and_simultaneous_wave(self):
        world = parse('open(). access() :- open(). '
                      'recv(P,"act"), access() -> send(P,"ok").')
        brain = parse('ready(). ready() -> send("world","act"), thinking(). '
                      'thinking() -> committed().')
        g = Game(world, {'bob': brain, 'alice': brain})
        initial = g.state('world')
        calls = []

        def choose(player, state, options):
            self.assertEqual(g.state('world'), initial)
            self.assertEqual(g.state('alice'), Counter({Atom('ready'): 1}))
            calls.append(player)
            return options[0]

        waves = g.round(choose, brain_budget=2)
        self.assertEqual(calls, ['alice', 'alice', 'bob', 'bob'])
        self.assertEqual(waves, 1)
        for p in g.players:
            self.assertIn(Atom('committed'), g.state(p))
            self.assertIn(Atom('recv', ('world', 'ok')), g.state(p))
        self.assertEqual(g.state('world'), initial)

    def test_world_waves_and_buffered_responses(self):
        g = Game(parse('a(). a() -> b(), send("alice","first"). '
                       'b() -> c(), send("alice","second").'), {'alice': parse('')})
        self.assertEqual(g.world_phase(1), 1)
        self.assertFalse(g.state('alice'))
        with self.assertRaises(ValueError):
            g.round(lambda *args: None)
        self.assertEqual(g.world_phase(1), 1)
        self.assertEqual(g.state('alice'), Counter({Atom('recv', ('world', 'first')): 1,
                                                    Atom('recv', ('world', 'second')): 1}))
        self.assertEqual(g.state('world'), Counter({Atom('c'): 1}))

    def test_aborted_brain_round(self):
        g = Game(parse(''), {p: parse('ready(). ready() -> send("world","act").')
                             for p in ('alice', 'bob')})
        before = {p: g.state(p) for p in ('alice', 'bob', 'world')}
        commands = iter(('1', 'q'))
        run_repl(g, read=lambda prompt: next(commands), write=lambda line: None)
        self.assertEqual({p: g.state(p) for p in before}, before)

    def test_contested_resource_and_invalid_selector(self):
        d = parse('treasure(). take(1). take(2). treasure(), take(X) -> owns(X).')
        s = Counter(d.facts)
        opts = tuple(infer(s, d.rules))
        self.assertEqual(len(maximal_batch(s, opts)), 1)
        self.assertEqual(apply(s, *maximal_batch(s, opts, lambda xs: xs[-1]))[Atom('owns', (2,))], 1)
        with self.assertRaises(ValueError):
            maximal_batch(s, opts, lambda xs: None)

    def test_message_predicates_cannot_be_derived(self):
        for name in ('send', 'recv'):
            with self.assertRaises(ValueError):
                Game(parse(f'{name}() :- a().'), {})


if __name__ == '__main__':
    unittest.main()
