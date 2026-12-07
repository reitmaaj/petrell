import unittest
from random import Random

from petrell.categorical import Game
from petrell.categorical.query import ReferenceEvaluator


def raw():
    return {
        "types": {"Agent": ["a", "b"]},
        "fields": {
            "flag": {"args": [], "returns": "Bool", "initial": [False],
                     "visibility": "public"},
            "remember": {"args": [], "returns": "Bool", "initial": [False],
                         "visibility": "public"},
        },
        "predicates": {
            "p": {"params": {}, "body": ["get", "flag"]},
            "q": {"params": {}, "body": ["get", "remember"]},
        },
        "refresh": {"remember": {"params": {}, "value": ["pred", "p"]}},
        "invariants": {"same": ["eq", ["get", "flag"], ["get", "remember"]]},
        "decisions": {
            "toggle": {"params": {"a": "Agent"}, "by": "a",
                       "preferences": [{"when": ["not", ["get", "flag"]], "weight": 2}],
                       "outcomes": {"changed": {"effects": [
                           {"field": "flag", "at": [], "value": ["not", ["get", "flag"]]}]}}},
            "wait": {"params": {"a": "Agent"}, "by": "a",
                     "outcomes": {"waited": {"effects": []}}},
        },
    }


class IncrementalGameTests(unittest.TestCase):
    def assert_reference(self, game, state):
        e = game._evaluator(state)
        ref = ReferenceEvaluator(game.spec, game.category, state.values)
        for key in ref.derived:
            self.assertEqual(e.derived[key][1].values(), ref.derived[key][1].values())

    def test_shared_refresh_uses_provisional_world(self):
        spec = raw()
        spec["fields"]["copy"] = dict(spec["fields"]["remember"])
        spec["refresh"]["copy"] = dict(spec["refresh"]["remember"])
        game = Game.compile(spec)
        state = game.initial_state()
        choice = next(d for d in game.decisions(state, "a") if d.name == "toggle")
        state, _ = game.execute(state, choice, rng=Random(1))
        self.assertEqual(state.values, ((1,), (1,), (1,)))
        self.assert_reference(game, state)

    def test_successor_cache_and_branch(self):
        game = Game.compile(raw())
        initial = game.initial_state()
        initial_e = game._evaluator(initial)
        menu = game.decisions(initial, "a")
        choice = game.autonomous_choice(initial, menu, rng=Random(7))
        self.assertEqual(choice.name, "toggle")
        state, _ = game.execute(initial, choice, rng=Random(7))
        self.assertIs(game._cached_state, state)
        successor = game._cached_evaluator
        self.assertIs(game._evaluator(state), successor)
        self.assertEqual(state.values, ((1,), (1,)))
        self.assert_reference(game, state)
        self.assert_reference(game, initial)
        self.assertEqual(initial_e.derived["p"][1].values(), (0,))
        self.assert_reference(game, state)
        menu = game.decisions(state, "b")
        wait = next(d for d in menu if d.name == "wait")
        before = game._evaluator(state)
        after, _ = game.execute(state, wait, rng=Random(7))
        self.assertIs(game._evaluator(after), before)
        self.assertEqual(after.values, state.values)
        self.assert_reference(game, after)
