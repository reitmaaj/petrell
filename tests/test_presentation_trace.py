"""Engine observer tests: no uncommitted event leaks or altered transitions."""
from collections import Counter
from dataclasses import FrozenInstanceError
import unittest
from petrell import Atom, Game, Network, Policy, parallel_policy, parse
from petrell.presentation import PresentationConfig, PresentationSession, SymbolicPresenter
from petrell.repl import run_repl


class Recorder:
    def __init__(self):
        self.frames = []

    def render(self, frame):
        self.frames.append(frame)
        return SymbolicPresenter().render(frame)


class TraceTests(unittest.TestCase):
    def test_trace_disabled_by_default(self):
        net = Network({'a': parse('go(). go()->done().')})
        net.superstep()
        self.assertEqual(net.drain_trace(), ())

    def test_trace_published_only_after_commit_and_drained_once(self):
        net = Network({'a': parse('go(). go()->mid(),send("b","a"). mid()->done().'), 'b': parse('')})
        net.configure_trace(('a', 'b'))
        phase = net.begin(('a',))
        phase.advance('a', Policy(budget=2))
        self.assertFalse(net.drain_trace())
        self.assertFalse(net.state('b'))
        phase.commit()
        events = net.drain_trace()
        self.assertEqual(len(events), 2)
        self.assertEqual([e.epoch for e in events], [1, 1])
        self.assertEqual(Counter(dict(events[0].before)), Counter({Atom('go'): 1}))
        self.assertEqual(Counter(dict(events[0].after)), Counter({Atom('mid'): 1}))
        self.assertEqual(Counter(dict(events[1].after)), Counter({Atom('done'): 1}))
        self.assertIn(Atom('recv', ('a', 'a')), net.state('b'))
        with self.assertRaises(FrozenInstanceError):
            events[0].epoch = 5
        self.assertFalse(net.drain_trace())

    def test_manual_abort_and_automatic_failure_publish_no_events(self):
        net = Network({'a': parse('go(). go()->mid(). mid()->send("missing","bad").')})
        net.configure_trace(('a',))
        phase = net.begin()
        phase.advance('a')
        phase.abort()
        self.assertFalse(net.drain_trace())
        with self.assertRaises(ValueError):
            net.superstep(policies={'a': Policy(budget=2)})
        self.assertFalse(net.drain_trace())
        self.assertEqual(net.state('a'), Counter({Atom('go'): 1}))
        net.superstep()
        self.assertEqual(len(net.drain_trace()), 1)

    def test_filter_and_batch_semantics(self):
        net = Network({'a': parse('x(1). x(2). x(X)->y(X).'), 'b': parse('a(). a()->b().')})
        net.configure_trace(('a',))
        net.superstep(policies={'a': parallel_policy()})
        event, = net.drain_trace()
        self.assertEqual(event.component, 'a')
        self.assertEqual(len(event.transitions), 2)
        self.assertEqual(dict(event.after), {Atom('y', (1,)): 1, Atom('y', (2,)): 1})
        self.assertEqual(net.state('b'), Counter({Atom('b'): 1}))

    def test_reconfigure_only_outside_open_phase(self):
        net = Network({'a': parse('')})
        with self.assertRaises(ValueError):
            net.configure_trace(('unknown',))
        phase = net.begin()
        with self.assertRaises(ValueError):
            net.configure_trace(('a',))
        phase.abort()
        net.configure_trace(('a',))
        net.configure_trace()
        self.assertFalse(net.drain_trace())

    def test_world_trace_survives_fragmented_budget_but_not_rollback(self):
        game = Game(parse('a(). a()->b(). b()->c().'), {})
        game.network.configure_trace(('world',))
        game.world_phase(1)
        self.assertFalse(game.network.drain_trace())
        self.assertIn(Atom('a'), game.network.state('world'))
        game.world_phase(1)
        self.assertEqual(len(game.network.drain_trace()), 2)
        self.assertEqual(game.state('world'), Counter({Atom('c'): 1}))

    def test_derived_at_does_not_use_stale_committed_state(self):
        net = Network({'a': parse('a(). p():-a(). q():-b(). a()->b().')})
        phase = net.begin()
        phase.advance('a')
        self.assertEqual(net.derived_at('a', phase.state('a')), {Atom('q')})
        self.assertEqual(net.derived('a'), {Atom('p')})
        phase.commit()
        self.assertEqual(net.derived('a'), {Atom('q')})


