"""Pure frame, output schema, chunking, cache and fallback tests."""
from collections import Counter
from dataclasses import FrozenInstanceError, replace
import json
from random import Random
import unittest
from petrell import Atom, Transition, infer, parse
from petrell.presentation import (Config, Frame, LLMConfig, LLMPresenter, ModelError,
                                   PresentationConfig, SymbolicPresenter, make_frame)
from petrell.presentation.frame import safe_text, terminal_text
from petrell.presentation.http import json_bytes
from petrell.presentation.presenter import SECTIONS, split_requests, validate_rendering


def reply(payload):
    return {'narrative': 'Visible state rendered.', 'options': [
        {'id': o['id'], 'text': f'Action {o["id"]}'} for o in reversed(payload['options'])]}


class FakeModel:
    def __init__(self, respond=reply):
        self.calls = []
        self.respond = respond
        self.closed = False

    def encode(self, payload):
        return json_bytes(payload)

    def request(self, body):
        payload = json.loads(body)
        self.calls.append(payload)
        return self.respond(payload)

    def close(self):
        self.closed = True


def config(**kw):
    return Config(LLMConfig(model='mock', **kw), PresentationConfig(backend='llm'))


def frame(n=3):
    d = parse(''.join(f'coin({i}).' for i in range(n)) + 'coin(X)->take(X).')
    state = Counter(d.facts)
    return make_frame('alice', 4, 'decision', state, options=tuple(infer(state, d.rules)))


class FrameTests(unittest.TestCase):
    def test_immutable_multiset_and_guards(self):
        d = parse('coin("a"). coin("a"). ready(X):-coin(X). coin(X),ready(X)->send("world","take",X).')
        state = Counter(d.facts)
        f = make_frame('alice', 2, 'decision', state, {Atom('ready', ('a',))}, tuple(infer(state, d.rules, d.clauses)))
        state.clear()
        self.assertEqual(f.state[0].count, '2')
        self.assertEqual(f.state[0].atom, 'coin("a")')
        self.assertEqual(f.options[0].consumes, ('coin("a")',))
        self.assertEqual(f.options[0].guards, ('ready("a")',))
        self.assertEqual(f.options[0].produces, ('send("world", "take", "a")',))
        self.assertEqual(f.options[0].id, 1)
        with self.assertRaises(FrozenInstanceError):
            f.component = 'bob'

    def test_delta_preserves_multiplicity_and_derived_deletion(self):
        a, b = Atom('a'), Atom('b')
        f = make_frame('a', 8, 'trace', Counter({a: 1, b: 3}), {b},
                       previous=Counter({a: 2, b: 1}), previous_derived={a})
        self.assertEqual([(x.atom, x.count) for x in f.added], [('b()', '2')])
        self.assertEqual([(x.atom, x.count) for x in f.removed], [('a()', '1')])
        self.assertEqual(f.derived_added, ('b()',))
        self.assertEqual(f.derived_removed, ('a()',))

    def test_arbitrary_precision_and_no_multiset_expansion(self):
        n = 10**5000
        f = make_frame('alice', 1, 'round', Counter({Atom('p', (n,)): n, Atom('zero'): 0}))
        self.assertEqual(len(f.state), 1)
        self.assertEqual(f.state[0].count, '1' + '0'*5000)
        self.assertIn('0'*5000, f.state[0].atom)
        self.assertEqual(len(f.payload()['state']), 1)

    def test_canonical_state_and_original_option_order(self):
        a, b = Atom('a', (10,)), Atom('a', (2,))
        t1, t2 = Transition(1, (b,), ()), Transition(0, (a,), ())
        f1 = make_frame('p', 0, 'decision', Counter([a, b]), options=(t1, t2))
        f2 = make_frame('p', 0, 'decision', Counter([b, a]), options=(t1, t2))
        self.assertEqual(f1, f2)
        self.assertEqual([o.rule_index for o in f1.options], [1, 0])
        self.assertEqual([o.id for o in f1.options], [1, 2])

    def test_applied_batch_separate_from_choices(self):
        t = Transition(0, (Atom('a'),), (Atom('b'),))
        f = make_frame('world', 4, 'trace', Counter({Atom('b'): 1}), applied=(t, t))
        self.assertEqual(len(f.applied), 2)
        self.assertFalse(f.options)
        self.assertIn('Applied together:', SymbolicPresenter().render(f).narrative)

    def test_symbolic_exact_spaces_and_control_escaping(self):
        t = Transition(0, (Atom('p', ('a  b\x9b\u202e',)),), ())
        f = make_frame('p', 0, 'decision', options=(t,))
        label = SymbolicPresenter().render(f).options[0].text
        self.assertIn('a  b', label)
        self.assertNotIn('\x9b', label)
        self.assertNotIn('\u202e', label)
        self.assertEqual(parse(label).rules[0].lhs, t.lhs)
        self.assertNotIn('\x1b', terminal_text('a\x1b[2J'))
        self.assertEqual(safe_text('a\x1b\n\u202eb', single_line=True), 'a b')


