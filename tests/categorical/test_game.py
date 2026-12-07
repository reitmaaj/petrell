from dataclasses import replace
from random import Random
import unittest

from petrell.categorical import Game, InvalidTransition, SpecificationError


def treasure():
    return {
        "types": {"Agent": ["alice", "bob"], "Owner": ["none", "alice", "bob"]},
        "fields": {"owner": {"args": [], "returns": "Owner", "initial": ["none"],
                             "visibility": "public"}},
        "terminal": ["not", ["eq", ["get", "owner"], ["const", "Owner", "none"]]],
        "decisions": {"take": {"params": {"a": "Agent"}, "by": "a",
            "requires": ["eq", ["get", "owner"], ["const", "Owner", "none"]],
            "outcomes": {
                "alice_wins": {"when": ["eq", ["var", "a"], ["const", "Agent", "alice"]],
                               "effects": [{"field": "owner", "at": [],
                                            "value": ["const", "Owner", "alice"]}]},
                "bob_wins": {"when": ["eq", ["var", "a"], ["const", "Agent", "bob"]],
                             "effects": [{"field": "owner", "at": [],
                                          "value": ["const", "Owner", "bob"]}]}
            }}}
    }


class GameTests(unittest.TestCase):
    def test_round_and_paths(self):
        game = Game.compile(treasure())
        state = game.initial_state()
        a, = game.decisions(state, "alice")
        b, = game.decisions(state, "bob")
        with self.assertRaises(InvalidTransition):
            game.execute(state, replace(a))
        after, events = game.execute_round(state, [b, a], rng=Random(1))
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0].outcome, "alice_wins")
        self.assertEqual(events[1].outcome, "denied")
        self.assertTrue(game.finished(after))
        self.assertEqual(state.values, ((0,),))
        self.assertEqual(after.values, ((1,),))
        path = events[1].arrow @ events[0].arrow
        self.assertTrue(path.dom.same(game.paths.vertex(state.values)))
        self.assertTrue(path.cod.same(game.paths.vertex(after.values)))
        with self.assertRaises(InvalidTransition):
            game.execute(after, a)
        self.assertTrue(game.verify().proved)
        self.assertTrue(game.explore().proved)

    def test_hidden_outcomes_do_not_change_menu(self):
        raw = {
            "types": {"Agent": ["a"]},
            "fields": {"secret": {"args": [], "returns": "Bool", "initial": [False]}},
            "decisions": {"toggle": {"params": {"a": "Agent"}, "by": "a",
                "outcomes": {"change": {"effects": [{"field": "secret", "at": [],
                                                    "value": ["not", ["get", "secret"]]}]}}},
                "probe": {"params": {"a": "Agent"}, "by": "a",
                    "outcomes": {"yes": {"when": ["get", "secret"], "effects": []},
                                 "no": {"when": ["not", ["get", "secret"]], "effects": []}}}}
        }
        game = Game.compile(raw)
        s = game.initial_state()
        before = game.decisions(s, "a")
        after, event = game.execute(s, before[0], rng=Random(2))
        self.assertEqual(game.observe(s, "a").facts, game.observe(after, "a").facts)
        self.assertEqual([x.symbolic for x in before],
                         [x.symbolic for x in game.decisions(after, "a")])
        self.assertNotIn("secret", str(event.visible_to("a")))

    def test_verification_counterexamples(self):
        raw = treasure()
        raw["invariants"] = {"unowned": ["eq", ["get", "owner"],
                                          ["const", "Owner", "none"]]}
        game = Game.compile(raw)
        self.assertEqual(game.verify().findings["invariant_preservation"].status,
                         "disproved")
        self.assertEqual(game.verify(max_states=1).findings["invariant_preservation"].status,
                         "unknown")
        raw = treasure()
        del raw["decisions"]["take"]["outcomes"]["bob_wins"]
        self.assertEqual(Game.compile(raw).verify().findings["outcome_totality"].status,
                         "disproved")
        raw = treasure()
        effects = raw["decisions"]["take"]["outcomes"]["alice_wins"]["effects"]
        effects.append(effects[0])
        self.assertEqual(Game.compile(raw).verify().findings["unambiguous_effects"].status,
                         "disproved")


if __name__ == "__main__":
    unittest.main()