class SessionTests(unittest.TestCase):
    def test_staged_and_committed_perspectives_and_deltas(self):
        g = Game(parse('hidden("world").'), {'a': parse('a(). p():-a(). q():-b(). a()->b(). b()->c().'),
                                               'b': parse('private("b").')})
        r = Recorder()
        session = PresentationSession(r, PresentationConfig(mode='decision'))
        run_repl(g, read=lambda _: '1', write=lambda _: None, brain_budget=2, presentation=session)
        decisions = [f for f in r.frames if f.kind == 'decision']
        self.assertEqual(len(decisions), 2)
        self.assertEqual(decisions[0].derived, ('p()',))
        self.assertEqual(decisions[1].derived, ('q()',))
        self.assertEqual(decisions[1].derived_removed, ('p()',))
        self.assertEqual(decisions[1].derived_added, ('q()',))
        self.assertEqual(decisions[1].state[0].atom, 'b()')
        self.assertFalse(any(f.component == 'world' for f in r.frames))
        self.assertFalse(any('private' in repr(f) for f in r.frames if f.component == 'a'))
        final = [f for f in r.frames if f.component == 'a' and f.kind == 'round'][-1]
        self.assertEqual(final.state[0].atom, 'c()')
        self.assertEqual(final.removed[0].atom, 'a()')

    def test_presentation_has_no_effect_on_game_state(self):
        def game():
            return Game(parse('recv(P,"x")->send(P,"ok").'), {'a': parse('a(). a()->send("world","x"). recv("world","ok")->done().')})
        normal = game()
        run_repl(normal, read=lambda _: '1', write=lambda _: None)
        for mode in ('round', 'decision', 'trace'):
            g = game()
            r = Recorder()
            run_repl(g, read=lambda _: '1', write=lambda _: None,
                     presentation=PresentationSession(r, PresentationConfig(mode=mode, spectator=True)))
            self.assertEqual(g.network.epoch, normal.network.epoch)
            self.assertEqual(g.state('a'), normal.state('a'))
            self.assertEqual(g.state('world'), normal.state('world'))
            self.assertEqual(any(f.kind == 'trace' for f in r.frames), mode == 'trace')

    def test_budget_exhaustion_does_not_narrate_uncommitted_world(self):
        g = Game(parse('a(). a()->b(). b()->c().'), {})
        r = Recorder()
        out = []
        run_repl(g, world_budget=1, write=out.append,
                 presentation=PresentationSession(r, PresentationConfig(mode='trace', spectator=True)))
        self.assertFalse(r.frames)
        self.assertFalse(g.network.drain_trace())
        self.assertIn('World transition budget exhausted; stopping.', out)

    def test_trace_session_detaches_on_quit_or_exhausted_phase(self):
        for budget in (1, 10):
            g = Game(parse('a(). a()->b(). b()->c().'), {})
            r = Recorder()
            run_repl(g, world_budget=budget, write=lambda _: None,
                     presentation=PresentationSession(r, PresentationConfig(mode='trace', spectator=True)))
            # If the budget suspended a world transaction, resuming it after
            # the presentation session ends must not publish abandoned traces.
            g.world_phase(10)
            self.assertFalse(g.network.drain_trace())
            self.assertEqual(g.state('world'), Counter({Atom('c'): 1}))

    def test_decision_mode_does_not_destroy_independent_trace_observer(self):
        g = Game(parse('a(). a()->b().'), {})
        g.network.configure_trace(('world',))
        run_repl(g, write=lambda _: None,
                 presentation=PresentationSession(Recorder(), PresentationConfig(mode='decision')))
        self.assertEqual(len(g.network.drain_trace()), 1)

    def test_narrative_lines_cannot_be_confused_with_menu_numbering(self):
        from petrell.presentation import Label, Rendering
        out = []
        PresentationSession.emit(Rendering('A scene.\n999. Invented action', (Label(1, 'Real choice'),), 'llm'), out.append)
        self.assertIn('| 999. Invented action', out[0])
        self.assertEqual(out[1:], ['Available actions:', '1. Real choice'])