class SchemaTests(unittest.TestCase):
    def test_reorders_to_engine_ids(self):
        value = {'narrative': 'state', 'options': [{'id': 3, 'text': 'three'}, {'id': 1, 'text': 'one'}]}
        r = validate_rendering(value, (1, 3), narrative_required=True)
        self.assertEqual([(o.id, o.text) for o in r.options], [(1, 'one'), (3, 'three')])

    def test_every_invalid_schema_rejected(self):
        valid = {'narrative': 'state', 'options': [{'id': 1, 'text': 'one'}]}
        variants = [None, [], 'text', {}, {'narrative': 'state'}, dict(valid, extra=0),
                    dict(valid, narrative=None), dict(valid, narrative=''), dict(valid, narrative='x'*16001),
                    dict(valid, options=None), dict(valid, options=[]), dict(valid, options=[{}]),
                    dict(valid, options=[{'id': True, 'text': 'one'}]),
                    dict(valid, options=[{'id': 1.0, 'text': 'one'}]),
                    dict(valid, options=[{'id': 2, 'text': 'one'}]),
                    dict(valid, options=[{'id': 1, 'text': ''}]),
                    dict(valid, options=[{'id': 1, 'text': '\x1b'}]),
                    dict(valid, options=[{'id': 1, 'text': 3}]),
                    dict(valid, options=[{'id': 1, 'text': 'x'*2001}]),
                    dict(valid, options=[{'id': 1, 'text': 'one', 'action': 'forged'}])]
        for value in variants:
            with self.subTest(value=repr(value)[:100]), self.assertRaises(ModelError):
                validate_rendering(value, (1,), narrative_required=True)
        duplicate = {'narrative': 'state', 'options': [{'id': 1, 'text': 'a'}, {'id': 1, 'text': 'b'}]}
        with self.assertRaises(ModelError):
            validate_rendering(duplicate, (1, 2), narrative_required=True)

    def test_empty_menu_only_narrative_and_sanitization(self):
        value = {'narrative': '', 'options': [{'id': 1, 'text': 'move\n\x1b[2J\u202e north'}]}
        r = validate_rendering(value, (1,), narrative_required=False)
        self.assertEqual(r.options[0].text, 'move [2J north')
        self.assertFalse(r.narrative)
        with self.assertRaises(ModelError):
            validate_rendering(value, (1,), narrative_required=True)


class PresenterTests(unittest.TestCase):
    def test_complete_menu_batched_and_cache_reused(self):
        model = FakeModel()
        p = LLMPresenter(model, config(), 'scenario context')
        f = frame(20)
        r = p.render(f)
        self.assertEqual(r.source, 'llm')
        self.assertEqual(len(model.calls), 1)
        self.assertEqual([o.id for o in r.options], list(range(1, 21)))
        self.assertEqual(model.calls[0]['context'], 'scenario context')
        self.assertEqual(p.render(f), r)
        self.assertEqual(len(model.calls), 1)
        p.render(replace(f, component='bob'))
        p.render(replace(f, epoch=5))
        self.assertEqual(len(model.calls), 3)
        p.close()
        self.assertTrue(model.closed)

    def test_lru_bound_and_disable(self):
        for size in (0, 1, 2):
            cfg = config()
            cfg = replace(cfg, presentation=replace(cfg.presentation, cache_entries=size))
            model = FakeModel()
            p = LLMPresenter(model, cfg)
            f = frame()
            p.render(f)
            p.render(f)
            self.assertEqual(len(model.calls), 1 if size else 2)
            for i in range(10):
                p.render(replace(f, epoch=i+100))
                self.assertLessEqual(len(p.cache), size)
        cfg = config()
        p = LLMPresenter(FakeModel(), replace(cfg, presentation=replace(cfg.presentation, cache=False)))
        p.render(frame())
        p.render(frame())
        self.assertEqual(len(p.model.calls), 2)

    def test_chunking_preserves_every_record_and_option_id(self):
        f = frame(80)
        model = FakeModel()
        cfg = config(max_request_bytes=2048, max_chunks=64, max_options_per_request=5)
        p = LLMPresenter(model, cfg)
        r = p.render(f)
        self.assertEqual(r.source, 'llm')
        self.assertGreater(len(model.calls), 1)
        self.assertEqual([o.id for o in r.options], list(range(1, 81)))
        for key in SECTIONS:
            expected = json.loads(json_bytes(f.payload()[key]))
            actual = [v for part in model.calls for v in part[key]]
            self.assertEqual(actual, expected)
        for part in model.calls:
            self.assertTrue(part['partial'])
            self.assertLessEqual(len(model.encode(part)), 2048)
            self.assertLessEqual(len(part['options']), 5)
        count = len(model.calls)
        self.assertEqual(p.render(f), r)
        self.assertEqual(len(model.calls), count)

    def test_oversize_indivisible_record_and_chunk_cap_fallback(self):
        f = replace(make_frame('p', 1, 'decision', Counter({Atom('huge', ('x'*4000,)): 1})), options=frame().options)
        m = FakeModel()
        p = LLMPresenter(m, config(max_request_bytes=1024))
        r = p.render(f)
        self.assertTrue(r.fallback)
        self.assertEqual(len(r.options), 3)
        self.assertFalse(m.calls)
        p = LLMPresenter(FakeModel(), config(max_request_bytes=2048, max_chunks=1, max_options_per_request=2))
        self.assertTrue(p.render(frame(30)).fallback)
        self.assertFalse(p.model.calls)

    def test_retries_and_fallback_preserve_exact_menu(self):
        calls = []
        def fail_then_success(payload):
            calls.append(payload)
            return {} if len(calls) == 1 else reply(payload)
        p = LLMPresenter(FakeModel(fail_then_success), config(retries=1))
        self.assertEqual(p.render(frame()).source, 'llm')
        self.assertEqual(len(calls), 2)
        f = frame()
        for retryable, expected_calls in ((True, 3), (False, 1)):
            def fail(payload):
                raise ModelError('secret server error', retryable=retryable)
            m = FakeModel(fail)
            p = LLMPresenter(m, config(retries=2))
            r = p.render(f)
            self.assertEqual(len(m.calls), expected_calls)
            self.assertTrue(r.fallback)
            self.assertEqual(r.options, SymbolicPresenter().render(f).options)
            self.assertNotIn('secret', r.narrative)
            self.assertFalse(p.cache)

    def test_late_chunk_failure_never_exposes_partial_menu(self):
        seen = []
        def respond(payload):
            seen.append(payload)
            if len(seen) == 2:
                return {'narrative': 'invented', 'options': [{'id': 999, 'text': 'fake'}]}
            return reply(payload)
        p = LLMPresenter(FakeModel(respond), config(max_request_bytes=2048, max_options_per_request=2, retries=0))
        f = frame(30)
        r = p.render(f)
        self.assertTrue(r.fallback)
        self.assertEqual(r.options, SymbolicPresenter().render(f).options)
        self.assertNotIn('Visible state rendered.', r.narrative)

    def test_random_chunk_boundaries_never_drop_rows(self):
        rng = Random(134)
        for _ in range(40):
            f = frame(rng.randrange(1, 50))
            payload = f.payload()
            chunks = split_requests(FakeModel(), payload, rng.randrange(1200, 3500), 128, rng.randrange(1, 8))
            for key in SECTIONS:
                self.assertEqual([v for part, _ in chunks for v in part[key]], list(payload[key]))
